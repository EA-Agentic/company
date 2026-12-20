"""Reviewed native routine templates and bounded owner-admission definitions.

Version 1 is Workspace-only, text-only and tool-free. The reviewed state is a
recorded exact human/local decision, not a running schedule or authorization
to reserve spend. Occurrence admission remains a separate explicit native Run boundary.
Automatic schedule admission is opt-in. Project/grant bundles remain separate.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import and_, or_, select, update, text
from sqlalchemy.orm import sessionmaker

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import Identifier, Digest, ID_PATTERN, digest, request_digest, require_workspace, write_actor
from agentic_company.goal_schedules import as_utc
from agentic_company.db import ModelBudgetRow
from agentic_company.model_budget_units import budget_unit
from agentic_company.model_budgets import budget_remaining, ModelBudgetError
from agentic_company.model_capacity import confirmed_capacity
from agentic_company.model_prices import confirmed_price, estimate_revision_cost
from agentic_company.model_runtime_config import lock_and_resolve_agent_model, ModelResolutionError
from agentic_company.routine_models import RoutineRow, RoutineVersionRow, RoutineEventRow
from agentic_company.routine_scheduler import RoutineSchedule, preview_slots
from agentic_company.security_models import WorkspaceMemberRow
from agentic_company.workspace_invitations import principal_for

MAX_VERSION_BYTES = 32768
MAX_ALLOWANCE = 1_000_000_000_000


class RoutineDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    title: str = Field(min_length=3, max_length=120)
    objective: str = Field(min_length=10, max_length=8000)
    output_contract: str = Field(min_length=10, max_length=2000)
    agent_id: Identifier
    model_preset: Literal["default", "economy", "balanced", "structured_output"] = "default"
    schedule: RoutineSchedule
    input_tokens: int = Field(ge=1, le=10_000_000, strict=True)
    output_tokens: int = Field(ge=1, le=10_000_000, strict=True)
    budget_unit: Literal["USD", "codex_credit"]
    per_occurrence_limit: int = Field(ge=1, le=MAX_ALLOWANCE, strict=True)
    aggregate_limit: int = Field(ge=1, le=MAX_ALLOWANCE, strict=True)
    max_occurrences: int = Field(ge=1, le=366, strict=True)
    confirm_workspace_visibility: Literal[True]
    execution_profile: Literal["review_only", "owner_admitted_native_v1", "automatic_schedule_native_v1"] = "review_only"
    confirm_automatic_provider_send: bool = Field(default=False, strict=True)

    @field_validator("confirm_workspace_visibility", mode="before")
    @classmethod
    def explicit_visibility(cls, value):
        if value is not True:
            raise ValueError("Confirm workspace visibility explicitly")
        return value

    @model_validator(mode="after")
    def validate_bounds(self):
        for value, minimum in ((self.title, 3), (self.objective, 10), (self.output_contract, 10)):
            if len(value.strip()) < minimum or "\x00" in value:
                raise ValueError("Meaningful text without NUL is required")
        if (self.execution_profile == "automatic_schedule_native_v1") != self.confirm_automatic_provider_send:
            raise ValueError("Automatic scheduling requires explicit provider-spend consent")
        if self.per_occurrence_limit * self.max_occurrences > self.aggregate_limit:
            raise ValueError("Aggregate limit must cover every bounded occurrence")
        return self


class RoutineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: Identifier
    definition: RoutineDefinition

    @field_validator("definition")
    @classmethod
    def portable_zone(cls, value):
        # Apply on writes so older reviewed records are still inspectable.
        zone = value.schedule.zone
        if zone in ("localtime", "posixrules") or zone.startswith(("posix/", "right/")):
            raise ValueError("Use an explicit IANA time zone")
        return value


class RoutineRevise(RoutineCreate):
    expected_generation: int = Field(ge=1, strict=True)
    expected_version_sha256: Digest


class RoutineTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: Identifier
    expected_generation: int = Field(ge=1, strict=True)
    expected_version_sha256: Digest
    note: str = Field(min_length=10, max_length=1000)


class RoutineReview(RoutineTransition):
    decision: Literal["accepted", "changes_required"]


def lock_routine_state(session, wid, rid):
    """Serialize review/pause/revision with the exact native pre-send fence.

    PostgreSQL workers only need read privileges on the routine tables. A
    transaction advisory lock avoids granting them routine mutation rights.
    """
    if not re.fullmatch(ID_PATTERN, rid):
        raise HTTPException(404, "Routine unavailable")
    if session.get_bind().dialect.name == "postgresql":
        raw = hashlib.sha256(("agentic-company:routine-state:" + wid + ":" + rid).encode("ascii")).digest()
        key = int.from_bytes(raw[:8], "big", signed=True)
        session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


def _snapshot(session, wid, definition):
    """Server-derived model and budget pins; no credentials or provider calls."""
    try:
        model = lock_and_resolve_agent_model(session, wid, definition.agent_id,
                                             selection_preset=definition.model_preset)
    except ModelResolutionError as exc:
        raise HTTPException(409, exc.code) from None
    price = confirmed_price(session, wid, model.profile_id)
    capacity = confirmed_capacity(session, wid, model.profile_id)
    if not price or not capacity:
        raise HTTPException(409, "MODEL_PRICE_OR_CAPACITY_UNCONFIRMED")
    if definition.execution_profile in {"owner_admitted_native_v1", "automatic_schedule_native_v1"}:
        from agentic_company.chat_admission import MAX_REQUEST_OUTPUT_TOKENS
        # The existing native chat contract reserves the entire attested
        # context ceiling. Do not silently widen an earlier reviewed limit.
        if (definition.input_tokens != capacity.context_tokens
                or definition.output_tokens > min(MAX_REQUEST_OUTPUT_TOKENS, capacity.output_tokens)):
            raise HTTPException(409, "ROUTINE_NATIVE_FULL_CONTEXT_LIMIT_REQUIRED")
    elif (definition.input_tokens + definition.output_tokens > capacity.context_tokens
            or definition.output_tokens > capacity.output_tokens):
        raise HTTPException(409, "ROUTINE_TOKEN_LIMIT_EXCEEDS_CAPACITY")
    amount = max(1, estimate_revision_cost(price, definition.input_tokens, definition.output_tokens))
    if amount > definition.per_occurrence_limit:
        raise HTTPException(409, "ROUTINE_ESTIMATE_EXCEEDS_OCCURRENCE_LIMIT")
    unit = budget_unit(price.input_microcredits_per_million)
    if definition.budget_unit != unit:
        raise HTTPException(409, "ROUTINE_BUDGET_UNIT_MISMATCH")
    try:
        remaining = budget_remaining(session.get(ModelBudgetRow, wid, populate_existing=True), unit)
    except ModelBudgetError:
        raise HTTPException(409, "ROUTINE_BUDGET_INVALID") from None
    if remaining is None or remaining < definition.per_occurrence_limit:
        raise HTTPException(409, "ROUTINE_BUDGET_UNAVAILABLE")
    pins = {"model": model.public_snapshot(), "price_revision_id": price.id,
            "capacity_revision_id": capacity.id, "budget_unit": unit,
            "estimated_upper_bound": amount, "allowed_capabilities": [],
            "scope": "workspace_only", "output_kind": "text",
            "effect": "none", "max_concurrent_occurrences": 1}
    if definition.execution_profile in {"owner_admitted_native_v1", "automatic_schedule_native_v1"}:
        from agentic_company.runtime_prompt_skills import prompt_skills_for_agent
        from agentic_company.model_runs import ModelRunError
        try:
            skills = prompt_skills_for_agent(session, wid, definition.agent_id, "conversation")
            pins["prompt_skill_pins_sha256"] = hashlib.sha256(
                (skills.pin if skills.revisions else "").encode("utf-8")).hexdigest()
        except ModelRunError as exc:
            raise HTTPException(409, exc.code) from None
    return pins


def _routine(session, wid, rid):
    if not re.fullmatch(ID_PATTERN, rid):
        raise HTTPException(404, "Routine unavailable")
    row = session.get(RoutineRow, rid, populate_existing=True)
    if not row or row.workspace_id != wid:
        raise HTTPException(404, "Routine unavailable")
    return row


def _version(session, row, number):
    v = session.get(RoutineVersionRow, (row.workspace_id, row.id, number), populate_existing=True)
    if not v:
        raise HTTPException(404, "Routine version unavailable")
    try:
        raw = v.content_json.encode("utf-8")
        if len(raw) > MAX_VERSION_BYTES or hashlib.sha256(raw).hexdigest() != v.content_sha256:
            raise ValueError("Integrity")
        value = json.loads(raw)
        if (canonical_json(value) != raw or set(value) != {"schema_version", "workspace_id", "routine_id", "version", "definition", "pins"}
                or value["schema_version"] != 1 or value["workspace_id"] != row.workspace_id
                or value["routine_id"] != row.id or value["version"] != number):
            raise ValueError("Scope")
        definition = RoutineDefinition.model_validate(value["definition"])
        if definition.agent_id != v.agent_id or v.author != row.owner:
            raise ValueError("Agent or author mismatch")
    except (ValueError, TypeError, KeyError, AttributeError):
        raise HTTPException(409, "Routine version integrity failed") from None
    return v, value, definition


def _create_version(session, row, number, definition, actor):
    value = {"schema_version": 1, "workspace_id": row.workspace_id, "routine_id": row.id,
             "version": number, "definition": definition.model_dump(mode="json"),
             "pins": _snapshot(session, row.workspace_id, definition)}
    raw = canonical_json(value)
    if len(raw) > MAX_VERSION_BYTES:
        raise HTTPException(422, "Routine version exceeds byte limit")
    v = RoutineVersionRow(workspace_id=row.workspace_id, routine_id=row.id, version=number,
                          agent_id=definition.agent_id, content_json=raw.decode("utf-8"),
                          content_sha256=hashlib.sha256(raw).hexdigest(), author=actor)
    session.add(v)
    session.flush()
    return v


def _event_view(row):
    return {"id": row.id, "routine_id": row.routine_id, "routine_version": row.routine_version,
            "generation": row.generation, "version_sha256": row.version_sha256, "kind": row.kind,
            "authority": row.authority, "actor": row.actor, "note": row.note, "created_at": as_utc(row.created_at)}


def _replay(session, wid, actor, request_id, sha):
    row = session.scalar(select(RoutineEventRow).where(RoutineEventRow.workspace_id == wid,
                                                       RoutineEventRow.request_id == request_id))
    if row is None:
        return None
    if row.actor != actor or row.request_sha256 != sha:
        raise HTTPException(409, "Routine request identity conflict")
    return _event_view(row)


def _event(session, row, v, *, actor, authority, kind, note, request_id, sha):
    event = RoutineEventRow(workspace_id=row.workspace_id, routine_id=row.id, routine_version=v.version,
                            generation=row.generation, version_sha256=v.content_sha256, kind=kind,
                            authority=authority, actor=actor, note=note, request_id=request_id, request_sha256=sha)
    session.add(event)
    session.flush()
    return _event_view(event)


def _summary(session, row):
    version, value, definition = _version(session, row, row.latest_version)
    return {"id": row.id, "owner": row.owner, "generation": row.generation, "latest_version": row.latest_version,
            "version_sha256": version.content_sha256, "title": definition.title, "state": row.state,
            "definition": value["definition"], "pins": value["pins"],
            "execution_ready": False,
            "execution_blocker": ("ROUTINE_OWNER_ADMISSION_REQUIRED"
                if definition.execution_profile == "owner_admitted_native_v1" and row.state == "reviewed"
                else "ROUTINE_AUTO_SCHEDULER_ENABLED_CHECK_LIVE_SCOPE"
                if definition.execution_profile == "automatic_schedule_native_v1" and row.state == "reviewed"
                and os.getenv("AGENTIC_COMPANY_ROUTINE_SCHEDULER_ENABLED", "false") == "true"
                else "ROUTINE_AUTO_SCHEDULER_DISABLED"
                if definition.execution_profile == "automatic_schedule_native_v1" and row.state == "reviewed"
                else "ROUTINE_REVIEW_OR_NATIVE_PROFILE_REQUIRED"),
            "schedule_preview": preview_slots(definition.schedule, datetime.now(timezone.utc))}


def _expected(session, row, payload):
    version, value, definition = _version(session, row, row.latest_version)
    if row.generation != payload.expected_generation or version.content_sha256 != payload.expected_version_sha256:
        raise HTTPException(409, "Routine changed; inspect current exact version")
    return version, value, definition


def _move(session, row, state, *, number=None):
    values = {"generation": row.generation + 1, "state": state}
    if number is not None:
        values["latest_version"] = number
    changed = session.execute(update(RoutineRow).where(RoutineRow.workspace_id == row.workspace_id,
        RoutineRow.id == row.id, RoutineRow.generation == row.generation).values(**values))
    if changed.rowcount != 1:
        raise HTTPException(409, "Routine generation changed")
    session.refresh(row)


def _owner_live(session, security, row):
    if not security.enabled:
        return row.owner == "local-operator"
    member = session.get(WorkspaceMemberRow, (row.workspace_id, row.owner), populate_existing=True)
    return bool(member and member.role in ("editor", "admin") or any(
        principal_for(security.settings.issuer, subject) == row.owner for subject in security.settings.admin_subjects))


def _note(value):
    clean = value.strip()
    if len(clean) < 10 or "\x00" in clean:
        raise HTTPException(422, "Meaningful routine decision note required")
    return clean


def register_routine_routes(app: FastAPI, factory: sessionmaker):
    base = "/api/workspaces/{wid}/routines"

    @app.get(base)
    def list_routines(wid: str, response: Response, before: str | None = Query(None, pattern=ID_PATTERN),
                      limit: int = Query(20, ge=1, le=50)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            require_workspace(session, wid)
            query = select(RoutineRow).where(RoutineRow.workspace_id == wid)
            if before:
                anchor = _routine(session, wid, before)
                query = query.where(or_(RoutineRow.created_at < anchor.created_at,
                    and_(RoutineRow.created_at == anchor.created_at, RoutineRow.id < anchor.id)))
            rows = session.scalars(query.order_by(RoutineRow.created_at.desc(), RoutineRow.id.desc()).limit(limit+1)).all()
            return {"items": [_summary(session, r) for r in rows[:limit]],
                    "next_before": rows[limit-1].id if len(rows) > limit else None}

    @app.get(base + "/{rid}")
    def inspect(wid: str, rid: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return _summary(session, _routine(session, wid, rid))

    @app.get(base + "/{rid}/versions/{number}")
    def inspect_version(wid: str, rid: str, number: int, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            v, value, _ = _version(session, _routine(session, wid, rid), number)
            return {**value, "content_sha256": v.content_sha256, "author": v.author, "created_at": v.created_at}

    @app.get(base + "/{rid}/events")
    def events(wid: str, rid: str, response: Response, before: int | None = Query(None, ge=1),
               limit: int = Query(20, ge=1, le=50)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            row = _routine(session, wid, rid)
            query = select(RoutineEventRow).where(RoutineEventRow.workspace_id == wid, RoutineEventRow.routine_id == row.id)
            if before is not None:
                query = query.where(RoutineEventRow.generation < before)
            items = session.scalars(query.order_by(RoutineEventRow.generation.desc()).limit(limit+1)).all()
            return {"items": [_event_view(e) for e in items[:limit]],
                    "next_before": items[limit-1].generation if len(items) > limit else None}

    @app.post(base, status_code=201)
    def create(wid: str, payload: RoutineCreate, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = request_digest("routine_create", payload, workspace_id=wid)
            prior = _replay(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            row = RoutineRow(workspace_id=wid, owner=actor, generation=1, latest_version=1, state="draft")
            session.add(row)
            session.flush()
            v = _create_version(session, row, 1, payload.definition, actor)
            return _event(session, row, v, actor=actor, authority="owner", kind="create", note=None,
                          request_id=payload.request_id, sha=sha)

    @app.post(base + "/{rid}/versions", status_code=201)
    def revise(wid: str, rid: str, payload: RoutineRevise, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = request_digest("routine_revise", payload, workspace_id=wid, routine_id=rid)
            prior = _replay(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            lock_routine_state(session, wid, rid)
            row = _routine(session, wid, rid)
            if row.owner != actor or row.state == "archived":
                raise HTTPException(403, "Current routine owner and non-archived routine required")
            _expected(session, row, payload)
            v = _create_version(session, row, row.latest_version+1, payload.definition, actor)
            _move(session, row, "draft", number=v.version)
            return _event(session, row, v, actor=actor, authority="owner", kind="revise", note=None,
                          request_id=payload.request_id, sha=sha)

    @app.post(base + "/{rid}/review")
    def review(wid: str, rid: str, payload: RoutineReview, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            sha = request_digest("routine_review", payload, workspace_id=wid, routine_id=rid)
            prior = _replay(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            lock_routine_state(session, wid, rid)
            row = _routine(session, wid, rid)
            security = request.app.state.security
            if row.state != "draft" or not _owner_live(session, security, row):
                raise HTTPException(409, "Current draft and live owner required")
            v, value, definition = _expected(session, row, payload)
            if security.enabled and actor in (row.owner, v.author):
                raise HTTPException(403, "Independent human reviewer required")
            if payload.decision == "accepted" and _snapshot(session, wid, definition) != value["pins"]:
                raise HTTPException(409, "Routine model or price/capacity pins changed; create a new draft")
            _move(session, row, "reviewed" if payload.decision == "accepted" else "changes_required")
            return _event(session, row, v, actor=actor,
                authority="human_reviewer" if security.enabled else "local_confirmation",
                kind="accept" if payload.decision == "accepted" else "changes_required",
                note=_note(payload.note), request_id=payload.request_id, sha=sha)

    def transition(wid, rid, payload, request, kind):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = request_digest("routine_" + kind, payload, workspace_id=wid, routine_id=rid)
            prior = _replay(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            lock_routine_state(session, wid, rid)
            row = _routine(session, wid, rid)
            if row.owner != actor:
                raise HTTPException(403, "Routine owner required")
            if row.state == "archived" or (kind == "pause" and row.state != "reviewed"):
                raise HTTPException(409, "Routine transition unavailable")
            v, _, _ = _expected(session, row, payload)
            _move(session, row, "paused" if kind == "pause" else "archived")
            return _event(session, row, v, actor=actor, authority="owner", kind=kind,
                          note=_note(payload.note), request_id=payload.request_id, sha=sha)

    @app.post(base + "/{rid}/pause")
    def pause(wid: str, rid: str, payload: RoutineTransition, request: Request):
        return transition(wid, rid, payload, request, "pause")

    @app.post(base + "/{rid}/archive")
    def archive(wid: str, rid: str, payload: RoutineTransition, request: Request):
        return transition(wid, rid, payload, request, "archive")
