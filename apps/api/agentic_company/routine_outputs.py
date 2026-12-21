"""Explicit output review/publication for one settled, tool-free routine occurrence.

Publishing never starts a model, retries a Run or certifies functional QA.
Only an exact owner-consented response may reach an independent reviewer.
The final workspace artifact is immutable; its ordinary owner revoke path
continues to remove visibility without deleting the historical decision.
"""
from __future__ import annotations

import hashlib
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from agentic_company.authorized_routes import ROLES
from agentic_company.call_context import checked_call_context
from agentic_company.config_repository import digest, write_actor
from agentic_company.conversations import valid_text
from agentic_company.db import (
    ConversationRow, ConversationTurnRow, ManagedArtifactRow, ModelBudgetReservationRow,
    ModelPriceRevisionRow, ModelRunRow, WorkspaceRow,
)
from agentic_company.managed_artifacts import verified_content, readable_artifact
from agentic_company.model_budgets import reservation_matches
from agentic_company.model_prices import estimate_revision_cost
from agentic_company.model_run_calls import CALL_PROTOCOL, call_rows
from agentic_company.model_runs import ModelRunError
from agentic_company.project_scope import ProjectScopeError, visible_project_scope
from agentic_company.project_scope_models import ProjectRunRow
from agentic_company.routine_admission import RoutineConsent, _occurrence, _run_matches, require_routine_run_current
from agentic_company.routine_admission_models import (
    RoutineOutputCandidateRow, RoutineOutputDecisionRow, RoutineRunAdmissionRow,
)
from agentic_company.routines import _routine, _version
from agentic_company.security import request_principal
from agentic_company.security_models import WorkspaceMemberRow

BASE = "/api/workspaces/{wid}/routines/{rid}/occurrences/{oid}/output"
MAX_OUTPUT_BYTES = 48000


class PrepareOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_candidate_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirm_review_share: RoutineConsent


class WithdrawOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_candidate_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirm_withdrawal: RoutineConsent


class DecideOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_candidate_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["accepted", "rejected"]
    note: str = Field(min_length=10, max_length=1000)
    confirm_workspace_publication: bool = Field(strict=True)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _role(session, request, wid, actor):
    security = request.app.state.security
    if not security.enabled:
        return "admin" if actor == "local-operator" else None
    who = security.resolve(request)
    if not who or who.id != actor:
        raise HTTPException(401, "Session expired")
    member = session.get(WorkspaceMemberRow, (wid, actor), populate_existing=True)
    return "admin" if security.is_platform_admin(who) else member.role if member else None


def _source(session, security, wid, rid, oid, *, lock=False):
    """Reconstruct only the single exact eligible native response."""
    try:
        occurrence = _occurrence(session, wid, rid, oid)
        routine = _routine(session, wid, rid)
        version, value, definition = _version(session, routine, occurrence.routine_version)
        binding = session.get(RoutineRunAdmissionRow, oid, populate_existing=True)
        if (binding is None or binding.workspace_id != wid or binding.routine_id != rid
                or binding.owner != routine.owner or version.content_sha256 != occurrence.version_sha256):
            raise ValueError()
        run = session.get(ModelRunRow, binding.run_id, populate_existing=True)
        turn = session.get(ConversationTurnRow, binding.turn_id, populate_existing=True)
        conversation = session.get(ConversationRow, turn.conversation_id, populate_existing=True) if turn else None
        if (run is None or turn is None or conversation is None
                or run.workspace_id != wid or turn.workspace_id != wid or conversation.workspace_id != wid
                or turn.run_id != run.id or conversation.owner_principal_id != binding.owner
                or run.state != "completed" or turn.state != "completed" or turn.blocked_reason
                or run.dispatch_protocol != CALL_PROTOCOL or not _run_matches(run, definition, value["pins"])
                or session.get(ProjectRunRow, run.id) is not None
                or visible_project_scope(session, wid, conversation.id) is not None):
            raise ValueError()
        require_routine_run_current(session, security.settings, run, turn, conversation, lock=lock)
        reservation = session.scalar(select(ModelBudgetReservationRow).where(
            ModelBudgetReservationRow.workspace_id == wid, ModelBudgetReservationRow.run_id == run.id
        ).execution_options(populate_existing=True))
        calls = call_rows(session, run)
        if (not reservation_matches(run, reservation) or reservation.state != "settled"
                or len(calls) != 1 or calls[0].sequence != 1 or calls[0].state != "recorded"
                or calls[0].tool_call_id is not None or calls[0].tool_invocation_id is not None
                or (calls[0].input_tokens, calls[0].output_tokens) != (run.input_tokens_used, run.output_tokens_used)
                or any(type(n) is not int or n < 0 for n in (run.input_tokens_used, run.output_tokens_used))
                or run.input_tokens_used > run.input_token_bound or run.output_tokens_used > run.output_token_bound):
            raise ValueError()
        price = session.get(ModelPriceRevisionRow, run.price_revision_id, populate_existing=True)
        if price is None or price.workspace_id != wid:
            raise ValueError()
        actual = reservation.actual_microcredits if run.budget_microcredits is not None else reservation.actual_microusd
        reserved = reservation.reserved_microcredits if run.budget_microcredits is not None else reservation.reserved_microusd
        if (type(actual) is not int or not 0 <= actual <= reserved
                or reserved != binding.reserved_amount
                or actual != estimate_revision_cost(price, run.input_tokens_used, run.output_tokens_used)):
            raise ValueError()
        manifest = checked_call_context(run, calls[0])
        if (manifest is None or manifest.kind != "conversation" or manifest.tool_count
                or manifest.tool_inputs or manifest.attachment_manifest_sha256 or manifest.resume_from_run_id):
            raise ValueError()
        if not isinstance(turn.response_text, str) or not turn.response_text.strip():
            raise ValueError()
        valid_text(turn.response_text)
        data = turn.response_text.encode("utf-8")
        if not 1 <= len(data) <= MAX_OUTPUT_BYTES:
            raise ValueError()
        identity = {"schema_version": 1, "workspace_id": wid, "routine_id": rid,
                    "occurrence_id": oid, "routine_generation": occurrence.routine_generation,
                    "routine_version": occurrence.routine_version, "version_sha256": occurrence.version_sha256,
                    "owner": binding.owner, "run_id": run.id, "turn_id": turn.id,
                    "response_sha256": _sha(data), "call_sha256": calls[0].context_manifest_sha256,
                    "size_bytes": len(data)}
        return identity, digest(identity), data
    except (HTTPException, ModelRunError, ProjectScopeError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
        raise HTTPException(409, "Exact settled routine output is unavailable or changed") from None


def _candidate_matches(row, identity, sha):
    return (row.candidate_sha256 == sha and all(getattr(row, field) == identity[field] for field in (
        "workspace_id", "routine_id", "occurrence_id", "owner", "run_id", "turn_id",
        "response_sha256", "call_sha256", "size_bytes"
    )))


def _decision_hash(wid, oid, reviewer, authority, candidate_sha, decision, note, artifact_id):
    return digest({"format": "routine-output-decision/v1", "workspace_id": wid, "occurrence_id": oid,
                   "reviewer": reviewer, "authority": authority, "candidate_sha256": candidate_sha,
                   "decision": decision, "note": note, "artifact_id": artifact_id})


def _view(session, request, wid, rid, oid):
    occurrence = _occurrence(session, wid, rid, oid)
    routine = _routine(session, wid, rid)
    actor = request_principal(request)
    role = _role(session, request, wid, actor)
    if role not in ROLES["read"]:
        raise HTTPException(403, "Current Workspace permission required")
    security = request.app.state.security
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    active = bool(workspace and workspace.archived_at is None)
    candidate = session.get(RoutineOutputCandidateRow, (wid, oid), populate_existing=True)
    decision = session.get(RoutineOutputDecisionRow, (wid, oid), populate_existing=True)
    if candidate is not None and (candidate.routine_id != rid or candidate.owner != routine.owner):
        raise HTTPException(409, "Routine output identity unavailable")
    owner = actor == routine.owner and role in ROLES["edit"]
    reviewer = role in ROLES["review"] and (not security.enabled or actor != routine.owner)
    if decision is not None:
        if (candidate is None or decision.candidate_sha256 != candidate.candidate_sha256
                or decision.decision_sha256 != _decision_hash(
                    wid, oid, decision.reviewer, decision.authority, decision.candidate_sha256,
                    decision.decision, decision.note, decision.artifact_id)):
            raise HTTPException(409, "Routine output decision integrity unavailable")
        result = {"state": decision.decision, "can_prepare": False, "can_review": False,
                  "can_withdraw": False, "publication_available": False}
        if owner or reviewer:
            result.update(candidate_sha256=candidate.candidate_sha256, review_authority=decision.authority)
        elif decision.decision != "accepted":
            result["state"] = "unavailable"
        if decision.decision == "accepted":
            try:
                artifact = readable_artifact(session, wid, decision.artifact_id, actor)
                if (artifact.owner_principal_id != candidate.owner or artifact.visibility != "workspace"
                        or artifact.media_type != "text/plain" or artifact.sha256 != candidate.response_sha256
                        or artifact.size_bytes != candidate.size_bytes):
                    raise HTTPException(409, "Published artifact changed")
                verified_content(artifact)
                result.update(publication_available=True, artifact_id=artifact.id)
            except HTTPException:
                pass
        return result

    # No private response/digest for ordinary members before explicit owner
    # consent. Review access is restricted to current reviewers, not all readers.
    if not active or not (owner or (candidate is not None and reviewer)):
        return {"state": "unavailable", "can_prepare": False, "can_review": False,
                "publication_available": False}
    try:
        identity, sha, data = _source(session, security, wid, rid, oid)
        if candidate is not None and not _candidate_matches(candidate, identity, sha):
            raise HTTPException(409, "Routine output changed")
    except HTTPException:
        result = {"state": "unavailable", "can_prepare": False, "can_review": False,
                  "publication_available": False, "can_withdraw": bool(owner and candidate is not None)}
        if result["can_withdraw"]:
            result["candidate_sha256"] = candidate.candidate_sha256
        return result
    return {"state": "pending_review" if candidate else "eligible",
            "candidate_sha256": sha, "response_sha256": identity["response_sha256"],
            "call_sha256": identity["call_sha256"], "size_bytes": len(data),
            "text": data.decode("utf-8"), "output_contract": _version(
                session, routine, occurrence.routine_version)[2].output_contract,
            "can_prepare": bool(owner and candidate is None),
            "can_review": bool(reviewer and candidate is not None),
            "can_withdraw": bool(owner and candidate is not None),
            "publication_available": False}


def register_routine_output_routes(app, factory):
    @app.get(BASE)
    def inspect_output(wid: str, rid: str, oid: str, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return _view(session, request, wid, rid, oid)

    @app.post(BASE + "/prepare", status_code=201)
    def prepare_output(wid: str, rid: str, oid: str, payload: PrepareOutput, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            routine = _routine(session, wid, rid)
            if routine.owner != actor:
                raise HTTPException(403, "Current routine owner required")
            identity, sha, _ = _source(session, request.app.state.security, wid, rid, oid, lock=True)
            if sha != payload.expected_candidate_sha256:
                raise HTTPException(409, "Review the exact output before sharing")
            candidate = session.get(RoutineOutputCandidateRow, (wid, oid), populate_existing=True)
            if candidate is None:
                candidate = RoutineOutputCandidateRow(candidate_sha256=sha, **{
                    key: identity[key] for key in ("workspace_id", "routine_id", "occurrence_id", "owner",
                                                   "run_id", "turn_id", "response_sha256", "call_sha256", "size_bytes")
                })
                session.add(candidate)
                session.flush()
            elif not _candidate_matches(candidate, identity, sha):
                raise HTTPException(409, "Routine output consent differs")
            return _view(session, request, wid, rid, oid)

    @app.post(BASE + "/decision", status_code=201)
    def decide_output(wid: str, rid: str, oid: str, payload: DecideOutput, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            security = request.app.state.security
            routine = _routine(session, wid, rid)
            occurrence = _occurrence(session, wid, rid, oid)
            if security.enabled and routine.owner == actor:
                raise HTTPException(403, "Independent human output reviewer required")
            if payload.confirm_workspace_publication != (payload.decision == "accepted"):
                raise HTTPException(422, "Acceptance requires explicit workspace publication confirmation")
            note = payload.note.strip()
            if len(note) < 10 or "\x00" in note:
                raise HTTPException(422, "Meaningful decision note required")
            authority = "human_reviewer" if security.enabled else "local_confirmation"
            candidate = session.get(RoutineOutputCandidateRow, (wid, oid), populate_existing=True)
            if (candidate is None or candidate.routine_id != rid or candidate.owner != routine.owner
                    or candidate.candidate_sha256 != payload.expected_candidate_sha256):
                raise HTTPException(409, "Exact owner-consented candidate required")
            previous = session.get(RoutineOutputDecisionRow, (wid, oid), populate_existing=True)
            if previous is not None:
                if (previous.reviewer != actor or previous.authority != authority
                        or previous.decision != payload.decision or previous.note != note
                        or previous.candidate_sha256 != candidate.candidate_sha256):
                    raise HTTPException(409, "An immutable output decision already exists")
                return _view(session, request, wid, rid, oid)
            identity, sha, data = _source(session, security, wid, rid, occurrence.id, lock=True)
            if not _candidate_matches(candidate, identity, sha):
                raise HTTPException(409, "Routine output changed after owner consent")
            artifact_id = None
            if payload.decision == "accepted":
                key = str(uuid5(NAMESPACE_URL, "agentic-company:routine-output:" + oid))
                collision = session.scalar(select(ManagedArtifactRow.id).where(
                    ManagedArtifactRow.workspace_id == wid, ManagedArtifactRow.owner_principal_id == routine.owner,
                    ManagedArtifactRow.request_key == key))
                if collision:
                    raise HTTPException(409, "Publication artifact identity already exists")
                artifact = ManagedArtifactRow(workspace_id=wid, owner_principal_id=routine.owner,
                    request_key=key, filename="routine-" + oid + ".txt", media_type="text/plain",
                    visibility="workspace", status="active", size_bytes=len(data), sha256=_sha(data), content=data)
                session.add(artifact)
                session.flush()
                artifact_id = artifact.id
            decision_sha = _decision_hash(wid, oid, actor, authority, sha, payload.decision, note, artifact_id)
            session.add(RoutineOutputDecisionRow(workspace_id=wid, occurrence_id=oid, candidate_sha256=sha,
                reviewer=actor, authority=authority, decision=payload.decision, note=note,
                decision_sha256=decision_sha, artifact_id=artifact_id))
            session.flush()
            return _view(session, request, wid, rid, oid)

    @app.post(BASE + "/withdraw", status_code=201)
    def withdraw_output(wid: str, rid: str, oid: str, payload: WithdrawOutput, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            routine = _routine(session, wid, rid)
            _occurrence(session, wid, rid, oid)
            if routine.owner != actor:
                raise HTTPException(403, "Current routine owner required")
            candidate = session.get(RoutineOutputCandidateRow, (wid, oid), populate_existing=True)
            if (candidate is None or candidate.routine_id != rid or candidate.owner != actor
                    or candidate.candidate_sha256 != payload.expected_candidate_sha256):
                raise HTTPException(409, "Exact owner-consented candidate required")
            prior = session.get(RoutineOutputDecisionRow, (wid, oid), populate_existing=True)
            if prior is not None:
                if prior.decision != "withdrawn" or prior.reviewer != actor:
                    raise HTTPException(409, "An immutable output decision already exists")
                return _view(session, request, wid, rid, oid)
            note = "Owner withdrew review consent"
            sha = _decision_hash(wid, oid, actor, "owner_withdrawal", candidate.candidate_sha256,
                                 "withdrawn", note, None)
            session.add(RoutineOutputDecisionRow(workspace_id=wid, occurrence_id=oid,
                candidate_sha256=candidate.candidate_sha256, reviewer=actor, authority="owner_withdrawal",
                decision="withdrawn", note=note, decision_sha256=sha, artifact_id=None))
            session.flush()
            return _view(session, request, wid, rid, oid)
