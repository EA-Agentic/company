"""Revalidate exact private settled reply provenance without expanding authority."""
from contextvars import ContextVar
import hashlib

from fastapi import HTTPException
from sqlalchemy import select

from agentic_company.db import (
    ConversationRow, ConversationTurnRow, ModelRunRow, ModelBudgetReservationRow, NativeDecisionRow,
)
from agentic_company.project_scope import ProjectScopeError, visible_project_scope
from agentic_company.security_models import WorkspaceMemberRow

_active = ContextVar("memory_source_reply_stack", default=())


def _owner_live(session, wid, owner):
    # Shared derived notes must not retain a revoked owner's private source.
    from agentic_company.conversation_context import ConversationAuthoritySettings
    from agentic_company.security import principal_id
    settings = ConversationAuthoritySettings.from_env()
    if owner == "local-operator":
        return settings.mode == "local"
    if settings.mode == "oidc" and any(principal_id(settings.issuer, subject) == owner
                                      for subject in settings.admin_subjects):
        return True
    if settings.mode != "oidc":
        return False
    member = session.get(WorkspaceMemberRow, (wid, owner), populate_existing=True)
    return bool(member and member.role in ("viewer", "editor", "reviewer", "admin"))


def current_source_reply(session, wid, owner, turn_id, *, require_owner_live=False):
    """Return exact settled text only while all recorded references remain usable.

    Nested memory-source graphs may be cyclic or large. Fail closed instead of
    traversing beyond the bounded stack or treating old notes as current.
    """
    if require_owner_live and not _owner_live(session, wid, owner):
        raise HTTPException(404, "Memory source owner unavailable")
    key = (wid, owner, str(turn_id))
    stack = _active.get()
    if key in stack or len(stack) >= 8:
        raise HTTPException(409, "Memory source provenance cycle or depth limit")
    token = _active.set((*stack, key))
    try:
        turn = session.get(ConversationTurnRow, str(turn_id), populate_existing=True)
        conversation = session.get(ConversationRow, turn.conversation_id, populate_existing=True) if turn else None
        if (not turn or turn.workspace_id != wid or not conversation or conversation.workspace_id != wid
                or conversation.owner_principal_id != owner):
            raise HTTPException(404, "Source reply unavailable")
        try:
            project_scope = visible_project_scope(session, wid, conversation.id)
        except ProjectScopeError:
            raise HTTPException(409, "Source reply scope unavailable") from None
        if conversation.test_agent_version is not None or project_scope:
            raise HTTPException(409, "Synthetic or Project reply cannot become Workspace memory")
        run = session.get(ModelRunRow, turn.run_id, populate_existing=True) if turn.run_id else None
        reservation = session.scalar(select(ModelBudgetReservationRow).where(
            ModelBudgetReservationRow.workspace_id == wid,
            ModelBudgetReservationRow.run_id == turn.run_id)) if turn.run_id else None
        from agentic_company.model_budgets import reservation_matches
        text = turn.response_text
        if (turn.state != "completed" or not isinstance(text, str) or not 1 <= len(text) <= 12000
                or "\x00" in text or turn.grounding_state not in (None, "cited")
                or turn.blocked_reason or not run or run.workspace_id != wid or run.state != "completed"
                or run.agent_id != conversation.agent_id or not reservation_matches(run, reservation)
                or reservation.state != "settled"):
            raise HTTPException(409, "A settled source reply is required")
        from agentic_company.run_references import checked_preview
        from agentic_company.tool_invocation import completed_read_context_is_current
        from agentic_company.native_decisions import (
            NativeDecisionError, parse_persisted_decision, resolve_output_references,
        )
        from agentic_company.model_runs import ModelRunError
        try:
            from agentic_company.conversation_compaction import derived_reply_is_current
            if not derived_reply_is_current(session, turn, run, owner):
                raise ValueError("Compacted reply source changed")
            checked_preview(session, wid, owner, run.reference_claims_json, run.reference_preview_sha256,
                            agent_id=conversation.agent_id, project_id=None)
            if run.tool_grant_id and not completed_read_context_is_current(
                    session, wid, run.id, run.tool_grant_id, run.usage_steps_json, project_id=None):
                raise ValueError()
            if run.attachment_manifest_sha256:
                from agentic_company.context_manifest import _image_items
                if not _image_items(session, run, conversation, turn):
                    raise ValueError("Attachment provenance missing")
            decision_row = session.get(NativeDecisionRow, (wid, turn.id))
            if decision_row is not None:
                decision = parse_persisted_decision(decision_row, run, turn)
                if decision.kind == "final":
                    resolve_output_references(session, wid, owner, conversation.id, decision.output_refs)
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        except (NativeDecisionError, ModelRunError, ValueError, UnicodeError):
            raise HTTPException(409, "Source reply references are no longer available") from None
        return text, digest
    finally:
        _active.reset(token)
