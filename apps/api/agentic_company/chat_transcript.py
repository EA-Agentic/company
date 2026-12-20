"""Bounded, private two-way chat history from recorded human and settled Agent turns."""
from dataclasses import dataclass, field
import hashlib
import json

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from agentic_company.conversation_context import build_conversation_context, reauthorize_context_owner
from agentic_company.db import (ASSISTANT_PROJECT_CLARIFICATION, ConversationMessageRow, ConversationRow, ConversationTurnRow,
                         ModelBudgetReservationRow, ModelRunRow, NativeDecisionRow)
from agentic_company.model_runs import ModelRunError
from agentic_company.native_decisions import (
    NativeDecisionError, parse_persisted_decision, resolve_output_references,
)
from agentic_company.oidc import SecuritySettings
from agentic_company.project_scope import visible_project_scope
from agentic_company.run_references import checked_preview
from agentic_company.tool_invocation import completed_read_context_is_current

MAX_TRANSCRIPT_BYTES = 120_000


class ChatTranscriptError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ChatItem:
    role: str
    content: str = field(repr=False)


@dataclass(frozen=True)
class ChatTranscript:
    workspace_id: str
    conversation_id: str
    through_message_id: str
    user_count: int
    assistant_count: int
    omitted_assistant_count: int
    utf8_bytes: int
    sha256: str
    items: tuple[ChatItem, ...] = field(repr=False)
    compaction_sha256: str | None = None

    def snapshot(self) -> dict:
        return {"workspace_id": self.workspace_id, "conversation_id": self.conversation_id,
                "through_message_id": self.through_message_id, "user_count": self.user_count,
                "assistant_count": self.assistant_count, "utf8_bytes": self.utf8_bytes,
                "sha256": self.sha256,
                **({"compaction_sha256": self.compaction_sha256} if self.compaction_sha256 else {})}


def _transcript_digest(workspace_id: str, conversation_id: str, through_message_id: str,
                       items: list[ChatItem]) -> str:
    canonical = json.dumps({"workspace_id": workspace_id, "conversation_id": conversation_id,
                            "through_message_id": through_message_id,
                            "items": [[item.role, item.content] for item in items]},
                           ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _build_raw_transcript(session: Session, workspace_id: str, conversation_id: str,
                          owner_principal_id: str, through_message_id: str, *, allow_completed_turn=False,
                          expanded=False) -> ChatTranscript:
    from agentic_company.conversation_compaction import scoped_reply_validation
    with scoped_reply_validation():
        return _build_raw_transcript_inner(session, workspace_id, conversation_id,
            owner_principal_id, through_message_id, allow_completed_turn=allow_completed_turn, expanded=expanded)


def _build_raw_transcript_inner(session: Session, workspace_id: str, conversation_id: str,
                          owner_principal_id: str, through_message_id: str, *, allow_completed_turn=False,
                          expanded=False) -> ChatTranscript:
    """Include only responses with a completed run and settled budget reservation.

    An earlier unknown or queued turn blocks the next response; skipping one
    would make the model's view of the conversation differ from the user's.
    The caller must recheck current Workspace authority before calling this.
    """
    context = build_conversation_context(session, workspace_id, conversation_id,
                                         owner_principal_id, through_message_id, expanded=expanded)
    conversation = session.get(ConversationRow, conversation_id)
    project = visible_project_scope(session, workspace_id, conversation_id)
    project_id = project.project_id if project else None
    rows = session.execute(
        select(ConversationMessageRow, ConversationTurnRow, ModelRunRow,
               ModelBudgetReservationRow, NativeDecisionRow)
        .select_from(ConversationTurnRow)
        .join(ConversationMessageRow, and_(
            ConversationTurnRow.workspace_id == ConversationMessageRow.workspace_id,
            ConversationTurnRow.conversation_id == ConversationMessageRow.conversation_id,
            ConversationTurnRow.message_id == ConversationMessageRow.id,
        ))
        .outerjoin(ModelRunRow, and_(
            ConversationTurnRow.run_id == ModelRunRow.id,
            ConversationTurnRow.workspace_id == ModelRunRow.workspace_id,
        ))
        .outerjoin(ModelBudgetReservationRow, and_(
            ModelBudgetReservationRow.run_id == ModelRunRow.id,
            ModelBudgetReservationRow.workspace_id == ModelRunRow.workspace_id,
        ))
        .outerjoin(NativeDecisionRow, and_(
            NativeDecisionRow.workspace_id == ConversationTurnRow.workspace_id,
            NativeDecisionRow.turn_id == ConversationTurnRow.id,
            NativeDecisionRow.run_id == ConversationTurnRow.run_id,
        ))
        .where(
            ConversationTurnRow.workspace_id == workspace_id,
            ConversationTurnRow.conversation_id == conversation_id,
            ConversationMessageRow.workspace_id == workspace_id,
            ConversationMessageRow.conversation_id == conversation_id,
            ConversationMessageRow.sequence <= context.through_sequence,
        )
    ).all()
    turns = {
        message.sequence: (turn, run, reservation, decision)
        for message, turn, run, reservation, decision in rows
    }
    items: list[ChatItem] = []
    assistant_count = 0
    omitted_assistant_count = 0
    history_changed = False
    for message in context.messages:
        items.append(ChatItem("user", message.content))
        record = turns.get(message.sequence)
        if not record:
            continue
        turn, run, reservation, decision_row = record
        state, response = turn.state, turn.response_text
        run_state = run.state if run else None
        reservation_state = reservation.state if reservation else None
        if message.sequence == context.through_sequence:
            if state == "completed" and not allow_completed_turn:
                raise ChatTranscriptError("TURN_ALREADY_COMPLETED")
            continue
        if state in {"queued", "unknown"}:
            raise ChatTranscriptError("PRIOR_TURN_UNRESOLVED")
        if state == "blocked":
            continue
        if state == "completed" and not turn.run_id and turn.blocked_reason == ASSISTANT_PROJECT_CLARIFICATION:
            continue
        if (state == "completed" and run_state == "completed" and reservation_state == "settled"
                and response is None and turn.blocked_reason in {
                    "REFERENCE_INVALID", "TOOL_SOURCE_INVALID", "PROJECT_SCOPE_INVALID",
                    "NATIVE_DECISION_INVALID", "NATIVE_DECISION_REPEAT_LIMIT",
                }):
            history_changed = True
            omitted_assistant_count += 1
            continue
        if (state != "completed" or not run or run_state != "completed" or
                reservation_state != "settled" or
                type(response) is not str or not 1 <= len(response) <= 12000 or "\x00" in response):
            raise ChatTranscriptError("PRIOR_RESPONSE_UNVERIFIED")
        try:
            response.encode("utf-8")
        except UnicodeError:
            raise ChatTranscriptError("PRIOR_RESPONSE_UNVERIFIED") from None
        if decision_row is not None:
            try:
                decision = parse_persisted_decision(decision_row, run, turn, session=session)
                if decision.kind == "final":
                    resolve_output_references(
                        session, workspace_id, owner_principal_id, conversation_id, decision.output_refs,
                    )
            except (NativeDecisionError, UnicodeError):
                history_changed = True
                omitted_assistant_count += 1
                continue
        if history_changed and run.context_sha256 != _transcript_digest(
                workspace_id, conversation_id, turn.message_id, items):
            omitted_assistant_count += 1
            continue
        try:
            checked_preview(session, workspace_id, owner_principal_id,
                            run.reference_claims_json, run.reference_preview_sha256,
                            agent_id=conversation.agent_id, project_id=project_id)
        except ModelRunError:
            history_changed = True
            omitted_assistant_count += 1
            continue
        if run.tool_grant_id and not completed_read_context_is_current(
                session, workspace_id, turn.run_id, run.tool_grant_id, run.usage_steps_json,
                project_id=project_id):
            history_changed = True
            omitted_assistant_count += 1
            continue
        from agentic_company.conversation_compaction import derived_reply_is_current
        if not derived_reply_is_current(session, turn, run, owner_principal_id):
            history_changed = True
            omitted_assistant_count += 1
            continue
        if expanded:
            # Compaction requires provenance for all included prior replies,
            # including sources outside the excerpts that will be discarded.
            from agentic_company.model_budgets import reservation_matches
            from agentic_company.project_scope import validate_project_run, ProjectScopeError
            from fastapi import HTTPException
            try:
                if (not reservation_matches(run, reservation) or run.agent_id != conversation.agent_id
                        or run.request_key != turn.request_key):
                    raise ValueError("Run identity changed")
                validate_project_run(session, workspace_id, run.id, conversation_id, owner_principal_id)
                if run.attachment_manifest_sha256:
                    from agentic_company.context_manifest import _image_items
                    if not _image_items(session, run, conversation, turn):
                        raise ValueError("Attachment provenance missing")
            except (ProjectScopeError, ModelRunError, HTTPException, ValueError, UnicodeError):
                history_changed = True
                omitted_assistant_count += 1
                continue
        if turn.grounding_state == "conflicting_sources":
            response = "The previous model reply reported conflicting references:\n" + response
        items.append(ChatItem("assistant", response))
        assistant_count += 1
    try:
        size = sum(len(item.content.encode("utf-8")) for item in items)
    except UnicodeError:
        raise ChatTranscriptError("TRANSCRIPT_INVALID") from None
    if size > (2_000_000 if expanded else MAX_TRANSCRIPT_BYTES):
        raise ChatTranscriptError("TRANSCRIPT_BYTE_LIMIT")
    return ChatTranscript(workspace_id=workspace_id, conversation_id=conversation_id,
                          through_message_id=through_message_id, user_count=context.message_count,
                          assistant_count=assistant_count, omitted_assistant_count=omitted_assistant_count,
                          utf8_bytes=size,
                          sha256=_transcript_digest(workspace_id, conversation_id, through_message_id, items),
                          items=tuple(items))


def build_chat_transcript(session: Session, workspace_id: str, conversation_id: str,
                          owner_principal_id: str, through_message_id: str, *, allow_completed_turn=False) -> ChatTranscript:
    from agentic_company.conversation_compaction_models import ConversationCompactionRow
    row = session.get(ConversationCompactionRow, through_message_id, populate_existing=True)
    if row is not None:
        from agentic_company.conversation_compaction import compacted_transcript
        return compacted_transcript(session, workspace_id, conversation_id, owner_principal_id,
                                    through_message_id, row, allow_completed_turn=allow_completed_turn)
    return _build_raw_transcript(session, workspace_id, conversation_id, owner_principal_id,
                                 through_message_id, allow_completed_turn=allow_completed_turn)


def reauthorize_and_build_chat_transcript(session: Session, settings: SecuritySettings,
                                           actor_principal_id: str, workspace_id: str,
                                           conversation_id: str, through_message_id: str) -> ChatTranscript:
    """Lock current membership before reading private two-way context."""
    reauthorize_context_owner(session, settings, actor_principal_id, workspace_id)
    return build_chat_transcript(session, workspace_id, conversation_id,
                                 actor_principal_id, through_message_id)
