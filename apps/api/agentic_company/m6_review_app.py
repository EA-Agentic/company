"""Optional reviewed MCP App for an exact native staging review.

MCP transport and app/host bridge are separate. A short-lived, database-backed
session records negotiated MIME support and exact reviewer/proposal identity.
Every tool and resource call rechecks native authorization; no approval tool
exists on this endpoint. Only repository-authored UI bytes are served.
"""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
from time import time
from uuid import UUID

from fastapi import HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from agentic_company.review_app_session_models import ReviewAppSessionRow
from agentic_company.workspace_invitations import lock_membership_workspace
from agentic_company.config_repository import digest
from starlette.concurrency import run_in_threadpool

from agentic_company.m6_a2ui import (
    OPERATION, ReviewContext, current_review, prepare, review_context, review_snapshot, surface_id,
)
from agentic_company.m6_service_mcp import RpcError, _parse, _params, _bounded_info, _error, _result
from agentic_company.mcp_registry import PROTOCOL
from agentic_company.release import API_VERSION

ROUTE = OPERATION + "/mcp-apps"
RESOURCE_ROUTE = OPERATION + "/review-app-resource"
EXTENSION = "io.modelcontextprotocol/ui"
MIME = "text/html;profile=mcp-app"
UI_VERSION = "2026-01-26"
UI_URI = "ui://agentic-company/staging-review-v1.html"
OBSERVE = "native.preview_staging_review"
PREPARE = "native.prepare_staging_review"
MAX_REQUEST_BYTES = 32768
SESSION_SECONDS = 120
MAX_SESSIONS = 128

# Static, reviewed application. No HTML from a model, peer, proposal field or
# tool result enters this template. Dynamic values use textContent only.
VIEW_SCRIPT = r"""
(() => {
  'use strict';
  const state = document.getElementById('state');
  const details = document.getElementById('details');
  const button = document.getElementById('prepare');
  const initialId = 'review-ui-initialize';
  let origin = null, ready = false, snapshot = null, pending = null, counter = 0;
  const obj = x => x !== null && typeof x === 'object' && !Array.isArray(x);
  const digest = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);
  const uuid = x => typeof x === 'string' && /^[a-f0-9-]{36}$/.test(x);
  const text = (x, max) => typeof x === 'string' && x.length <= max;
  const send = m => window.parent.postMessage(m, origin && origin !== 'null' ? origin : '*');
  const checked = v => obj(v) && uuid(v.operation_id) && Number.isSafeInteger(v.expected_version)
    && v.expected_version > 0 && digest(v.proposal_sha256) && v.state === 'proposed'
    && ['draft.label.set','draft.summary.set'].includes(v.tool_key)
    && text(v.origin,500) && uuid(v.resource_id) && text(v.proposed_value,160)
    && Number.isSafeInteger(v.expected_revision) && v.expected_revision > 0
    && v.approved_or_dispatched === false;
  function show(result) {
    const value = obj(result) ? result.structuredContent : null;
    if (!checked(value)) { snapshot = null; button.disabled = true; details.textContent = ''; state.textContent = 'Current review unavailable.'; return; }
    snapshot = value;
    details.textContent = 'Target: ' + value.origin + '\nDraft: ' + value.resource_id
      + '\nExpected revision: ' + value.expected_revision + '\nProposed value: ' + value.proposed_value
      + '\nProposal SHA-256: ' + value.proposal_sha256;
    state.textContent = 'Exact proposal snapshot. No approval or dispatch.';
    button.disabled = false;
  }
  window.addEventListener('message', event => {
    if (event.source !== window.parent || !obj(event.data) || event.data.jsonrpc !== '2.0') return;
    const message = event.data;
    if (!ready) {
      if (message.id !== initialId || !obj(message.result)
          || message.result.protocolVersion !== '2026-01-26') return;
      origin = event.origin; ready = true;
      send({jsonrpc:'2.0',method:'ui/notifications/initialized'});
      return;
    }
    if (event.origin !== origin) return;
    if (message.method === 'ui/notifications/tool-result') { show(message.params); return; }
    if (message.method === 'ui/notifications/tool-cancelled') {
      snapshot = null; pending = null; button.disabled = true; state.textContent = 'Review observation canceled.'; return;
    }
    if (message.method === 'ui/resource-teardown' && Object.prototype.hasOwnProperty.call(message,'id')) {
      snapshot = null; button.disabled = true; details.textContent = '';
      send({jsonrpc:'2.0',id:message.id,result:{}}); return;
    }
    if (pending !== null && message.id === pending) {
      pending = null;
      const v = obj(message.result) ? message.result.structuredContent : null;
      if (snapshot && obj(v) && v.review_ready === true && v.approved_or_dispatched === false
          && v.native_confirmation_required === true && v.operation_id === snapshot.operation_id
          && v.expected_version === snapshot.expected_version && v.proposal_sha256 === snapshot.proposal_sha256) {
        state.textContent = 'Review prepared. Confirm separately in the native review UI.';
      } else {
        state.textContent = 'Review unavailable. Refresh the native proposal.';
      }
      button.disabled = true;
    }
  });
  button.addEventListener('click', () => {
    if (!ready || !snapshot || pending !== null) return;
    button.disabled = true; pending = 'prepare-' + (++counter);
    send({jsonrpc:'2.0',id:pending,method:'tools/call',params:{name:'native.prepare_staging_review',
      arguments:{operation_id:snapshot.operation_id,expected_version:snapshot.expected_version,
                 proposal_sha256:snapshot.proposal_sha256}}});
  });
  if (window.parent !== window) send({jsonrpc:'2.0',id:initialId,method:'ui/initialize',params:{
    protocolVersion:'2026-01-26',appCapabilities:{},appInfo:{name:'agentic-company-staging-review',version:'1.0.0'}}});
})();
""".strip()
SCRIPT_HASH = base64.b64encode(hashlib.sha256(VIEW_SCRIPT.encode("utf-8")).digest()).decode("ascii")
APP_HTML = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
    "script-src 'sha256-" + SCRIPT_HASH + "'; style-src 'unsafe-inline'; "
    "connect-src 'none'; frame-src 'none'; object-src 'none'; "
    "base-uri 'none'; form-action 'none'\">"
    '<title>Staging review</title><style>body{font:14px system-ui;margin:16px}'
    'pre{white-space:pre-wrap;overflow-wrap:anywhere}button{padding:8px 12px}</style>'
    '</head><body><h3>Staging review</h3><p id="state" role="status">Waiting for the reviewed snapshot.</p>'
    '<pre id="details"></pre><button id="prepare" type="button" disabled>Prepare native review</button>'
    '<script>' + VIEW_SCRIPT + '</script></body></html>'
)
APP_SHA256 = hashlib.sha256(APP_HTML.encode("utf-8")).hexdigest()


SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{43}$")


def _scope(row, actor, reviewer_version, session_hash, request):
    security = request.app.state.security
    # Exact resource, reviewer, human session (when present), native pins and
    # deployment identity. No process-local IDs, raw bearer or UI content.
    return (row.workspace_id, actor, digest({
        "workspace_id": row.workspace_id, "project_id": row.project_id,
        "operation_id": row.id, "actor": actor, "reviewer_version": reviewer_version,
        "browser_session": session_hash, "operation_version": row.version,
        "proposal_sha256": row.proposal_sha256, "app_sha256": APP_SHA256,
        "issuer": security.settings.issuer, "audience": security.settings.audience,
        "public_url": security.settings.public_url, "protocol": PROTOCOL, "ui_version": UI_VERSION,
    }))


def _token_sha(key):
    if not isinstance(key, str) or not SESSION_ID.fullmatch(key):
        raise HTTPException(404, "MCP App session unavailable")
    return hashlib.sha256(key.encode("ascii")).hexdigest()


def _create(session, scope):
    wid, actor, scope_sha = scope
    now = int(time())
    session.execute(delete(ReviewAppSessionRow).where(
        ReviewAppSessionRow.workspace_id == wid, ReviewAppSessionRow.expires_at <= now))
    count = session.scalar(select(func.count()).select_from(ReviewAppSessionRow).where(
        ReviewAppSessionRow.workspace_id == wid))
    actor_count = session.scalar(select(func.count()).select_from(ReviewAppSessionRow).where(
        ReviewAppSessionRow.workspace_id == wid, ReviewAppSessionRow.actor == actor))
    if count >= MAX_SESSIONS or actor_count >= 4:
        raise HTTPException(429, "MCP App session capacity reached")
    key = secrets.token_urlsafe(32)
    session.add(ReviewAppSessionRow(token_sha256=_token_sha(key), workspace_id=wid,
        actor=actor, scope_sha256=scope_sha, expires_at=now + SESSION_SECONDS, initialized=False))
    session.flush()
    return key


def _check(session, key, scope, *, initialized=True):
    wid, actor, scope_sha = scope
    row = session.get(ReviewAppSessionRow, _token_sha(key), populate_existing=True)
    if (not row or row.workspace_id != wid or row.actor != actor
            or row.scope_sha256 != scope_sha or row.expires_at <= int(time())):
        raise HTTPException(404, "MCP App session unavailable")
    if initialized and not row.initialized:
        raise HTTPException(400, "MCP App initialization incomplete")
    return row


def _initialize(session, key, scope):
    row = _check(session, key, scope, initialized=False)
    if row.initialized:
        raise HTTPException(409, "MCP App session already initialized")
    row.initialized = True
    session.flush()


def _end(session, key, scope):
    row = _check(session, key, scope, initialized=False)
    session.delete(row)
    session.flush()


def _session_header(request, *, required):
    values = request.headers.getlist("mcp-session-id")
    if not values and not required:
        return None
    if len(values) != 1 or not SESSION_ID.fullmatch(values[0]):
        raise HTTPException(400, "Exact MCP App session required")
    return values[0]


def _app_access(session, request, wid, pid, oid):
    security = request.app.state.security
    if not security.enabled:
        raise HTTPException(403, "Human OIDC authorization required")
    origins = request.headers.getlist("origin")
    if origins and origins != [security.settings.public_url]:
        raise HTTPException(403, "MCP Origin unavailable")
    return current_review(session, request, wid, pid, oid)


def _tool_result(value):
    import json
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=True, separators=(",", ":"))}],
            "structuredContent": value, "isError": False}


def _dispatch(factory, request, wid, pid, oid, key, request_id, method, params):
    try:
        with factory.begin() as session:
            lock_membership_workspace(session, wid)
            row, actor, version, session_hash = _app_access(session, request, wid, pid, oid)
            scope = _scope(row, actor, version, session_hash, request)
            if method == "initialize":
                _params(params, fields=("protocolVersion", "capabilities", "clientInfo"),
                        required=("protocolVersion", "capabilities", "clientInfo"))
                info, caps = params["clientInfo"], params["capabilities"]
                ext = caps.get("extensions") if isinstance(caps, dict) else None
                ui = ext.get(EXTENSION) if isinstance(ext, dict) else None
                types = ui.get("mimeTypes") if isinstance(ui, dict) else None
                if (key is not None or request_id is None or not _bounded_info(params["protocolVersion"])
                        or not isinstance(info, dict) or not _bounded_info(info.get("name"))
                        or not _bounded_info(info.get("version")) or not isinstance(types, list)
                        or not 1 <= len(types) <= 16
                        or any(not _bounded_info(item) for item in types)
                        or len(set(types)) != len(types) or MIME not in types):
                    raise RpcError(-32602, "MCP Apps MIME negotiation required on this endpoint")
                key = _create(session, scope)
                response = _result(request_id, {"protocolVersion": PROTOCOL,
                    "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False},
                                     "extensions": {EXTENSION: {}}},
                    "serverInfo": {"name": "agentic-company-staging-review", "version": API_VERSION}})
                response.headers["Mcp-Session-Id"] = key
                return response
            if method == "notifications/initialized":
                _params(params)
                if request_id is not None:
                    raise RpcError(-32600, "Expected initialization notification")
                _initialize(session, key, scope)
                return Response(status_code=202, headers={"Cache-Control": "no-store"})
            _check(session, key, scope)
            if method == "ping":
                _params(params)
                result = {}
            elif method == "tools/list":
                _params(params)
                result = {"tools": [
                    {"name": OBSERVE, "description": "Observe the exact native staging proposal without approval.",
                     "inputSchema": {"type": "object", "additionalProperties": False},
                     "annotations": {"readOnlyHint": True, "destructiveHint": False,
                                     "idempotentHint": True, "openWorldHint": False},
                     "_meta": {"ui": {"resourceUri": UI_URI}}},
                    {"name": PREPARE, "description": "Prepare exact native review; never approve or dispatch.",
                     "inputSchema": ReviewContext.model_json_schema(),
                     "annotations": {"readOnlyHint": True, "destructiveHint": False,
                                     "idempotentHint": True, "openWorldHint": False},
                     "_meta": {"ui": {"resourceUri": UI_URI, "visibility": ["app"]}}},
                ]}
            elif method == "resources/list":
                _params(params)
                result = {"resources": [{"uri": UI_URI, "name": "Reviewed staging app", "mimeType": MIME}]}
            elif method == "resources/templates/list":
                _params(params)
                result = {"resourceTemplates": []}
            elif method == "resources/read":
                _params(params, fields=("uri",), required=("uri",))
                if params["uri"] != UI_URI:
                    raise RpcError(-32602, "Resource unavailable")
                result = {"contents": [{"uri": UI_URI, "mimeType": MIME, "text": APP_HTML,
                    "_meta": {"ui": {"csp": {"connectDomains": [], "resourceDomains": [],
                                             "frameDomains": [], "baseUriDomains": []},
                                     "permissions": {}, "prefersBorder": True}}}]}
            elif method == "tools/call":
                _params(params, fields=("name", "arguments"), required=("name",))
                if params["name"] == OBSERVE and params.get("arguments", {}) == {}:
                    result = _tool_result(review_snapshot(row))
                elif params["name"] == PREPARE:
                    try:
                        expected = ReviewContext.model_validate(params.get("arguments"))
                    except (ValidationError, ValueError, UnicodeError):
                        raise RpcError(-32602, "Invalid review arguments") from None
                    result = _tool_result(prepare(row, expected.model_dump(mode="json")))
                else:
                    raise RpcError(-32602, "Capability unavailable")
            else:
                raise RpcError(-32601, "Method not found")
            # Recheck both the native review and exact session before delivery.
            current, actor, version, session_hash = _app_access(session, request, wid, pid, oid)
            _check(session, key, _scope(current, actor, version, session_hash, request))
        return _result(request_id, result)
    except RpcError as exc:
        return _error(request_id, exc.code, exc.message, 400 if request_id is None else 200)


def register_review_app_routes(app, factory):
    @app.get(RESOURCE_ROUTE)
    def resource(workspace_id: str, project_id: UUID, operation_id: UUID,
                 request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            row, actor, version, session_hash = _app_access(session, request, workspace_id,
                                                str(project_id), str(operation_id))
            return {"uri": UI_URI, "mime_type": MIME, "html": APP_HTML, "sha256": APP_SHA256,
                    "surface_id": surface_id(row, actor, version, session_hash), "snapshot": review_snapshot(row)}

    @app.get(ROUTE)
    def no_stream(workspace_id: str, project_id: UUID, operation_id: UUID, request: Request):
        with factory.begin() as session:
            lock_membership_workspace(session, workspace_id)
            row, actor, version, browser = _app_access(session, request, workspace_id,
                                                       str(project_id), str(operation_id))
            _check(session, _session_header(request, required=True), _scope(row, actor, version, browser, request))
        return Response(status_code=405, headers={"Allow": "POST, DELETE", "Cache-Control": "no-store"})

    @app.delete(ROUTE)
    def end(workspace_id: str, project_id: UUID, operation_id: UUID, request: Request):
        with factory.begin() as session:
            lock_membership_workspace(session, workspace_id)
            row, actor, version, browser = _app_access(session, request, workspace_id,
                                                       str(project_id), str(operation_id))
            _end(session, _session_header(request, required=True), _scope(row, actor, version, browser, request))
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post(ROUTE)
    async def receive(workspace_id: str, project_id: UUID, operation_id: UUID, request: Request):
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json" or request.headers.get("content-encoding", "identity").lower() != "identity":
            raise HTTPException(415, "Send one uncompressed JSON-RPC message")
        accepted = {part.split(";", 1)[0].strip().lower()
                    for value in request.headers.getlist("accept") for part in value.split(",")}
        if not {"application/json", "text/event-stream"}.issubset(accepted):
            raise HTTPException(406, "MCP requires JSON and SSE Accept types")
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_REQUEST_BYTES:
                raise HTTPException(413, "MCP App request exceeds limit")
            raw.extend(part)
        try:
            request_id, method, params = _parse(bytes(raw))
        except RpcError as exc:
            return _error(None, exc.code, exc.message, 400)
        versions = request.headers.getlist("mcp-protocol-version")
        if (len(versions) > 1 or versions and versions[0] != PROTOCOL
                or method != "initialize" and versions != [PROTOCOL]):
            raise HTTPException(400, "Unsupported or missing MCP protocol version")
        if request_id is None and method != "notifications/initialized":
            return _error(None, -32600, "Unsupported notification", 400)
        key = _session_header(request, required=method != "initialize")
        return await run_in_threadpool(_dispatch, factory, request, workspace_id,
                                       str(project_id), str(operation_id), key, request_id, method, params)
