"""Real source/edit/static QA pipeline tests, no trusted functional QA claims."""
from agentic_company.db import MissionPatchDraftRow
from agentic_company.mission_executor import process_one as execute_one
from agentic_company.patch_model_worker import process_one as model_one
from agentic_company.patch_snapshot_worker import process_one as snapshot_one
from agentic_company.qa_worker import process_one as qa_one
from agentic_company.task_delivery_worker import process_one as delivery_one
from test_delivery import setup_execution
from agentic_company.mission_delivery import digest


def setup_task(tmp_path, *, database_url=None):
    client, engine, factory, root, base, mid, tree_id, location = setup_execution(tmp_path, database_url=database_url)
    wid = client.get(base + "/" + mid).json()["workspace_id"]
    org = "/api/workspaces/" + wid + "/organization"
    agent = client.post(org + "/agents", json={
        "name": "Developer", "role": "Developer", "capabilities": ["coding"],
    }).json()["id"]
    task_url = base + "/" + mid + "/tasks"
    return client, engine, factory, root, base, mid, tree_id, location, task_url, agent


def new_active_task(client, base, mid, task_url, agent, *, before_start=None):
    assert client.post(base + "/" + mid + "/approve").status_code == 200
    created = client.post(task_url, json={
        "task_key": "code-task", "title": "Fix documentation example",
        "expected_result": "Change the README documentation with exact evidence",
        "owner_agent_id": agent,
    })
    assert created.status_code == 201, created.text
    task = created.json()
    if before_start is not None:
        before_start(client, task)
        task = client.get(task_url + "/" + task["id"]).json()
    result = client.post(task_url + "/" + task["id"] + "/start", json={
        "expected_version": task["version"],
    })
    assert result.status_code == 200, result.text
    return result.json()


def develop_body(task, tree_id):
    return {
        "expected_version": task["version"], "worktree_id": tree_id,
        "file_path": "README.md", "instruction": "Fix the documented broken example safely",
        "consent_send_source_to_model": True, "confirm": True,
    }


def test_task_development_needs_exact_consent_and_unique_mission_scope(tmp_path):
    client, engine, factory, root, base, mid, tree_id, location, url, agent = setup_task(tmp_path)
    try:
        task = new_active_task(client, base, mid, url, agent)
        endpoint = url + "/" + task["id"] + "/develop"
        payload = develop_body(task, tree_id)
        assert client.get(endpoint).json() is None
        assert client.post(endpoint, json={**payload, "confirm": False}).status_code == 422
        assert client.post(endpoint, json={
            **payload, "consent_send_source_to_model": False
        }).status_code == 422
        assert client.post(endpoint, json={**payload, "file_path": ".env"}).status_code == 422
        first = client.post(endpoint, json=payload)
        assert first.status_code == 202, first.text
        assert first.json()["state"] == "proposal_queued"
        assert first.json()["functional_tests"] == "not_run"
        assert first.json()["release_ready"] is False
        assert client.post(endpoint, json=payload).json()["patch_id"] == first.json()["patch_id"]
        assert client.post(endpoint, json={
            **payload, "instruction": "Change another file instead"
        }).status_code == 409
    finally:
        client.__exit__(None, None, None)
        engine.dispose()


def test_human_approved_agent_patch_flows_into_static_qa_but_no_done(tmp_path):
    client, engine, factory, root, base, mid, tree_id, location, url, agent = setup_task(tmp_path)
    try:
        task = new_active_task(client, base, mid, url, agent)
        endpoint = url + "/" + task["id"] + "/develop"
        queued = client.post(endpoint, json=develop_body(task, tree_id))
        assert queued.status_code == 202, queued.text
        assert snapshot_one(factory, root)
        assert model_one(factory, "sqlite:///unused", suggest=lambda _draft, state: {
            "replacement": "After: working example\n",
            "rationale": "Replace the broken documentation with a reproducible working example.",
            "suggested_tests": ["Check Markdown content"],
        })
        proposed = client.get(base + "/" + mid + "/patch-draft").json()
        assert proposed["state"] == "proposed"
        assert delivery_one(factory)
        assert client.get(endpoint).json()["state"] == "awaiting_patch_approval"
        assert not delivery_one(factory)
        assert client.get(url + "/" + task["id"]).json()["state"] == "active"
        accepted = client.post(base + "/" + mid + "/patch-draft/accept", json={
            "proposal_id": proposed["id"],
            "expected_proposal_sha256": proposed["proposed_sha256"],
            "confirm": True,
        })
        assert accepted.status_code == 202, accepted.text
        assert delivery_one(factory)
        assert client.get(endpoint).json()["state"] == "awaiting_execution"
        assert execute_one(factory, root)
        assert delivery_one(factory)
        linked = client.get(endpoint).json()
        assert linked["state"] == "qa_queued"
        assert linked["execution_id"] == accepted.json()["execution_id"]
        assert qa_one(factory, root)
        assert delivery_one(factory)
        final = client.get(endpoint).json()
        assert final["state"] == "functional_qa_required"
        assert final["static_qa_state"] == "blocked"
        assert len(final["qa_evidence_sha256"]) == 64
        assert final["functional_tests"] == "not_run"
        assert final["release_ready"] is False
        assert (location / "README.md").read_text() == "After: working example\n"
        assert digest((location / "README.md").read_text()) == proposed["proposed_sha256"]
        assert client.get(url + "/" + task["id"]).json()["state"] == "active"
        assert client.get(url + "/" + task["id"]).json()["evidence_sha256"] is None
    finally:
        client.__exit__(None, None, None)
        engine.dispose()


def test_acp_unclaimed_cancel_fences_snapshot_and_retains_identity(tmp_path):
    from types import SimpleNamespace
    from uuid import uuid4
    import pytest
    from fastapi import HTTPException
    from agentic_company.db import TaskDeliveryRow
    from agentic_company.m6_acp_api import _cancel_unclaimed
    from agentic_company.patch_snapshot_worker import claim

    client, engine, factory, root, base, mid, tree, location, url, agent = setup_task(tmp_path)
    try:
        task = new_active_task(client, base, mid, url, agent)
        endpoint = url + "/" + task["id"] + "/develop"
        payload = develop_body(task, tree)
        patch_id = client.post(endpoint, json=payload).json()["patch_id"]
        with factory.begin() as s:
            delivery = s.get(TaskDeliveryRow, task["id"])
            binding = SimpleNamespace(workspace_id=delivery.workspace_id, mission_id=mid,
                task_id=task["id"], plan_sha256=delivery.plan_sha256, worktree_id=tree,
                agent_id=agent, agent_version=delivery.owner_profile_version, file_path="README.md")
            s.get(MissionPatchDraftRow, patch_id).requested_by_principal_id = "alice"
        for user, pid, code in [("bob", patch_id, 403), ("alice", str(uuid4()), 409)]:
            with pytest.raises(HTTPException) as exc, factory.begin() as s:
                _cancel_unclaimed(s, binding, user, pid)
            assert exc.value.status_code == code
        for field, value in [("snapshot_attempts", 1), ("state", "reading"), ("claim_token", str(uuid4()))]:
            with pytest.raises(HTTPException) as exc, factory.begin() as s:
                setattr(s.get(MissionPatchDraftRow, patch_id), field, value)
                s.flush()
                _cancel_unclaimed(s, binding, "alice", patch_id)
            assert exc.value.status_code == 409
        for _ in range(2):
            with factory.begin() as s:
                _cancel_unclaimed(s, binding, "alice", patch_id)
        assert claim(factory) is None
        assert not delivery_one(factory)
        replay = client.post(endpoint, json=payload).json()
        assert replay["patch_id"] == patch_id
        assert replay["patch_state"] == replay["state"] == "cancelled"
        assert replay["execution_id"] is None
    finally:
        client.__exit__(None, None, None)
        engine.dispose()
