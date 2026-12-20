"""Import preview for a deliberately narrow OpenAPI 3.1 public GET operation.

No document/remote reference is fetched and no authority is created. The
reviewed exact URL is handed to the existing native HTTP read grant workflow.
"""
from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from agentic_company.db import WorkspaceRow
from agentic_company.m6_cloudevents import strict_json
from agentic_company.tool_registry import approved_http_urls

MAX_DOCUMENT = 65536
PATH = re.compile(r"^/[A-Za-z0-9._~/-]{0,350}$")
MEDIA = frozenset({"text/plain", "text/markdown", "text/html", "text/csv"})
OP_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,119}$")


def _safe_tree(value):
    """Bound nesting and forbid remote and local reference resolution."""
    nodes = [(value, 0)]
    count = 0
    while nodes:
        obj, depth = nodes.pop()
        count += 1
        if depth > 20 or count > 4096:
            raise ValueError("OpenAPI document exceeds structure limit")
        if isinstance(obj, dict):
            if {"$ref", "$dynamicRef", "$recursiveRef"} & set(obj):
                raise ValueError("References are unsupported")
            nodes.extend((item, depth + 1) for item in obj.values())
        elif isinstance(obj, list):
            nodes.extend((item, depth + 1) for item in obj)


def preview_operation(raw, path):
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > MAX_DOCUMENT:
        raise ValueError("Invalid bounded OpenAPI document")
    doc = strict_json(raw)
    _safe_tree(doc)
    if (not isinstance(doc, dict) or doc.get("openapi") not in {"3.1.0", "3.1.1"}
            or not PATH.fullmatch(path) or "//" in path or
            any(segment in {".", ".."} for segment in path.split("/"))):
        raise ValueError("Only static OpenAPI 3.1 GET paths are supported")
    servers = doc.get("servers")
    if (not isinstance(servers, list) or len(servers) != 1
            or not isinstance(servers[0], dict) or set(servers[0]) - {"url", "description"}
            or not isinstance(servers[0].get("url"), str)):
        raise ValueError("One exact static server URL is required")
    base = servers[0]["url"]
    parts = urlsplit(base)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment or not base.isascii() or any(ord(c) <= 32 for c in base)
            or not PATH.fullmatch(parts.path or "/") or "//" in parts.path
            or any(segment in {".", ".."} for segment in parts.path.split("/"))):
        raise ValueError("Unsupported server URL")
    paths = doc.get("paths")
    item = paths.get(path) if isinstance(paths, dict) else None
    get = item.get("get") if isinstance(item, dict) else None
    if not isinstance(get, dict):
        raise ValueError("GET operation unavailable")
    if (item.get("parameters", []) != [] or get.get("parameters", []) != []
            or "requestBody" in get or "servers" in get or "servers" in item
            or get.get("security", doc.get("security", [])) != []
            or get.get("callbacks") or get.get("deprecated") is True
            or "webhooks" in doc or "callbacks" in item):
        raise ValueError("Authenticated, parameterized or dynamic operations are unsupported")
    op_id = get.get("operationId")
    if not isinstance(op_id, str) or not OP_ID.fullmatch(op_id):
        raise ValueError("Stable operationId is required")
    methods = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
    if any(other.get("operationId") == op_id
           for other_path, path_item in paths.items() if isinstance(path_item, dict)
           for method, other in path_item.items()
           if method in methods and isinstance(other, dict)
           and (other_path, method) != (path, "get")):
        raise ValueError("Ambiguous operationId")
    responses = get.get("responses")
    success = responses.get("200") if isinstance(responses, dict) else None
    media = success.get("content") if isinstance(success, dict) else None
    if not isinstance(media, dict) or not media or not set(media).issubset(MEDIA):
        raise ValueError("A supported public text response is required")
    url = base.rstrip("/") + path
    if url not in approved_http_urls():
        raise ValueError("Exact URL is not operator approved")
    identity = {"document_sha256": hashlib.sha256(raw).hexdigest(),
                "operation_id": op_id, "method": "GET", "path": path,
                "url": url, "response_media_types": sorted(media)}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {**identity, "preview_sha256": digest, "tool_key": "http.read",
            "grant_input": {"tool_key": "http.read", "approved_url": url},
            "execution_authority": False}


def register_openapi_routes(app, factory):
    @app.post("/api/workspaces/{workspace_id}/interop/openapi/preview")
    async def preview(workspace_id: str, request: Request, path: str):
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, "Send one OpenAPI JSON document")
        if request.headers.get("content-encoding", "identity").lower() != "identity":
            raise HTTPException(415, "Compressed documents are unsupported")
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_DOCUMENT:
                raise HTTPException(413, "OpenAPI document exceeds limit")
            raw.extend(part)
        def resolve():
            with factory() as session:
                workspace = session.get(WorkspaceRow, workspace_id)
                if not workspace or workspace.archived_at is not None:
                    raise HTTPException(404, "Workspace unavailable")
            try:
                return preview_operation(bytes(raw), path)
            except (ValueError, UnicodeError, RecursionError, TypeError):
                raise HTTPException(422, "Unsupported OpenAPI operation or URL") from None
        result = await run_in_threadpool(resolve)
        from fastapi.responses import JSONResponse
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
