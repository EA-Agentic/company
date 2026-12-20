"""Reviewed native routine authority, slot timing and signed event receipts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import time
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from agentic_company import routine_event_ingress
from agentic_company.main import create_app
from agentic_company.routine_scheduler import RoutineSchedule, due_slot, preview_slots
from test_chat_execution_path import configure_dispatch
from test_model_connections import master_key  # noqa: F401
from test_model_runs import setup
from test_security import grant, secured_client, signing_key  # noqa: F401


def binding(receipt):
    return {"expected_generation": receipt["generation"], "expected_version_sha256": receipt["version_sha256"]}


@pytest.fixture
def reviewed(tmp_path, monkeypatch, signing_key, master_key):
    url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") or f"sqlite:///{tmp_path}/routine.db"
    if url.startswith("postgresql"):
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(url)) as local:
        wid, agent, _, provider, model = setup(local)
        configure_dispatch(local, wid, provider, model)
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    with secured_client(url, signing_key) as (client, _, token, _):
        grant(client, token, wid, "scheduler", "editor")
        grant(client, token, wid, "auditor", "reviewer")
        owner = {"Authorization": "Bearer " + token("scheduler")}
        reviewer = {"Authorization": "Bearer " + token("auditor")}
        clock = datetime.now(timezone.utc)
        path = f"/api/workspaces/{wid}/routines"
        definition = {"title": "Inventory", "objective": "Check the inventory report",
                      "output_contract": "List missing items", "agent_id": agent,
                      "schedule": {"cadence": "daily", "zone": "UTC", "local_time": clock.strftime("%H:%M"),
                                   "start_on": clock.date().isoformat()},
                      "input_tokens": 10, "output_tokens": 5, "budget_unit": "USD", "per_occurrence_limit": 50,
                      "aggregate_limit": 150, "max_occurrences": 3, "confirm_workspace_visibility": True}
        result = client.post(path, headers=owner, json={"request_id": str(uuid4()), "definition": definition})
        assert result.status_code == 201, result.text
        route = f"{path}/{result.json()['routine_id']}"
        review = {"request_id": str(uuid4()), **binding(result.json()), "decision": "accepted",
                  "note": "The captured scope and budget are acceptable."}
        approved = client.post(route + "/review", headers=reviewer, json=review)
        assert approved.status_code == 200, approved.text
        yield client, token, wid, route, owner, definition, approved.json()


def test_version_visibility_and_scope_must_be_explicit(reviewed):
    client, token, wid, route, owner, definition, accepted = reviewed
    create = {"request_id": str(uuid4()), **binding(accepted)}
    for change, code in (({"confirm_workspace_visibility": 1}, 422),
                         ({"schedule": {**definition["schedule"], "zone": "localtime"}}, 422),
                         ({"agent_id": str(uuid4())}, 409), ({"per_occurrence_limit": 51}, 422)):
        res = client.post(route + "/versions", headers=owner, json={**create, "definition": {**definition, **change}})
        assert res.status_code == code, res.text
    assert client.get(route, headers=owner).json()["state"] == "reviewed"
    grant(client, token, wid, "auditor", "viewer")
    denied = client.post(route + "/occurrences/materialize", headers=owner, json=binding(accepted))
    assert denied.status_code == 409 and "reviewer" in denied.text
    assert client.get(route + "/occurrences", headers=owner).json()["items"] == []


def test_calendar_gaps_folds_and_bounded_admission():
    def schedule(zone, start, clock, **kwargs):
        return RoutineSchedule(zone=zone, start_on=start, local_time=clock, **({"cadence": "daily"} | kwargs))
    ny = schedule("America/New_York", "2026-03-08", "02:30", cadence="weekly", weekday=6)
    now = datetime.fromisoformat("2026-03-08T06:00:00+00:00")
    preview = preview_slots(ny, now, limit=1)
    assert preview["skipped_gap_dates"] == ["2026-03-08"]
    assert preview["items"][0]["utc"] == "2026-03-15T06:30:00+00:00"
    folded = schedule("America/New_York", "2026-11-01", "01:30")
    first = datetime.fromisoformat("2026-11-01T05:30:00+00:00")
    assert due_slot(folded, first + timedelta(minutes=5)) == first
    assert due_slot(folded, first + timedelta(minutes=5, seconds=1)) is None
    assert due_slot(folded, first + timedelta(hours=1)) is None
    assert due_slot(folded, first + timedelta(days=40)) is None
    # Samoa skipped 30 December entirely. The prior 23:59 is still within five minutes.
    samoa = schedule("Pacific/Apia", "2011-12-29", "23:59")
    slot = datetime.fromisoformat("2011-12-30T09:59:00+00:00")
    assert due_slot(samoa, slot + timedelta(minutes=2)) == slot
    with pytest.raises(ValueError):
        schedule("UTC", 1699920000, "11:00")


def test_two_materializers_share_one_persisted_slot(reviewed):
    client, _, _, route, owner, _, accepted = reviewed

    def request(_):
        result = client.post(route + "/occurrences/materialize", headers=owner, json=binding(accepted))
        assert result.status_code == 201, result.text
        return result.json()["id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(request, range(2))
    assert a == b == request(None)
    assert [row["id"] for row in client.get(route + "/occurrences", headers=owner).json()["items"]] == [a]


def test_signed_delivery_identity_rotation_and_live_authority(reviewed, monkeypatch):
    client, token, wid, route, owner, _, accepted = reviewed
    key = uuid4().hex
    source = "inventory-" + uuid4().hex
    other = "audit-" + uuid4().hex
    settings = {"workspace_id": wid, "routine_id": accepted["routine_id"], "generation": accepted["generation"],
                "version_sha256": accepted["version_sha256"], "secret_env": "AGENTIC_ROUTINE_SECRET_TEST",
                "event_kind": "inventory"}
    monkeypatch.setenv(settings["secret_env"], key)
    monkeypatch.setenv("AGENTIC_ROUTINE_EVENT_SOURCES", json.dumps({source: settings, other: settings}))
    body = b'{"event_id":"order-1","kind":"inventory"}'

    def send(payload=body, channel=source, secret=key, age=0, duplicate=False):
        timestamp = str(int(time.time()) - age)
        signed = f"v1\n{channel}\n{timestamp}\n".encode() + payload
        signature = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
        headers = [("X-Agentic-Timestamp", timestamp), ("X-Agentic-Signature", signature)]
        if duplicate:
            headers.append(headers[0])
        return client.post("/api/routine-events/" + channel, content=payload, headers=headers)

    assert send(secret="wrong").status_code == 401
    assert send(age=310).status_code == 401
    assert send(duplicate=True).status_code == 401
    with monkeypatch.context() as patch:
        now = datetime.now(timezone.utc)
        instants = iter((now, now + timedelta(minutes=6)))

        class DelayedUpload:
            @staticmethod
            def now(zone):
                return next(instants)

        patch.setattr(routine_event_ingress, "datetime", DelayedUpload)
        assert send().status_code == 401
    assert send(b"x" * 8193).status_code == 413
    assert send(body[:-1] + b',"instruction":"select a new target"}').status_code == 422
    assert client.get(route + "/occurrences", headers=owner).json()["items"] == []
    receipt = send()
    assert receipt.status_code == 201, receipt.text
    assert receipt.json()["payload_sha256"] == hashlib.sha256(body).hexdigest()
    assert send().json() == receipt.json()
    assert send(body + b" ").status_code == 409
    assert send(channel=other).json()["id"] != receipt.json()["id"]
    rotated = uuid4().hex
    monkeypatch.setenv(settings["secret_env"], rotated)
    assert send().status_code == 401
    assert send(secret=rotated).json() == receipt.json()
    grant(client, token, wid, "scheduler", "viewer")
    denied = send(body.replace(b"order-1", b"order-2"), secret=rotated)
    assert denied.status_code == 409, denied.text
    rows = client.get(route + "/occurrences", headers=owner).json()["items"]
    assert len(rows) == 2 and all(row["admission"] is None for row in rows)
