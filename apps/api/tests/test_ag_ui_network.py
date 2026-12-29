"""A separate HTTP consumer and packaged ASGI process share only the fixture DB."""
import json
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from agentic_company.main import create_app
from agentic_company.model_runs import claim_model_dispatch, mark_model_outcome_unknown
from test_model_connections import master_key  # noqa: F401
from test_project_execution import enroll, start
from test_run_references import configured


@contextmanager
def observer(database):
    # Bind before spawning to avoid a free-port selection race under xdist.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        command = """
import sys, uvicorn
from agentic_company.main import create_app
uvicorn.run(create_app(sys.argv[1]), fd=int(sys.argv[2]), access_log=False, log_level="warning")
"""
        child = subprocess.Popen([sys.executable, "-c", command, database, str(listener.fileno())],
                                 pass_fds=(listener.fileno(),))
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=12) as peer:
                yield peer
        finally:
            child.terminate()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def snapshot(lines, run_id, state):
    header = next(lines)
    assert header.startswith("id: ")
    event_id = header.removeprefix("id: ")
    raw = next(lines)
    assert raw.startswith("data: ") and "DO_NOT_EXPORT" not in raw
    event = json.loads(raw[6:])
    assert set(event) == {"type", "snapshot"} and event["type"] == "STATE_SNAPSHOT"
    item = event["snapshot"]
    assert set(item) == {"runId", "runVersion", "state", "reason", "occurredAt", "cursor"}
    assert type(item["cursor"]) is int and item["cursor"] > 0
    assert type(item["runVersion"]) is int and item["runVersion"] > 0
    assert item["runId"] == run_id and item["state"] == state
    assert event_id == f"{run_id}:{item['cursor']}" and next(lines) == ""
    return event_id


@pytest.mark.skipif(sys.platform == "win32", reason="This listener handoff requires POSIX descriptors")
def test_network_revoke_closes_lease_and_reconnect_replays_only_unseen_events(tmp_path, master_key):
    database = f"sqlite:///{tmp_path / 'network.db'}"
    with TestClient(create_app(database)) as owner:
        wid, agent, _ = configured(owner)
        base = f"/api/workspaces/{wid}"
        def post(url, **fields):
            return owner.post(url, json={"request_id": str(uuid4()), **fields}).raise_for_status().json()
        project, _ = enroll(owner, base, "Observer", limit=100000)
        executor = f"{base}/projects/{project}/execution/executors/local-operator"
        def grant(enabled, version):
            owner.put(executor, json={"enabled": enabled, "expected_version": version}).raise_for_status()
        conversation = post(base + "/conversations", title="Private", agent_id=agent, project_id=project)["id"]
        route = f"{base}/conversations/{conversation}"
        message = post(route + "/messages", content="DO_NOT_EXPORT")
        tid = post(route + "/turns", message_id=message["id"])["id"]
        factory = owner.app.state.security.factory
        admitted, _ = start(owner, route, tid)
        run_id = admitted.raise_for_status().json()["run_id"]
        path = f"{route}/turns/{tid}/run/ag-ui/events"
        with observer(database) as peer:
            with peer.stream("GET", path) as response:
                assert response.status_code == 200 and "text/event-stream" in response.headers["content-type"]
                lines = response.iter_lines()
                cursor = snapshot(lines, run_id, "queued")
                assert next(lines) == ": keepalive" and next(lines) == ""
                trace_path = path.removesuffix("ag-ui/events") + "trace"
                trace = peer.get(trace_path).raise_for_status().json()
                assert [e["ag_ui_cursor"] for e in trace["state_events"]] == [cursor]
                grant(False, 1)
                with factory.begin() as session:
                    assert claim_model_dispatch(session, wid, run_id)
                deadline = time.monotonic() + 10
                for line in lines:
                    assert line in ("", ": keepalive") and time.monotonic() < deadline
            resume = {"Last-Event-ID": cursor}
            assert peer.get(path, headers=resume).status_code == 404
            grant(True, 2)
            with factory.begin() as session:
                assert mark_model_outcome_unknown(session, wid, run_id)
            for bad in (cursor + "0" * 20, run_id + ":01", run_id + ":2147483648"):
                assert peer.get(path, headers={"Last-Event-ID": bad}).status_code == 400
            assert peer.get(path, headers=[("Last-Event-ID", cursor)] * 2).status_code == 400
            foreign = str(uuid4()) + ":" + cursor.split(":")[1]
            assert peer.get(path, headers={"Last-Event-ID": foreign}).status_code == 409
            with peer.stream("GET", path, headers=resume) as replay:
                lines = replay.raise_for_status().iter_lines()
                second = snapshot(lines, run_id, "dispatching")
                final = snapshot(lines, run_id, "unknown")
                assert len({cursor, second, final}) == 3 and not list(lines)
            # A different process must resume from the durable cursor without
            # process-local state, duplicating an event or replaying a model call.
            with observer(database) as replica:
                with replica.stream("GET", path, headers={"Last-Event-ID": second}) as resumed:
                    lines = resumed.raise_for_status().iter_lines()
                    assert snapshot(lines, run_id, "unknown") == final
                    assert not list(lines)
                assert replica.get(path, headers={"Last-Event-ID": final}).raise_for_status().content == b""
                grant(False, 3)
                assert replica.get(path, headers=resume).status_code == 404
                assert peer.get(path, headers=resume).status_code == 404
                grant(True, 4)
            assert peer.get(path, headers={"Last-Event-ID": final}).raise_for_status().content == b""
            # Regrant allows a new public-state lease. The original executor
            # generation no longer authorizes the private historical trace.
            assert peer.get(trace_path).status_code == 404
