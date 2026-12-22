"""Owner-scoped inspection of a conversation Run and its recorded tool calls."""
import hashlib
import json
from fastapi import FastAPI, HTTPException, Query, Request, Response
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from agentic_company.config_run_pins import inspect_admission_pin
from agentic_company.conversation_turns import view as turn_view
from agentic_company.context_manifest import admitted_context_manifest
from agentic_company.call_context import authorized_call_contexts
from agentic_company.conversations import principal
from agentic_company.db import ConversationRow, ConversationTurnRow, ModelBudgetReservationRow, ModelRunRow
from agentic_company.model_runs import ModelRunError, request_model_stop
from agentic_company.model_run_calls import call_evidence, call_rows, can_stop_model_run
from agentic_company.tool_models import ToolInvocationRow
from agentic_company.tool_invocation import MAX_RESULT_BYTES
from agentic_company.tool_registry import approved_http_urls
from agentic_company.run_events import ModelRunStateEventRow
from agentic_company.model_unknown_close import ModelUnknownCloseRow, closure_amount, closure_source
from agentic_company.model_budgets import reservation_amounts
from agentic_company.research_briefs import research_brief
from agentic_company.native_run_projection import model_run_scope, model_run_view, model_state_events
from agentic_company.security import allowed
from agentic_company.run_history import authorized_lineage, attempt_view, attempt_events, check_cursor
from agentic_company.telemetry import run_trace, trace_configuration
from agentic_company.task_native_admission import task_native_run_bound, task_native_run_inspection


def _private_run(session, workspace_id: str, conversation_id: str, turn_id: str, owner: str):
    conversation = session.scalar(select(ConversationRow).where(
        ConversationRow.id == conversation_id,
        ConversationRow.workspace_id == workspace_id,
        ConversationRow.owner_principal_id == owner))
    if conversation is None:
        raise HTTPException(404, 'Conversation not found')
    turn = session.scalar(select(ConversationTurnRow).where(
        ConversationTurnRow.id == turn_id,
        ConversationTurnRow.conversation_id == conversation_id,
        ConversationTurnRow.workspace_id == workspace_id))
    if turn is None or turn.run_id is None:
        raise HTTPException(404, 'Run not found')
    run = session.scalar(select(ModelRunRow).where(
        ModelRunRow.id == turn.run_id,
        ModelRunRow.workspace_id == workspace_id))
    if run is None:
        raise HTTPException(404, 'Run not found')
    return turn, run


def _tool_receipt(call: ToolInvocationRow) -> dict:
    view = {"id": call.id, "tool_key": call.tool_key, "state": call.state, "created_at": call.created_at}
    if call.tool_key not in {"http.read", "repository.inspect", "knowledge.artifact_excerpt", "woocommerce.catalog_read"}:
        return view
    try:
        encoded = call.result_json.encode("utf-8")
        if len(encoded) > MAX_RESULT_BYTES or hashlib.sha256(encoded).hexdigest() != call.result_sha256:
            return view
        data = json.loads(encoded)
        if data.get("workspace_id") != call.workspace_id or data.get("tool_key") != call.tool_key:
            return view
        if call.tool_key == "http.read" and data.get("source_url") in approved_http_urls():
            view["source_ref"] = {"kind": "https", "url": data["source_url"],
                                  "body_sha256": data["body_sha256"], "captured_at": data["captured_at"]}
        elif call.tool_key == "repository.inspect":
            view["source_ref"] = {"kind": "repository", "revision_sha": data["checkout"]["revision_sha"]}
        elif call.tool_key == "knowledge.artifact_excerpt":
            view["source_ref"] = {"kind": "knowledge", "revision": data["hits"][0]["revision"]}
        elif call.tool_key == "woocommerce.catalog_read":
            catalog = data["catalog"]
            view["source_ref"] = {"kind": "catalog", "sku": catalog["sku"], "status": catalog["status"],
                                  "environment_id": catalog["target"]["environment_id"],
                                  "report_sha256": catalog["report_sha256"]}
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return view
    return view


def register_run_inspection_routes(app: FastAPI, factory: sessionmaker) -> None:
    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/research-brief')
    def export_research_brief(workspace_id: str, conversation_id: str, turn_id: str, request: Request, response: Response):
        owner = principal(request)
        with factory() as session:
            turn, run = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            response.headers["Cache-Control"] = "no-store"
            return research_brief(session, workspace_id, conversation_id, owner, turn, run)

    @app.post('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/cancel')
    def cancel_run(workspace_id: str, conversation_id: str, turn_id: str, request: Request):
        owner = principal(request)
        with factory.begin() as session:
            turn, run = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            try:
                requested = request_model_stop(session, workspace_id, run.id, reason="RUN_CANCELLED")
            except ModelRunError:
                raise HTTPException(409, 'Run changed. Refresh its status before trying again.') from None
            if not requested:
                raise HTTPException(409, 'The Run has already reached a terminal or unknown state.')
            session.flush()
            session.refresh(turn)
            return turn_view(turn, session=session, actor=owner)

    @app.post('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/pause')
    def pause_run(workspace_id: str, conversation_id: str, turn_id: str, request: Request):
        owner = principal(request)
        with factory.begin() as session:
            turn, run = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            try:
                requested = request_model_stop(session, workspace_id, run.id, reason="RUN_PAUSED")
            except ModelRunError:
                raise HTTPException(409, 'Run changed. Refresh its status before trying again.') from None
            if not requested:
                raise HTTPException(409, 'The Run has already reached a terminal or unknown state.')
            session.flush()
            session.refresh(turn)
            return turn_view(turn, session=session, actor=owner)

    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run')
    def inspect_run(workspace_id: str, conversation_id: str, turn_id: str, request: Request, response: Response):
        owner = principal(request)
        with factory() as session:
            turn, run = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            security = request.app.state.security
            role = security.role(workspace_id, request.state.principal) if security.enabled else 'admin'
            can_edit = (
                allowed(role, 'POST', '/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/cancel')
                and allowed(role, 'POST', '/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/pause')
            )
            response.headers['Cache-Control'] = 'no-store'
            reservation = session.scalar(select(ModelBudgetReservationRow).where(
                ModelBudgetReservationRow.workspace_id == workspace_id,
                ModelBudgetReservationRow.run_id == run.id))
            unknown_close = session.get(ModelUnknownCloseRow, run.id)
            model_calls = call_rows(session, run)
            calls = session.scalars(select(ToolInvocationRow).where(
                ToolInvocationRow.workspace_id == workspace_id,
                ToolInvocationRow.run_id == run.id)
                .order_by(ToolInvocationRow.created_at, ToolInvocationRow.id).limit(51)).all()
            context = admitted_context_manifest(session, workspace_id, turn, run, owner)
            context["calls"] = authorized_call_contexts(session, run, model_calls, context)
            if context["calls"] and run.attachment_manifest_sha256 is None:
                first_call = context["calls"][0]
                if first_call["sequence"] == 1 and first_call["availability"] == "current":
                    context["initial_text_messages_sha256"] = first_call["messages_sha256"]
            context["subsequent_tool_context"] = "recorded_when_available"
            test_model = {}
            if role == "admin":
                conversation = session.get(ConversationRow, conversation_id)
                if conversation.test_agent_version is not None:
                    snapshot = json.loads(run.config_snapshot_json)
                    if (snapshot.get("workspace_id") == workspace_id and snapshot.get("agent_id") == conversation.agent_id
                            and snapshot.get("agent_version") == conversation.test_agent_version):
                        test_model = {"test_model_id": snapshot.get("model_id")}
            return {
                **test_model,
                'id': run.id, 'state': run.state, 'turn_state': turn.state,
                'blocked_reason': turn.blocked_reason,
                'created_at': run.created_at,
                'can_cancel': can_edit and can_stop_model_run(run, model_calls),
                'can_pause': can_edit and not task_native_run_bound(session, workspace_id, run.id)
                    and can_stop_model_run(run, model_calls),
                'stop_requested': bool(run.stop_requested and run.state == 'dispatching'),
                'stop_reason': run.stop_reason,
                'resume_from_run_id': run.resume_from_run_id,
                'resume_checkpoint_sha256': run.resume_checkpoint_sha256,
                'model_calls': call_evidence(run, model_calls),
                'input_tokens_used': run.input_tokens_used,
                'output_tokens_used': run.output_tokens_used,
                'usage_steps': json.loads(run.usage_steps_json) if run.usage_steps_json else [],
                'prompt_skills': json.loads(run.prompt_skill_pins_json) if run.prompt_skill_pins_json else None,
                'configuration_pin': inspect_admission_pin(session, run),
                'native_task_admission': task_native_run_inspection(session, run, owner),
                # Explicit human-associated jobs, not model tool invocations.
                'workbench_jobs_href': f'/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/workbench-jobs',
                'reservation': None if reservation is None else {
                    'state': reservation.state,
                    **reservation_amounts(reservation),
                    'source': closure_source(unknown_close) if unknown_close else 'administrator_declared_price',
                },
                'unknown_close': None if unknown_close is None else {
                    **closure_amount(unknown_close),
                    'created_at': unknown_close.created_at,
                },
                'tool_calls': [_tool_receipt(call) for call in calls[:50]],
                'tool_calls_truncated': len(calls) > 50,
                'context_manifest': context,
                'native': model_run_view(session, workspace_id, turn, run, owner, calls=model_calls,
                    reservation=reservation, unknown_close=unknown_close, can_edit=can_edit),
            }

    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/trace')
    def inspect_trace(workspace_id: str, conversation_id: str, turn_id: str, request: Request,
                      response: Response, run_id: UUID | None = None):
        owner = principal(request)
        with factory() as session:
            turn, current = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            conversation = session.get(ConversationRow, conversation_id, populate_existing=True)
            chain, scope = authorized_lineage(session, conversation, turn, current, owner)
            selected = current if run_id is None else next((r for r in chain if r.id == str(run_id)), None)
            if selected is None or selected.workspace_id != workspace_id:
                raise HTTPException(404, "Run trace unavailable")
            response.headers["Cache-Control"] = "no-store"
            return {**run_trace(session, selected), "scope": scope,
                    "configuration": trace_configuration(session, selected),
                    "current_run_id": current.id, "resume_from_run_id": selected.resume_from_run_id}

    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/history')
    def list_attempts(workspace_id: str, conversation_id: str, turn_id: str,
                      request: Request, response: Response):
        owner = principal(request)
        with factory() as session:
            turn, current = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            conversation = session.get(ConversationRow, conversation_id, populate_existing=True)
            chain, _ = authorized_lineage(session, conversation, turn, current, owner)
            response.headers["Cache-Control"] = "no-store"
            return {"schema_version": 1, "current_run_id": current.id,
                    "attempts": [attempt_view(session, run, turn, owner) for run in chain],
                    "historical_only": True, "replay_available": False, "reproduction_available": False}

    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/history/{run_id}/events')
    def list_attempt_events(workspace_id: str, conversation_id: str, turn_id: str,
                            run_id: UUID, request: Request, response: Response,
                            after: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=100)):
        owner = principal(request)
        with factory() as session:
            turn, current = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            conversation = session.get(ConversationRow, conversation_id, populate_existing=True)
            chain, scope = authorized_lineage(session, conversation, turn, current, owner)
            selected = next((run for run in chain if run.id == str(run_id)), None)
            if selected is None:
                raise HTTPException(404, "Run history unavailable")
            response.headers["Cache-Control"] = "no-store"
            return attempt_events(session, selected, scope, after, limit)

    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/events')
    def list_run_events(workspace_id: str, conversation_id: str, turn_id: str,
                        request: Request, response: Response, after: int = Query(default=0, ge=0),
                        limit: int = Query(default=50, ge=1, le=100)):
        with factory() as session:
            owner = principal(request)
            turn, run = _private_run(session, workspace_id, conversation_id, turn_id, owner)
            response.headers['Cache-Control'] = 'no-store'
            check_cursor(session, run, after)
            first = session.scalar(select(ModelRunStateEventRow).where(
                ModelRunStateEventRow.workspace_id == workspace_id,
                ModelRunStateEventRow.run_id == run.id)
                .order_by(ModelRunStateEventRow.id).limit(1))
            rows = session.scalars(select(ModelRunStateEventRow).where(
                ModelRunStateEventRow.workspace_id == workspace_id,
                ModelRunStateEventRow.run_id == run.id,
                ModelRunStateEventRow.id > after)
                .order_by(ModelRunStateEventRow.id).limit(limit + 1)).all()
            return {'items': [{'id': row.id, 'run_version': row.run_version,
                               'state': row.state, 'reason': row.reason,
                               'created_at': row.created_at} for row in rows[:limit]],
                    'native_items': model_state_events(workspace_id, run.id,
                        model_run_scope(session, workspace_id, turn, run, owner), rows[:limit]),
                    'next_cursor': rows[limit - 1].id if len(rows) > limit else None,
                    'history_complete': bool(first and first.run_version == 1 and first.state == 'queued')}
