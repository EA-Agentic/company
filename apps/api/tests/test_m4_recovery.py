"""AUTO-06. Exercise real admission and recovery with a deterministic provider."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import ModelBudgetRow
from agentic_company.main import create_app
from agentic_company.routine_auto_scheduler import process_due_routine
from test_chat_dispatch import CONTEXT_TOKENS, OUTPUT_TOKENS, result
from test_chat_execution_path import configure_dispatch
from test_model_connections import master_key  # noqa: F401
from test_model_runs import setup
from test_security import grant, secured_client, signing_key  # noqa: F401
from test_native_recovery_faults import EXIT_AT_FAULT, INTERRUPTED_WORKER, assert_isolated_queue

SLOT = datetime(2030, 7, 1, 10, 30, tzinfo=timezone.utc)
AMOUNT = CONTEXT_TOKENS * 2 + OUTPUT_TOKENS


def seed_schedule(client):
    wid, aid, _, provider, model = setup(client)
    configure_dispatch(client, wid, provider, model)
    return wid, review_schedule(client, wid, aid), model["model_id"]


def review_schedule(client, wid, aid, *, owner=None, reviewer=None):
    definition = {
        "title": "Scheduled release brief", "agent_id": aid,
        "objective": "Summarize this synthetic inventory record. All seven samples arrived.",
        "output_contract": "Return one short text statement about the record.",
        "schedule": {"cadence": "daily", "local_time": "10:30", "zone": "UTC", "start_on": "2030-07-01"},
        "execution_profile": "automatic_schedule_native_v1", "confirm_automatic_provider_send": True,
        "input_tokens": CONTEXT_TOKENS * 2, "output_tokens": OUTPUT_TOKENS,
        "budget_unit": "USD", "per_occurrence_limit": AMOUNT,
        "aggregate_limit": AMOUNT * 2, "max_occurrences": 2, "confirm_workspace_visibility": True,
    }
    path = f"/api/workspaces/{wid}/routines"
    draft = client.post(path, headers=owner, json={"request_id": str(uuid4()), "definition": definition})
    assert draft.status_code == 201, draft.text
    rid = draft.json()["routine_id"]
    approval = client.post(f"{path}/{rid}/review", headers=reviewer, json={
        "request_id": str(uuid4()), "decision": "accepted", "note": "Synthetic local confirmation",
        "expected_generation": draft.json()["generation"],
        "expected_version_sha256": draft.json()["version_sha256"],
    })
    assert approval.is_success, approval.text
    return rid


def tick(client, wid, rid, at=SLOT):
    security = client.app.state.security
    return process_due_routine(security.factory, security, wid, rid, now=at)


def dispatch(url, model_id, *, allow=True, authority=None):
    sends = []

    def synthetic(*args, **kwargs):
        sends.append(True)
        return result(model_id)

    worker = ChatModelWorker(url, authority or ConversationAuthoritySettings("local"), send=synthetic)
    try:
        assert worker.run_once()
        assert not worker.run_once()
        assert len(sends) == int(allow)
    finally:
        worker.engine.dispose()


@pytest.fixture
def isolated_queue(tmp_path, monkeypatch, master_key):
    api = os.getenv("AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_API_URL")
    model = os.getenv("AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_MODEL_URL")
    assert bool(api) == bool(model)
    if api:
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    else:
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "true")
        monkeypatch.delenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", raising=False)
    url = api or f"sqlite:///{tmp_path / 'scheduled.db'}"
    # Drive a fixed clock explicitly instead of running the background timer.
    monkeypatch.setenv("AGENTIC_COMPANY_ROUTINE_SCHEDULER_ENABLED", "false")
    return url, model or url


@pytest.fixture
def scheduled(monkeypatch, isolated_queue):
    url, worker_url = isolated_queue
    with TestClient(create_app(url)) as client:
        assert_isolated_queue(client.app.state.security.factory)
        wid, rid, model_id = seed_schedule(client)
        monkeypatch.setenv("AGENTIC_COMPANY_ROUTINE_SCHEDULER_ENABLED", "true")
        yield client, wid, rid, model_id, worker_url


def test_one_slot_one_output(scheduled, monkeypatch):
    client, wid, rid, model_id, worker_url = scheduled
    path = f"/api/workspaces/{wid}/routines/{rid}/occurrences"
    barrier = Barrier(2)

    def competing_scheduler(_):
        barrier.wait(timeout=10)
        return tick(client, wid, rid)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(competing_scheduler, range(2))) == [False, True]
    assert not tick(client, wid, rid)
    assert not tick(client, wid, rid, SLOT + timedelta(days=1))
    with monkeypatch.context() as patch:
        if worker_url.startswith("postgresql"):
            patch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        dispatch(worker_url, model_id)
    row, = client.get(path).json()["items"]
    assert row["state"] == "completed", row
    assert row["admission"]["settlement_state"] == "settled"
    output = f"{path}/{row['id']}/output"
    candidate = client.get(output).json()
    assert candidate["state"] == "eligible", candidate
    assert candidate["response_sha256"] == hashlib.sha256(b"A recorded answer").hexdigest()
    pin = {"expected_candidate_sha256": candidate["candidate_sha256"]}
    assert client.post(output + "/prepare", json={**pin, "confirm_review_share": 1}).status_code == 422
    assert client.get(output).json()["state"] == "eligible"
    share = client.post(output + "/prepare", json={**pin, "confirm_review_share": True})
    assert share.status_code == 201 and share.json()["state"] == "pending_review", share.text
    assert client.post(output + "/withdraw", json={**pin, "confirm_withdrawal": 1}).status_code == 422
    assert client.get(output).json()["state"] == "pending_review"
    decision = {**pin, "decision": "accepted", "note": "Synthetic local decision only",
                "confirm_workspace_publication": True}
    assert client.post(output + "/decision", json={**decision, "expected_candidate_sha256": "0"*64}).status_code == 409
    accepted = client.post(output + "/decision", json=decision)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["publication_available"]
    assert client.post(output + "/decision", json=decision).json() == accepted.json()
    artifact = accepted.json()["artifact_id"]
    assert client.get(f"/api/workspaces/{wid}/artifacts/{artifact}/content").content == b"A recorded answer"
    assert not tick(client, wid, rid)
    assert client.get(path).json()["items"] == [row]


@pytest.mark.parametrize("change", ["pause", "archive", "versions", "unbind"])
def test_queued_routine_loses_send_authority(scheduled, monkeypatch, change):
    client, wid, rid, model_id, worker_url = scheduled
    path = f"/api/workspaces/{wid}/routines/{rid}"
    assert tick(client, wid, rid)
    snapshot = client.get(path).json()
    binding = {"request_id": str(uuid4()), "expected_generation": snapshot["generation"],
               "expected_version_sha256": snapshot["version_sha256"]}
    if change == "unbind":
        aid = snapshot["definition"]["agent_id"]
        response = client.put(f"/api/workspaces/{wid}/model-connections/agent-bindings/{aid}",
                              json={"expected_version": 1, "model_id": None})
    elif change == "versions":
        response = client.post(path + "/versions", json={**binding,
            "definition": {**snapshot["definition"], "title": "Changed release brief"}})
    else:
        response = client.post(path + "/" + change, json={**binding, "note": "Suspend pending dispatch"})
    assert response.is_success, response.text
    with monkeypatch.context() as patch:
        if worker_url.startswith("postgresql"):
            patch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        dispatch(worker_url, model_id, allow=False)
    row, = client.get(path + "/occurrences").json()["items"]
    assert row["routine_version"] == 1
    assert row["state"] == "cancelled", row
    assert row["admission"]["settlement_state"] == "settled"
    assert not tick(client, wid, rid)
    with client.app.state.security.factory() as session:
        budget = session.get(ModelBudgetRow, wid)
        assert budget.spent_microusd == budget.reserved_microusd == 0


def test_blocked_budget_leaves_no_partial_intent(scheduled):
    client, wid, rid, *_ = scheduled
    budget = f"/api/workspaces/{wid}/model-connections/budget-policy/current"
    update = client.put(budget, json={"expected_version": 2, "limit_microusd": AMOUNT - 1})
    assert update.is_success, update.text
    assert not tick(client, wid, rid)
    assert not tick(client, wid, rid)
    assert_isolated_queue(client.app.state.security.factory)
    assert client.get(f"/api/workspaces/{wid}/routines/{rid}/occurrences").json()["items"] == []


@pytest.mark.parametrize(("fault", "state", "sent", "spent", "recovered"), [
    ("claimed-before-call", "cancelled", 0, 0, 1),
    ("result-before-commit", "unknown", 1, 0, 1),
    ("committed-before-worker-return", "completed", 1, 7, 0),
])
def test_routine_worker_crash_does_not_replay(scheduled, tmp_path, monkeypatch, master_key,
                                             fault, state, sent, spent, recovered):
    client, wid, rid, model_id, worker_url = scheduled
    assert tick(client, wid, rid)
    path = f"/api/workspaces/{wid}/routines/{rid}/occurrences"
    row, = client.get(path).json()["items"]
    run_id = row["admission"]["run_id"]
    sends = tmp_path / "synthetic-sends.txt"
    sends.touch(mode=0o600)
    tests = Path(__file__).resolve().parent
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": os.pathsep.join((str(tests), str(tests.parent))),
           "NATIVE_FAULT_DB_URL": worker_url, "AGENTIC_COMPANY_DB_BOOTSTRAP": "false",
           "AGENTIC_COMPANY_PROVIDER_MASTER_KEY_FILE": str(master_key)}
    if worker_url.startswith("postgresql"):
        env["AGENTIC_COMPANY_EXPECTED_DB_ROLE"] = "agentic_company_model_worker"
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
    crashed = subprocess.run(
        [sys.executable, "-c", INTERRUPTED_WORKER, fault, run_id, json.dumps(result(model_id)),
         str(sends), str(EXIT_AT_FAULT)],
        env=env, capture_output=True, timeout=40)
    assert crashed.returncode == EXIT_AT_FAULT
    assert not tick(client, wid, rid)
    worker = ChatModelWorker(worker_url, ConversationAuthoritySettings("local"),
                             send=lambda *_args, **_kwargs: pytest.fail("No retry authorized"))
    try:
        assert worker.recover_interrupted() == recovered
        assert worker.recover_interrupted() == 0
        assert not worker.run_once()
    finally:
        worker.engine.dispose()
    assert not tick(client, wid, rid)
    if state == "unknown":
        assert not tick(client, wid, rid, SLOT + timedelta(days=1))
    current, = client.get(path).json()["items"]
    assert current["id"] == row["id"] and current["admission"]["run_id"] == run_id
    assert current["state"] == state
    assert current["admission"]["settlement_state"] == ("reserved" if state == "unknown" else "settled")
    assert sends.read_text().splitlines() == ["synthetic send"] * sent
    with client.app.state.security.factory() as session:
        budget = session.get(ModelBudgetRow, wid)
        assert budget.spent_microusd == spent
        assert budget.reserved_microusd == (AMOUNT if state == "unknown" else 0)
    output = client.get(f"{path}/{row['id']}/output").json()
    assert output["state"] == ("eligible" if state == "completed" else "unavailable")


@pytest.mark.parametrize("revoked", ["owner", "reviewer", None])
def test_scheduled_authority_and_private_review(isolated_queue, monkeypatch, signing_key, revoked):
    url, worker_url = isolated_queue
    with TestClient(create_app(url)) as local:
        assert_isolated_queue(local.app.state.security.factory)
        wid, aid, _, provider, model = setup(local)
        configure_dispatch(local, wid, provider, model)
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    with secured_client(url, signing_key) as (client, app, token, _):
        for subject, role in (("owner", "editor"), ("reviewer", "reviewer"), ("reader", "viewer")):
            grant(client, token, wid, subject, role)
        owner, reviewer, reader = [{"Authorization": "Bearer " + token(subject)}
                                    for subject in ("owner", "reviewer", "reader")]
        rid = review_schedule(client, wid, aid, owner=owner, reviewer=reviewer)
        cue, = client.get(f"/api/workspaces/{wid}/routine-attention", headers=owner).json()["items"]
        assert cue["kind"] == "accept" and cue["routine_id"] == rid and cue["present"]
        assert not client.get(f"/api/workspaces/{wid}/routine-attention", headers=reader).json()["items"]
        monkeypatch.setenv("AGENTIC_COMPANY_ROUTINE_SCHEDULER_ENABLED", "true")
        assert tick(client, wid, rid)
        if revoked:
            grant(client, token, wid, revoked, "viewer")
        settings = app.state.security.settings
        authority = ConversationAuthoritySettings("oidc", settings.issuer, settings.admin_subjects)
        with monkeypatch.context() as patch:
            if worker_url.startswith("postgresql"):
                patch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
            dispatch(worker_url, model["model_id"], allow=not revoked, authority=authority)
        path = f"/api/workspaces/{wid}/routines/{rid}/occurrences"
        row, = client.get(path, headers=reader).json()["items"]
        assert not {"recorded_response_sha256", "turn_id", "conversation_id", "run_id"} & row["admission"].keys()
        output = f"{path}/{row['id']}/output"
        assert client.get(output, headers=reader).json()["state"] == "unavailable"
        assert client.get(output, headers=reviewer).json()["state"] == "unavailable"
        if revoked:
            assert row["state"] == "cancelled"
            assert not tick(client, wid, rid, SLOT + timedelta(days=1))
            return
        assert row["state"] == "completed"
        candidate = client.get(output, headers=owner).json()
        pin = {"expected_candidate_sha256": candidate["candidate_sha256"]}
        assert client.post(output + "/prepare", headers=owner,
                           json={**pin, "confirm_review_share": True}).status_code == 201
        assert client.get(output, headers=reviewer).json()["text"] == "A recorded answer"
        assert "text" not in client.get(output, headers=reader).json()
        grant(client, token, wid, "reviewer", "viewer")
        assert "text" not in client.get(output, headers=reviewer).json()
        attempt = client.post(output + "/decision", headers=reviewer, json={**pin,
            "decision": "accepted", "note": "Must deny after role revocation", "confirm_workspace_publication": True})
        assert attempt.status_code == 403


def test_admission_requires_boolean_consent():
    from agentic_company.routine_admission import Admit
    from pydantic import ValidationError

    quote = {"expected_generation": 1, "expected_version_sha256": "a" * 64,
             "expected_payload_sha256": "b" * 64, "confirm_reservation_amount": AMOUNT, "budget_unit": "USD"}
    for invalid in (1, 1.0, False, "true", None):
        with pytest.raises(ValidationError):
            Admit(**quote, confirm_provider_send=invalid)
    assert Admit(**quote, confirm_provider_send=True).confirm_provider_send is True
