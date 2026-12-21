"""One-shot chat dispatch uses synthetic provider results, never a paid endpoint."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from agentic_company import chat_dispatch
from agentic_company.chat_dispatch import dispatch_reserved_chat_run
from agentic_company.chat_run_preparation import prepare_linked_chat_run
from agentic_company.db import ConversationTurnRow, ModelBudgetReservationRow, ModelBudgetRow, ModelRunCallRow, ModelRunRow, make_session_factory
from agentic_company.main import create_app
from agentic_company.model_capacity import latest_capacity
from agentic_company.model_runs import ModelRunError
from agentic_company.oidc import SecuritySettings
from agentic_company.native_decisions import NATIVE_DECISION_SYSTEM_PROMPT
from agentic_company.provider_egress import ProviderEgressError
from test_model_connections import body as connection_body, master_key  # noqa: F401
from test_model_run_results import prepared_turn, price
from test_model_runs import setup
from test_security import grant, secured, signing_key  # noqa: F401


CONTEXT_TOKENS = 2048
OUTPUT_TOKENS = 10
RESERVATION = CONTEXT_TOKENS + OUTPUT_TOKENS
CONTRACT_MESSAGE = {"role": "system", "content": NATIVE_DECISION_SYSTEM_PROMPT}


def configured_run(tmp_path, master_key):
    url = f"sqlite:///{tmp_path / 'dispatch.db'}"
    client = TestClient(create_app(url))
    client.__enter__()
    wid, agent, connections, provider, model = setup(client)
    assert client.put(connections + "/budget-policy/current", json={
        "expected_version": 1, "limit_microusd": 10000,
    }).is_success
    price(client, wid, provider, model, 0, 1_000_000)
    capacity = client.put(f"/api/workspaces/{wid}/model-connections/{provider['id']}/models/{model['id']}/capacity",
        json={"expected_revision": 0, "expected_connection_version": 1,
              "expected_model_version": 1, "context_tokens": CONTEXT_TOKENS,
              "output_tokens": OUTPUT_TOKENS, "source_kind": "operator_contract"})
    assert capacity.status_code == 200, capacity.text
    conv, turns, turn, _ = prepared_turn(client, wid, agent)
    engine, factory = make_session_factory(url)
    with factory.begin() as session:
        run_id = prepare_linked_chat_run(session, SecuritySettings(), "local-operator",
            wid, conv["id"], turn["id"], CONTEXT_TOKENS, OUTPUT_TOKENS,
            latest_capacity(session, wid, model["id"]).id)[0].id
    return client, engine, factory, wid, model, turns, turn, run_id


def result(model_id, *, input_tokens=4, output_tokens=3):
    return {"model": model_id, "choices": [{"finish_reason": "stop",
        "message": {"role": "assistant", "content": "A recorded answer"}}],
        "usage": {"prompt_tokens": input_tokens, "completion_tokens": output_tokens,
                  "total_tokens": input_tokens + output_tokens}}


def test_dispatch_commits_claim_then_stores_answer_once(tmp_path, master_key):
    client, engine, factory, wid, model, turns, turn, run_id = configured_run(tmp_path, master_key)
    sends = []

    def send(base_url, api_key, payload, *, timeout_seconds):
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "dispatching"
            assert session.get(ModelRunCallRow, (run_id, 1)).state == "started"
        stop_path = f'{turns}/{turn["id"]}/run'
        assert client.post(stop_path + '/cancel').status_code == 200
        pending = client.get(stop_path).json()
        assert pending["state"] == "dispatching" and pending["stop_requested"]
        assert not pending["can_cancel"] and not pending["can_pause"]
        assert base_url == "https://models.example/v1" and api_key == "test-secret-123"
        assert payload["messages"] == [CONTRACT_MESSAGE, {"role": "user", "content": "Explain this briefly"}]
        assert payload["max_completion_tokens"] == 10 and payload["reasoning_effort"] == "medium"
        assert timeout_seconds == 60
        sends.append(1)
        return result(model["model_id"])

    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send)
        assert outcome.state == "completed" and len(sends) == 1
        assert dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send).state == "not_claimed"
        assert len(sends) == 1
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "completed"
            assert session.get(ModelBudgetRow, wid).reserved_microusd == 0
            assert session.get(ModelBudgetRow, wid).spent_microusd == 7
            assert session.get(ConversationTurnRow, turn["id"]).response_text == "A recorded answer"
        assert client.get(turns).json()["items"][0]["response_available"]
        snapshot = client.get(f'{turns}/{turn["id"]}/run').json()
        assert not snapshot["can_cancel"]
        assert [(call["state"], call["input_tokens"], call["output_tokens"]) for call in snapshot["model_calls"]] == [
            ("recorded", 4, 3)]
    finally:
        engine.dispose()
        client.__exit__(None, None, None)


@pytest.mark.parametrize("upgrade_pause", [False, True])
def test_owner_can_cancel_after_claim_before_send(tmp_path, master_key, monkeypatch, upgrade_pause):
    client, engine, factory, wid, _, turns, turn, run_id = configured_run(tmp_path, master_key)
    original = chat_dispatch.claim_linked_chat_dispatch
    settle = chat_dispatch.mark_model_pre_send_failure

    def claim(session, *args):
        result = original(session, *args)
        if result[0]:
            session.info["cancel_before_transport"] = True
        return result

    def cancel(session):
        if session.info.pop("cancel_before_transport", False):
            base = f'{turns}/{turn["id"]}/run'
            assert client.get(base).json()["can_cancel"]
            stopped = client.post(base + ("/pause" if upgrade_pause else "/cancel"))
            assert stopped.status_code == 200
            waiting = client.get(base).json()
            assert waiting["state"] == "dispatching" and waiting["stop_requested"]

    def settle_after_cancel(session, *args, **kwargs):
        assert kwargs["blocked_reason"] == "RUN_PAUSED"
        assert client.post(f'{turns}/{turn["id"]}/run/cancel').status_code == 200
        return settle(session, *args, **kwargs)

    monkeypatch.setattr(chat_dispatch, "claim_linked_chat_dispatch", claim)
    if upgrade_pause:
        monkeypatch.setattr(chat_dispatch, "mark_model_pre_send_failure", settle_after_cancel)
    event.listen(factory, "after_commit", cancel)
    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id,
            send=lambda *_args, **_kwargs: pytest.fail("Cancelled run must never reach transport"))
        assert (outcome.state, outcome.reason) == ("blocked", "RUN_CANCELLED")
        assert client.get(f'{turns}/{turn["id"]}/run').json()["blocked_reason"] == "RUN_CANCELLED"
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "cancelled"
            assert session.get(ModelRunCallRow, (run_id, 1)) is None
            budget = session.get(ModelBudgetRow, wid)
            assert budget.spent_microusd == budget.reserved_microusd == 0
    finally:
        event.remove(factory, "after_commit", cancel)
        engine.dispose()
        client.__exit__(None, None, None)


def test_pause_committed_before_presend_settlement_is_preserved(tmp_path, master_key, monkeypatch):
    client, engine, factory, wid, _, turns, turn, run_id = configured_run(tmp_path, master_key)
    settle = chat_dispatch.mark_model_pre_send_failure

    def reject_context(*args, **kwargs):
        raise ModelRunError("NATIVE_DECISION_CONTEXT_TOO_LARGE")

    def settle_after_pause(session, *args, **kwargs):
        assert kwargs["blocked_reason"] == "NATIVE_DECISION_CONTEXT_TOO_LARGE"
        assert client.post(f'{turns}/{turn["id"]}/run/pause').status_code == 200
        return settle(session, *args, **kwargs)

    monkeypatch.setattr(chat_dispatch, "start_model_call", reject_context)
    monkeypatch.setattr(chat_dispatch, "mark_model_pre_send_failure", settle_after_pause)
    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id,
            send=lambda *_args, **_kwargs: pytest.fail("A failed pre-send check must not call transport"))
        assert (outcome.state, outcome.reason) == ("blocked", "RUN_PAUSED")
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "paused"
            assert session.get(ConversationTurnRow, turn["id"]).blocked_reason == "RUN_PAUSED"
            assert session.get(ModelRunCallRow, (run_id, 1)) is None
            assert session.get(ModelBudgetRow, wid).reserved_microusd == 0
    finally:
        engine.dispose()
        client.__exit__(None, None, None)


@pytest.mark.parametrize("membership_change", ["revoked", "viewer"])
def test_membership_change_after_claim_blocks_plain_chat(secured, master_key, monkeypatch,
                                                          membership_change):
    client, app, token, _ = secured
    settings = app.state.security.settings
    factory = app.state.security.factory
    admin = "Bearer " + token()
    client.headers["Authorization"] = admin
    wid, agent, connections, provider, model = setup(client)
    assert client.put(connections + "/budget-policy/current", json={
        "expected_version": 1, "limit_microusd": 10000,
    }).is_success
    price(client, wid, provider, model, 0, 1_000_000)
    capacity = client.put(f"/api/workspaces/{wid}/model-connections/{provider['id']}/models/{model['id']}/capacity",
        json={"expected_revision": 0, "expected_connection_version": 1,
              "expected_model_version": 1, "context_tokens": CONTEXT_TOKENS,
              "output_tokens": OUTPUT_TOKENS, "source_kind": "operator_contract"})
    assert capacity.status_code == 200, capacity.text
    principal = grant(client, token, wid, "writer", "editor")
    client.headers["Authorization"] = "Bearer " + token("writer")
    conv, _, turn, _ = prepared_turn(client, wid, agent)
    client.headers["Authorization"] = admin
    with factory.begin() as session:
        run_id = prepare_linked_chat_run(session, settings, principal, wid, conv["id"],
            turn["id"], CONTEXT_TOKENS, OUTPUT_TOKENS, latest_capacity(session, wid, model["id"]).id)[0].id
    original = chat_dispatch.claim_linked_chat_dispatch
    changes = []
    sends = []

    def track_claim(session, *args):
        outcome = original(session, *args)
        if outcome[0]:
            session.info["change_membership_after_claim"] = True
        return outcome

    def change_membership(session):
        if not session.info.pop("change_membership_after_claim", False):
            return
        if membership_change == "revoked":
            response = client.delete(f"/api/workspaces/{wid}/members/{principal}")
            assert response.status_code == 204, response.text
        else:
            assert grant(client, token, wid, "writer", "viewer") == principal
        changes.append(membership_change)

    def send(*args, **kwargs):
        sends.append(1)
        return result(model["model_id"])

    monkeypatch.setattr(chat_dispatch, "claim_linked_chat_dispatch", track_claim)
    event.listen(factory, "after_commit", change_membership)
    try:
        outcome = dispatch_reserved_chat_run(factory, settings, wid, run_id, send=send)
        assert outcome.state == "blocked" and outcome.reason == "PROVIDER_NOT_SENT"
        assert dispatch_reserved_chat_run(factory, settings, wid, run_id, send=send).state == "not_claimed"
        assert changes == [membership_change] and sends == []
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "cancelled"
            budget = session.get(ModelBudgetRow, wid)
            assert budget.reserved_microusd == budget.spent_microusd == 0
            stored = session.get(ConversationTurnRow, turn["id"])
            assert stored.state == "blocked" and stored.response_text is None
    finally:
        event.remove(factory, "after_commit", change_membership)


@pytest.mark.parametrize("connection_change", ["disabled", "rotated"])
def test_connection_change_after_claim_blocks_first_send(tmp_path, master_key, monkeypatch,
                                                         connection_change):
    client, engine, factory, wid, model, _, turn, run_id = configured_run(tmp_path, master_key)
    endpoint = f"/api/workspaces/{wid}/model-connections/{model['connection_id']}"
    original = chat_dispatch.claim_linked_chat_dispatch
    changed_versions = []
    sends = []

    def track_claim(session, *args):
        outcome = original(session, *args)
        if outcome[0]:
            session.info["change_connection_after_claim"] = True
        return outcome

    def change_connection(session):
        if not session.info.pop("change_connection_after_claim", False):
            return
        if connection_change == "disabled":
            response = client.post(endpoint + "/disable", json={"expected_version": 1})
        else:
            replacement = connection_body()
            del replacement["request_id"]
            replacement.update(expected_version=1, api_key="rotated-test-secret")
            response = client.put(endpoint, json=replacement)
        assert response.status_code == 200, response.text
        changed_versions.append(response.json()["version"])

    def send(*args, **kwargs):
        sends.append(1)
        return result(model["model_id"])

    monkeypatch.setattr(chat_dispatch, "claim_linked_chat_dispatch", track_claim)
    event.listen(factory, "after_commit", change_connection)
    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send)
        assert outcome.state == "blocked" and outcome.reason == "PROVIDER_NOT_SENT"
        assert changed_versions == [2] and sends == []
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "cancelled"
            budget = session.get(ModelBudgetRow, wid)
            assert budget.reserved_microusd == budget.spent_microusd == 0
            assert session.get(ConversationTurnRow, turn["id"]).blocked_reason == "PROVIDER_NOT_SENT"
    finally:
        event.remove(factory, "after_commit", change_connection)
        engine.dispose()
        client.__exit__(None, None, None)


def test_bad_usage_is_unknown_and_never_replayed(tmp_path, master_key):
    client, engine, factory, wid, model, turns, turn, run_id = configured_run(tmp_path, master_key)
    sends = []

    def send(*args, **kwargs):
        sends.append(1)
        return result(model["model_id"], input_tokens=CONTEXT_TOKENS + 1)

    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send)
        assert outcome.state == "unknown" and outcome.reason == "USAGE_EXCEEDS_BOUND"
        assert dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send).state == "not_claimed"
        assert len(sends) == 1
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "unknown"
            assert session.get(ModelBudgetRow, wid).reserved_microusd == RESERVATION
            assert session.query(ModelBudgetReservationRow).filter_by(run_id=run_id).one().state == "reserved"
            assert session.get(ConversationTurnRow, turn["id"]).response_text is None
        saved_turn = client.get(turns).json()["items"][0]
        assert saved_turn["state"] == "unknown" and saved_turn["blocked_reason"] == "USAGE_EXCEEDS_BOUND"
        event_path = turns + f"/{turn['id']}/run/events"
        assert client.get(event_path).json()["items"][-1]["reason"] == "USAGE_EXCEEDS_BOUND"
        conversation_path = turns.removesuffix("/turns")
        message = client.post(conversation_path + "/messages", json={
            "request_id": str(uuid4()), "content": "Follow-up"}).json()
        followup = client.post(turns, json={"request_id": str(uuid4()), "message_id": message["id"]}).json()
        readiness = client.get(conversation_path + "/readiness", params={"turn_id": followup["id"]}).json()
        assert readiness["history_state"] == "unavailable"
        assert readiness["history_blocker"] == "PRIOR_TURN_UNRESOLVED"
        assert "context_sha256" not in readiness
    finally:
        engine.dispose()
        client.__exit__(None, None, None)


def test_transport_exception_is_unknown_without_leaking_secret(tmp_path, master_key):
    client, engine, factory, wid, _, _, _, run_id = configured_run(tmp_path, master_key)

    def send(*args, **kwargs):
        raise RuntimeError("test-secret-123")

    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send)
        assert outcome.state == "unknown" and outcome.reason == "DISPATCH_FAILED"
        assert "test-secret-123" not in repr(outcome)
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "unknown"
    finally:
        engine.dispose()
        client.__exit__(None, None, None)


def test_proven_pre_send_failure_releases_reservation(tmp_path, master_key):
    client, engine, factory, wid, _, turns, turn, run_id = configured_run(tmp_path, master_key)

    def send(*args, **kwargs):
        raise ProviderEgressError("DNS_FAILED", outcome_unknown=False)

    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send)
        assert outcome.state == "blocked" and outcome.reason == "DNS_FAILED"
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "cancelled"
            assert session.get(ModelBudgetRow, wid).reserved_microusd == 0
            assert session.get(ModelBudgetRow, wid).spent_microusd == 0
            assert session.get(ConversationTurnRow, turn["id"]).state == "blocked"
            assert session.get(ConversationTurnRow, turn["id"]).blocked_reason == "PROVIDER_NOT_SENT"
        assert client.get(turns).json()["items"][0]["response_available"] is False
    finally:
        engine.dispose()
        client.__exit__(None, None, None)


@pytest.mark.parametrize("lifecycle", ["unchanged", "disable", "replace"])
def test_possible_send_failure_keeps_reservation(tmp_path, master_key, lifecycle):
    client, engine, factory, wid, model, _, _, run_id = configured_run(tmp_path, master_key)
    endpoint = f"/api/workspaces/{wid}/model-connections/{model['connection_id']}"
    sends = []

    def send(*args, **kwargs):
        sends.append(1)
        if lifecycle == "disable":
            changed = client.post(endpoint + "/disable", json={"expected_version": 1})
        elif lifecycle == "replace":
            replacement = connection_body()
            del replacement["request_id"]
            replacement.update(expected_version=1, api_key="synthetic-new-key")
            changed = client.put(endpoint, json=replacement)
        if lifecycle != "unchanged":
            assert changed.status_code == 200 and changed.json()["version"] == 2
            assert "synthetic-new-key" not in changed.text and "test-secret-123" not in changed.text
        raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=True)

    try:
        outcome = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send)
        assert outcome.state == "unknown" and outcome.reason == "PROVIDER_TIMEOUT"
        assert dispatch_reserved_chat_run(factory, SecuritySettings(), wid, run_id, send=send).state == "not_claimed"
        assert sends == [1]
        with factory() as session:
            assert session.get(ModelRunRow, run_id).state == "unknown"
            assert session.get(ModelBudgetRow, wid).reserved_microusd == RESERVATION
    finally:
        engine.dispose()
        client.__exit__(None, None, None)


def test_second_turn_receives_only_settled_first_answer(tmp_path, master_key):
    client, engine, factory, wid, model, turns, _, first_id = configured_run(tmp_path, master_key)
    try:
        first = dispatch_reserved_chat_run(factory, SecuritySettings(), wid, first_id,
            send=lambda *args, **kwargs: result(model["model_id"]))
        assert first.state == "completed"
        conversation_path = turns.removesuffix("/turns")
        message = client.post(conversation_path + "/messages", json={
            "request_id": str(uuid4()), "content": "And why?"}).json()
        turn = client.post(turns, json={"request_id": str(uuid4()), "message_id": message["id"]}).json()
        with factory.begin() as session:
            second_id = prepare_linked_chat_run(session, SecuritySettings(), "local-operator",
                wid, turn["conversation_id"], turn["id"], CONTEXT_TOKENS, OUTPUT_TOKENS,
                latest_capacity(session, wid, model["id"]).id)[0].id

        def second_send(base_url, api_key, payload, *, timeout_seconds):
            assert payload["messages"] == [
                CONTRACT_MESSAGE,
                {"role": "user", "content": "Explain this briefly"},
                {"role": "assistant", "content": "A recorded answer"},
                {"role": "user", "content": "And why?"}]
            return result(model["model_id"])

        assert dispatch_reserved_chat_run(factory, SecuritySettings(), wid, second_id,
                                          send=second_send).state == "completed"
        assert [item["state"] for item in client.get(turns).json()["items"]] == ["completed", "completed"]
    finally:
        engine.dispose()
        client.__exit__(None, None, None)
