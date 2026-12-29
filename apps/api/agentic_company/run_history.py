"""Read-only, owner-scoped inspection of the exact native continuation lineage.

Do not reconstruct a missing provider response or grant replay authority. Each
attempt retains its own recorded costs, call fences and state events.
"""
from __future__ import annotations

import hashlib
import re

from fastapi import HTTPException
from sqlalchemy import func, select

from agentic_company.chat_tool_grant import require_active_chat_grant
from agentic_company.conversation_turns import view as turn_view
from agentic_company.model_runs import ModelRunError
from agentic_company.native_work_policy import checked_native_work_policy
from agentic_company.run_capabilities import validate_pinned_capabilities
from agentic_company.config_run_pins import inspect_admission_pin
from agentic_company.context_manifest import admitted_context_manifest

from agentic_company.db import ConversationTurnRow, ModelBudgetReservationRow, ModelRunRow
from agentic_company.model_budgets import reservation_amounts
from agentic_company.model_run_calls import call_evidence, call_rows
from agentic_company.model_unknown_close import ModelUnknownCloseRow, closure_source
from agentic_company.native_run_projection import model_state_events
from agentic_company.project_scope import ProjectScopeError, require_project_member, visible_project_scope
from agentic_company.project_scope_models import ProjectRunRow
from agentic_company.run_events import ModelRunStateEventRow

MAX_ATTEMPTS = 16
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def authorized_lineage(session, conversation, turn, current, actor):
    """Follow only durable parent links from this owner's current Turn.

    An unrelated Run ID is never accepted as an inspection selector. Historical
    Project pins must match current authorized scope; no old membership grants
    present access. Reject inconsistent, cyclic or unbounded lineage.
    """
    if (conversation is None or conversation.owner_principal_id != actor or
            turn.workspace_id != conversation.workspace_id or
            turn.conversation_id != conversation.id or turn.run_id != current.id or
            turn.request_key != current.request_key):
        raise HTTPException(404, "Run history unavailable")
    wid = conversation.workspace_id
    try:
        project = visible_project_scope(session, wid, conversation.id)
        member = require_project_member(session, wid, project.project_id, actor) if project else None
    except ProjectScopeError:
        raise HTTPException(404, "Run history unavailable") from None
    chain = []
    seen = set()
    run = current
    while run is not None:
        if (len(chain) >= MAX_ATTEMPTS or run.id in seen or run.workspace_id != wid or
                run.agent_id != conversation.agent_id or
                (chain and (run.state != "paused" or run.stop_reason != "RUN_PAUSED"))):
            raise HTTPException(409, "Run lineage is inconsistent")
        binding = session.get(ProjectRunRow, run.id, populate_existing=True)
        if ((project is None) != (binding is None) or
                (binding is not None and
                 (binding.workspace_id != wid or binding.conversation_id != conversation.id or
                  binding.advisory_project_id is not None or binding.executor_version != member.version))):
            raise HTTPException(404, "Run history unavailable")
        # A parent cannot belong to another live Turn or another continuation.
        other_turn = session.scalar(select(ConversationTurnRow.id).where(
            ConversationTurnRow.workspace_id == wid, ConversationTurnRow.run_id == run.id,
            ConversationTurnRow.id != turn.id).limit(1))
        if other_turn:
            raise HTTPException(409, "Run lineage is inconsistent")
        if chain:
            child = chain[-1]
            siblings = list(session.scalars(select(ModelRunRow.id).where(
                ModelRunRow.workspace_id == wid, ModelRunRow.resume_from_run_id == run.id
            ).limit(2)))
            if (siblings != [child.id] or child.context_sha256 != run.context_sha256 or
                    child.config_snapshot_json != run.config_snapshot_json or
                    child.price_revision_id != run.price_revision_id or
                    child.capacity_revision_id != run.capacity_revision_id):
                raise HTTPException(409, "Run lineage is inconsistent")
        seen.add(run.id)
        chain.append(run)
        if run.resume_from_run_id is None:
            # link_queued_run moves the Turn request key to the latest attempt.
            # The root is proven by the exact durable parent chain, not that moving key.
            if run.resume_checkpoint_sha256 is not None:
                raise HTTPException(409, "Run lineage is inconsistent")
            break
        if not SHA256.fullmatch(run.resume_checkpoint_sha256 or ""):
            raise HTTPException(409, "Run lineage is inconsistent")
        run = session.get(ModelRunRow, run.resume_from_run_id, populate_existing=True)
        if run is None:
            raise HTTPException(409, "Run lineage is incomplete")
    return chain, {"conversation_id": conversation.id, "turn_id": turn.id,
                   **({"project_id": project.project_id} if project else {})}


def _recording(session, run, turn, actor, calls):
    """Only hashes of currently authorized inputs and the exact attached output.

    A historical parent no longer owns the Turn. Never attach a successor's
    context or response to it, even if they have matching configuration.
    """
    blockers = ["new_authorization_required"]
    current = turn.run_id == run.id
    context = admitted_context_manifest(session, run.workspace_id, turn, run, actor) if current else {}
    try:
        policy = checked_native_work_policy(run, require_current=True)
        if policy:
            validate_pinned_capabilities(session, run, policy.manifest, lock=False)
        elif run.tool_grant_id:
            require_active_chat_grant(session, run.workspace_id, run.agent_id, run.tool_grant_id)
    except (ModelRunError, ProjectScopeError):
        context = {}
        blockers.append("authority_unavailable")
    if context.get("state") != "current":
        blockers.append("inputs_unavailable")
    if run.state == "unknown" or any(call.state in ("started", "unknown") for call in calls):
        blockers.append("provider_outcome_uncertain")
    try:
        pin = inspect_admission_pin(session, run)
    except HTTPException as error:
        if error.status_code != 409:
            raise
        pin = None
    if not pin:
        blockers.append("release_pin_unavailable")
    completed = (current and run.state == "completed" and turn.state == "completed" and
                 "authority_unavailable" not in blockers and
                 turn_view(turn, session=session, actor=actor)["response_available"])
    return {
        "input_sha256": run.context_sha256 if context.get("state") == "current" else None,
        "output_sha256": hashlib.sha256(turn.response_text.encode()).hexdigest()
        if completed and turn.response_text is not None else None,
        "release_pin_sha256": pin["sha256"] if pin else None,
        "reproduction_blockers": blockers, "fork_available": False,
    }


def attempt_view(session, run, turn, actor):
    reservation = session.scalar(select(ModelBudgetReservationRow).where(
        ModelBudgetReservationRow.workspace_id == run.workspace_id,
        ModelBudgetReservationRow.run_id == run.id))
    close = session.get(ModelUnknownCloseRow, run.id)
    if close and (close.workspace_id != run.workspace_id or close.run_id != run.id):
        close = None
    calls = call_rows(session, run)
    return {
        "id": run.id, "version": run.version, "state": run.state,
        "created_at": run.created_at, "resume_from_run_id": run.resume_from_run_id,
        "resume_checkpoint_sha256": run.resume_checkpoint_sha256,
        "configuration_sha256": hashlib.sha256(run.config_snapshot_json.encode("utf-8")).hexdigest(),
        "price_revision_id": run.price_revision_id, "capacity_revision_id": run.capacity_revision_id,
        "input_tokens_used": run.input_tokens_used, "output_tokens_used": run.output_tokens_used,
        "model_calls": call_evidence(run, calls),
        "recording": _recording(session, run, turn, actor, calls),
        "reservation": None if reservation is None else {
            "state": reservation.state, **reservation_amounts(reservation),
            "source": closure_source(close) if close else "administrator_declared_price",
        },
        "historical_only": True, "replay_available": False, "reproduction_available": False,
    }


def check_cursor(session, run, after):
    if after and (after > 2**31 - 1 or session.scalar(select(ModelRunStateEventRow.id).where(
            ModelRunStateEventRow.workspace_id == run.workspace_id,
            ModelRunStateEventRow.run_id == run.id,
            ModelRunStateEventRow.id == after)) is None):
        raise HTTPException(409, "Run event cursor changed; reload history")


def attempt_events(session, run, scope, after, limit):
    check_cursor(session, run, after)
    rows = list(session.scalars(select(ModelRunStateEventRow).where(
        ModelRunStateEventRow.workspace_id == run.workspace_id,
        ModelRunStateEventRow.run_id == run.id,
        ModelRunStateEventRow.id > after).order_by(ModelRunStateEventRow.id).limit(limit + 1)))
    events = ModelRunStateEventRow
    count, highest = session.execute(select(func.count(events.id), func.max(events.run_version)).where(
        events.workspace_id == run.workspace_id, events.run_id == run.id)).one()
    first = session.scalar(select(events).where(events.workspace_id == run.workspace_id,
        events.run_id == run.id).order_by(events.id).limit(1))
    last = session.scalar(select(events).where(events.workspace_id == run.workspace_id,
        events.run_id == run.id).order_by(events.id.desc()).limit(1))
    # Versions are positive and unique within a Run. A gap must never be
    # presented as a complete replay, even when the first event survived.
    complete = bool(first and first.run_version == 1 and first.state == "queued"
                    and last and last.state == run.state and last.run_version == run.version
                    and count == highest == run.version)
    return {"run_id": run.id, "items": model_state_events(run.workspace_id, run.id, scope, rows[:limit]),
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
            "history_complete": complete, "historical_only": True}
