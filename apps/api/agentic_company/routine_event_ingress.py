"""Authenticated, bounded event ingress and durable reviewed occurrence intents.

Intents never authorize provider dispatch. Only an operator-configured source
may choose its server-bound routine; untrusted event data cannot choose tools.
"""
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import and_, func, or_, select

from agentic_company.goal_schedules import as_utc
from agentic_company.config_repository import Identifier, Digest, digest, write_actor
from agentic_company.m6_cloudevents import checked_source, parse_event, strict_json
from agentic_company.db import WorkspaceRow
from agentic_company.routine_models import RoutineOccurrenceRow, RoutineEventRow
from agentic_company.routine_scheduler import due_slot
from agentic_company.routines import _routine, _version, _owner_live, _snapshot
from agentic_company.security_models import WorkspaceMemberRow
from agentic_company.security import principal_id
from agentic_company.workspace_invitations import lock_membership_workspace

MAX_BODY = 8192
MAX_AGE = 300


class EventBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: Identifier
    routine_id: Identifier
    generation: int = Field(strict=True, ge=1)
    version_sha256: Digest
    secret_env: str = Field(pattern=r"^AGENTIC_ROUTINE_SECRET_[A-Z0-9_]{1,64}$")
    event_kind: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")
    cloud_event_source: str | None = None

    @field_validator("cloud_event_source")
    @classmethod
    def valid_cloud_source(cls, value):
        return checked_source(value) if value is not None else None


class EventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    kind: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")


class Materialize(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_generation: int = Field(strict=True, ge=1)
    expected_version_sha256: Digest


def _binding(source):
    try:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", source):
            raise ValueError()
        raw = os.getenv("AGENTIC_ROUTINE_EVENT_SOURCES", "{}")
        if len(raw.encode()) > 32768:
            raise ValueError()
        obj = strict_json(raw)
        if not isinstance(obj, dict) or len(obj) > 32:
            raise ValueError()
        bindings = {key: EventBinding.model_validate(value) for key, value in obj.items()}
        sources = [(item.workspace_id, item.cloud_event_source) for item in bindings.values()
                   if item.cloud_event_source is not None]
        if len(sources) != len(set(sources)):
            raise ValueError("Duplicate CloudEvents source binding")
        binding = bindings[source]
        secret = os.environ[binding.secret_env].encode()
        if not 32 <= len(secret) <= 1024:
            raise ValueError()
        return binding, secret
    except (ValueError, KeyError, TypeError, ValidationError, RecursionError):
        raise HTTPException(401, "Event authentication unavailable") from None


def _authorize_review(session, security, row, version):
    event = session.scalar(select(RoutineEventRow).where(
        RoutineEventRow.workspace_id == row.workspace_id, RoutineEventRow.routine_id == row.id,
        RoutineEventRow.generation == row.generation, RoutineEventRow.kind == "accept"))
    if not event or event.routine_version != version.version or event.version_sha256 != version.content_sha256:
        raise HTTPException(409, "Exact routine review unavailable")
    if not security.enabled:
        valid = event.authority == "local_confirmation" and event.actor == "local-operator"
    else:
        member = session.get(WorkspaceMemberRow, (row.workspace_id, event.actor), populate_existing=True)
        admin = any(principal_id(security.settings.issuer, subject) == event.actor for subject in security.settings.admin_subjects)
        valid = (event.authority == "human_reviewer" and event.actor not in (row.owner, version.author)
                 and (admin or member and member.role in ("reviewer", "admin")))
    if not valid:
        raise HTTPException(409, "Routine reviewer authority changed")


def _view(row, session=None, actor=None):
    from agentic_company.routine_admission import admission_view
    admitted = admission_view(session, row, actor) if session is not None else None
    return {"id": row.id, "routine_id": row.routine_id, "routine_version": row.routine_version,
            "routine_generation": row.routine_generation, "version_sha256": row.version_sha256,
            "trigger_kind": row.trigger_kind, "source": row.source, "event_id": row.event_id,
            "payload_sha256": row.payload_sha256, "scheduled_at": as_utc(row.scheduled_at) if row.scheduled_at is not None else None,
            "created_at": as_utc(row.created_at), "state": admitted["state"] if admitted else "blocked",
            "blocker": admitted.get("blocker") if admitted else "ROUTINE_OWNER_ADMISSION_REQUIRED",
            "admission": admitted}


def _intent(session, security, wid, rid, generation, version_sha, source, event_id, payload_sha, kind, slot=None):
    lock_membership_workspace(session, wid)
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    if not workspace or workspace.archived_at is not None:
        raise HTTPException(409, "Workspace unavailable")
    prior = session.scalar(select(RoutineOccurrenceRow).where(
        RoutineOccurrenceRow.workspace_id == wid, RoutineOccurrenceRow.source == source,
        RoutineOccurrenceRow.event_id == event_id))
    if prior:
        if prior.routine_id != rid or prior.payload_sha256 != payload_sha:
            raise HTTPException(409, "Occurrence event identity changed")
        return _view(prior)
    row = _routine(session, wid, rid)
    version, value, definition = _version(session, row, row.latest_version)
    if row.state != "reviewed" or row.generation != generation or version.content_sha256 != version_sha or not _owner_live(session, security, row):
        raise HTTPException(409, "Current reviewed routine required")
    _authorize_review(session, security, row, version)
    if _snapshot(session, wid, definition) != value["pins"]:
        raise HTTPException(409, "Routine model or budget pins changed")
    count = session.scalar(select(func.count()).select_from(RoutineOccurrenceRow).where(
        RoutineOccurrenceRow.workspace_id == wid, RoutineOccurrenceRow.routine_id == rid,
        RoutineOccurrenceRow.routine_version == version.version))
    if count >= definition.max_occurrences:
        raise HTTPException(409, "Routine occurrence limit reached")
    occurrence = RoutineOccurrenceRow(id=str(uuid4()), workspace_id=wid, routine_id=rid,
        routine_version=version.version, routine_generation=generation, version_sha256=version_sha,
        source=source, event_id=event_id, payload_sha256=payload_sha, trigger_kind=kind, scheduled_at=slot)
    session.add(occurrence)
    session.flush()
    if source.startswith("cloudevent:"):
        from agentic_company.interop_provenance import persist_occurrence_event
        persist_occurrence_event(session, occurrence)
    return _view(occurrence)


def register_occurrence_routes(app, factory):
    @app.post("/api/routine-events/{source}", status_code=201)
    async def signed_event(source: str, request: Request):
        binding, secret = _binding(source)
        security = request.app.state.security
        if any(len(request.headers.getlist(key)) != 1 for key in ("X-Agentic-Timestamp", "X-Agentic-Signature")):
            raise HTTPException(401, "Event authentication failed")
        timestamp = request.headers.get("X-Agentic-Timestamp", "")
        signature = request.headers.get("X-Agentic-Signature", "")
        if not re.fullmatch(r"[0-9]{10}", timestamp) or not re.fullmatch(r"[a-f0-9]{64}", signature):
            raise HTTPException(401, "Event authentication failed")
        if abs(datetime.now(timezone.utc).timestamp() - int(timestamp)) > MAX_AGE:
            raise HTTPException(401, "Event authentication expired")
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_BODY:
                raise HTTPException(413, "Event body too large")
            raw.extend(part)
        # A streamed upload may outlive its signature or source configuration.
        # Reject in-flight rotation or rebinding before any admission lookup.
        if abs(datetime.now(timezone.utc).timestamp() - int(timestamp)) > MAX_AGE:
            raise HTTPException(401, "Event authentication expired")
        current, current_secret = _binding(source)
        if current != binding or not hmac.compare_digest(secret, current_secret):
            raise HTTPException(401, "Event authentication changed")
        expected = hmac.new(secret, b"v1\n" + source.encode() + b"\n" + timestamp.encode() + b"\n" + bytes(raw), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise HTTPException(401, "Event authentication failed")
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(security.rate_limit, "routine-source:" + source, "routine-event", 30)
        try:
            if binding.cloud_event_source is not None:
                media = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if (media != "application/cloudevents+json" or
                        request.headers.get("content-encoding", "identity").lower() != "identity"):
                    raise ValueError("Unsupported CloudEvents transport")
                occurrence_source, event_id = parse_event(
                    bytes(raw), binding.cloud_event_source, binding.event_kind)
            else:
                event = EventPayload.model_validate(strict_json(bytes(raw)))
                if event.kind != binding.event_kind:
                    raise ValueError("Unsupported event kind")
                occurrence_source, event_id = "event:" + source, event.event_id
        except (ValueError, ValidationError, UnicodeError, RecursionError):
            raise HTTPException(422, "Invalid or unsupported event schema") from None
        def persist():
            with factory.begin() as session:
                return _intent(session, security, binding.workspace_id, binding.routine_id,
                    binding.generation, binding.version_sha256, occurrence_source, event_id,
                    hashlib.sha256(raw).hexdigest(), "event")
        return await run_in_threadpool(persist)

    base = "/api/workspaces/{wid}/routines/{rid}/occurrences"

    @app.get(base)
    def occurrences(wid: str, rid: str, request: Request, response: Response, after: UUID | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _routine(session, wid, rid)
            occurrence = RoutineOccurrenceRow
            scoped = select(occurrence).where(occurrence.workspace_id == wid, occurrence.routine_id == rid)
            if after is not None:
                anchor = session.scalar(scoped.where(occurrence.id == str(after)))
                if anchor is None:
                    raise HTTPException(422, "Invalid occurrence cursor for this routine")
                scoped = scoped.where(or_(occurrence.created_at < anchor.created_at,
                    and_(occurrence.created_at == anchor.created_at, occurrence.id > anchor.id)))
            rows = session.scalars(scoped.order_by(occurrence.created_at.desc(), occurrence.id).limit(51)).all()
            from agentic_company.conversations import principal
            return {"items": [_view(row, session, principal(request)) for row in rows[:50]], "truncated": len(rows) > 50}

    @app.post(base + "/materialize", status_code=201)
    def materialize(wid: str, rid: str, payload: Materialize, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            row = _routine(session, wid, rid)
            if row.owner != actor:
                raise HTTPException(403, "Routine owner required")
            version, _, definition = _version(session, row, row.latest_version)
            now = datetime.now(timezone.utc)
            slot = due_slot(definition.schedule, now)
            if slot is None:
                raise HTTPException(409, "No current schedule slot (missed slots are skipped)")
            source = "schedule:" + rid
            event_id = slot.isoformat()
            payload_sha = digest({"routine_id": rid, "version": version.version, "generation": payload.expected_generation,
                                  "version_sha256": payload.expected_version_sha256, "slot": event_id})
            return _intent(session, request.app.state.security, wid, rid, payload.expected_generation,
                           payload.expected_version_sha256, source, event_id, payload_sha, "schedule", slot)
