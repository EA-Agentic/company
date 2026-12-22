"""Read-only native Run trace and optional redacted HTTP observations.

The database remains the authority for state, receipts and charges. Logging
cannot dispatch, settle or retry work. No prompt, response, URL, header,
credential, tool argument or result body is exported by this module.
"""
from datetime import timezone
import hashlib
import logging
import os
import re
from time import perf_counter_ns

from sqlalchemy import select

from agentic_company.db import ModelBudgetReservationRow
from agentic_company.model_budgets import reservation_matches
from agentic_company.model_run_calls import call_rows
from agentic_company.run_events import ModelRunStateEventRow
from agentic_company.tool_models import ToolInvocationRow

MAX_TRACE_EVENTS = 128
METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"})
ROUTE_TEMPLATE = re.compile(r"/[A-Za-z0-9_/{}/.:-]{0,239}")
REASON = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
REQUEST_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def safe_reason(value):
    return value if isinstance(value, str) and REASON.fullmatch(value) else None


def elapsed_ms(start, end):
    if start is None or end is None:
        return None
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return max(0, int((end - start).total_seconds() * 1000))


def trace_configuration(session, run):
    """Correlate only validated admission receipts, never the current release pointer."""
    from agentic_company.config_run_pins import inspect_admission_pin
    pin = inspect_admission_pin(session, run)
    if pin is None:
        return None
    activation = pin["identity"].get("runtime_skill_activation")
    return {"admission_sha256": pin["sha256"], "activation": {
        key: activation[key] for key in ("generation", "release_id", "manifest_sha256", "activation_sha256")
    } if activation else None}


def run_trace(session, run):
    # Never emit raw client idempotency keys, provider IDs or tool inputs.
    request_digest = hashlib.sha256(f"{run.workspace_id}:{run.request_key}".encode()).hexdigest()
    state = ModelRunStateEventRow
    rows = session.scalars(select(state).where(state.workspace_id == run.workspace_id,
        state.run_id == run.id).order_by(state.id).limit(MAX_TRACE_EVENTS + 1)).all()
    ledger = session.scalar(select(ModelBudgetReservationRow).where(
        ModelBudgetReservationRow.workspace_id == run.workspace_id, ModelBudgetReservationRow.run_id == run.id))
    ledger_state = ledger.state if ledger and ledger.state in {"reserved", "settled", "released"} else "unavailable"
    calls = []
    for call in call_rows(session, run):
        entry = {"step_id": f"{run.id}:{call.sequence}", "sequence": call.sequence, "state": call.state,
                 "started_at": call.started_at, "finished_at": call.finished_at,
                 "elapsed_ms": elapsed_ms(call.started_at, call.finished_at),
                 "provider_receipt_recorded": call.state == "recorded",
                 "tool_receipt": None}
        if call.tool_invocation_id is not None:
            receipt = session.scalar(select(ToolInvocationRow).where(
                ToolInvocationRow.id == call.tool_invocation_id,
                ToolInvocationRow.workspace_id == run.workspace_id,
                ToolInvocationRow.run_id == run.id))
            if receipt is not None:
                entry["tool_receipt"] = {"id": receipt.id, "state": receipt.state,
                                         "created_at": receipt.created_at}
            else:
                entry["tool_receipt_unavailable"] = True
        calls.append(entry)
    admitted = rows[0] if rows and rows[0].run_version == 1 and rows[0].state == "queued" else None
    dispatched = next((event for event in rows[:MAX_TRACE_EVENTS] if event.state == "dispatching"), None)
    return {"schema_version": 1, "run_id": run.id, "state": run.state,
            "admission_request_sha256": request_digest,
            "reservation_state": ledger_state, "reservation_matches_admission": reservation_matches(run, ledger),
            "queue_wait_ms": elapsed_ms(admitted.created_at, dispatched.created_at)
                             if admitted and dispatched else None,
            "first_dispatch_event_id": dispatched.id if dispatched else None,
            "state_events": [{"ag_ui_cursor": f"{run.id}:{row.id}", "id": row.id, "version": row.run_version, "state": row.state,
                              "reason": safe_reason(row.reason), "occurred_at": row.created_at}
                             for row in rows[:MAX_TRACE_EVENTS]],
            "state_events_truncated": len(rows) > MAX_TRACE_EVENTS,
            "history_has_admission": bool(rows and rows[0].run_version == 1 and rows[0].state == "queued"),
            "model_calls": calls, "external_collector_required": False,
            "provider_send_proven_by_fence": False, "business_acceptance_proven": False}


def observe_http(request, status_code, started_ns):
    """Emit a low-cardinality route template and duration, never raw request data."""
    if os.getenv("AGENTIC_COMPANY_HTTP_TELEMETRY_ENABLED", "false").lower() != "true":
        return
    try:
        path = getattr(request.scope.get("route"), "path", "")
        route = path if isinstance(path, str) and ROUTE_TEMPLATE.fullmatch(path) else "unmatched"
        request_id = getattr(request.state, "request_id", "")
        correlation = request_id if isinstance(request_id, str) and REQUEST_ID.fullmatch(request_id) else "-"
        method = request.method if request.method in METHODS else "OTHER"
        status = status_code if type(status_code) is int and 100 <= status_code <= 599 else 500
        duration = max(0, (perf_counter_ns() - started_ns) // 1_000_000)
        logging.getLogger("uvicorn.error").info(
            "agentic_http_observation method=%s route=%s status=%d latency_ms=%d request_id=%s",
            method, route, status, duration, correlation)
    except Exception:
        # Operational logging is strictly outside the authoritative write path.
        return
