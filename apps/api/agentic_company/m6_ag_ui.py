"""Read-only, reconnectable AG-UI STATE_SNAPSHOT observation stream.

Existing private native Runs and their committed event rows are authoritative.
This is not a full AG-UI agent execution endpoint or a provider stream.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import timezone

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from agentic_company.conversations import principal
from agentic_company.db import WorkspaceRow
from agentic_company.native_run_projection import safe_reason
from agentic_company.project_scope import ProjectScopeError, require_project_member, visible_project_scope
from agentic_company.run_events import ModelRunStateEventRow
from agentic_company.run_inspection import _private_run
from agentic_company.security import allowed

ROUTE = "/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/ag-ui/events"
CURSOR = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}):([1-9][0-9]{0,18})$")
MAX_SECONDS = 30
MAX_EVENTS = 100


def _access(session, request, wid, cid, tid, owner, expected_run, expected_scope=None):
    security = request.app.state.security
    if security.enabled:
        current = security.resolve(request)
        if current is None or current.id != owner or not allowed(security.role(wid, current), "GET", ROUTE):
            raise HTTPException(403, "Run stream permission changed")
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    if workspace is None or workspace.archived_at is not None:
        raise HTTPException(404, "Workspace unavailable")
    try:
        scope = visible_project_scope(session, wid, cid)
        # A regranted membership must not silently extend an already-open
        # stream. Reconnect under the current authority to obtain a new lease.
        scope_pin = ()
        if scope:
            member = require_project_member(session, wid, scope.project_id, owner)
            scope_pin = (scope.project_id, member.version)
        if expected_scope is not None and scope_pin != expected_scope:
            raise HTTPException(409, "Run stream scope changed")
    except ProjectScopeError:
        raise HTTPException(404, "Conversation not found") from None
    _, run = _private_run(session, wid, cid, tid, owner)
    if expected_run is not None and run.id != expected_run:
        raise HTTPException(409, "Run changed")
    return run, scope_pin


def _frame(row):
    # Only public, native operational state; no prompts, reasoning, tokens,
    # tool payloads, private content or fabricated lifecycle completions.
    occurred = row.created_at
    if occurred.tzinfo is None:
        occurred = occurred.replace(tzinfo=timezone.utc)
    event = {"type": "STATE_SNAPSHOT", "snapshot": {
        "runId": row.run_id, "runVersion": row.run_version, "state": row.state,
        "reason": safe_reason(row.reason), "occurredAt": occurred.astimezone(timezone.utc).isoformat(),
        "cursor": row.id}}
    return ("id: " + row.run_id + ":" + str(row.id) + "\ndata: " +
            json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n\n").encode()


def register_ag_ui_routes(app, factory):
    @app.get(ROUTE)
    async def events(workspace_id: str, conversation_id: str, turn_id: str, request: Request):
        owner = principal(request)
        headers = request.headers.getlist("last-event-id")
        if len(headers) > 1 or headers and not CURSOR.fullmatch(headers[0]):
            raise HTTPException(400, "Invalid event cursor")
        match = CURSOR.fullmatch(headers[0]) if headers else None
        cursor = int(match.group(2)) if match else 0
        # The native event PK is SQL INTEGER (int4 on PostgreSQL).
        # Reject oversized values before binding a database parameter.
        if cursor > 2**31 - 1:
            raise HTTPException(400, "Invalid event cursor")
        def initialize():
            with factory() as session:
                run, scope_pin = _access(session, request, workspace_id, conversation_id, turn_id,
                                         owner, match.group(1) if match else None)
                version = 0
                if cursor:
                    row = session.get(ModelRunStateEventRow, cursor)
                    if not row or row.workspace_id != workspace_id or row.run_id != run.id:
                        raise HTTPException(409, "Cursor unavailable for this Run")
                    version = row.run_version
                return run.id, scope_pin, version
        run_id, initial_scope, initial_version = await run_in_threadpool(initialize)

        def next_event(after, last_version):
            with factory() as session:
                run, _ = _access(session, request, workspace_id, conversation_id, turn_id,
                                 owner, run_id, expected_scope=initial_scope)
                row = session.scalar(select(ModelRunStateEventRow).where(
                    ModelRunStateEventRow.workspace_id == workspace_id,
                    ModelRunStateEventRow.run_id == run_id,
                    ModelRunStateEventRow.id > after).order_by(ModelRunStateEventRow.id).limit(1))
                if row is not None:
                    if row.run_version <= last_version:
                        raise HTTPException(409, "Run version out of order")
                    return row.id, row.run_version, _frame(row), False
                return after, last_version, None, run.state in {"completed", "unknown", "cancelled", "paused"}

        async def stream():
            after, version = cursor, initial_version
            deadline = time.monotonic() + MAX_SECONDS
            count = 0
            while time.monotonic() < deadline and count < MAX_EVENTS:
                if await request.is_disconnected():
                    return
                try:
                    after, version, frame, terminal = await run_in_threadpool(next_event, after, version)
                except HTTPException:
                    # Do not emit private state or expose authorization details
                    # after a live revocation. A reconnect reauthorizes normally.
                    return
                if time.monotonic() >= deadline or await request.is_disconnected():
                    return
                if frame is not None:
                    count += 1
                    yield frame
                    continue
                if terminal:
                    return
                yield b": keepalive\n\n"
                await asyncio.sleep(2)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-store", "X-Accel-Buffering": "no"})
