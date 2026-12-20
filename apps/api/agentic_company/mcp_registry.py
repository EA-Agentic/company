"""Workspace-admin registry and bounded discovery of approved MCP tools."""
import hashlib
import json
import math
import re
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from agentic_company.db import McpServerRow
from agentic_company.provider_egress import ProviderEgressError, _request_https
from agentic_company.release import API_VERSION
from agentic_company.tool_registry import approved_https_urls

BASE = '/api/workspaces/{workspace_id}/mcp-servers'
PROTOCOL = '2025-11-25'
RESPONSE_LIMIT = 64 * 1024
TOOL_NAME = re.compile(r'^[A-Za-z0-9_.-]{1,128}$')


class NewServer(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    endpoint: str = Field(min_length=9, max_length=500)


class Revision(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    expected_version: int = Field(ge=1)


class ServerState(Revision):
    enabled: bool


def approved_endpoints():
    return approved_https_urls('AGENTIC_COMPANY_APPROVED_MCP_URLS')


def sse_endpoint(endpoint):
    """Finite POST SSE is an additional explicitly approved transport."""
    return endpoint in (approved_endpoints()
                        & approved_https_urls("AGENTIC_COMPANY_MCP_SSE_URLS"))


def response_types(use_sse):
    return frozenset({"application/json", "text/event-stream"} if use_sse else {"application/json"})


def _strict_pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("MCP_RESPONSE_DUPLICATE_KEY")
        value[key] = item
    return value


def _invalid_constant(_value):
    raise ValueError("MCP_RESPONSE_INVALID_CONSTANT")


def _finite_float(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("MCP_RESPONSE_INVALID_CONSTANT")
    return parsed


def _finite_sse(raw):
    """Accept only a completed POST response containing one message event.

    The transport already enforces a size limit and one deadline. No GET
    stream, resume, server request/notification, or retry is supported. A
    partial/truncated event is never consumed as a response.
    """
    message = None
    data = []
    event_type = None
    seen_id = False
    source = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    lines = source.split("\n")
    if source.endswith("\n"):
        lines.pop()  # A single final line ending is not an event separator.
    for line in lines:
        if not line:
            if data:
                if message is not None or event_type not in (None, "message"):
                    raise ValueError("MCP_SSE_UNSUPPORTED")
                message = "\n".join(data)
            data, event_type, seen_id = [], None, False
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "data":
            data.append(value)
        elif field == "event" and event_type is None:
            event_type = value
        elif field == "id" and not seen_id:
            # A bounded event ID may be present, but is never used for resume.
            if not 1 <= len(value) <= 256 or any(ord(ch) < 33 or ord(ch) > 126 for ch in value):
                raise ValueError("MCP_SSE_UNSUPPORTED")
            seen_id = True
        else:
            raise ValueError("MCP_SSE_UNSUPPORTED")
    if message is None or data or event_type is not None or seen_id or not source.endswith("\n"):
        raise ValueError("MCP_SSE_INCOMPLETE")
    return message


def parse_rpc_response(raw, media_type, status, request_id, *, allow_sse):
    if status != 200 or not isinstance(raw, bytes) or len(raw) > RESPONSE_LIMIT:
        raise ValueError("MCP_RESPONSE_STATUS_INVALID")
    if media_type == "application/json":
        value = raw.decode("utf-8")
    elif media_type == "text/event-stream" and allow_sse:
        value = _finite_sse(raw)
    else:
        raise ValueError("MCP_RESPONSE_MEDIA_UNSUPPORTED")
    response = json.loads(value, object_pairs_hook=_strict_pairs,
                          parse_constant=_invalid_constant, parse_float=_finite_float)
    if (not isinstance(response, dict) or set(response) != {"jsonrpc", "id", "result"}
            or response.get("jsonrpc") != "2.0"
            or type(response.get("id")) is not int or response["id"] != request_id
            or not isinstance(response.get("result"), dict)):
        raise ValueError("MCP_RESPONSE_INVALID")
    # Reject unpaired Unicode escapes before they can enter a persisted
    # catalog, a native receipt, or a model context.
    json.dumps(response["result"], ensure_ascii=False, allow_nan=False).encode("utf-8")
    return response["result"]


def mcp_request(endpoint, method, params, request_id, *, initialized=False):
    if endpoint not in approved_endpoints():
        raise ValueError('MCP_ENDPOINT_UNAPPROVED')
    target = urlsplit(endpoint)
    payload = {'jsonrpc':'2.0', 'method':method, 'params':params}
    if request_id is not None:
        payload['id'] = request_id
    headers = {'Accept':'application/json, text/event-stream', 'Content-Type':'application/json',
               'Accept-Encoding':'identity'}
    if initialized:
        headers['MCP-Protocol-Version'] = PROTOCOL
    metadata = {}
    allow_sse = sse_endpoint(endpoint)
    raw, media_type = _request_https(target.hostname, target.path or '/', 'POST', json.dumps(payload).encode(),
        headers, 5, RESPONSE_LIMIT, None if request_id is None else response_types(allow_sse), metadata=metadata)
    if endpoint not in approved_endpoints() or sse_endpoint(endpoint) != allow_sse:
        raise ValueError('MCP_TRANSPORT_APPROVAL_CHANGED')
    if metadata.get('session_id') is not None:
        raise ValueError('MCP_STATEFUL_SESSION_UNSUPPORTED')
    if request_id is None:
        if raw or metadata.get('status') != 202:
            raise ValueError('MCP_NOTIFICATION_REJECTED')
        return None
    return parse_rpc_response(raw, media_type, metadata.get("status"), request_id, allow_sse=allow_sse)


def discover_catalog(endpoint):
    from agentic_company.m6_mcp_session import stateful_endpoint, stateful_catalog
    stateful, allow_sse = stateful_endpoint(endpoint), sse_endpoint(endpoint)
    if stateful:
        with stateful_catalog(endpoint) as (catalog, _client):
            result = catalog
        if not stateful_endpoint(endpoint) or sse_endpoint(endpoint) != allow_sse:
            raise ValueError('MCP_TRANSPORT_APPROVAL_CHANGED')
        return result
    initial = mcp_request(endpoint, 'initialize', {'protocolVersion':PROTOCOL, 'capabilities':{},
        'clientInfo':{'name':'Agentic Company','version':API_VERSION}}, 1)
    if (initial.get('protocolVersion') != PROTOCOL or not isinstance(initial.get('capabilities'), dict)
            or not isinstance(initial['capabilities'].get('tools'), dict)):
        raise ValueError('MCP_CAPABILITIES_UNSUPPORTED')
    mcp_request(endpoint, 'notifications/initialized', {}, None, initialized=True)
    catalog = read_catalog_pages(lambda params, request_id:
        mcp_request(endpoint, 'tools/list', params, request_id, initialized=True))
    if stateful_endpoint(endpoint) or sse_endpoint(endpoint) != allow_sse:
        raise ValueError('MCP_TRANSPORT_APPROVAL_CHANGED')
    return catalog


def read_catalog_pages(read_page):
    """Build a bounded catalog before publishing or comparing its digest."""
    tools = []
    seen = set()
    params = {}
    # ID 3 is reserved for tools/call on the same initialized transport.
    for request_id in (2, 4, 5, 6):
        page = read_page(params, request_id)
        entries = page.get('tools')
        if not isinstance(entries, list) or len(tools) + len(entries) > 32:
            raise ValueError('MCP_CATALOG_LIMIT')
        tools.extend(entries)
        if 'nextCursor' not in page:
            catalog = catalog_json({'tools': tools})
            if len(catalog.encode('utf-8')) > RESPONSE_LIMIT:
                raise ValueError('MCP_CATALOG_LIMIT')
            return catalog
        cursor = page['nextCursor']
        if not isinstance(cursor, str) or not cursor or len(cursor.encode('utf-8')) > 1024 or cursor in seen:
            raise ValueError('MCP_CATALOG_CURSOR_INVALID')
        seen.add(cursor)
        params = {'cursor': cursor}
    raise ValueError('MCP_CATALOG_LIMIT')


def catalog_json(found):
    tools = found.get('tools')
    if found.get('nextCursor') or not isinstance(tools, list) or len(tools) > 32:
        raise ValueError('MCP_CATALOG_LIMIT')
    catalog = {}
    for tool in tools:
        if not isinstance(tool, dict):
            raise ValueError('MCP_CATALOG_INVALID')
        name, description, schema = tool.get('name'), tool.get('description', ''), tool.get('inputSchema')
        if (not isinstance(name, str) or not TOOL_NAME.fullmatch(name) or name in catalog
                or not isinstance(description, str) or len(description) > 1000 or
                not isinstance(schema, dict) or schema.get('type') != 'object'):
            raise ValueError('MCP_CATALOG_INVALID')
        catalog[name] = {'name':name, 'description':description, 'input_schema':schema}
    return json.dumps([catalog[name] for name in sorted(catalog)], sort_keys=True, separators=(',', ':'), allow_nan=False)


def server_view(server):
    return {'id': server.id, 'name': server.name, 'endpoint': server.endpoint, 'enabled': server.enabled,
        'approved': server.endpoint in approved_endpoints(), 'version': server.version,
        'catalog_sha256': server.catalog_sha256, 'tools': json.loads(server.catalog_json) if server.catalog_json else []}


def register_mcp_routes(app, factory):
    def current(session, workspace_id, server_id, expected_version, *, lock=False):
        query = select(McpServerRow).where(McpServerRow.workspace_id == workspace_id, McpServerRow.id == str(server_id))
        row = session.scalar(query.with_for_update() if lock else query)
        if not row:
            raise HTTPException(404, 'MCP server not found')
        if row.version != expected_version:
            raise HTTPException(409, 'MCP registration changed. Refresh before retrying.')
        return row

    @app.get(BASE)
    def list_servers(workspace_id: str, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        with factory() as session:
            return [server_view(server) for server in session.scalars(select(McpServerRow).where(
                McpServerRow.workspace_id == workspace_id).order_by(McpServerRow.name, McpServerRow.id))]

    @app.post(BASE, status_code=201)
    def add_server(workspace_id: str, payload: NewServer, request: Request):
        if payload.endpoint not in approved_endpoints():
            raise HTTPException(422, 'An operator must approve this exact HTTPS MCP endpoint')
        try:
            with factory.begin() as session:
                from agentic_company.config_repository import write_actor
                write_actor(session, request, workspace_id, 'admin')
                if payload.endpoint not in approved_endpoints():
                    raise HTTPException(409, 'The endpoint approval expired')
                server = McpServerRow(workspace_id=workspace_id, name=payload.name, endpoint=payload.endpoint)
                session.add(server)
                session.flush()
                return server_view(server)
        except IntegrityError:
            raise HTTPException(409, 'This MCP endpoint is already registered') from None

    @app.patch(BASE + '/{server_id}')
    def set_state(workspace_id: str, server_id: UUID, payload: ServerState, request: Request):
        from agentic_company.config_repository import write_actor
        with factory.begin() as session:
            write_actor(session, request, workspace_id, "admin")
            server = current(session, workspace_id, server_id, payload.expected_version, lock=True)
            if payload.enabled and server.endpoint not in approved_endpoints():
                raise HTTPException(409, 'The endpoint approval expired')
            if server.enabled != payload.enabled:
                server.enabled = payload.enabled
                server.version += 1
            return server_view(server)

    @app.post(BASE + '/{server_id}/discover')
    def refresh_catalog(workspace_id: str, server_id: UUID, payload: Revision, request: Request):
        from agentic_company.config_repository import write_actor
        with factory.begin() as session:
            write_actor(session, request, workspace_id, "admin")
            server = current(session, workspace_id, server_id, payload.expected_version)
            if not server.enabled or server.endpoint not in approved_endpoints():
                raise HTTPException(409, 'Enable an approved endpoint before discovery')
            endpoint = server.endpoint
        try:
            catalog = discover_catalog(endpoint)
        except (ProviderEgressError, ValueError, TypeError, RecursionError):
            raise HTTPException(502, 'The MCP server did not provide a supported approved JSON tool catalog') from None
        with factory.begin() as session:
            write_actor(session, request, workspace_id, 'admin')
            server = current(session, workspace_id, server_id, payload.expected_version, lock=True)
            if (not server.enabled or endpoint != server.endpoint or endpoint not in approved_endpoints()):
                raise HTTPException(409, 'MCP endpoint changed during discovery')
            digest = hashlib.sha256(catalog.encode()).hexdigest()
            if server.catalog_sha256 != digest:
                server.catalog_json = catalog
                server.catalog_sha256 = digest
                server.version += 1
            return server_view(server)
