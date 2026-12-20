"""Explicit reviewed A2A peer observation, not outbound work admission.

Only fixed HTTPS card/status endpoints are contacted. Dedicated same-issuer
service tokens are verified for their exact distinct downstream audience and
principal. Remote bytes remain in API-only quarantine and never become native
evidence, instructions, or automatically fetched artifact URLs.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import timezone
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from agentic_company.a2a_observation_models import A2AObservationRow
from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import write_actor
from agentic_company.m6_cloudevents import strict_json
from agentic_company.managed_identity import _audit
from agentic_company.model_connections import validate_url
from agentic_company.oidc import InvalidIdentity, OIDCUnavailable
from agentic_company.project_scope import ProjectScopeError, require_project_executor
from agentic_company.provider_egress import ProviderEgressError, _request_https
from agentic_company.secrets import read_secret
from agentic_company.service_identity import SERVICE_SCOPE, TOKEN_MAX_SECONDS, _task_scope

BASE = "/api/workspaces/{workspace_id}/interop/a2a/peers"
LIMIT = 65536
MAX_OBSERVATIONS = 64
STATES = {"submitted", "working", "input-required", "completed", "canceled",
          "failed", "rejected", "auth-required", "unknown"}


class Peer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    project_id: UUID
    task_id: UUID
    endpoint: str = Field(max_length=440)
    card_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    remote_task_id: UUID
    remote_context_id: UUID
    audience: str = Field(min_length=1, max_length=255)
    client_id: str = Field(min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=255)
    token_secret: str = Field(pattern=r"^AGENTIC_A2A_TOKEN_[A-Z0-9_]{1,64}$")

    @field_validator("endpoint")
    @classmethod
    def endpoint_valid(cls, value):
        if (validate_url(value) != value or not value.isascii()
                or not urlsplit(value).path or "//" in urlsplit(value).path
                or "%" in value or any(part in {".", ".."} for part in urlsplit(value).path.split("/"))):
            raise ValueError("Invalid exact peer endpoint")
        return value


class Observe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    expected_peer_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_task_version: int = Field(strict=True, ge=1)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _pin(peer):
    return _sha(canonical_json(peer.model_dump(mode="json")))


def _peers():
    try:
        raw = os.getenv("AGENTIC_COMPANY_A2A_PEERS", "[]")
        if len(raw.encode("utf-8")) > 65536:
            raise ValueError()
        value = strict_json(raw)
        if not isinstance(value, list) or len(value) > 32:
            raise ValueError()
        peers = [Peer.model_validate(item) for item in value]
        index = {(str(item.workspace_id), item.name): item for item in peers}
        if len(index) != len(peers) or len({item.token_secret for item in peers}) != len(peers):
            raise ValueError()
        return index
    except (ValueError, UnicodeError, TypeError, RecursionError):
        raise HTTPException(503, "A2A peer configuration unavailable") from None


def _peer(wid, name):
    item = _peers().get((wid, name))
    if item is None:
        raise HTTPException(404, "Peer unavailable")
    return item


def _scope(session, request, wid, peer, expected_version):
    security = request.app.state.security
    if not security.enabled:
        raise HTTPException(403, "Human OIDC authorization required")
    actor = write_actor(session, request, wid, "admin")
    try:
        membership = require_project_executor(session, wid, str(peer.project_id), actor)
        task = _task_scope(session, wid, str(peer.project_id), str(peer.task_id))
    except ProjectScopeError:
        raise HTTPException(403, "Project execution authority required") from None
    if task.version != expected_version:
        raise HTTPException(409, "Native Task version changed")
    return actor, membership.version


def _token(security, peer):
    if peer.audience in {security.settings.audience, security.settings.client_id,
                         security.settings.service_audience}:
        raise HTTPException(409, "Distinct downstream peer audience required")
    try:
        token = read_secret(peer.token_secret)
        if not token or len(token) > 16384 or any(not 33 <= ord(ch) <= 126 for ch in token):
            raise ValueError()
        claims = security.provider.verify(token, audience=peer.audience, required_scope=SERVICE_SCOPE)
        now = int(time.time())
        iat, exp = claims.get("iat"), claims.get("exp")
        if (claims.get("aud") not in (peer.audience, [peer.audience])
                or claims.get("azp") != peer.client_id or claims.get("sub") != peer.subject
                or claims.get("agentic_principal_type") != "service"
                or type(iat) is not int or type(exp) is not int
                or iat > now + 5 or not now < exp <= iat + TOKEN_MAX_SECONDS
                or now - iat >= TOKEN_MAX_SECONDS):
            raise ValueError()
        return token
    except (InvalidIdentity, OIDCUnavailable, RuntimeError, ValueError, UnicodeError):
        raise HTTPException(503, "Dedicated peer credential unavailable") from None


def _exchange(peer, token, method, suffix, payload=None):
    target = urlsplit(peer.endpoint)
    data, _ = _request_https(target.hostname, target.path + suffix, method,
        canonical_json(payload) if payload is not None else None,
        {"Authorization": "Bearer " + token, "Content-Type": "application/json",
         "Accept": "application/json", "Accept-Encoding": "identity"},
        5, LIMIT, frozenset({"application/json"}))
    return data


def _observe(security, peer, rpc_id):
    # Never use a URL supplied by the card, or forward the initiating bearer.
    try:
        token = _token(security, peer)
        card = strict_json(_exchange(peer, token, "GET", "/agent-card"))
        if (not isinstance(card, dict) or card.get("protocolVersion") != "0.3.0"
                or card.get("url") != peer.endpoint or card.get("preferredTransport") != "JSONRPC"
                or not isinstance(card.get("capabilities"), dict)
                or _sha(canonical_json(card)) != peer.card_sha256):
            raise ValueError("Peer card identity changed")
        raw = _exchange(peer, token, "POST", "", {"jsonrpc": "2.0", "id": rpc_id,
             "method": "tasks/get", "params": {"id": str(peer.remote_task_id), "historyLength": 0}})
        response = strict_json(raw)
        if (not isinstance(response, dict) or set(response) != {"jsonrpc", "id", "result"}
                or response["jsonrpc"] != "2.0" or response["id"] != rpc_id):
            raise ValueError("Invalid RPC envelope")
        task = response["result"]
        if (not isinstance(task, dict) or task.get("kind") != "task"
                or task.get("id") != str(peer.remote_task_id)
                or task.get("contextId") != str(peer.remote_context_id)
                or task.get("history") not in (None, [])):
            raise ValueError("Wrong remote Task")
        status = task.get("status")
        state = status.get("state") if isinstance(status, dict) else None
        artifacts = task.get("artifacts", [])
        if (not isinstance(state, str) or state not in STATES
                or not isinstance(artifacts, list) or len(artifacts) > 16
                or any(not isinstance(item, dict) or not isinstance(item.get("artifactId"), str)
                       or not 1 <= len(item["artifactId"]) <= 128 for item in artifacts)
                or len({item["artifactId"] for item in artifacts}) != len(artifacts)):
            raise ValueError("Invalid remote status")
        # No artifact data is interpreted, rendered, downloaded or trusted.
        return raw, state, len(artifacts)
    except (ProviderEgressError, ValueError, UnicodeError, RecursionError, TypeError):
        raise HTTPException(502, "Peer identity or bounded status exchange unavailable") from None


def _receipt(row):
    if (len(row.response_bytes) != row.size_bytes or _sha(row.response_bytes) != row.response_sha256
            or row.remote_state not in STATES or not 0 <= row.artifact_count <= 16):
        raise HTTPException(409, "Quarantine receipt integrity failed")
    stamp = row.created_at
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return {"id": row.id, "peer": row.peer, "peer_sha256": row.peer_sha256,
            "task_id": row.task_id, "remote_reported_state": row.remote_state,
            "response_sha256": row.response_sha256, "size_bytes": row.size_bytes,
            "quarantined_artifact_count": row.artifact_count, "quarantined": True,
            "native_completion_verified": False, "created_at": stamp.astimezone(timezone.utc)}


def register_a2a_peer_routes(app, factory):
    @app.get(BASE)
    def peers(workspace_id: str, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        if not request.app.state.security.enabled:
            raise HTTPException(403, "Human OIDC authorization required")
        with factory() as session:
            actor = write_actor(session, request, workspace_id, "admin")
            items = []
            for (wid, _), peer in sorted(_peers().items()):
                if wid != workspace_id:
                    continue
                try:
                    require_project_executor(session, wid, str(peer.project_id), actor)
                    task = _task_scope(session, wid, str(peer.project_id), str(peer.task_id))
                except (HTTPException, ProjectScopeError):
                    continue
                items.append({"name": peer.name, "peer_sha256": _pin(peer),
                              "task_id": task.id, "task_version": task.version,
                              "operation": "tasks/get", "execution_authority": False})
            return {"items": items}

    @app.post(BASE + "/{name}/observe", status_code=201)
    def observe(workspace_id: str, name: str, payload: Observe, request: Request):
        peer = _peer(workspace_id, name)
        pin = _pin(peer)
        if pin != payload.expected_peer_sha256:
            raise HTTPException(409, "Review the exact current peer binding")
        request_id = str(payload.request_id)
        request_sha = _sha(canonical_json({"peer_sha256": pin, "request": payload.model_dump(mode="json")}))
        def prior(session, actor):
            row = session.scalar(select(A2AObservationRow).where(
                A2AObservationRow.workspace_id == workspace_id, A2AObservationRow.request_id == request_id))
            if row is not None and (row.request_sha256 != request_sha or row.actor != actor):
                raise HTTPException(409, "Peer observation request identity changed")
            return row
        def capacity(session):
            count = session.scalar(select(func.count()).select_from(A2AObservationRow).where(
                A2AObservationRow.workspace_id == workspace_id))
            if count >= MAX_OBSERVATIONS:
                raise HTTPException(409, "Workspace peer quarantine capacity reached")
        # Do not keep a database transaction or membership lock across network.
        with factory.begin() as session:
            actor, authority_version = _scope(session, request, workspace_id, peer, payload.expected_task_version)
            found = prior(session, actor)
            if found:
                return _receipt(found)
            capacity(session)
        raw, state, artifact_count = _observe(request.app.state.security, peer, request_id)
        with factory.begin() as session:
            actor_after, version_after = _scope(session, request, workspace_id, peer, payload.expected_task_version)
            if (actor_after != actor or version_after != authority_version
                    or _pin(_peer(workspace_id, name)) != pin):
                raise HTTPException(409, "Peer observation authorization changed")
            found = prior(session, actor)
            if found:
                return _receipt(found)
            capacity(session)
            row = A2AObservationRow(id=str(uuid4()), workspace_id=workspace_id,
                project_id=str(peer.project_id), task_id=str(peer.task_id), request_id=request_id,
                request_sha256=request_sha, actor=actor, peer=name, peer_sha256=pin,
                remote_state=state, response_sha256=_sha(raw), size_bytes=len(raw),
                artifact_count=artifact_count, response_bytes=raw)
            session.add(row)
            session.flush()
            _audit(session, request, workspace_id, "a2a_peer_observation", actor,
                   {"task_id": row.task_id, "peer_sha256": row.peer_sha256,
                    "observation_id": row.id, "response_sha256": row.response_sha256})
            return _receipt(row)
