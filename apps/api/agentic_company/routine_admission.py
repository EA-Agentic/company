"""Explicit owner-confirmed admission of one reviewed routine occurrence.

The existing private chat preparation and dispatch owner is authoritative.
No automatic schedule worker, external source read, tool, or effect is
authorized by this initial admission profile. An unknown/paused Run holds
the overlap slot. A recorded admission is never replayed into a new Run.
"""
from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal
from uuid import UUID, NAMESPACE_URL, uuid5

from fastapi import HTTPException, Request
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.assistant_intake import prepared_message
from agentic_company.chat_admission import admission_for_agent
from agentic_company.chat_transcript import ChatTranscriptError
from agentic_company.conversation_context import ConversationContextError
from agentic_company.conversation_runs import ConversationRunLinkError
from agentic_company.chat_run_preparation import prepare_linked_chat_run
from agentic_company.config_repository import digest, write_actor
from agentic_company.db import (
    ConversationRow, ConversationTurnRow, ModelBudgetRow, ModelRunRow,
    ModelBudgetReservationRow, WorkspaceRow,
)
from agentic_company.model_budget_units import budget_unit
from agentic_company.model_budgets import ModelBudgetError
from agentic_company.model_runs import ModelRunError
from agentic_company.model_runtime_config import ModelResolutionError
from agentic_company.routine_admission_models import RoutineRunAdmissionRow
from agentic_company.routine_models import RoutineOccurrenceRow
from agentic_company.routines import _routine, _version, _owner_live, _snapshot, lock_routine_state
from agentic_company.runtime_prompt_skills import prompt_skills_for_agent

BASE = "/api/workspaces/{wid}/routines/{rid}/occurrences/{oid}/admit"


def _explicit_consent(value):
    # Literal[True] alone also accepts the JSON number 1.
    if value is not True:
        raise ValueError("Confirm the exact routine action explicitly")
    return value


RoutineConsent = Annotated[Literal[True], BeforeValidator(_explicit_consent)]


class Admit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_generation: int = Field(strict=True, ge=1)
    expected_version_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_payload_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirm_reservation_amount: int = Field(strict=True, ge=1, le=1_000_000_000_000)
    budget_unit: Literal["USD", "codex_credit"]
    confirm_provider_send: RoutineConsent


def _security(settings):
    # The worker does not need the browser secret or a human bearer to
    # revalidate the existing owner/reviewer authority records.
    from types import SimpleNamespace
    return SimpleNamespace(enabled=settings.mode == "oidc", settings=settings)


def _occurrence(session, wid, rid, oid):
    row = session.get(RoutineOccurrenceRow, oid, populate_existing=True)
    if row is None or row.workspace_id != wid or row.routine_id != rid:
        raise HTTPException(404, "Routine occurrence unavailable")
    return row


def _current(session, security, occurrence, *, lock=True):
    from agentic_company.routine_event_ingress import _authorize_review
    wid = occurrence.workspace_id
    if lock:
        lock_routine_state(session, wid, occurrence.routine_id)
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    row = _routine(session, wid, occurrence.routine_id)
    version, value, definition = _version(session, row, row.latest_version)
    if (not workspace or workspace.archived_at is not None
            or row.state != "reviewed" or row.generation != occurrence.routine_generation
            or row.latest_version != occurrence.routine_version
            or version.content_sha256 != occurrence.version_sha256
            or definition.execution_profile not in {"owner_admitted_native_v1", "automatic_schedule_native_v1"}
            or not _owner_live(session, security, row)):
        raise HTTPException(409, "Current reviewed native admission profile required")
    _authorize_review(session, security, row, version)
    return row, definition, value["pins"]


def _amount(run):
    return run.budget_microcredits if run.budget_microcredits is not None else run.budget_microusd


def _run_matches(run, definition, pins):
    return (run.agent_id == definition.agent_id
            and run.config_snapshot_json == json.dumps(pins["model"], sort_keys=True, separators=(",", ":"))
            and run.price_revision_id == pins["price_revision_id"]
            and run.capacity_revision_id == pins["capacity_revision_id"]
            and run.input_token_bound == definition.input_tokens
            and run.output_token_bound == definition.output_tokens
            and _amount(run) == pins["estimated_upper_bound"]
            and budget_unit(run.budget_microcredits) == definition.budget_unit
            and hashlib.sha256((run.prompt_skill_pins_json or "").encode("utf-8")).hexdigest() == pins["prompt_skill_pins_sha256"]
            and run.model_call_limit == 1
            and not any((run.tool_grant_id, run.native_policy_json, run.reference_claims_json,
                         run.attachment_manifest_sha256, run.resume_from_run_id)))


def _prompt(occurrence, definition):
    # No event payload, peer content or external source is passed to the model.
    return ("Perform the independently reviewed bounded routine. Return a text response only. "
            "Do not claim to have accessed external sources, performed tools or completed external effects.\n"
            + canonical_json({"routine_id": occurrence.routine_id, "occurrence_id": occurrence.id,
                "version_sha256": occurrence.version_sha256, "objective": definition.objective,
                "output_contract": definition.output_contract}).decode("utf-8"))


def admission_view(session, occurrence, actor=None):
    row = session.get(RoutineRunAdmissionRow, occurrence.id, populate_existing=True)
    if row is None:
        return None
    run = session.get(ModelRunRow, row.run_id, populate_existing=True)
    turn = session.get(ConversationTurnRow, row.turn_id, populate_existing=True)
    if (row.workspace_id != occurrence.workspace_id or row.routine_id != occurrence.routine_id
            or not run or not turn or run.workspace_id != row.workspace_id
            or turn.workspace_id != row.workspace_id or turn.run_id != run.id):
        return {"state": "unavailable", "blocker": "ROUTINE_ADMISSION_IDENTITY_UNAVAILABLE"}
    reservation = session.scalar(select(ModelBudgetReservationRow).where(
        ModelBudgetReservationRow.workspace_id == row.workspace_id,
        ModelBudgetReservationRow.run_id == run.id))
    result = {"state": run.state, "turn_state": turn.state, "reservation_amount": row.reserved_amount,
              "budget_unit": row.currency, "blocker": turn.blocked_reason or None,
              "native_run_recorded": True, "delivery_verified": False,
              "settlement_state": reservation.state if reservation else "unavailable"}
    if row.owner == actor:
        result.update(run_id=run.id, turn_id=turn.id, conversation_id=turn.conversation_id)
        if (run.state == "completed" and turn.state == "completed"
                and reservation is not None and reservation.state == "settled"
                and isinstance(turn.response_text, str) and turn.response_text):
            result["recorded_response_sha256"] = hashlib.sha256(turn.response_text.encode("utf-8")).hexdigest()
    return result


def routine_turn_bound(session, wid, turn_id):
    return session.scalar(select(RoutineRunAdmissionRow.occurrence_id).where(
        RoutineRunAdmissionRow.workspace_id == wid, RoutineRunAdmissionRow.turn_id == turn_id)) is not None


def require_routine_run_current(session, settings, run, turn, conversation, *, lock=True):
    """Live native dispatch fence, including the pre-send transaction.

    Role changes, pause, archive and changed version stop a not-yet-sent
    native Run. The existing send-fence/settlement owner handles uncertain
    in-flight calls; no new automatic recovery or replay is introduced.
    """
    from agentic_company.db import ConversationMessageRow
    binding = session.scalar(select(RoutineRunAdmissionRow).where(
        RoutineRunAdmissionRow.workspace_id == run.workspace_id,
        RoutineRunAdmissionRow.run_id == run.id))
    if binding is None:
        if routine_turn_bound(session, run.workspace_id, turn.id):
            raise ModelRunError("ROUTINE_ADMISSION_CHANGED")
        return
    try:
        occurrence = _occurrence(session, run.workspace_id, binding.routine_id, binding.occurrence_id)
        row, definition, pins = _current(session, _security(settings), occurrence, lock=lock)
        skills = prompt_skills_for_agent(session, run.workspace_id, run.agent_id, "conversation")
        live_skill_sha = hashlib.sha256((skills.pin if skills.revisions else "").encode("utf-8")).hexdigest()
        message = session.get(ConversationMessageRow, turn.message_id, populate_existing=True)
        if (binding.turn_id != turn.id or turn.run_id != run.id
                or binding.owner != row.owner or conversation.owner_principal_id != row.owner
                or conversation.agent_id != definition.agent_id or conversation.assistant_mode
                or conversation.test_agent_version is not None or not message
                or message.workspace_id != run.workspace_id or message.conversation_id != conversation.id
                or message.sequence != 1 or message.attachments_json
                or message.content != _prompt(occurrence, definition)
                or binding.reserved_amount != _amount(run) or binding.currency != definition.budget_unit
                or live_skill_sha != pins["prompt_skill_pins_sha256"]
                or not _run_matches(run, definition, pins)):
            raise ValueError()
    except (HTTPException, ValueError, KeyError, TypeError, UnicodeError):
        raise ModelRunError("ROUTINE_ADMISSION_CHANGED") from None


def _check_overlap(session, wid, rid):
    blocked = session.scalar(select(RoutineRunAdmissionRow.occurrence_id)
        .join(ModelRunRow, (RoutineRunAdmissionRow.workspace_id == ModelRunRow.workspace_id)
              & (RoutineRunAdmissionRow.run_id == ModelRunRow.id))
        .outerjoin(ModelBudgetReservationRow,
            (ModelBudgetReservationRow.workspace_id == ModelRunRow.workspace_id)
            & (ModelBudgetReservationRow.run_id == ModelRunRow.id))
        .where(RoutineRunAdmissionRow.workspace_id == wid, RoutineRunAdmissionRow.routine_id == rid,
               or_(ModelRunRow.state.not_in(("completed", "cancelled")),
                   ModelBudgetReservationRow.run_id.is_(None),
                   ModelBudgetReservationRow.state != "settled"))
        .limit(1))
    if blocked is not None:
        raise HTTPException(409, "A prior routine Run still occupies the overlap slot")


def admit_locked_occurrence(session, security, actor, wid, rid, oid, payload: Admit, *, automatic=False):
    """The trusted API control plane holds budget and Workspace write fences."""
    occurrence = _occurrence(session, wid, rid, oid)
    routine = _routine(session, wid, rid)
    if routine.owner != actor:
        raise HTTPException(403, "Current routine owner required")
    # The scheduler acts only on its explicit immutable reviewed profile.
    # This is not a request-created principal or a general service grant.
    row, definition, pins = _current(session, security, occurrence)
    if automatic:
        if (definition.execution_profile != "automatic_schedule_native_v1"
                or definition.confirm_automatic_provider_send is not True
                or occurrence.trigger_kind != "schedule"):
            raise HTTPException(403, "Reviewed automatic schedule consent required")
    elif definition.execution_profile != "owner_admitted_native_v1":
        raise HTTPException(409, "This profile does not permit manual admission")
    sha = digest({"format": "routine-native-admission/v1", "workspace_id": wid,
                  "routine_id": rid, "occurrence_id": oid, "owner": actor,
                  "request": payload.model_dump(mode="json")})
    prior = session.get(RoutineRunAdmissionRow, oid)
    if prior:
        if prior.owner != actor or prior.request_sha256 != sha:
            raise HTTPException(409, "Routine admission request identity changed")
        return admission_view(session, occurrence, actor)
    if (payload.expected_generation != occurrence.routine_generation
            or payload.expected_version_sha256 != occurrence.version_sha256
            or payload.expected_payload_sha256 != occurrence.payload_sha256
            or payload.budget_unit != definition.budget_unit
            or _snapshot(session, wid, definition) != pins):
        raise HTTPException(409, "Review the exact current occurrence and model quote")
    _check_overlap(session, wid, rid)
    quote = admission_for_agent(session, wid, definition.agent_id,
        output_tokens=definition.output_tokens, model_preset=definition.model_preset)
    if (quote.input_token_bound != definition.input_tokens or quote.output_token_bound != definition.output_tokens
            or quote.reservation_amount != pins["estimated_upper_bound"]
            or quote.reservation_amount != payload.confirm_reservation_amount
            or quote.reservation_amount > definition.per_occurrence_limit
            or quote.currency != definition.budget_unit):
        raise HTTPException(409, "Exact full-capacity native reservation changed")
    reserved = session.scalar(select(func.sum(RoutineRunAdmissionRow.reserved_amount))
        .join(RoutineOccurrenceRow, RoutineOccurrenceRow.id == RoutineRunAdmissionRow.occurrence_id)
        .where(RoutineRunAdmissionRow.workspace_id == wid, RoutineRunAdmissionRow.routine_id == rid,
               RoutineOccurrenceRow.routine_version == occurrence.routine_version)) or 0
    if reserved + quote.reservation_amount > definition.aggregate_limit:
        raise HTTPException(409, "Routine aggregate allowance exhausted")
    key = str(uuid5(NAMESPACE_URL, "agentic-company:routine-admission:" + oid))
    conversation = ConversationRow(workspace_id=wid, owner_principal_id=actor,
        request_key=key, title=("Routine: " + definition.title)[:120], agent_id=definition.agent_id)
    session.add(conversation)
    session.flush()
    _, turn = prepared_message(session, conversation, actor, key, _prompt(occurrence, definition))
    session.flush()
    run, _ = prepare_linked_chat_run(session, security.settings, actor, wid, conversation.id,
        turn.id, quote.input_token_bound, quote.output_token_bound, quote.capacity_revision_id,
        selection_preset=definition.model_preset)
    if not _run_matches(run, definition, pins):
        raise HTTPException(409, "Prepared native Run differs from reviewed allowance")
    session.add(RoutineRunAdmissionRow(occurrence_id=oid, workspace_id=wid,
        routine_id=rid, owner=actor, run_id=run.id, turn_id=turn.id,
        request_sha256=sha, reserved_amount=quote.reservation_amount, currency=quote.currency))
    session.flush()
    return admission_view(session, occurrence, actor)


def register_routine_admission_routes(app, factory):
    @app.post(BASE, status_code=202)
    def admit(wid: UUID, rid: UUID, oid: UUID, payload: Admit, request: Request):
        wid, rid, oid = str(wid), str(rid), str(oid)
        security = request.app.state.security
        try:
            with factory.begin() as session:
                # Match the existing budget-first chat admission lock order.
                budget = session.scalar(select(ModelBudgetRow).where(
                    ModelBudgetRow.workspace_id == wid).with_for_update())
                if budget is None:
                    raise HTTPException(409, "Workspace model budget unavailable")
                actor = write_actor(session, request, wid, "edit")
                return admit_locked_occurrence(session, security, actor, wid, rid, oid, payload)
        except IntegrityError:
            raise HTTPException(409, "Concurrent routine admission; refresh") from None
        except (ModelRunError, ModelBudgetError, ModelResolutionError, ChatTranscriptError,
                ConversationContextError, ConversationRunLinkError) as error:
            raise HTTPException(409, getattr(error, "code", "Native routine admission unavailable")) from None
