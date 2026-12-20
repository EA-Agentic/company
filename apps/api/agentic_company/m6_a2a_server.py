"""Private A2A 0.3.0 JSON-RPC status profile over exact native grants.

An operator publication binds one reviewed release, Agent and existing native
Task read grant. The profile neither admits new work nor grants cancellation.
No history or private task output is exposed; the artifact is a status snapshot.
"""
from __future__ import annotations

import hashlib
import json
import os
from uuid import UUID, NAMESPACE_URL, uuid5

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_releases import _release
from agentic_company.config_repository import RevisionRef, _scope_ref
from agentic_company.db import AgentProfileRow
from agentic_company.m6_service_mcp import RpcError, _parse, _error, _result, _grant
from agentic_company.managed_identity import _audit
from agentic_company.service_identity import (
    SERVICE_A2A, _task_scope, revalidate_credential_intent,
)

VERSION = "0.3.0"
MAX_BODY = 32768
MAX_PUBLICATIONS = 32


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID
    grant_id: UUID
    release_id: UUID
    manifest_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    agent_id: UUID


def _publications():
    from agentic_company.m6_service_mcp import _pairs
    try:
        raw = os.getenv("AGENTIC_COMPANY_A2A_PUBLICATIONS", "[]")
        if len(raw.encode("utf-8")) > 65536:
            raise ValueError()
        data = json.loads(raw, object_pairs_hook=_pairs)
        if not isinstance(data, list) or len(data) > MAX_PUBLICATIONS:
            raise ValueError()
        rows = [Publication.model_validate(item) for item in data]
        index = {(str(row.workspace_id), str(row.grant_id)): row for row in rows}
        if len(index) != len(rows):
            raise ValueError()
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise HTTPException(503, "A2A publication configuration unavailable") from None
    return index


def _configuration(wid, gid):
    item = _publications().get((wid, gid))
    if item is None:
        raise HTTPException(404, "A2A publication unavailable")
    return item


def _published(session, security, request, wid, gid):
    binding = _configuration(wid, gid)
    grant, intent, _, _ = _grant(session, security, request, wid, gid)
    if grant.operation != "project.task.read":
        raise HTTPException(404, "A2A task grant unavailable")
    task = _task_scope(session, wid, grant.project_id, grant.task_id)
    aid = str(binding.agent_id)
    if task.owner_agent_id != aid:
        raise HTTPException(409, "Published Agent no longer owns the granted Task")
    release, value = _release(session, wid, str(binding.release_id), security)
    if release.manifest_sha256 != binding.manifest_sha256:
        raise HTTPException(409, "Published release identity changed")
    matches = [entry["revision"] for entry in value["tree"]["entries"]
               if entry["revision"]["resource_kind"] == "agent"
               and entry["revision"]["resource_id"] == aid]
    if len(matches) != 1:
        raise HTTPException(409, "Agent absent from reviewed release")
    ref = RevisionRef.model_validate(matches[0])
    _, _, definition = _scope_ref(session, wid, ref)
    profile = session.get(AgentProfileRow, aid, populate_existing=True)
    if (not profile or not profile.enabled or profile.workspace_id != wid
            or profile.version != ref.revision_number or not definition.get("enabled")):
        raise HTTPException(409, "Published Agent revision is not current")
    return binding, grant, intent, task, ref


def _card(security, wid, gid, binding, ref):
    # No private profile prompts, descriptions, model configuration or data.
    endpoint = security.settings.public_url + SERVICE_A2A.format(workspace_id=wid, grant_id=gid)
    return {
        "protocolVersion": VERSION,
        "name": "Agentic Company scoped Task status",
        "description": "Authenticated status observation of one existing Task. No work admission or cancellation.",
        "url": endpoint, "preferredTransport": "JSONRPC",
        "version": binding.manifest_sha256,
        "capabilities": {"streaming": False, "pushNotifications": False, "stateTransitionHistory": False},
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [{"id": "native.task.status", "name": "Observe Task status",
                    "description": "Read the exact granted native Task without executing it.",
                    "tags": ["read-only", "task-status"]}],
        "securitySchemes": {"serviceBearer": {"type": "http", "scheme": "bearer",
                            "bearerFormat": "JWT",
                            "description": "Separate service audience: " + security.settings.service_audience}},
        "security": [{"serviceBearer": []}],
        "supportsAuthenticatedExtendedCard": False,
    }


def _snapshot(task, grant, ref):
    # Native reviewed/advisory or reported-done states do not prove an A2A
    # terminal successful delivery. Native active is admission, not proof
    # of execution. Preserve actual state as metadata instead of inventing it.
    state = {"pending": "submitted", "cancelled": "canceled",
             "active": "submitted", "review_ready": "input-required", "needs_changes": "input-required",
             "human_reported_done": "input-required"}.get(task.state, "unknown")
    context_id = str(uuid5(NAMESPACE_URL, "agentic-company:a2a-context:" + grant.id))
    data = {"native_task_id": task.id, "native_state": task.state,
            "native_version": task.version, "agent_revision": ref.revision_number,
            "artifact_kind": "status_snapshot", "completion_verified": False}
    digest = hashlib.sha256(canonical_json(data)).hexdigest()
    artifact_id = str(uuid5(NAMESPACE_URL, "agentic-company:a2a-status:" + grant.id + ":" + digest))
    return {"kind": "task", "id": task.id, "contextId": context_id,
            "status": {"state": state},
            "artifacts": [{"artifactId": artifact_id, "name": "Native Task status",
                           "parts": [{"kind": "data", "data": data}]}],
            "metadata": {"nativeSnapshotSha256": digest,
                         "nativeState": task.state, "nativeVersion": task.version}}


def _observe(security, request, wid, gid, request_id, method, params):
    try:
        with security.factory.begin() as session:
            binding, grant, intent, task, ref = _published(session, security, request, wid, gid)
            if method == "tasks/get":
                if (set(params) - {"id", "historyLength"} or params.get("id") != task.id
                        or "historyLength" in params and (type(params["historyLength"]) is not int
                            or not 0 <= params["historyLength"] <= 50)):
                    raise RpcError(-32001, "Task unavailable")
                result = _snapshot(task, grant, ref)
            elif method == "message/send":
                # A read-only message form, not arbitrary task admission.
                message = params.get("message")
                if (set(params) != {"message"} or not isinstance(message, dict)
                        or set(message) != {"kind", "role", "messageId", "taskId", "parts"}
                        or message["kind"] != "message" or message["role"] != "user"
                        or message["taskId"] != task.id or message["parts"] != [{"kind": "text", "text": "status"}]
                        or not isinstance(message["messageId"], str)
                        or not 1 <= len(message["messageId"]) <= 128
                        or not all(32 <= ord(ch) <= 126 for ch in message["messageId"])):
                    raise RpcError(-32602, "Only the exact granted Task status query is supported")
                result = _snapshot(task, grant, ref)
            elif method == "tasks/cancel":
                raise RpcError(-32002, "Read grant cannot cancel a Task")
            else:
                raise RpcError(-32601, "Method not found")
            revalidate_credential_intent(session, intent, security.settings)
            _audit(session, request, wid, "a2a_task_status_read", intent.service_principal_id,
                   {"grant_id": intent.grant_id, "version": intent.grant_version,
                    "task_id": task.id, "release_id": str(binding.release_id),
                    "manifest_sha256": binding.manifest_sha256})
        return _result(request_id, result)
    except RpcError as exc:
        return _error(request_id, exc.code, exc.message)


def register_service_a2a_routes(app, security):
    @app.get(SERVICE_A2A + "/agent-card")
    def agent_card(workspace_id: UUID, grant_id: UUID, request: Request):
        wid, gid = str(workspace_id), str(grant_id)
        with security.factory.begin() as session:
            binding, _, intent, _, ref = _published(session, security, request, wid, gid)
            value = _card(security, wid, gid, binding, ref)
            revalidate_credential_intent(session, intent, security.settings)
        from fastapi.responses import JSONResponse
        return JSONResponse(value, headers={"Cache-Control": "no-store"})

    @app.post(SERVICE_A2A)
    async def a2a_rpc(workspace_id: UUID, grant_id: UUID, request: Request):
        if (request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json"
                or request.headers.get("content-encoding", "identity").lower() != "identity"):
            raise HTTPException(415, "Send one uncompressed A2A JSON-RPC request")
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_BODY:
                raise HTTPException(413, "A2A message exceeds limit")
            raw.extend(part)
        try:
            request_id, method, params = _parse(bytes(raw))
            if request_id is None:
                raise RpcError(-32600, "Expected request ID")
        except RpcError as exc:
            return _error(None, exc.code, exc.message, 400)
        return await run_in_threadpool(_observe, security, request, str(workspace_id),
                                       str(grant_id), request_id, method, params)
