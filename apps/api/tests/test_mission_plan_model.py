"""Exercise the priced Mission queue through separate model and planner workers."""
import json
import os
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import MissionPlanModelRunRow, ModelBudgetReservationRow, ModelRunCallRow, ModelRunRow, make_session_factory
from agentic_company.main import create_app
from agentic_company.mission_graph import PlanDraft, PlanTask
from agentic_company.mission_worker import claim_job, finalize_job, process_one, recover_expired
from agentic_company.project_scope_models import ProjectBudgetRow
from agentic_company.provider_egress import ProviderEgressError

from test_chat_dispatch import result
from test_context_manifest import canonical_bytes
from test_model_connections import master_key  # noqa: F401
from test_model_runs import setup
from test_project_execution import enroll
from test_provider_egress import COMPLETE_USAGE, DONE, frame, install_transport, text_chunks


def plan():
    return PlanDraft(
        summary="Audit the sample warehouse and document the count.",
        steps=["Count items in the sample", "Record the resulting count"],
        acceptance_criteria=["The sample count is recorded."],
        tasks=[
            PlanTask(key="count-inventory", title="Count items", deliverable="Count of the sample items"),
            PlanTask(key="record-count", title="Record the count", deliverable="Report with the sample item count",
                     depends_on=["count-inventory"]),
        ],
    )


def configure(client):
    wid, agent, connections, provider, model = setup(client)
    route = f"{connections}/{provider['id']}/models/{model['id']}"
    version = {"expected_revision": 0, "expected_connection_version": 1, "expected_model_version": 1}
    assert client.put(route + "/capacity", json={
        **version, "context_tokens": 12000, "output_tokens": 1024, "source_kind": "operator_contract",
    }).status_code == 200
    assert client.put(route + "/pricing", json={
        **version, "input_microusd_per_million": 1000, "output_microusd_per_million": 1000,
    }).status_code == 200
    root = f"/api/workspaces/{wid}"
    mission = client.post(root + "/missions", json={"objective": "Audit the fictional warehouse inventory"}).json()
    return root, agent, model, f"{root}/missions/{mission['id']}"


def confirmation_for(client, path, agent):
    response = client.get(path + "/plan/readiness", params={"agent_id": agent})
    assert response.status_code == 200, response.text
    return {**response.json(), "request_key": str(uuid4())}


def no_legacy_calls(*_):
    pytest.fail("A managed attempt must never call the legacy planner")


@pytest.mark.parametrize("outcome", ["proposed", "unknown", "invalid", "recover"])
def test_managed_plan_lifecycle(tmp_path, master_key, outcome):
    url = f"sqlite:///{tmp_path / 'mission-model.db'}"
    engine, factory = make_session_factory(url)
    with TestClient(create_app(url)) as client:
        root, agent, model, path = configure(client)
        project, _ = enroll(client, root, "Scoped planning")
        mid = path.rsplit("/", 1)[-1]
        request = confirmation_for(client, path, agent)
        assert client.put(f"{root}/projects/{project}/missions/{mid}").status_code == 200
        assert client.post(path + "/plan", json=request).status_code == 409
        assert client.get(path).json()["state"] == "draft"
        request = confirmation_for(client, path, agent)
        assert request["project_id"] == project
        assert request["output_tokens"] == 1024
        assert client.post(path + "/plan", json=request).status_code == 202
        assert client.post(path + "/plan", json=request).status_code == 202
        assert client.post(path + "/plan", json={**request, "request_key": str(uuid4())}).status_code == 409
        assert not process_one(factory, url, runner=no_legacy_calls)
        with factory() as session:
            run_id = session.scalars(select(MissionPlanModelRunRow.run_id)).one()
            assert session.get(ProjectBudgetRow, (root.rsplit("/", 1)[-1], project)).reserved_microusd == request["maximum_reservation"]
        sends = []

        def send(_url, _key, payload, **_):
            sends.append(payload)
            assert "tools" not in payload
            assert "fictional warehouse" in payload["messages"][-1]["content"]
            if outcome == "unknown":
                raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=True)
            reply = result(model["model_id"], input_tokens=180, output_tokens=120)
            reply["choices"][0]["message"]["content"] = (
                '{"broken": true}' if outcome == "invalid" else plan().model_dump_json()
            )
            return reply

        worker = ChatModelWorker(url, ConversationAuthoritySettings("local"), send=send)
        try:
            assert worker.run_once()
            assert not worker.run_once()
        finally:
            worker.engine.dispose()
        if outcome == "recover":
            expired = datetime.now(timezone.utc) - timedelta(minutes=10)
            claim = claim_job(factory, now=expired)
            assert claim and claim[0] == mid
            assert recover_expired(factory) == 1
            assert not finalize_job(factory, mid, claim[1], proposal=plan())
        assert process_one(factory, url, runner=no_legacy_calls)
        assert not process_one(factory, url, runner=no_legacy_calls)
        assert len(sends) == 1
        mission = client.get(path).json()
        assert mission["attempts"] == 1
        assert client.post(path + "/plan", json=request).status_code == 202
        with factory() as session:
            run = session.get(ModelRunRow, run_id)
            receipt = session.scalars(select(ModelBudgetReservationRow)).one()
            assert receipt.state == ("reserved" if outcome == "unknown" else "settled")
            if outcome != "unknown":
                assert run.input_tokens_used == 180
        if outcome == "unknown":
            assert mission["state"] == "blocked"
            assert mission["error_code"] == "PLAN_MODEL_OUTCOME_UNKNOWN"
            assert client.post(path + "/plan").status_code == 409
            assert client.get(path + "/plan/readiness", params={"agent_id": agent}).status_code == 409
            row = client.get(root + "/model-runs/unknown").json()["items"][0]
            closed = client.post(root + f"/model-runs/{run_id}/close-unknown", json={
                "request_id": str(uuid4()), "expected_run_version": row["run_version"],
                "confirm_charge_full_reservation": True,
            })
            assert closed.status_code == 200, closed.text
            new_request = confirmation_for(client, path, agent)
            assert new_request["request_key"] != request["request_key"]
            assert not process_one(factory, url, runner=no_legacy_calls)
        elif outcome == "invalid":
            assert mission["state"] == "failed"
            assert mission["proposal"] is None
            assert mission["error_code"] == "PLAN_MODEL_OUTPUT_INVALID"
        else:
            assert mission["state"] == "proposed"
            assert mission["proposal"] == plan().model_dump()
            assert client.post(path + "/approve").status_code == 409
            assert client.post(path + "/approve", json={"expected_plan_sha256": "a" * 64}).status_code == 409
            assert client.post(path + "/approve", json={"expected_plan_sha256": mission["plan_sha256"]}).status_code == 200
    engine.dispose()


@pytest.mark.skipif(not all(os.getenv(var) for var in (
    "AGENTIC_COMPANY_TEST_DB_API_URL", "AGENTIC_COMPANY_TEST_DB_MODEL_URL", "AGENTIC_COMPANY_TEST_DB_PLANNER_URL",
)), reason="Disposable API, Model and Planner PostgreSQL roles are required")
def test_budgeted_mission_under_separate_postgres_roles(monkeypatch, master_key):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    planner_url = os.environ["AGENTIC_COMPANY_TEST_DB_PLANNER_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        _, agent, model, path = configure(client)
        started = client.post(path + "/plan", json=confirmation_for(client, path, agent))
        assert started.status_code == 202
        sent = []

        def send(_url, _key, payload, **_):
            sent.append(payload)
            reply = result(model["model_id"], input_tokens=180, output_tokens=120)
            reply["choices"][0]["message"]["content"] = plan().model_dump_json()
            return reply

        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        worker = ChatModelWorker(model_url, ConversationAuthoritySettings("local"), send=send)
        planner_engine, planner_factory = make_session_factory(planner_url, expected_role="agentic_company_planner_worker")
        try:
            assert worker.run_once()
            mission_id = path.rsplit("/", 1)[-1]
            from agentic_company.call_context import checked_call_context
            with client.app.state.security.factory() as session:
                plan_run = session.scalar(select(MissionPlanModelRunRow).filter_by(mission_id=mission_id))
                run = session.get(ModelRunRow, plan_run.run_id)
                call = session.get(ModelRunCallRow, (run.id, 1))
                manifest = checked_call_context(run, call)
                [payload] = sent
                assert manifest.kind == "planning"
                assert manifest.payload_sha256 == sha256(canonical_bytes(payload)).hexdigest()
                assert manifest.messages_sha256 == sha256(canonical_bytes(payload["messages"])).hexdigest()
            with planner_factory() as session:
                with pytest.raises(ProgrammingError):
                    session.execute(text("SELECT response_text FROM conversation_turns LIMIT 1"))
            assert process_one(planner_factory, planner_url, runner=no_legacy_calls)
            assert client.get(path).json()["state"] == "proposed"
        finally:
            worker.engine.dispose()
            planner_engine.dispose()


def save_clarification(client, path, source, version, answer):
    saved = client.put(path + "/questions", json={
        "plan_sha256": source, "question_index": 0, "expected_version": version, "answer": answer,
    })
    assert saved.status_code == 200, saved.text


def revision_confirmation(client, path, agent):
    response = client.get(path + "/plan/revisions/readiness", params={"agent_id": agent})
    assert response.status_code == 200, response.text
    quote = response.json()
    source = quote.pop("source_plan_sha256")
    answers = quote.pop("clarifications_sha256")
    versions = quote.pop("answer_versions")
    return {"request_id": str(uuid4()), "source_plan_sha256": source,
            "clarifications_sha256": answers, "model": quote}, versions


@pytest.mark.parametrize("outcome", ["recovered", "unchanged", "unknown"])
def test_priced_revision_uses_exact_saved_answers_and_one_send(tmp_path, master_key, outcome):
    url = f"sqlite:///{tmp_path / 'revision-model.db'}"
    engine, factory = make_session_factory(url)
    original = plan().model_copy(update={"open_questions": ["Which method verifies the count?"]})
    revised = plan().model_copy(update={"summary": "Use paired recounts and save the reconciled figure."})
    provider_sends = []

    with TestClient(create_app(url)) as client:
        root, agent, model, path = configure(client)
        assert client.post(path + "/plan", json=confirmation_for(client, path, agent)).status_code == 202

        def send(_url, _key, payload, **_):
            provider_sends.append(payload["messages"][-1]["content"])
            response = result(model["model_id"], input_tokens=180, output_tokens=120)
            draft = original
            if len(provider_sends) > 1:
                assert "Human clarifications:" in provider_sends[-1]
                assert '"answer":"Use paired recounts"' in provider_sends[-1]
                assert '"answer_version":2' in provider_sends[-1]
                assert "Use a single recount" not in provider_sends[-1]
                assert "tools" not in payload
                if outcome == "unknown":
                    raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=True)
                draft = revised if outcome == "recovered" else original
            response["choices"][0]["message"]["content"] = draft.model_dump_json()
            return response

        worker = ChatModelWorker(url, ConversationAuthoritySettings("local"), send=send)
        try:
            assert worker.run_once()
            assert process_one(factory, url, runner=no_legacy_calls)
            source = client.get(path).json()["plan_sha256"]
            endpoint = path + "/plan/revisions"
            assert client.get(endpoint + "/readiness", params={"agent_id": agent}).status_code == 409
            save_clarification(client, path, source, 0, "Use a single recount")
            outdated, versions = revision_confirmation(client, path, agent)
            assert versions == [1]
            save_clarification(client, path, source, 1, "Use paired recounts")
            assert client.post(endpoint, json=outdated).status_code == 409
            assert client.post(endpoint, json={
                "request_id": str(uuid4()), "source_plan_sha256": source,
            }).status_code == 409
            confirmed, versions = revision_confirmation(client, path, agent)
            assert versions == [2]
            assert client.post(endpoint, json=confirmed).status_code == 202
            assert client.post(endpoint, json=confirmed).status_code == 202
            assert client.put(path + "/questions", json={"plan_sha256": source, "question_index": 0,
                "expected_version": 2, "answer": "Other answer"}).status_code == 409
            assert not process_one(factory, url, runner=no_legacy_calls)
            assert worker.run_once()
            assert not worker.run_once()
            mid = path.rsplit("/", 1)[-1]
            if outcome == "recovered":
                expired = datetime.now(timezone.utc) - timedelta(minutes=10)
                claim = claim_job(factory, now=expired)
                assert claim and claim[5].endswith(":revision:2")
                assert recover_expired(factory) == 1
                assert not finalize_job(factory, mid, claim[1], proposal=revised)
                assert client.get(endpoint).json()["items"][0]["state"] == "queued"
            assert process_one(factory, url, runner=no_legacy_calls)
            assert not process_one(factory, url, runner=no_legacy_calls)
            assert len(provider_sends) == 2
            assert client.post(endpoint, json=confirmed).status_code == 202
            assert client.post(endpoint, json={**confirmed, "clarifications_sha256": "a" * 64}).status_code == 409
            current = client.get(path).json()
            history = client.get(endpoint).json()["items"]
            assert current["attempts"] == 2
            assert len(history) == 1 and history[0]["source"] == original.model_dump()
            assert history[0]["answers"][0]["answer"] == "Use paired recounts"
            assert client.post(path + "/approve", json={"expected_plan_sha256": source}).status_code == 409
            with factory() as session:
                reservations = session.execute(select(ModelBudgetReservationRow.state)
                    .join(MissionPlanModelRunRow, MissionPlanModelRunRow.run_id == ModelBudgetReservationRow.run_id)
                    .where(MissionPlanModelRunRow.mission_id == mid).order_by(MissionPlanModelRunRow.attempt)).scalars().all()
                assert reservations == ["settled", "reserved" if outcome == "unknown" else "settled"]
            if outcome == "recovered":
                assert current["state"] == "proposed"
                assert history[0]["result"] == revised.model_dump()
                assert current["plan_sha256"] != source
                assert client.post(path + "/approve", json={"expected_plan_sha256": current["plan_sha256"]}).status_code == 200
            else:
                assert current["state"] == "revision_failed"
                assert current["plan_sha256"] == source and history[0]["state"] == "failed"
                assert current["error_code"] == (
                    "PLAN_MODEL_OUTCOME_UNKNOWN" if outcome == "unknown" else "PLAN_REVISION_UNCHANGED"
                )
                if outcome == "unknown":
                    assert client.get(endpoint + "/readiness", params={"agent_id": agent}).status_code == 409
        finally:
            worker.engine.dispose()
    engine.dispose()


@pytest.mark.parametrize("route", ["json", "opted-in", "unlisted", "missing-usage"])
def test_mission_provider_response_contract(tmp_path, master_key, monkeypatch, route):
    url = f"sqlite:///{tmp_path / 'mission-provider.db'}"
    engine, factory = make_session_factory(url)
    try:
        with TestClient(create_app(url)) as client:
            root, agent, model, path = configure(client)
            connection, = client.get(root + "/model-connections").json()
            scope = connection["id"] if route in {"opted-in", "missing-usage"} else str(uuid4())
            monkeypatch.setenv("AGENTIC_COMPANY_OPENAI_SSE_CONNECTION_IDS", scope)
            request = confirmation_for(client, path, agent)
            assert client.post(path + "/plan", json=request).status_code == 202
            if route == "json":
                reply = result(model["model_id"], input_tokens=180, output_tokens=120)
                reply.update(id="chatcmpl-fixture", object="chat.completion")
                reply["choices"][0]["message"]["content"] = plan().model_dump_json()
                content, media = json.dumps(reply).encode(), "application/json"
            else:
                chunks = text_chunks(model["model_id"], plan().model_dump_json(),
                                     usage=None if route == "missing-usage" else COMPLETE_USAGE)
                content, media = b"".join(frame(event) for event in chunks) + DONE, "text/event-stream"
            calls = install_transport(monkeypatch, content=content, media=media)
            worker = ChatModelWorker(url, ConversationAuthoritySettings("local"))
            try:
                assert worker.run_once()
                assert not worker.run_once()
                assert process_one(factory, url, runner=no_legacy_calls)
                assert client.post(path + "/plan", json=request).status_code == 202
                assert not worker.run_once()
            finally:
                worker.engine.dispose()

            mission = client.get(path).json()
            assert mission["attempts"] == 1
            outbound, = [item for item in calls if item[0] == "request"]
            assert outbound[1:3] == ("POST", "/v1/chat/completions")
            assert outbound[3]["Accept"] == "application/json"
            payload = json.loads(outbound[4])
            assert payload["stream"] is False
            assert payload["model"] == model["model_id"]
            completed = route in {"json", "opted-in"}
            with factory() as session:
                from agentic_company.call_context import checked_call_context
                link = session.scalars(select(MissionPlanModelRunRow)).one()
                run = session.get(ModelRunRow, link.run_id)
                call = session.scalars(select(ModelRunCallRow)).one()
                reservation = session.scalars(select(ModelBudgetReservationRow)).one()
                assert link.request_key == request["request_key"]
                assert call.run_id == reservation.run_id == run.id and call.sequence == 1
                assert checked_call_context(run, call).payload_sha256 == sha256(canonical_bytes(payload)).hexdigest()
                if completed:
                    assert (run.state, call.state, reservation.state) == ("completed", "recorded", "settled")
                    assert (call.input_tokens, call.output_tokens) == (180, 120)
                    assert mission["state"] == "proposed" and mission["proposal"] == plan().model_dump()
                else:
                    assert (run.state, call.state, reservation.state) == ("unknown", "started", "reserved")
                    assert call.input_tokens is None and call.output_tokens is None
                    assert reservation.reserved_microusd == request["maximum_reservation"]
                    assert mission["state"] == "blocked" and mission["error_code"] == "PLAN_MODEL_OUTCOME_UNKNOWN"
                    assert client.get(path + "/plan/readiness", params={"agent_id": agent}).status_code == 409
    finally:
        engine.dispose()
