"""Verify durable native model state after an abrupt worker process exit."""

import json
import os
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import ConversationTurnRow, ModelBudgetRow, ModelRunCallRow, ModelRunRow
from agentic_company.main import create_app
from test_chat_dispatch import result
from test_chat_execution_path import configure_dispatch, start_body
from test_model_connections import master_key  # noqa: F401
from test_model_run_results import prepared_turn
from test_model_runs import setup


EXIT_AT_FAULT = 73
INTERRUPTED_WORKER = """
import json
import os
import sys

from sqlalchemy import select

from agentic_company import chat_dispatch, chat_model_worker
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import ModelRunRow

fault, run_id, response_fixture, sends_file, fault_exit = sys.argv[1:]
exit_at_fault = int(fault_exit)

def intercepted_send(*args, **kwargs):
    with open(sends_file, "a", encoding="utf-8") as file:
        file.write("synthetic send" + chr(10))
    return json.loads(response_fixture)

def terminate_before_call(*args, **kwargs):
    os._exit(exit_at_fault)

def terminate_before_commit(*args, **kwargs):
    finalize(*args, **kwargs)
    os._exit(exit_at_fault)

def terminate_after_commit(*args, **kwargs):
    outcome = dispatch(*args, **kwargs)
    if outcome.state == "completed":
        os._exit(exit_at_fault)

finalize = chat_dispatch.finalize_conversation_run
dispatch = chat_model_worker.dispatch_reserved_chat_run
if fault == "claimed-before-call":
    chat_dispatch.start_model_call = terminate_before_call
elif fault == "result-before-commit":
    chat_dispatch.finalize_conversation_run = terminate_before_commit
elif fault == "committed-before-worker-return":
    chat_model_worker.dispatch_reserved_chat_run = terminate_after_commit
else:
    raise ValueError("Unexpected fault point")

worker = chat_model_worker.ChatModelWorker(os.environ["NATIVE_FAULT_DB_URL"],
    ConversationAuthoritySettings("local"), send=intercepted_send)
with worker.factory() as session:
    active = set(session.scalars(select(ModelRunRow.id).where(
        ModelRunRow.state.in_(("queued", "dispatching")))))
    assert active == {run_id}, "Expected only the admitted recovery fixture"
worker.run_once()
raise RuntimeError("The worker did not reach the selected fault point")
"""


def assert_isolated_queue(factory, allowed_run_id=None):
    with factory() as session:
        active = set(session.scalars(select(ModelRunRow.id).where(
            ModelRunRow.state.in_(("queued", "dispatching")))))
    assert active <= ({allowed_run_id} if allowed_run_id else set()), "Expected an isolated recovery queue"


@pytest.mark.parametrize(("fault", "state", "sent", "spent", "recovered"), [
    ("claimed-before-call", "cancelled", 0, 0, 1),
    ("result-before-commit", "unknown", 1, 0, 1),
    ("committed-before-worker-return", "completed", 1, 7, 0),
])
def test_model_worker_process_exit_preserves_call_and_budget(tmp_path, monkeypatch, master_key,
                                                           fault, state, sent, spent, recovered):
    api_url = os.getenv("AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_API_URL")
    model_url = os.getenv("AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_MODEL_URL")
    assert bool(api_url) == bool(model_url)
    if api_url:
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    url = api_url or f"sqlite:///{tmp_path / 'recovery.db'}"
    with TestClient(create_app(url)) as client:
        assert_isolated_queue(client.app.state.security.factory)
        wid, agent, _, provider, model = setup(client)
        configure_dispatch(client, wid, provider, model)
        conversation, turns, turn, _ = prepared_turn(client, wid, agent)
        readiness_url = f"/api/workspaces/{wid}/conversations/{conversation['id']}/readiness"
        readiness = client.get(readiness_url, params={"turn_id": turn["id"]}).json()
        assert readiness["ready"] is True
        prefix = f"{turns}/{turn['id']}"
        started = client.post(prefix + "/start", json=start_body(readiness))
        assert started.status_code == 202, started.text
        run_id = started.json()["run_id"]
        assert_isolated_queue(client.app.state.security.factory, run_id)

        sends_file = tmp_path / "synthetic-sends.txt"
        sends_file.touch(mode=0o600)
        test_directory = Path(__file__).resolve().parent
        env = {
            "PATH": os.environ["PATH"],
            "PYTHONPATH": os.pathsep.join((str(test_directory), str(test_directory.parent))),
            "NATIVE_FAULT_DB_URL": model_url or url,
            "AGENTIC_COMPANY_PROVIDER_MASTER_KEY_FILE": str(master_key),
            "AGENTIC_COMPANY_DB_BOOTSTRAP": "false",
        }
        if model_url:
            env["AGENTIC_COMPANY_EXPECTED_DB_ROLE"] = "agentic_company_model_worker"
        crashed = subprocess.run(
            [sys.executable, "-c", INTERRUPTED_WORKER, fault, run_id, json.dumps(result(model["model_id"])),
             str(sends_file),
             str(EXIT_AT_FAULT)],
            env=env, capture_output=True, timeout=30,
        )
        assert crashed.returncode == EXIT_AT_FAULT, crashed.returncode
        assert sends_file.read_text().splitlines() == ["synthetic send"] * sent

        if model_url:
            monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")

        def unexpected_send(*_args, **_kwargs):
            pytest.fail("Recovering a claimed or completed run must not resend")

        worker = ChatModelWorker(model_url or url, ConversationAuthoritySettings("local"), send=unexpected_send)
        try:
            assert_isolated_queue(worker.factory, run_id)
            assert worker.recover_interrupted() == recovered
            assert worker.recover_interrupted() == 0
            assert not worker.run_once()
        finally:
            worker.engine.dispose()

        trace = client.get(prefix + "/run/trace")
        assert trace.status_code == 200
        timeline = trace.json()
        assert timeline["run_id"] == run_id and timeline["state"] == state
        assert timeline["queue_wait_ms"] >= 0
        assert timeline["first_dispatch_event_id"] in {
            event["id"] for event in timeline["state_events"] if event["state"] == "dispatching"}
        assert timeline["provider_send_proven_by_fence"] is False
        assert timeline["business_acceptance_proven"] is False
        assert timeline["reservation_state"] == ("reserved" if state == "unknown" else "settled")
        assert timeline["reservation_matches_admission"] is True
        cursor = timeline["state_events"][0]["ag_ui_cursor"]
        events_url = prefix + "/run/ag-ui/events"
        replay = client.get(events_url, headers={"Last-Event-ID": cursor}).raise_for_status()
        observed = [line[4:] for line in replay.text.splitlines() if line.startswith("id: ")]
        assert observed == [event["ag_ui_cursor"] for event in timeline["state_events"][1:]]
        assert client.get(events_url, headers={"Last-Event-ID": observed[-1]}).raise_for_status().content == b""
        # Exercise the historical reader after the process restart. A cursor
        # from outside the SQL integer domain must fail before driver binding.
        history_url = prefix + "/run/history/" + run_id + "/events"
        assert client.get(history_url, params={"after": 2**31}).status_code == 409
        replayed = []
        after = 0
        for _ in range(len(timeline["state_events"])):
            page = client.get(history_url, params={"after": after, "limit": 1}).raise_for_status().json()
            assert page["run_id"] == run_id and page["historical_only"]
            replayed.extend(event["cursor"] for event in page["items"])
            if page["next_cursor"] is None:
                break
            assert page["next_cursor"] > after
            after = page["next_cursor"]
        assert replayed == [event["id"] for event in timeline["state_events"]]
        inspection = client.get(prefix + "/run")
        assert inspection.status_code == 200
        payload = inspection.json()
        assert payload["id"] == run_id and payload["state"] == state
        assert payload["reservation"]["state"] == ("reserved" if state == "unknown" else "settled")
        with client.app.state.security.factory() as session:
            turn_row = session.get(ConversationTurnRow, turn["id"])
            assert turn_row.response_text == ("A recorded answer" if state == "completed" else None)
            budget = session.get(ModelBudgetRow, wid)
            assert budget.spent_microusd == spent
            assert budget.reserved_microusd == (readiness["max_reservation_microusd"] if state == "unknown" else 0)
            call = session.get(ModelRunCallRow, (run_id, 1))
            assert (call.state if call else None) == {"cancelled": None, "unknown": "started", "completed": "recorded"}[state]
        assert sends_file.read_text().splitlines() == ["synthetic send"] * sent
