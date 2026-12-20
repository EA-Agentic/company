"""A2UI v0.9.1 fixed native staging review surface.

Only a server-authored allowlisted component tree and one exact preview action
are supported. The action cannot approve, queue, dispatch or reconcile work.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.conversations import principal
from agentic_company.external_operation_models import ExternalOperationRow
from agentic_company.external_operations import OperationError, actor_version, verify_scope
from agentic_company.security import allowed

OPERATION = "/api/workspaces/{workspace_id}/projects/{project_id}/external-operations/{operation_id}"
A2UI = OPERATION + "/a2ui"
CATALOG = "https://a2ui.org/specification/v0_9_1/catalogs/basic/catalog.json"
VERSION = "v0.9.1"
ACTION = "prepare_native_review"
SHA = r"^[a-f0-9]{64}$"


class ReviewContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID
    expected_version: int = Field(strict=True, ge=1)
    proposal_sha256: str = Field(pattern=SHA)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Literal["prepare_native_review"]
    surfaceId: str = Field(pattern=r"^review-[a-f0-9]{64}$")
    sourceComponentId: Literal["prepare"]
    timestamp: datetime
    context: ReviewContext

    @field_validator("timestamp", mode="before")
    @classmethod
    def timestamp_text(cls, value):
        if (not isinstance(value, str) or not 1 <= len(value) <= 64
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})", value)):
            raise ValueError("Bounded ISO timestamp required")
        return value


class ActionMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["v0.9.1"]
    action: Action


def current_review(session, request, wid, pid, oid):
    security = request.app.state.security
    actor = principal(request)
    session_hash = None
    if security.enabled:
        who = security.resolve(request)
        if who is None or who.id != actor or not allowed(security.role(wid, who), "POST", A2UI + "/action"):
            raise HTTPException(403, "Current native reviewer required")
        session_hash = who.session_hash
    try:
        version = actor_version(session, wid, pid, actor, "review", secured=security.enabled)
    except OperationError:
        raise HTTPException(403, "Current Project review authority required") from None
    row = session.get(ExternalOperationRow, oid, populate_existing=True)
    if row is None or row.workspace_id != wid or row.project_id != pid:
        raise HTTPException(404, "Native operation unavailable")
    if row.state != "proposed" or (security.enabled and row.proposer == actor):
        raise HTTPException(409, "An independent current proposal review is required")
    try:
        verify_scope(session, row)
        if actor_version(session, wid, pid, row.proposer, "edit", secured=security.enabled) != row.proposer_version:
            raise OperationError("OPERATION_ACTOR_CHANGED")
    except OperationError:
        raise HTTPException(409, "Native proposal or authority changed") from None
    return row, actor, version, session_hash


def review_context(row):
    return {"operation_id": row.id, "expected_version": row.version, "proposal_sha256": row.proposal_sha256}


def review_snapshot(row):
    return {**review_context(row), "state": row.state, "tool_key": row.tool_key,
            "origin": row.origin, "environment_version": row.environment_version,
            "resource_id": row.resource_id, "expected_revision": row.expected_revision,
            "proposed_value": row.label, "approved_or_dispatched": False}


def surface_id(row, actor, reviewer_version, session_hash=None):
    data = {"workspace_id": row.workspace_id, "project_id": row.project_id,
            "actor": actor, "reviewer_version": reviewer_version, **review_context(row)}
    if session_hash is not None:
        data["browser_session"] = session_hash
    return "review-" + hashlib.sha256(canonical_json(data)).hexdigest()


def surface(row, actor, reviewer_version, session_hash=None):
    sid = surface_id(row, actor, reviewer_version, session_hash)
    nodes = [
        {"id": "root", "component": "Column",
         "children": ["title", "target", "resource", "value", "digest", "prepare", "boundary"]},
        {"id": "title", "component": "Text", "text": "Review exact Staging proposal", "variant": "h3"},
        {"id": "target", "component": "Text", "text": "Target: " + row.origin},
        {"id": "resource", "component": "Text", "text": "Draft " + row.resource_id + " · revision " + str(row.expected_revision)},
        {"id": "value", "component": "Text", "text": "Proposed value: " + row.label},
        {"id": "digest", "component": "Text", "text": "Proposal SHA-256: " + row.proposal_sha256},
        {"id": "prepare-label", "component": "Text", "text": "Prepare native review"},
        {"id": "prepare", "component": "Button", "child": "prepare-label",
         "action": {"event": {"name": ACTION, "context": review_context(row)}}},
        {"id": "boundary", "component": "Text", "text": "Preparation does not approve or dispatch this effect."},
    ]
    return {"messages": [
        {"version": VERSION, "createSurface": {"surfaceId": sid, "catalogId": CATALOG, "sendDataModel": False}},
        {"version": VERSION, "updateComponents": {"surfaceId": sid, "components": nodes}},
    ], "snapshot": review_snapshot(row)}


def prepare(row, expected):
    if expected != review_context(row):
        raise HTTPException(409, "Review the exact current proposal")
    return {**expected, "review_ready": True, "approved_or_dispatched": False,
            "native_confirmation_required": True}


def register_a2ui_routes(app, factory):
    @app.get(A2UI)
    def inspect(workspace_id: str, project_id: UUID, operation_id: UUID,
                request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            row, actor, version, session_hash = current_review(session, request, workspace_id,
                                                   str(project_id), str(operation_id))
            return surface(row, actor, version, session_hash)

    @app.post(A2UI + "/action")
    def action(workspace_id: str, project_id: UUID, operation_id: UUID,
               payload: ActionMessage, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        when = payload.action.timestamp
        if when.tzinfo is None or abs((datetime.now(timezone.utc) - when).total_seconds()) > 300:
            raise HTTPException(409, "Review action timestamp expired")
        with factory() as session:
            row, actor, version, session_hash = current_review(session, request, workspace_id,
                                                   str(project_id), str(operation_id))
            if payload.action.surfaceId != surface_id(row, actor, version, session_hash):
                raise HTTPException(409, "Review surface changed")
            return prepare(row, payload.action.context.model_dump(mode="json"))
