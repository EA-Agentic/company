"""Exact human-authorized ACP v1 coding proposal bridge.

The stdio adapter owns ephemeral IDE sessions, not native execution authority.
An operator binding pins the current Task, approved contract, enabled Agent,
Project checkout, worktree and one relative file. Native Task delivery remains
the only proposal writer; its separate acceptance/QA path is unchanged.
"""
from __future__ import annotations

import difflib
import hashlib
import os
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Request, Response
from sqlalchemy import update
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import write_actor
from agentic_company.conversations import principal
from agentic_company.db import (
    AgentProfileRow, GitWorktreeRow, MissionApprovalRow, MissionPatchDraftRow, TaskDeliveryRow, WorkspaceRow,
)
from agentic_company.m6_cloudevents import strict_json
from agentic_company.mission_delivery import validate_target
from agentic_company.mission_tasks import (
    lock_task_graph, approved_mission, task_or_404, require_task_contract, require_task_capabilities,
    delegation_projects,
)
from agentic_company.project_scope import (
    ProjectScopeError, require_project_executor, require_project_checkout,
)
from agentic_company.security import allowed
from agentic_company.task_delivery import DevelopTask, delivery_view, request_native_task_development

BASE = "/api/workspaces/{workspace_id}/interop/acp/bindings"
SHA = r"^[a-f0-9]{64}$"
GIT_SHA = r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$"
MAX_DIFF_BYTES = 32768


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    project_id: UUID
    mission_id: UUID
    task_id: UUID
    task_version: int = Field(strict=True, ge=1)
    agent_id: UUID
    agent_version: int = Field(strict=True, ge=1)
    plan_sha256: str = Field(pattern=SHA)
    contract_sha256: str = Field(pattern=SHA)
    checkout_id: UUID
    checkout_sha: str = Field(pattern=GIT_SHA)
    worktree_id: UUID
    worktree_sha: str = Field(pattern=GIT_SHA)
    file_path: str = Field(min_length=1, max_length=300)

    @field_validator("file_path")
    @classmethod
    def path_valid(cls, value):
        return validate_target(value)


class Propose(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_binding_sha256: str = Field(pattern=SHA)
    instruction: str = Field(min_length=10, max_length=1200)
    consent_send_source_to_model: Literal[True]
    confirm: Literal[True]

    @field_validator("instruction")
    @classmethod
    def instruction_valid(cls, value):
        value = value.strip()
        if len(value) < 10 or "\x00" in value or len(value.encode("utf-8")) > 4800:
            raise ValueError("Invalid bounded coding instruction")
        return value


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _pin(binding):
    return _sha(canonical_json(binding.model_dump(mode="json")))


def _bindings():
    try:
        raw = os.getenv("AGENTIC_COMPANY_ACP_BINDINGS", "[]")
        if len(raw.encode("utf-8")) > 65536:
            raise ValueError()
        data = strict_json(raw)
        if not isinstance(data, list) or len(data) > 32:
            raise ValueError()
        rows = [Binding.model_validate(item) for item in data]
        index = {(str(row.workspace_id), row.name): row for row in rows}
        if len(index) != len(rows):
            raise ValueError()
    except (ValueError, UnicodeError, TypeError, RecursionError):
        raise HTTPException(503, "ACP binding configuration unavailable") from None
    return index


def _binding(wid, name):
    item = _bindings().get((wid, name))
    if item is None:
        raise HTTPException(404, "ACP binding unavailable")
    return item


def _authorize(session, request, wid, binding, mission, task, plan_sha, *, mutate):
    security = request.app.state.security
    if not security.enabled:
        raise HTTPException(403, "Human OIDC authorization required")
    if mutate:
        actor = write_actor(session, request, wid, "edit")
        # The admission owner already holds its Task graph lock. Reload the
        # exact business rows after the Workspace membership fence as well.
        session.refresh(mission)
        session.refresh(task)
        session.get(MissionApprovalRow, mission.id, populate_existing=True)
        _, live_plan = approved_mission(session, wid, mission.id)
        if live_plan != plan_sha:
            raise HTTPException(409, "ACP approved Mission plan changed")
    else:
        who = security.resolve(request)
        if (who is None or who.id != principal(request)
                or not allowed(security.role(wid, who), "GET", BASE + "/{name}")):
            raise HTTPException(403, "Current Workspace permission required")
        actor = who.id
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    if not workspace or workspace.archived_at is not None:
        raise HTTPException(404, "Workspace unavailable")
    # Recheck the exact operator binding after acquiring native write locks.
    if _pin(_binding(wid, binding.name)) != _pin(binding):
        raise HTTPException(409, "ACP binding changed")
    if (mission.workspace_id != wid or mission.id != str(binding.mission_id)
            or task.workspace_id != wid or task.id != str(binding.task_id)
            or task.mission_id != mission.id or plan_sha != binding.plan_sha256
            or task.plan_sha256 != plan_sha or task.version != binding.task_version
            or task.owner_agent_id != str(binding.agent_id)
            or delegation_projects(session, task) != {str(binding.project_id)}):
        raise HTTPException(409, "ACP Task or Project pin changed")
    contract = require_task_contract(session, task, plan_sha)
    if contract is None or contract.contract_sha256 != binding.contract_sha256:
        raise HTTPException(409, "ACP approved contract changed")
    agent = session.get(AgentProfileRow, str(binding.agent_id), populate_existing=True)
    if (not agent or agent.workspace_id != wid or not agent.enabled
            or agent.version != binding.agent_version):
        raise HTTPException(409, "ACP Agent revision changed")
    require_task_capabilities(agent, task)
    try:
        require_project_executor(session, wid, str(binding.project_id), actor)
        checkout = require_project_checkout(session, wid, str(binding.project_id), str(binding.checkout_id))
    except ProjectScopeError:
        raise HTTPException(403, "Exact current Project and checkout authority required") from None
    worktree = session.get(GitWorktreeRow, str(binding.worktree_id), populate_existing=True)
    if (checkout.revision_sha != binding.checkout_sha or not worktree
            or worktree.workspace_id != wid or worktree.checkout_id != str(binding.checkout_id)
            or worktree.state != "ready" or worktree.revision_sha != binding.worktree_sha):
        raise HTTPException(409, "ACP worktree or checkout revision changed")
    if mutate and (task.state != "active" or mission.state != "approved"):
        raise HTTPException(409, "Current active Task and approved Mission required")
    return actor


def _status(session, binding, request):
    wid, mid, tid = str(binding.workspace_id), str(binding.mission_id), str(binding.task_id)
    mission, plan_sha = approved_mission(session, wid, mid)
    task = task_or_404(session, wid, mid, tid)
    _authorize(session, request, wid, binding, mission, task, plan_sha, mutate=False)
    view = {"binding_sha256": _pin(binding), "task_id": tid, "task_version": task.version,
            "task_state": task.state, "file_path": binding.file_path,
            "proposal": None, "completion_verified": False}
    record = session.get(TaskDeliveryRow, tid, populate_existing=True)
    if record is None:
        return view
    if (record.workspace_id != wid or record.mission_id != mid
            or record.plan_sha256 != binding.plan_sha256 or record.worktree_id != str(binding.worktree_id)
            or record.file_path != binding.file_path or record.owner_agent_id != str(binding.agent_id)
            or record.owner_profile_version != binding.agent_version):
        raise HTTPException(409, "Native delivery no longer matches the binding")
    patch = session.get(MissionPatchDraftRow, record.patch_id, populate_existing=True)
    if (not patch or patch.workspace_id != wid or patch.mission_id != mid
            or patch.worktree_id != record.worktree_id or patch.file_path != record.file_path
            or patch.plan_sha256 != record.plan_sha256):
        raise HTTPException(409, "Native proposal identity unavailable")
    native = delivery_view(session, record, actor=getattr(request.state, "principal", None))
    result = {"id": patch.id, "state": patch.state, "delivery_state": record.state,
              "preimage_sha256": patch.snapshot_sha256, "replacement_sha256": patch.replacement_sha256,
              "functional_tests": native["functional_tests"],
              "reviewed_functional_evidence": native["reviewed_functional_evidence"],
              "diff": None, "diff_omitted": True, "release_ready": False}
    if record.state == "functional_qa_required":
        from agentic_company.task_qa_bridge import QAWorkflowBlocked, trusted_task_inputs
        try:
            expected = trusted_task_inputs(session, wid, mid, tid).expected
        except (QAWorkflowBlocked, HTTPException):
            raise HTTPException(409, "Current execution evidence unavailable") from None
        if expected.source_sha256 != patch.replacement_sha256:
            raise HTTPException(409, "Execution source changed")
        functional = native["functional_qa"] or {}
        verified = functional if functional.get("evidence_current") is True else {}
        result["evidence"] = {
            "execution_id": expected.execution_id,
            "source_sha256": expected.source_sha256,
            "static_report_sha256": expected.static_qa_evidence_sha256,
            "functional_receipt_sha256": (verified.get("result") or {}).get("receipt_sha256"),
            "review_verdict": (verified.get("review") or {}).get("verdict"),
        }
    if patch.state == "proposed" and patch.snapshot_text is not None and patch.replacement is not None:
        try:
            before, after = patch.snapshot_text.encode("utf-8"), patch.replacement.encode("utf-8")
            if _sha(before) != patch.snapshot_sha256 or _sha(after) != patch.replacement_sha256:
                raise HTTPException(409, "Native proposal integrity failed")
            if len(before) + len(after) <= MAX_DIFF_BYTES:
                diff = "".join(difflib.unified_diff(
                    patch.snapshot_text.splitlines(keepends=True),
                    patch.replacement.splitlines(keepends=True),
                    fromfile="a/" + binding.file_path, tofile="b/" + binding.file_path))
                if len(diff.encode("utf-8")) <= MAX_DIFF_BYTES:
                    result.update(diff=diff, diff_omitted=False)
        except UnicodeError:
            raise HTTPException(409, "Native proposal encoding unavailable") from None
    view["proposal"] = result
    return view


class CancelQueued(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_binding_sha256: str = Field(pattern=SHA)
    patch_id: UUID
    confirm: Literal["cancel unclaimed proposal"]


def _cancel_unclaimed(session, binding, actor, patch_id):
    """Serialize with delivery reconciliation and race the snapshot claim by CAS."""
    wid, mid, tid = str(binding.workspace_id), str(binding.mission_id), str(binding.task_id)
    record = session.get(TaskDeliveryRow, tid, with_for_update=True, populate_existing=True)
    if (not record or record.patch_id != patch_id or record.workspace_id != wid
            or record.mission_id != mid or record.plan_sha256 != binding.plan_sha256
            or record.worktree_id != str(binding.worktree_id) or record.file_path != binding.file_path
            or record.owner_agent_id != str(binding.agent_id) or record.owner_profile_version != binding.agent_version
            or record.execution_id is not None):
        raise HTTPException(409, "Proposal no longer matches this Task")
    patch = session.get(MissionPatchDraftRow, patch_id, populate_existing=True)
    if not patch or not actor or patch.requested_by_principal_id != actor:
        raise HTTPException(403, "Only the original requester may cancel")
    code = "ACP_REQUESTER_CANCELLED"
    if (record.state == patch.state == "cancelled" and record.error_code == patch.error_code == code):
        return
    if record.state != "proposal_queued":
        raise HTTPException(409, "Delivery is no longer queued")
    row = MissionPatchDraftRow
    result = session.execute(update(row).where(
        row.id == patch_id, row.workspace_id == wid, row.mission_id == mid,
        row.worktree_id == record.worktree_id, row.file_path == record.file_path,
        row.plan_sha256 == binding.plan_sha256, row.requested_by_principal_id == actor,
        row.state == "queued", row.phase == "snapshot", row.claim_token.is_(None),
        row.lease_until.is_(None), row.snapshot_attempts == 0, row.model_attempts == 0,
        row.accepted_by_principal_id.is_(None), row.snapshot_sha256.is_(None),
        row.replacement_sha256.is_(None)
    ).values(state="cancelled", error_code=code))
    if result.rowcount != 1:
        raise HTTPException(409, "Proposal may have started. Inspect native status.")
    record.state, record.error_code = "cancelled", code


def register_acp_routes(app, factory):
    @app.get(BASE + "/{name}")
    def inspect(workspace_id: str, name: str, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        binding = _binding(workspace_id, name)
        with factory() as session:
            return _status(session, binding, request)

    @app.post(BASE + "/{name}/proposal", status_code=202)
    def propose(workspace_id: str, name: str, payload: Propose, request: Request):
        binding = _binding(workspace_id, name)
        if _pin(binding) != payload.expected_binding_sha256:
            raise HTTPException(409, "Review the current exact ACP binding")
        native = DevelopTask(worktree_id=str(binding.worktree_id), file_path=binding.file_path,
            instruction=payload.instruction, expected_version=binding.task_version,
            consent_send_source_to_model=True, confirm=True)

        def guard(session, mission, task, plan_sha):
            _authorize(session, request, workspace_id, binding, mission, task, plan_sha, mutate=True)

        receipt = request_native_task_development(factory, workspace_id, str(binding.mission_id),
            str(binding.task_id), native, request, scope_guard=guard)
        return {"binding_sha256": _pin(binding), "task_id": str(binding.task_id),
                "patch_id": receipt["patch_id"], "patch_state": receipt["patch_state"],
                "delivery_state": receipt["state"], "release_ready": False,
                "completion_verified": False}

    @app.post(BASE + "/{name}/cancel")
    def cancel(workspace_id: str, name: str, payload: CancelQueued, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        binding = _binding(workspace_id, name)
        if _pin(binding) != payload.expected_binding_sha256:
            raise HTTPException(409, "Review the current exact ACP binding")
        mid, tid = str(binding.mission_id), str(binding.task_id)
        with factory.begin() as session:
            mission, plan = approved_mission(session, workspace_id, mid)
            lock_task_graph(session, mid)
            task = task_or_404(session, workspace_id, mid, tid)
            actor = _authorize(session, request, workspace_id, binding, mission, task, plan, mutate=True)
            _cancel_unclaimed(session, binding, actor, str(payload.patch_id))
        return {"binding_sha256": _pin(binding), "task_id": tid, "patch_id": str(payload.patch_id),
                "patch_state": "cancelled", "delivery_state": "cancelled",
                "release_ready": False, "completion_verified": False}
