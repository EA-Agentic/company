"""Optional data-bearing PostgreSQL acceptance for the first separated roles.

Run only against a disposable, migrated database with db_role_grants.sql applied.
The model response is a labeled fixture; no provider is contacted.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from agentic_company.chat_dispatch import dispatch_reserved_chat_run
from agentic_company import collaboration_worker
from agentic_company.advisory_model_bridge import process_advisory_model
from agentic_company.model_tool_step import execute_read_tool_step
from agentic_company.provider_results import parse_read_tool_proposal
from agentic_company.tool_models import ToolGrantRow, ToolInvocationRow
from agentic_company.tool_invocation import ToolInvocationError
from agentic_company.model_runs import claim_model_dispatch, prepare_model_run
from agentic_company.checkpoint_schema import checkpoint_ready, provision
from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import MissionPatchDraftRow, ModelBudgetRow, make_session_factory
from agentic_company.main import create_app
from agentic_company.mission_delivery import digest
from agentic_company.mission_executor import apply_claimed_edit, claim as claim_edit, finish as finish_edit, process_one, recover_expired as recover_edit, reconcile_interrupted
from agentic_company.mission_worker import process_one as plan_mission
from agentic_company.qa_worker import process_one as run_static_qa
from agentic_company.patch_snapshot_worker import process_one as run_snapshot
from agentic_company.patch_model_worker import process_one as run_model_patch
from agentic_company.task_dispatcher import process_one as dispatch_task
from agentic_company.mission_task_worker import process_one as coordinate_task
from agentic_company.task_delivery_worker import process_one as deliver_task
from agentic_company.task_interaction_worker import process_one as reconcile_interaction
from test_project_execution import enroll
from agentic_company.collaboration_worker import process_one as run_adviser
from agentic_company.worker import GitWorker
from agentic_company.worker_observation import record
from test_chat_dispatch import result
from test_chat_execution_path import configure, start_body
from test_delivery import queue_payload, setup_execution
from test_model_connections import master_key  # noqa: F401
from test_model_run_results import prepared_turn, price
from test_model_runs import setup
from test_managed_artifacts import CLIPBOARD_PNG, upload
from test_mission_tasks import approve, new, setup as setup_mission_tasks, start
from test_missions import proposal, workspace_and_mission
from test_task_dispatcher import create_agent, dispatch_payload
from test_task_interactions import create_interaction, relate, reply
from test_task_delivery import develop_body, new_active_task, setup_task
from test_patch_proposals import payload as patch_payload, valid_suggestion
from test_knowledge_sources import source
from test_provider_results import tool_response
from test_tool_grants import grant_body


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_MODEL_URL")),
                    reason="Disposable API and model PostgreSQL URLs are required")
@pytest.mark.parametrize("revoke", [False, True])
def test_model_role_reads_only_admitted_assistant_images(monkeypatch, master_key, revoke):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        wid, _, _, provider, model = setup(client, image_input_enabled=True)
        configure(client, wid, provider, model, context_tokens=4096)
        budget = f"/api/workspaces/{wid}/model-connections/budget-policy/current"
        assert client.put(budget, json={"expected_version": 1, "limit_microusd": 10000}).is_success
        base = f"/api/workspaces/{wid}"
        artifact = upload(client, wid, CLIPBOARD_PNG, name="scope.png",
                          headers={"Content-Type": "image/png"}).json()
        initial = client.post(base + "/assistant/requests", json={"request_id": str(uuid4()),
            "content": "Inspect this fixture", "attachments": [{"artifact_id": artifact["id"],
            "sha256": artifact["sha256"]}]}).json()
        cid, tid = initial["conversation"]["id"], initial["turn"]["id"]
        conversation = base + "/conversations/" + cid
        quote = client.get(conversation + "/readiness", params={"turn_id": tid}).json()
        prepared = client.post(conversation + f"/turns/{tid}/start", json={**start_body(quote),
            "expected_context_sha256": quote["context_sha256"],
            "confirm_image_manifest_sha256": quote["image_input"]["manifest_sha256"]})
        assert prepared.status_code == 202, prepared.text
        run_id = prepared.json()["run_id"]
        if revoke:
            assert client.delete(base + "/artifacts/" + artifact["id"]).status_code == 204

        def send(_, __, payload, **kwargs):
            assert not revoke and kwargs["image_input"] is True
            assert payload["messages"][-1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
            return result(model["model_id"])

        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        worker = ChatModelWorker(model_url, ConversationAuthoritySettings("local"), send=send)
        try:
            with worker.factory() as session:
                query = text("SELECT count(*) FROM public.agentic_company_assistant_images(:workspace, :run)")
                assert session.scalar(query, {"workspace": wid, "run": run_id}) == 0
            with worker.factory() as session:
                with pytest.raises(ProgrammingError):
                    session.execute(text("SELECT content FROM managed_artifacts LIMIT 1"))
            for statement, target in (
                ("UPDATE model_runs SET attachment_manifest_sha256 = NULL WHERE id = :id", run_id),
                ("UPDATE conversation_turns SET message_id = message_id WHERE run_id = :id", run_id),
                ("UPDATE model_profiles SET image_input_enabled = TRUE WHERE id = :id", model["id"]),
                ("UPDATE model_profiles SET response_model_id = 'unapproved' WHERE id = :id", model["id"]),
            ):
                with worker.factory() as session, pytest.raises(ProgrammingError):
                    session.execute(text(statement), {"id": target})
            assert worker.run_once()
        finally:
            worker.engine.dispose()
        receipt = client.get(conversation + f"/turns/{tid}/run").json()
        assert receipt["state"] == ("cancelled" if revoke else "completed")
        assert receipt["reservation"]["state"] == "settled"
        if revoke:
            assert receipt["blocked_reason"] == "ATTACHMENT_INVALID"


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_MODEL_URL")),
                    reason="Disposable API and model PostgreSQL URLs are required")
def test_api_role_closes_unknown_reservation_without_model_role_access(monkeypatch, master_key):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        wid, agent, _, _, _ = setup(client)
        engine, factory = make_session_factory(api_url, expected_role="agentic_company_api")
        try:
            with factory.begin() as session:
                for role, expected in (("agentic_company_api", (True, True, False, False)),
                                       ("agentic_company_model_worker", (False,) * 4)):
                    for table in ("published_config_contracts", "artifact_retention_events"):
                        assert tuple(session.scalar(text(
                            "select has_table_privilege(:role, :table, :priv)"),
                            {"role": role, "table": table, "priv": op})
                            for op in ("SELECT", "INSERT", "UPDATE", "DELETE")) == expected
                run_id = prepare_model_run(session, wid, str(uuid4()), agent, 40).id
        finally:
            engine.dispose()
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        worker_engine, worker_factory = make_session_factory(model_url, expected_role="agentic_company_model_worker")
        try:
            with worker_factory.begin() as session:
                assert claim_model_dispatch(session, wid, run_id)
            with worker_factory.begin() as session:
                from agentic_company.model_runs import mark_model_outcome_unknown
                assert mark_model_outcome_unknown(session, wid, run_id)
            with worker_factory() as session:
                with pytest.raises(ProgrammingError):
                    session.execute(text("SELECT run_id FROM model_unknown_closures LIMIT 1"))
        finally:
            worker_engine.dispose()
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
        closed = client.post(f"/api/workspaces/{wid}/model-runs/{run_id}/close-unknown", json={
            "request_id": str(uuid4()), "expected_run_version": 3,
            "confirm_charge_full_reservation": True})
        assert closed.status_code == 200, closed.text
        assert closed.json()["charged_microusd"] == 40


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_MODEL_URL")),
                    reason="Disposable API and model PostgreSQL URLs are required")
def test_role_separated_worker_completes_one_consent_granted_read(monkeypatch, master_key):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        wid, agent, connections, provider, model = setup(client)
        assert client.put(f"{connections}/budget-policy/current", json={
            "expected_version": 1, "limit_microusd": 100_000}).status_code == 200
        price(client, wid, provider, model, 0, 1_000_000)
        assert client.put(f"{connections}/{provider['id']}/models/{model['id']}/capacity", json={
            "expected_revision": 0, "expected_connection_version": 1,
            "expected_model_version": 1, "context_tokens": 20_000,
            "output_tokens": 128, "source_kind": "operator_contract"}).status_code == 200
        visible = client.post(f"/api/workspaces/{wid}/knowledge/sources", json=source(
            "Shared", "The private catalog may be read by this workspace.", "workspace")).json()["id"]
        private = client.post(f"/api/workspaces/{wid}/knowledge/sources", json=source(
            "Private", "A private catalog contains hidden information.", "private")).json()["id"]
        grant = client.post(f"/api/workspaces/{wid}/organization/agents/{agent}/tool-grants",
                            json=grant_body(calls=1)).json()["id"]
        conv, turns, turn, _ = prepared_turn(client, wid, agent)
        readiness = client.get(f"/api/workspaces/{wid}/conversations/{conv['id']}/readiness",
                               params={"tool_grant_id": grant}).json()
        assert readiness["ready"]
        started = client.post(f"{turns}/{turn['id']}/start", json={
            "expected_capacity_revision": readiness["capacity_revision"],
            "expected_price_revision": readiness["price_revision"],
            "confirm_max_reservation_microusd": readiness["max_reservation_microusd"],
            "tool_grant_id": grant, "confirm_workspace_read": True})
        assert started.status_code == 202, started.text
        sends = []

        def fixture_send(_base, _key, payload, *, timeout_seconds):
            sends.append(payload)
            if len(sends) == 1:
                response = tool_response()
                response["model"] = model["model_id"]
                return response
            assert payload["tool_choice"] == "none"
            assert visible in payload["messages"][-1]["content"]
            assert private not in payload["messages"][-1]["content"]
            return result(model["model_id"])

        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        worker = ChatModelWorker(model_url, ConversationAuthoritySettings("local"), send=fixture_send)
        try:
            assert worker.run_once() is True and worker.run_once() is False
            assert len(sends) == 2
            with worker.factory() as session:
                assert session.get(ModelBudgetRow, wid).reserved_microusd == 0
                assert session.get(ModelBudgetRow, wid).spent_microusd == 23
                assert session.get(ToolGrantRow, grant).used_calls == 1
                assert session.query(ToolInvocationRow).filter_by(run_id=started.json()["run_id"]).count() == 1
        finally:
            worker.engine.dispose()


def test_checkpoint_provision_requires_migration_owner(monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_planner_worker")
    with pytest.raises(RuntimeError, match="CHECKPOINT_PROVISION_DENIED"):
        provision("postgresql+psycopg://fixture")
    monkeypatch.delenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE")
    with pytest.raises(RuntimeError, match="CHECKPOINT_NOT_READY"):
        checkpoint_ready("sqlite:///:memory:")


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_MODEL_URL")),
                    reason="Disposable API and model PostgreSQL URLs are required")
def test_model_role_executes_one_granted_read_without_protected_write(monkeypatch, master_key):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    with TestClient(create_app(api_url)) as client:
        wid, agent, _, _, model = setup(client)
        private = client.post(f"/api/workspaces/{wid}/knowledge/sources", json=source(
            "Private", "A private catalog contains hidden data.", "private")).json()["id"]
        shared = client.post(f"/api/workspaces/{wid}/knowledge/sources", json=source(
            "Shared", "The private catalog is visible to a granted reader.", "workspace")).json()["id"]
        base = f"/api/workspaces/{wid}/organization/agents/{agent}/tool-grants"
        grant_id = client.post(base, json=grant_body(calls=1)).json()["id"]
        api_engine, api_factory = make_session_factory(api_url, expected_role="agentic_company_api")
        try:
            with api_factory.begin() as session:
                run = prepare_model_run(session, wid, str(uuid4()), agent, 100)
                run.tool_grant_id = grant_id
                run_id = run.id
        finally:
            api_engine.dispose()
        payload = tool_response()
        payload["model"] = model["model_id"]
        proposal = parse_read_tool_proposal(payload, model["model_id"])
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        engine, factory = make_session_factory(model_url, expected_role="agentic_company_model_worker")
        try:
            with factory.begin() as session:
                assert claim_model_dispatch(session, wid, run_id)
            with factory.begin() as session:
                first = execute_read_tool_step(session, wid, run_id, grant_id, proposal)
            assert shared in first["content"] and private not in first["content"]
            with factory.begin() as session:
                assert execute_read_tool_step(session, wid, run_id, grant_id, proposal) == first
                assert session.get(ToolGrantRow, grant_id).used_calls == 1
                assert session.query(ToolInvocationRow).count() >= 1
            monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
            assert client.post(f"{base}/{grant_id}/revoke", json={
                "expected_version": 1}).status_code == 200
            monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
            with factory.begin() as session:
                with pytest.raises(ToolInvocationError, match="TOOL_GRANT_DENIED"):
                    execute_read_tool_step(session, wid, run_id, grant_id, proposal)
            with factory() as session:
                with pytest.raises(ProgrammingError):
                    session.execute(text("UPDATE tool_grants SET state = state WHERE false"))
        finally:
            engine.dispose()


@pytest.mark.parametrize("role,suffix", (
    ("agentic_company_planner_worker", "PLANNER"),
    ("agentic_company_advisory_worker", "ADVISORY"),
    ("agentic_company_patch_model_worker", "PATCH_MODEL"),
))
def test_model_workflow_role_persists_private_checkpoint_without_ddl(role, suffix, monkeypatch):
    url = os.getenv(f"AGENTIC_COMPANY_TEST_DB_{suffix}_URL")
    if not url:
        pytest.skip("Disposable model workflow PostgreSQL role URL is required")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", role)
    engine, factory = make_session_factory(url, expected_role=role)
    try:
        with factory() as session:
            assert session.execute(text("SELECT current_schema()")).scalar() == {
                "agentic_company_planner_worker": "checkpoint_planner",
                "agentic_company_advisory_worker": "checkpoint_advisory",
                "agentic_company_patch_model_worker": "checkpoint_patch",
            }[role]
        checkpoint_ready(url)
        if role == "agentic_company_planner_worker":
            import agentic_company.mission_graph as graph
            from agentic_company.mission_graph import PlanDraft
            monkeypatch.setattr(graph, "openai_planner", lambda: lambda *_: PlanDraft(
                summary="A bounded offline plan fixture with no external work.",
                steps=["Inspect the request and record evidence"],
                acceptance_criteria=["Review the exact recorded proposal"]))
            result = graph.run_postgres_plan(url, str(uuid4()), "Plan a review", "Fixture")
            assert result["steps"] == ["Inspect the request and record evidence"]
        elif role == "agentic_company_advisory_worker":
            import agentic_company.collaboration_graph as graph
            monkeypatch.setattr(graph, "runtime_adviser", lambda: lambda _: {
                "answer": "Inspect the exact evidence before making a decision.",
                "uncertainty": "No external provider was contacted."})
            result = graph.postgres_advice(url, str(uuid4()), {
                "purpose": "Review the scoped fixture", "expected_result": "A bounded answer",
                "specialist_role": "Reviewer", "capabilities": [], "mission_objective": "Review",
                "active_skills": []})
            assert "exact evidence" in result.answer
        else:
            import agentic_company.patch_model_worker as graph
            monkeypatch.setattr(graph, "model_suggestor", lambda: lambda _: {
                "replacement": "After: reviewed fixture\n",
                "rationale": "Replace the broken example in the isolated fixture.",
                "suggested_tests": ["Inspect the README content"]})
            result = graph.run_graph(url, str(uuid4()), {
                "mission_objective": "Review", "approved_plan": "Fixture plan",
                "file_path": "README.md", "instruction": "Improve the fixture",
                "original": "Before: broken fixture\n"})
            assert result.replacement == "After: reviewed fixture\n"
        with factory() as session:
            with pytest.raises(ProgrammingError):
                session.execute(text("SELECT id FROM model_connections LIMIT 1")).all()
        with factory() as session:
            with pytest.raises(ProgrammingError):
                session.execute(text("CREATE TABLE checkpoint_role_probe (id integer)"))
    finally:
        engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_PLANNER_URL")),
                    reason="Disposable API and planner PostgreSQL URLs are required")
def test_planner_role_records_one_scoped_plan_without_owner_credential(monkeypatch):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        _, base, mid = workspace_and_mission(client)
        assert client.post(f"{base}/{mid}/plan").status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_planner_worker")
        engine, factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_PLANNER_URL"], expected_role="agentic_company_planner_worker")
        try:
            assert plan_mission(factory, os.environ["AGENTIC_COMPANY_TEST_DB_PLANNER_URL"],
                                runner=lambda *_: proposal().model_dump()) is True
            assert plan_mission(factory, os.environ["AGENTIC_COMPANY_TEST_DB_PLANNER_URL"],
                                runner=lambda *_: (_ for _ in ()).throw(AssertionError("duplicate plan"))) is False
        finally:
            engine.dispose()
        assert client.get(f"{base}/{mid}").json()["state"] == "proposed"


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_ADVISORY_URL")),
                    reason="Disposable API and advisory PostgreSQL URLs are required")
def test_advisory_role_answers_one_scoped_consultation_without_owner_credential(monkeypatch):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        wid = client.post("/api/workspaces", json={
            "name": "Role consultation fixture", "blueprint_id": "collaborative-team"}).json()["id"]
        base = f"/api/workspaces/{wid}/organization"
        sender = client.post(base + "/agents", json={
            "name": "Sender", "role": "Developer"}).json()["id"]
        recipient = client.post(base + "/agents", json={
            "name": "Recipient", "role": "Reviewer"}).json()["id"]
        queued = client.post(base + "/collaborations", json={
            "request_key": str(uuid4()), "from_agent_id": sender, "to_agent_id": recipient,
            "kind": "consult", "purpose": "Review the scoped role fixture",
            "expected_result": "Record a bounded review response"})
        assert queued.status_code == 201
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_advisory_worker")
        engine, factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_ADVISORY_URL"], expected_role="agentic_company_advisory_worker")
        try:
            assert run_adviser(factory, os.environ["AGENTIC_COMPANY_TEST_DB_ADVISORY_URL"], adviser=lambda *_: {
                "answer": "Check the exact scoped evidence before acceptance.",
                "uncertainty": "No provider was contacted."}) is True
            assert run_adviser(factory, os.environ["AGENTIC_COMPANY_TEST_DB_ADVISORY_URL"],
                               adviser=lambda *_: (_ for _ in ()).throw(AssertionError("duplicate answer"))) is False
        finally:
            engine.dispose()
        assert client.get(base + "/collaborations").json()[0]["state"] == "answered"


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_SNAPSHOT_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_PATCH_MODEL_URL")),
                    reason="Disposable API, snapshot and patch PostgreSQL URLs are required")
def test_patch_model_role_records_proposal_without_editing_disposable_file(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, root, base, mid, tree_id, location = setup_execution(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        endpoint = f"{base}/{mid}"
        assert client.post(endpoint + "/approve").status_code == 200
        assert client.post(endpoint + "/patch-draft", json=patch_payload(tree_id)).status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_snapshot_worker")
        snapshot_engine, snapshot_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_SNAPSHOT_URL"], expected_role="agentic_company_snapshot_worker")
        try:
            assert run_snapshot(snapshot_factory, root) is True
        finally:
            snapshot_engine.dispose()
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_patch_model_worker")
        patch_engine, patch_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_PATCH_MODEL_URL"], expected_role="agentic_company_patch_model_worker")
        try:
            assert run_model_patch(patch_factory, os.environ["AGENTIC_COMPANY_TEST_DB_PATCH_MODEL_URL"],
                                   suggest=valid_suggestion) is True
            assert run_model_patch(patch_factory, os.environ["AGENTIC_COMPANY_TEST_DB_PATCH_MODEL_URL"],
                                   suggest=lambda *_: (_ for _ in ()).throw(AssertionError("duplicate patch"))) is False
        finally:
            patch_engine.dispose()
        after = client.get(endpoint + "/patch-draft").json()
        assert after["state"] == "proposed"
        assert (location / "README.md").read_text() == "Before: broken example\n"
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_MODEL_URL")),
                    reason="Disposable PostgreSQL role URLs are required")
def test_api_and_model_roles_complete_two_private_turns_without_provider(monkeypatch, master_key):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(api_url)) as client:
        wid, agent, _, provider, model = setup(client)
        configure(client, wid, provider, model, context_tokens=4096)
        budget = f"/api/workspaces/{wid}/model-connections/budget-policy/current"
        assert client.put(budget, json={"expected_version": 1, "limit_microusd": 10000}).is_success
        conv, turns, turn, _ = prepared_turn(client, wid, agent)
        base = f"/api/workspaces/{wid}/conversations/{conv['id']}"
        readiness = client.get(base + "/readiness").json()
        assert readiness["ready"] is True
        first = client.post(f"{turns}/{turn['id']}/start", json=start_body(readiness))
        assert first.status_code == 202
        sends = []

        def fixture_send(base_url, api_key, payload, *, timeout_seconds):
            sends.append(payload["messages"])
            return result(model["model_id"])

        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_model_worker")
        worker = ChatModelWorker(model_url, ConversationAuthoritySettings("local"), send=fixture_send)
        try:
            outcome = dispatch_reserved_chat_run(worker.factory, worker.authority, wid,
                                                 first.json()["run_id"], send=fixture_send)
            assert outcome.state == "completed", outcome
            assert client.get(turns).json()["items"][0]["response_text"] == "A recorded answer"
            message = client.post(base + "/messages", json={
                "request_id": str(uuid4()), "content": "And why?"}).json()
            second_turn = client.post(turns, json={
                "request_id": str(uuid4()), "message_id": message["id"]}).json()
            readiness = client.get(base + "/readiness").json()
            assert client.post(f"{turns}/{second_turn['id']}/start",
                               json=start_body(readiness)).status_code == 202
            assert worker.run_once() is True
            assert worker.run_once() is False
            assert len(sends) == 2
            assert sends[1][-1] == {"role": "user", "content": "And why?"}
            engine, factory = make_session_factory(api_url, expected_role="agentic_company_api")
            try:
                with factory() as session:
                    budget = session.get(ModelBudgetRow, wid)
                    assert budget.reserved_microusd == 0 and budget.spent_microusd == 14
            finally:
                engine.dispose()
        finally:
            worker.engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL")),
                    reason="Disposable PostgreSQL role URLs are required")
def test_executor_role_applies_one_approved_file_edit_without_owner_credential(tmp_path, monkeypatch):
    api_url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    executor_url = os.environ["AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, engine, _, root, base, mid, tree_id, location = setup_execution(
        tmp_path, database_url=api_url)
    try:
        endpoint = f"{base}/{mid}"
        assert client.post(endpoint + "/approve").status_code == 200
        queued = client.post(endpoint + "/execution", json=queue_payload(tree_id))
        assert queued.status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_executor")
        executor_engine, executor_factory = make_session_factory(
            executor_url, expected_role="agentic_company_executor")
        try:
            assert process_one(executor_factory, root) is True
            assert process_one(executor_factory, root) is False
        finally:
            executor_engine.dispose()
        assert (location / "README.md").read_text() == queue_payload(tree_id)["replacement"]
        after = client.get(endpoint + "/execution").json()
        assert after["state"] == "review_ready"
        assert after["evidence"]["verification"] == "byte_integrity_only"
        assert after["evidence"]["functional_tests"] == "not_run"
    finally:
        client.__exit__(None, None, None)
        engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL")),
                    reason="Disposable PostgreSQL role URLs are required")
def test_executor_recovery_skips_file_effect_while_claim_fence_is_held(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, root, base, mid, tree_id, location = setup_execution(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        endpoint = f"{base}/{mid}"
        assert client.post(endpoint + "/approve").status_code == 200
        queued = client.post(endpoint + "/execution", json=queue_payload(tree_id))
        assert queued.status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_executor")
        worker_engine, factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL"], expected_role="agentic_company_executor")
        try:
            start = datetime.now(timezone.utc)
            lease = claim_edit(factory, now=start)
            assert lease and lease[0] == queued.json()["id"]
            import agentic_company.mission_executor as executor
            original = executor.apply_approved_edit
            entered, release = Event(), Event()

            def held_write(*args):
                entered.set()
                assert release.wait(10), "Timed out waiting for recovery probe"
                return original(*args)

            monkeypatch.setattr(executor, "apply_approved_edit", held_write)
            with ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(apply_claimed_edit, factory, root, *lease)
                try:
                    assert entered.wait(10), "File effect never reached the claim fence"
                    assert recover_edit(factory, now=start + timedelta(seconds=91)) == 0
                    assert (location / "README.md").read_text() == "Before: broken example\n"
                finally:
                    release.set()
                evidence = result.result(timeout=10)
            assert evidence["after_sha256"] == digest(queue_payload(tree_id)["replacement"])
            assert finish_edit(factory, lease[0], lease[1], evidence=evidence,
                               now=start + timedelta(seconds=1))
            assert recover_edit(factory, now=start + timedelta(seconds=91)) == 0
            assert (location / "README.md").read_text() == queue_payload(tree_id)["replacement"]
            assert client.get(endpoint + "/execution").json()["state"] == "review_ready"
        finally:
            worker_engine.dispose()
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL")),
                    reason="Disposable PostgreSQL role URLs are required")
def test_executor_role_reconciles_interrupted_postimage_without_rewrite(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, root, base, mid, tree_id, location = setup_execution(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        endpoint = f"{base}/{mid}"
        assert client.post(endpoint + "/approve").status_code == 200
        queued = client.post(endpoint + "/execution", json=queue_payload(tree_id))
        assert queued.status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_executor")
        worker_engine, factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL"], expected_role="agentic_company_executor")
        try:
            start = datetime.now(timezone.utc)
            lease = claim_edit(factory, now=start)
            assert lease and recover_edit(factory, now=start + timedelta(seconds=91)) == 1
            (location / "README.md").write_text(queue_payload(tree_id)["replacement"])
            assert reconcile_interrupted(factory, root)
            assert not reconcile_interrupted(factory, root)
        finally:
            worker_engine.dispose()
        after = client.get(endpoint + "/execution").json()
        assert after["state"] == "review_ready"
        assert after["evidence"]["reconciled_after_interrupt"] is True
        assert after["evidence"]["effect_attribution"] == "unknown"
        assert client.post(endpoint + "/execution/retry").status_code == 409
        assert (location / "README.md").read_text() == queue_payload(tree_id)["replacement"]
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.skipif(not os.getenv("AGENTIC_COMPANY_TEST_DB_GIT_URL"),
                    reason="Disposable PostgreSQL Git role URL is required")
def test_git_worker_role_runs_empty_queue_and_cannot_read_model_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_git_worker")
    worker = GitWorker(os.environ["AGENTIC_COMPANY_TEST_DB_GIT_URL"], tmp_path)
    try:
        worker.recover_interrupted()
        assert worker.run_once() is False
        record(worker.factory, "git", "not_required")
        with worker.factory() as session:
            with pytest.raises(ProgrammingError):
                session.execute(text("SELECT id FROM model_connections LIMIT 1")).all()
    finally:
        worker.engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_QA_URL")),
                    reason="Disposable API, executor and QA PostgreSQL URLs are required")
def test_qa_role_reviews_exact_disposable_edit_without_mission_write(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, root, base, mid, tree_id, _ = setup_execution(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        endpoint = f"{base}/{mid}"
        assert client.post(endpoint + "/approve").status_code == 200
        assert client.post(endpoint + "/execution", json=queue_payload(tree_id)).status_code == 202
        exec_engine, exec_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL"], expected_role="agentic_company_executor")
        try:
            assert process_one(exec_factory, root) is True
        finally:
            exec_engine.dispose()
        assert client.post(endpoint + "/execution/qa").status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_qa_worker")
        qa_engine, qa_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_QA_URL"], expected_role="agentic_company_qa_worker")
        try:
            assert run_static_qa(qa_factory, root) is True
            assert run_static_qa(qa_factory, root) is False
            with qa_factory() as session:
                with pytest.raises(ProgrammingError):
                    session.execute(text("UPDATE missions SET state='reviewed' WHERE id=:id"), {"id": mid})
        finally:
            qa_engine.dispose()
        review = client.get(endpoint + "/execution/qa").json()
        assert review["state"] == "blocked"
        assert review["report"]["functional_tests"] == "not_run"
        assert client.get(endpoint).json()["state"] != "completed"
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_SNAPSHOT_URL")),
                    reason="Disposable API and snapshot PostgreSQL URLs are required")
def test_snapshot_role_reads_only_approved_disposable_file(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, root, base, mid, tree_id, location = setup_execution(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        endpoint = f"{base}/{mid}"
        assert client.post(endpoint + "/approve").status_code == 200
        draft = client.post(endpoint + "/patch-draft", json=patch_payload(tree_id))
        assert draft.status_code == 202
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_snapshot_worker")
        snapshot_engine, snapshot_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_SNAPSHOT_URL"], expected_role="agentic_company_snapshot_worker")
        try:
            assert run_snapshot(snapshot_factory, root) is True
            assert run_snapshot(snapshot_factory, root) is False
            with snapshot_factory() as session:
                with pytest.raises(ProgrammingError):
                    session.execute(text("SELECT id FROM model_connections LIMIT 1")).all()
        finally:
            snapshot_engine.dispose()
        after = client.get(endpoint + "/patch-draft").json()
        assert after["state"] == "ready_for_model"
        check_engine, check_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"], expected_role="agentic_company_api")
        try:
            with check_factory() as session:
                assert session.get(MissionPatchDraftRow, after["id"]).snapshot_text == "Before: broken example\n"
            # Finish this fixture's model queue entry before another test uses
            # the same disposable database and claims the oldest pending draft.
            assert run_model_patch(check_factory, "sqlite:///fixture-only", suggest=valid_suggestion)
            assert client.get(endpoint + "/patch-draft").json()["state"] == "proposed"
        finally:
            check_engine.dispose()
        assert (location / "README.md").read_text() == "Before: broken example\n"
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.parametrize("role,suffix,kind,process", (
    ("agentic_company_dispatcher", "DISPATCHER", "dispatcher", dispatch_task),
    ("agentic_company_task_coordinator", "TASK_COORDINATOR", "task_coordinator", coordinate_task),
    ("agentic_company_task_delivery", "TASK_DELIVERY", "task_delivery", deliver_task),
    ("agentic_company_interactions", "INTERACTIONS", "interactions", reconcile_interaction),
))
def test_task_worker_role_empty_queue_and_model_read_denied(role, suffix, kind, process, monkeypatch):
    url = os.getenv(f"AGENTIC_COMPANY_TEST_DB_{suffix}_URL")
    if not url:
        pytest.skip("Disposable task-worker PostgreSQL role URL is required")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", role)
    engine, factory = make_session_factory(url, expected_role=role)
    try:
        assert process(factory) is False
        record(factory, kind, "not_required")
        with factory() as session:
            with pytest.raises(ProgrammingError):
                session.execute(text("SELECT id FROM model_connections LIMIT 1")).all()
    finally:
        engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_DISPATCHER_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_TASK_COORDINATOR_URL")),
                    reason="Disposable API and Task coordinator PostgreSQL URLs are required")
def test_dispatcher_and_coordinator_roles_preserve_owner_and_review_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, api_factory, wid, mid, url, org = setup_mission_tasks(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        approve(client, url)
        developer = create_agent(client, org, "Developer", ["coding"])
        create_agent(client, org, "Researcher", ["research"])
        task = new(client, url, "role-dispatch")
        endpoint = url + "/" + task["id"] + "/dispatch"
        assert client.post(endpoint, json=dispatch_payload(task["version"])).status_code == 202
        dispatcher_engine, dispatcher_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_DISPATCHER_URL"], expected_role="agentic_company_dispatcher")
        try:
            assert dispatch_task(dispatcher_factory) is True
            assert dispatch_task(dispatcher_factory) is False
        finally:
            dispatcher_engine.dispose()
        active = client.get(url + "/" + task["id"]).json()
        assert active["state"] == "active" and active["owner_agent_id"] == developer
        assert run_adviser(api_factory, "sqlite:///fixture-only", adviser=lambda *_: {
            "answer": "Review the scoped interface and its recorded evidence before acceptance.",
            "uncertainty": "No external service or source was inspected."})
        coordinator_engine, coordinator_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_TASK_COORDINATOR_URL"], expected_role="agentic_company_task_coordinator")
        try:
            assert coordinate_task(coordinator_factory) is True
            assert coordinate_task(coordinator_factory) is False
        finally:
            coordinator_engine.dispose()
        ready = client.get(url + "/" + task["id"]).json()
        assert ready["state"] == "review_ready" and ready["owner_agent_id"] == developer
        assert ready["review_level"] is None
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_INTERACTIONS_URL")),
                    reason="Disposable API and interaction PostgreSQL URLs are required")
def test_interaction_role_creates_child_without_completing_parent(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, wid, mid, url, org = setup_mission_tasks(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        approve(client, url)
        developer = create_agent(client, org, "Developer", ["coding"])
        researcher = create_agent(client, org, "Researcher", ["research"])
        relate(client, org, developer, researcher, "delegates_to")
        parent = new(client, url, "role-delegate", owner=developer)
        parent = start(client, url, parent).json()
        request = create_interaction(client, url, parent, "delegate", researcher, "role-delegate-001")
        assert request.status_code == 202
        reply(client, org, request.json()["collaboration_id"], researcher)
        interaction_engine, interaction_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_INTERACTIONS_URL"], expected_role="agentic_company_interactions")
        try:
            assert reconcile_interaction(interaction_factory) is True
            assert reconcile_interaction(interaction_factory) is False
        finally:
            interaction_engine.dispose()
        link = client.get(url + "/" + parent["id"] + "/interactions").json()[0]
        assert link["state"] == "child_created" and link["child_task_id"]
        child = client.get(url + "/" + link["child_task_id"]).json()
        assert child["owner_agent_id"] == researcher and child["state"] == "pending"
        assert client.get(url + "/" + parent["id"]).json()["state"] == "active"
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()


@pytest.mark.skipif(not all(os.getenv("AGENTIC_COMPANY_TEST_DB_" + name + "_URL") for name in
    ("API", "MODEL", "ADVISORY", "TASK_COORDINATOR", "INTERACTIONS")),
    reason="Disposable PostgreSQL URLs for the full advisory workflow are required")
def test_role_separated_model_runs_delegate_review_and_continue(tmp_path, monkeypatch, master_key):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, _, wid, mission_id, url, org = setup_mission_tasks(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    with ExitStack() as resources:
        resources.callback(api_engine.dispose)
        resources.callback(client.__exit__, None, None, None)
        factories = {}
        for suffix, role in (("MODEL", "model_worker"), ("ADVISORY", "advisory_worker"),
                             ("TASK_COORDINATOR", "task_coordinator"), ("INTERACTIONS", "interactions")):
            engine, factory = make_session_factory(os.environ[f"AGENTIC_COMPANY_TEST_DB_{suffix}_URL"],
                                                   expected_role=f"agentic_company_{role}")
            resources.callback(engine.dispose)
            factories[suffix] = factory
        approve(client, url)
        owner = create_agent(client, org, "Delivery owner", ["coding"])
        child_owner = create_agent(client, org, "Child work owner", ["research"])
        specialist = create_agent(client, org, "Specialist", ["research"])
        _, _, base, connection, model = setup(client, wid=wid, agent=specialist)
        assert client.put(f"{base}/budget-policy/current", json={
            "expected_version": 1, "limit_microusd": 100_000}).status_code == 200
        workspace = f"/api/workspaces/{wid}"
        project, project_execution = enroll(client, workspace, "Scoped delegation Project", limit=100_000)
        second, _ = enroll(client, workspace, "Second linked Project", limit=100_000)
        assert client.put(f"{workspace}/projects/{project}/missions/{mission_id}").status_code == 200
        price(client, wid, connection, model, 0, 1_000_000)
        assert client.put(f"{base}/{connection['id']}/models/{model['id']}/capacity", json={
            "expected_revision": 0, "expected_connection_version": 1, "expected_model_version": 1,
            "context_tokens": 8192, "output_tokens": 128, "source_kind": "operator_contract"}).status_code == 200
        prompts = []

        def send(_url, _key, payload, *, timeout_seconds):
            assert "tools" not in payload and timeout_seconds <= 30
            prompts.append(payload["messages"][1]["content"])
            response = result(model["model_id"])
            response["choices"][0]["message"]["content"] = json.dumps(
                {"answer": f"Recorded recommendation number {len(prompts)}.", "uncertainty": ""})
            return response

        wait_for_model = collaboration_worker._wait_for_model

        def dispatch_model_then_read(*args):
            assert process_advisory_model(factories["MODEL"], send=send)
            return wait_for_model(*args)

        monkeypatch.setattr(collaboration_worker, "_wait_for_model", dispatch_model_then_read)

        def advise(task, key, return_id=None):
            path = f"{url}/{task['id']}"
            body = {"expected_version": task["version"], "request_key": key, "to_agent_id": specialist,
                    "purpose": "Investigate the scoped Task using the attached evidence.",
                    "expected_result": "A recommendation tied to reviewed findings."}
            if return_id:
                body["delegation_return_id"] = return_id
            queued = client.post(path + "/consult", json=body)
            assert queued.status_code == 202, queued.text
            assert client.post(path + "/consult", json=body).json() == queued.json()
            assert run_adviser(factories["ADVISORY"], "unused", through_model_worker=True)
            assert coordinate_task(factories["TASK_COORDINATOR"])
            assert not process_advisory_model(factories["MODEL"], send=send)
            ready = client.get(path).json()
            assert ready["state"] == "review_ready"
            run = ready["consultation_run"]
            assert run["state"] == "completed" and run["reservation_state"] == "settled"
            assert run["settled_microusd"] == 7
            assert run["model_calls"][0]["state"] == "recorded"
            return ready

        def review(task, decision, note):
            response = client.post(f"{url}/{task['id']}/review",
                json={"expected_version": task["version"], "decision": decision, "note": note})
            assert response.status_code == 200, response.text
            return response.json()

        relate(client, org, owner, child_owner, "delegates_to")
        parent = start(client, url, new(client, url, "engine-parent", owner=owner)).json()
        conflict = f"{workspace}/projects/{second}/tasks/{parent['id']}"
        assert client.put(conflict).is_success
        rejected = client.post(f"{url}/{parent['id']}/consult", json={
            "expected_version": parent["version"], "request_key": "engine-scoped-conflict", "to_agent_id": specialist,
            "purpose": "Inspect the bounded observation.", "expected_result": "An evidence-backed recommendation."})
        assert rejected.status_code == 409 and "conflicting" in rejected.json()["detail"]
        assert client.delete(conflict).status_code == 204
        delegation = create_interaction(client, url, parent, "delegate", child_owner, "engine-delegation-01")
        assert delegation.status_code == 202
        delegate_id = delegation.json()["collaboration_id"]
        reply(client, org, delegate_id, child_owner)
        assert reconcile_interaction(factories["INTERACTIONS"])
        link = client.get(f"{url}/{parent['id']}/interactions").json()[0]
        child = client.get(f"{url}/{link['child_task_id']}").json()
        child = advise(start(client, url, child).json(), "engine-child-advice")
        assert review(child, "accepted", "The child recommendation is accepted.")["state"] == "reviewed"
        assert reconcile_interaction(factories["INTERACTIONS"])
        parent = client.get(f"{url}/{parent['id']}").json()
        parent = advise(parent, "engine-parent-advice", delegate_id)
        assert "Recorded recommendation number 1." in prompts[1]
        feedback = "Explain which independent evidence supports this recommendation."
        rework = review(parent, "changes_required", feedback)
        ready = advise(start(client, url, rework).json(), "engine-parent-rework")
        assert ready["owner_agent_id"] == owner and ready["attempts"] == 2
        assert ready["consultation_run"]["id"] != parent["consultation_run"]["id"]
        assert feedback in prompts[2] and "Recorded recommendation number 2." in prompts[2]
        assert parent["evidence_sha256"] in prompts[2]
        assert review(ready, "accepted", "The revised recommendation resolves the feedback.")["state"] == "reviewed"
        assert len(prompts) == 3
        for budget_url in (f"{base}/budget-policy/current", f"{project_execution}/budget"):
            budget = client.get(budget_url).json()
            assert budget["reserved_microusd"] == 0 and budget["spent_microusd"] == 21


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") and
                         os.getenv("AGENTIC_COMPANY_TEST_DB_TASK_DELIVERY_URL")),
                    reason="Disposable API and Task delivery PostgreSQL URLs are required")
def test_delivery_role_tracks_proposed_patch_without_approving_it(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, api_engine, api_factory, root, base, mid, tree_id, location, task_url, agent = setup_task(
        tmp_path, database_url=os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])
    try:
        task = new_active_task(client, base, mid, task_url, agent)
        endpoint = task_url + "/" + task["id"] + "/develop"
        assert client.post(endpoint, json=develop_body(task, tree_id)).status_code == 202
        assert run_snapshot(api_factory, root) is True
        assert run_model_patch(api_factory, "sqlite:///fixture-only", suggest=lambda *_: {
            "replacement": "After: bounded example\n",
            "rationale": "Replace the broken example while preserving the documentation context.",
            "suggested_tests": ["Inspect the changed Markdown content"]}) is True
        delivery_engine, delivery_factory = make_session_factory(
            os.environ["AGENTIC_COMPANY_TEST_DB_TASK_DELIVERY_URL"], expected_role="agentic_company_task_delivery")
        try:
            assert deliver_task(delivery_factory) is True
            assert deliver_task(delivery_factory) is False
        finally:
            delivery_engine.dispose()
        state = client.get(endpoint).json()
        assert state["state"] == "awaiting_patch_approval"
        assert client.get(task_url + "/" + task["id"]).json()["state"] == "active"
        assert (location / "README.md").read_text() == "Before: broken example\n"
    finally:
        client.__exit__(None, None, None)
        api_engine.dispose()
