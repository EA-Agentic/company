"""Bounded send fences and provider-reported usage shared by chat and advice."""
from datetime import datetime, timezone
import hashlib
import json
import re
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from agentic_company.db import ModelBudgetReservationRow, ModelRunCallRow, ModelRunRow
from agentic_company.model_budgets import reservation_matches
from agentic_company.tool_models import ToolInvocationRow
from agentic_company.model_prices import MAX_TOKENS


CALL_PROTOCOL = 1
MAX_MODEL_CALLS = 4


class ModelCallError(ValueError):
    """The send or receipt does not match the committed Run."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def call_rows(session, run):
    return list(session.scalars(select(ModelRunCallRow).where(
        ModelRunCallRow.workspace_id == run.workspace_id, ModelRunCallRow.run_id == run.id
    ).order_by(ModelRunCallRow.sequence)))


def run_call_limit(run):
    return run.model_call_limit if run.model_call_limit is not None else (2 if run.tool_grant_id else 1)


def start_model_call(session, workspace_id, run_id, sequence, *, context_payload=None, context_kind=None):
    """Commit this fence before the corresponding outbound request."""
    run = session.scalar(select(ModelRunRow).where(
        ModelRunRow.workspace_id == workspace_id, ModelRunRow.id == run_id
    ).with_for_update().execution_options(populate_existing=True))
    if run is None or run.state != "dispatching" or run.dispatch_protocol != CALL_PROTOCOL:
        raise ModelCallError("RUN_NOT_SENDABLE")
    if run.stop_requested:
        raise ModelCallError(run.stop_reason or "RUN_CANCELLED")
    reservation = session.scalar(select(ModelBudgetReservationRow).where(
        ModelBudgetReservationRow.workspace_id == workspace_id,
        ModelBudgetReservationRow.run_id == run_id).execution_options(populate_existing=True))
    if not reservation_matches(run, reservation) or reservation.state != "reserved":
        raise ModelCallError("RESERVATION_UNAVAILABLE")
    # The durable bundle is checked again at the existing send fence. Legacy
    # Runs have no native policy and retain their original semantics.
    from agentic_company.native_work_policy import checked_native_work_policy
    from agentic_company.model_runs import ModelRunError
    try:
        checked_native_work_policy(run, require_current=True)
    except ModelRunError as error:
        raise ModelCallError(error.code) from None
    prior = call_rows(session, run)
    if (not 1 <= sequence <= run_call_limit(run) <= MAX_MODEL_CALLS or sequence != len(prior) + 1 or
            (prior and (not run.tool_grant_id or any(call.state != "recorded" for call in prior)))):
        raise ModelCallError("CALL_NOT_SENDABLE")
    context_json = context_sha256 = None
    if context_payload is not None:
        from agentic_company.call_context import capture_call_context
        try:
            context_json, context_sha256 = capture_call_context(
                session, run, sequence, context_payload, context_kind)
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            raise ModelCallError("CALL_CONTEXT_INVALID") from error
    elif context_kind is not None:
        raise ModelCallError("CALL_CONTEXT_INVALID")
    session.add(ModelRunCallRow(run_id=run.id, sequence=sequence, workspace_id=workspace_id,
        state="started", context_manifest_json=context_json, context_manifest_sha256=context_sha256))


def finish_model_call(session, run, sequence, usage=None):
    """Complete a fence under the parent Run lock. None means proven unsent."""
    row = session.get(ModelRunCallRow, (run.id, sequence))
    if (run.state != "dispatching" or run.dispatch_protocol != CALL_PROTOCOL or row is None or
            row.workspace_id != run.workspace_id or row.state != "started"):
        raise ModelCallError("CALL_RECEIPT_CONFLICT")
    if usage is not None:
        if (not isinstance(usage, (tuple, list)) or len(usage) != 2 or
                any(type(value) is not int or not 0 <= value <= MAX_TOKENS for value in usage)):
            raise ModelCallError("CALL_USAGE_INVALID")
        row.input_tokens, row.output_tokens = usage
    row.state = "not_sent" if usage is None else "recorded"
    row.finished_at = datetime.now(timezone.utc)


def tool_proposal_digest(tool_key: str, arguments: dict) -> str:
    """Canonical identity of the validated provider proposal, without storing arguments."""
    if not isinstance(tool_key, str) or not isinstance(arguments, dict):
        raise ModelCallError("TOOL_PROPOSAL_INVALID")
    try:
        raw = json.dumps({"tool_key": tool_key, "arguments": arguments},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, UnicodeError):
        raise ModelCallError("TOOL_PROPOSAL_INVALID") from None
    return hashlib.sha256(raw).hexdigest()


def record_model_tool_proposal(session: Session, workspace_id: str, run_id: str, sequence: int,
                               call_id: str, tool_key: str, proposal_sha256: str) -> None:
    """Persist only the identity and digest of a provider tool proposal, never its raw arguments."""
    if (not isinstance(call_id, str) or not 1 <= len(call_id) <= 80 or
            not isinstance(tool_key, str) or not 1 <= len(tool_key) <= 80 or
            not isinstance(proposal_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", proposal_sha256)):
        raise ModelCallError("TOOL_PROPOSAL_INVALID")
    run = session.scalar(select(ModelRunRow).where(
        ModelRunRow.id == run_id, ModelRunRow.workspace_id == workspace_id
    ).with_for_update())
    call = session.scalar(select(ModelRunCallRow).where(
        ModelRunCallRow.workspace_id == workspace_id,
        ModelRunCallRow.run_id == run_id,
        ModelRunCallRow.sequence == sequence,
    ).with_for_update())
    if (not run or run.state != "dispatching" or not call or call.state != "recorded" or
            call.tool_call_id is not None or call.tool_invocation_id is not None):
        raise ModelCallError("TOOL_PROPOSAL_CONFLICT")
    call.tool_call_id = call_id
    call.tool_key = tool_key
    call.tool_proposal_sha256 = proposal_sha256
    session.flush()


def record_model_tool_invocation(session: Session, workspace_id: str, run_id: str, sequence: int,
                                 call_id: str, invocation_id: str) -> None:
    """Link the exact provider proposal to its deterministic completed read receipt."""
    if not isinstance(invocation_id, str) or not invocation_id:
        raise ModelCallError("TOOL_RECEIPT_INVALID")
    run = session.scalar(select(ModelRunRow).where(
        ModelRunRow.workspace_id == workspace_id, ModelRunRow.id == run_id
    ).with_for_update().execution_options(populate_existing=True))
    call = session.scalar(select(ModelRunCallRow).where(
        ModelRunCallRow.workspace_id == workspace_id,
        ModelRunCallRow.run_id == run_id,
        ModelRunCallRow.sequence == sequence,
    ).with_for_update())
    receipt = session.get(ToolInvocationRow, invocation_id, populate_existing=True)
    expected_key = str(uuid5(NAMESPACE_URL, f"{run_id}:{call_id}"))
    if (not run or run.state != "dispatching" or not call or call.state != "recorded" or
            call.tool_call_id != call_id or call.tool_invocation_id is not None or
            call.tool_key is None or call.tool_proposal_sha256 is None or
            not receipt or receipt.workspace_id != workspace_id or receipt.run_id != run_id or
            receipt.request_key != expected_key or receipt.tool_key != call.tool_key or
            receipt.state != "completed" or not receipt.result_json or
            hashlib.sha256(receipt.result_json.encode("utf-8")).hexdigest() != receipt.result_sha256):
        raise ModelCallError("TOOL_RECEIPT_CONFLICT")
    call.tool_invocation_id = invocation_id
    session.flush()

def can_stop_model_run(run, calls):
    # A stop request is durable and takes effect at the next safe boundary.
    return run.state == "queued" or (run.state == "dispatching" and not run.stop_requested)


def call_evidence(run, calls):
    return [{
        "sequence": call.sequence,
        "state": "unknown" if call.state == "started" and run.state == "unknown" else call.state,
        "started_at": call.started_at, "finished_at": call.finished_at,
        "input_tokens": call.input_tokens, "output_tokens": call.output_tokens,
    } for call in calls]


def single_call_charge_matches(session, run):
    """Read-only evidence check for derived summaries and pinned Skill comparisons."""
    from agentic_company.db import ModelPriceRevisionRow
    from agentic_company.model_prices import estimate_revision_cost

    tokens = (run.input_tokens_used, run.output_tokens_used)
    if (run.state != "completed" or run.dispatch_protocol != CALL_PROTOCOL
            or not run.price_revision_id or not run.capacity_revision_id
            or any(type(n) is not int or not 0 <= n <= MAX_TOKENS for n in tokens)
            or not run.input_token_bound or not run.output_token_bound
            or tokens[0] > run.input_token_bound or tokens[1] > run.output_token_bound
            or run.usage_steps_json not in (None, json.dumps([tokens], separators=(",", ":")))):
        return False
    price = session.get(ModelPriceRevisionRow, run.price_revision_id, populate_existing=True)
    row = session.scalar(select(ModelBudgetReservationRow).where(
        ModelBudgetReservationRow.run_id == run.id,
        ModelBudgetReservationRow.workspace_id == run.workspace_id).execution_options(populate_existing=True))
    if (not price or price.workspace_id != run.workspace_id or not reservation_matches(run, row)
            or row.state != "settled"):
        return False
    credit = run.budget_microcredits is not None
    if credit != (price.input_microcredits_per_million is not None):
        return False
    try:
        cost = estimate_revision_cost(price, *tokens)
    except (TypeError, ValueError, OverflowError):
        return False
    if credit:
        return (row.actual_microusd is None and row.actual_microcredits == cost
                and 0 <= cost <= row.reserved_microcredits)
    return (row.actual_microcredits is None and row.actual_microusd == cost
            and 0 <= cost <= row.reserved_microusd)
