"""Exercise ACP through native identity, contract, Project, checkout and Task boundaries."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from agentic_company.db import (GitWorktreeRow, MissionRow, ProjectTaskLinkRow,
                                RepositoryCheckoutRow, RepositorySourceRow)
from agentic_company.git_workspace import worktree_location
from agentic_company.m6_acp_api import Binding, _pin
from agentic_company.mission_executor import process_one as execute_one
from agentic_company.mission_graph import PlanDraft
from agentic_company.patch_model_worker import process_one as model_one
from agentic_company.patch_snapshot_worker import process_one as snapshot_one
from agentic_company.qa_worker import process_one as static_one
from agentic_company.task_delivery_worker import process_one as deliver_one
from test_security import grant, secured, signing_key, workspace  # noqa: F401


@pytest.mark.parametrize("cancel", [False, True])
def test_bound_acp_client_to_native_review_and_static_qa(tmp_path, monkeypatch, secured, cancel):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts"))
    import agentic_acp as acp
    client, app, token, _ = secured
    factory = app.state.security.factory
    wid = workspace(client, token)
    author = grant(client, token, wid, "author", "editor")
    grant(client, token, wid, "other", "editor")
    grant(client, token, wid, "approver", "reviewer")
    base = f"/api/workspaces/{wid}"

    def call(method, path, body=None, user="author", expected=None):
        response = client.request(method, path, headers={"Authorization": "Bearer " + token(user)}, json=body)
        assert response.status_code == expected if expected else response.is_success, response.text
        return response.json()

    project = call("POST", base+"/projects", {"request_id": str(uuid4()), "name": "Coding"}, "admin")["id"]
    scope = base+"/projects/"+project+"/execution"
    membership = scope+"/executors/"+author
    call("PUT", membership, {"enabled": True, "expected_version": 0}, "admin")
    objective = "Fix the approved documentation example"
    mid = call("POST", base+"/missions", {"objective": objective})["id"]
    mission = base+"/missions/"+mid
    root = tmp_path / "trees"
    with factory.begin() as session:
        row = session.get(MissionRow, mid)
        row.state = "proposed"
        row.proposal_json = PlanDraft(summary=objective, steps=["Update README.md"],
            acceptance_criteria=["Review the changed example"]).model_dump_json()
        plan = sha256(row.proposal_json.encode()).hexdigest()
        source = RepositorySourceRow(workspace_id=wid, url="https://example.invalid/fixture.git", name="Example")
        session.add(source)
        session.flush()
        checkout = RepositoryCheckoutRow(workspace_id=wid, source_id=source.id, state="ready", revision_sha="a"*40)
        session.add(checkout)
        session.flush()
        tree = GitWorktreeRow(workspace_id=wid, checkout_id=checkout.id, task_label="qa", state="ready",
            branch="agentic_company/qa-fixture", revision_sha="a"*40)
        session.add(tree)
        session.flush()
        checkout_id, tree_id = checkout.id, tree.id
        location = worktree_location(root, wid, source.id, tree.id)
    location.mkdir(parents=True)
    file = location / "README.md"
    file.write_text("Before: incomplete example\n")
    call("PUT", scope+"/checkouts/"+checkout_id, {"expected_version": 0, "enabled": True,
                                                  "expected_sha": "a"*40}, "admin")
    call("POST", mission+"/approve", user="approver")
    agent = call("POST", base+"/organization/agents", {"name": "Developer", "role": "Developer",
                                                       "capabilities": ["coding"]}, "admin")
    task = call("POST", mission+"/tasks", {"task_key": "example", "title": objective,
        "expected_result": "An approved example with independent evidence", "owner_agent_id": agent["id"]})
    tid = task["id"]
    tasks = mission+"/tasks/"+tid
    contracts = mission+"/contracts"
    contract = call("POST", contracts, {"request_id": str(uuid4()), "expected_revision": 0,
        "source_plan_sha256": plan, "change_summary": "Review the example against its source.",
        "contract": {"original_request": objective, "objective": objective,
          "requirements": [{"id": "REQ-FILE", "statement": "Verify the referenced file."}],
          "criteria": [{"id": "CRIT-FILE", "requirement_id": "REQ-FILE", "check_id": "CHECK-FILE",
                        "description": "Check the actual artifact provenance.", "evidence_class": "artifact"}]}})
    pin = {"expected_contract_sha256": contract["contract_sha256"]}
    coverage = call("POST", contracts+"/1/coverage", {**pin, "items": [
        {"target_kind": kind, "target_id": identity, "task_ids": [tid], "check_ids": ["CHECK-FILE"]}
        for kind, identity in (("requirement","REQ-FILE"), ("criterion","CRIT-FILE"))]})
    call("POST", contracts+"/1/approve", {**pin, "expected_coverage_sha256": coverage["coverage_sha256"]}, "approver")
    active = call("POST", tasks+"/start", {"expected_version": call("GET", tasks)["version"]})
    with factory.begin() as session:
        session.add(ProjectTaskLinkRow(workspace_id=wid, project_id=project, task_id=tid))
    binding = Binding(name="example", workspace_id=wid, project_id=project, mission_id=mid, task_id=tid,
        task_version=active["version"], agent_id=agent["id"], agent_version=agent["version"],
        plan_sha256=plan, contract_sha256=contract["contract_sha256"], checkout_id=checkout_id,
        checkout_sha="a"*40, worktree_id=tree_id, worktree_sha="a"*40, file_path=file.name)
    monkeypatch.setenv("AGENTIC_COMPANY_ACP_BINDINGS", json.dumps([binding.model_dump(mode="json")]))
    endpoint = base+"/interop/acp/bindings/example"
    call("GET", endpoint, user="other", expected=403)
    other = binding.model_copy(update={"project_id": uuid4()})
    monkeypatch.setenv("AGENTIC_COMPANY_ACP_BINDINGS", json.dumps([other.model_dump(mode="json")]))
    call("GET", endpoint, expected=409)
    monkeypatch.setenv("AGENTIC_COMPANY_ACP_BINDINGS", json.dumps([binding.model_dump(mode="json")]))
    call("POST", endpoint+"/proposal", {"expected_binding_sha256": _pin(other),
        "instruction": "Change this example", "consent_send_source_to_model": True, "confirm": True}, expected=409)
    adapter = acp.Adapter(SimpleNamespace(endpoint=endpoint, cwd=str(location), binding_sha=_pin(binding),
        confirm_send_source=True, allow_cancel_queued=True))
    messages = []
    adapter.send = messages.append
    def exchange(method="GET", payload=None, *, cancel=False):
        path = endpoint + ("/cancel" if cancel else "/proposal" if method=="POST" else "")
        return acp.native_view(call(method, path, payload), _pin(binding), method)
    monkeypatch.setattr(adapter, "request", exchange)
    def prompt(text):
        messages.clear()
        adapter.start_prompt(2, {"sessionId": adapter.session, "prompt": [{"type": "text", "text": text}]})
        adapter.executor.submit(lambda: None).result(timeout=10)
        assert messages[-1]["result"]["stopReason"] == "end_turn"
        return messages[0]["params"]["update"]["content"]["text"]
    try:
        adapter.initialize({"protocolVersion": 1})
        adapter.new({"cwd": str(location)})
        receipt = json.loads(prompt("Update the approved documentation example").split("\n", 1)[1])
        patch = receipt["patch_id"]
        if cancel:
            assert patch in prompt("cancel queued "+patch)
            assert not snapshot_one(factory, root)
            assert exchange()["proposal"]["state"] == "cancelled"
            return
        assert snapshot_one(factory, root)
        call("POST", endpoint+"/cancel", {"patch_id": patch, "expected_binding_sha256": _pin(binding),
            "confirm": "cancel unclaimed proposal"}, expected=409)
        assert model_one(factory, "unused", suggest=lambda *_: {"replacement": "After: working example\n",
            "rationale": "Document one reproducible working example.", "suggested_tests": ["Read documentation"]})
        assert deliver_one(factory)
        proposal = json.loads(prompt("status").split("\n", 1)[1])["proposal"]
        assert proposal["id"] == patch and "+After: working example" in proposal["diff"]
        assert file.read_text().startswith("Before")
        call("POST", mission+"/patch-draft/accept", {"proposal_id": patch, "confirm": True,
            "expected_proposal_sha256": proposal["replacement_sha256"]}, "approver")
        assert deliver_one(factory) and execute_one(factory, root) and deliver_one(factory)
        assert static_one(factory, root) and deliver_one(factory)
        result = json.loads(prompt("status").split("\n", 1)[1])
        assert result["proposal"]["delivery_state"] == "functional_qa_required"
        assert result["proposal"]["functional_tests"] == "not_run" and not result["completion_verified"]
        assert file.read_text() == "After: working example\n"
        evidence = result["proposal"]["evidence"]
        native = call("GET", tasks+"/develop")
        assert evidence["execution_id"] == native["execution_id"]
        assert evidence["source_sha256"] == sha256(file.read_bytes()).hexdigest()
        assert evidence["static_report_sha256"] == native["qa_evidence_sha256"]
        assert evidence["functional_receipt_sha256"] is None and evidence["review_verdict"] is None
        # A synthetic signed receipt exercises the review protocol only.
        from agentic_company.task_qa_registry import TaskQARecipeRow, _pin_expected
        from agentic_company.task_qa_bridge import trusted_task_inputs
        from agentic_company.task_qa_flow import claim_task_qa, submit_task_qa_receipt
        from test_task_qa_gate import receipt as signed, KEY
        grant(client, token, wid, "quality", "reviewer")
        monkeypatch.setenv("AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA", "true")
        manifest = json.dumps({"artifact": file.name, "files": [file.name]})
        with factory.begin() as session:
            session.add(TaskQARecipeRow(task_id=tid, execution_id=evidence["execution_id"],
                test_revision_sha256="a"*64, recipe_sha256=sha256(manifest.encode()).hexdigest(),
                snapshot_sha256="c"*64, sandbox_image_id="sha256:"+"d"*64, manifest_json=manifest))
        qa = tasks + "/functional-qa"
        job = call("POST", qa, {"confirm": True, "expected_version": active["version"]})
        with factory.begin() as session:
            lease = claim_task_qa(session, runner_id="fixture-runner")
            authority = trusted_task_inputs(session, wid, mid, tid)
            report = signed(**_pin_expected(session, authority.expected))
            verified = submit_task_qa_receipt(session, job_id=job["job_id"], runner_id=lease.runner_id,
                lease_token=lease.lease_token, authority=authority, receipt=report,
                signing_keys={"trusted-local-runner-v1": KEY})
            version = verified.version
        pending = exchange()["proposal"]
        assert pending["functional_tests"] == "passed" and not pending["reviewed_functional_evidence"]
        review = {"confirm": True, "expected_version": version, "job_id": job["job_id"],
                  "evidence_run_id": report["run_id"], "note": "Private reviewer note", "verdict": "accepted"}
        call("POST", qa+"/review", review, "approver", expected=403)
        call("POST", qa+"/review", review, "quality")
        status = prompt("status")
        assert "Private reviewer note" not in status and "fixture-runner" not in status
        reviewed = json.loads(status.split("\n", 1)[1])["proposal"]
        assert reviewed["reviewed_functional_evidence"] and not reviewed["release_ready"]
        assert reviewed["evidence"]["review_verdict"] == "accepted"
        assert reviewed["evidence"]["functional_receipt_sha256"] == pending["evidence"]["functional_receipt_sha256"]
        call("PUT", membership, {"enabled": False, "expected_version": 1}, "admin")
        call("GET", endpoint, expected=403)
    finally:
        adapter.executor.shutdown(wait=True)
