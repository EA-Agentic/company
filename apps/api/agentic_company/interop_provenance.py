"""Admin-reviewed imports and durable, non-dispatching CloudEvents export.

Native tool grants remain the only execution authority. The outbox records
native occurrence creation, never a completed Run or external delivery.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from agentic_company.config_repository import write_actor
from agentic_company.db import WorkspaceRow
from agentic_company.interop_provenance_models import (
    ImportedReadOperationRow, ImportedReadGrantRow, CloudEventOutboxRow, CloudEventAckRow,
)
from agentic_company.m6_cloudevents import strict_json
from agentic_company.m6_openapi import MAX_DOCUMENT, preview_operation
from agentic_company.tool_registry import approved_http_urls

BASE = "/api/workspaces/{workspace_id}/interop"
OPERATIONS = BASE + "/openapi/operations"
OUTBOX = BASE + "/cloudevents/outbox"
SHA = r"^[a-f0-9]{64}$"
MAX_IMPORTS = 128
MAX_PAGE = 50
CONSUMER_NAME = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")


def configured_consumers():
    try:
        raw = os.getenv("AGENTIC_COMPANY_CLOUDEVENT_CONSUMERS", "[]")
        if len(raw.encode("utf-8")) > 16384:
            raise ValueError()
        entries = strict_json(raw)
        if not isinstance(entries, list) or len(entries) > 64:
            raise ValueError()
        keys = set()
        for entry in entries:
            if (not isinstance(entry, dict) or set(entry) != {"workspace_id", "consumer"}
                    or not isinstance(entry["consumer"], str) or not CONSUMER_NAME.fullmatch(entry["consumer"])):
                raise ValueError()
            key = (str(UUID(entry["workspace_id"])), entry["consumer"])
            if key in keys:
                raise ValueError()
            keys.add(key)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, UnicodeError):
        raise HTTPException(503, "Outbox consumer configuration unavailable") from None
    return frozenset(keys)


def require_consumer(wid, name):
    if (wid, name) not in configured_consumers():
        raise HTTPException(404, "Outbox consumer unavailable")


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _workspace(session, wid):
    row = session.get(WorkspaceRow, wid, populate_existing=True)
    if row is None or row.archived_at is not None:
        raise HTTPException(404, "Workspace unavailable")


def _identity(value):
    return {key: value[key] for key in ("document_sha256", "operation_id", "method", "path", "url", "response_media_types")}


def _preview_value(row):
    try:
        value = strict_json(row.preview_json)
        if (_canonical(value) != row.preview_json or value["method"] != "GET"
                or value["preview_sha256"] != row.preview_sha256
                or _sha(_canonical(_identity(value))) != row.preview_sha256
                or value["tool_key"] != "http.read"
                or value["grant_input"] != {"tool_key": "http.read", "approved_url": value["url"]}
                or value["execution_authority"] is not False):
            raise ValueError()
        return value
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
        raise HTTPException(409, "Imported read operation integrity failed") from None


def reviewed_import(session, wid, operation_id, preview_sha, approved_url):
    row = session.get(ImportedReadOperationRow, operation_id, populate_existing=True)
    if row is None or row.workspace_id != wid:
        raise HTTPException(404, "Imported read operation unavailable")
    value = _preview_value(row)
    if (row.preview_sha256 != preview_sha or value["url"] != approved_url
            or approved_url not in approved_http_urls()):
        raise HTTPException(409, "Review the exact current approved read import")
    return row


def add_grant_provenance(session, grant, imported):
    session.add(ImportedReadGrantRow(workspace_id=grant.workspace_id, grant_id=grant.id,
                    operation_id=imported.id, preview_sha256=imported.preview_sha256))


def grant_provenance(session, grant):
    if grant.tool_key != "http.read":
        return None
    link = session.get(ImportedReadGrantRow, (grant.workspace_id, grant.id))
    if link is None:
        return None
    row = session.get(ImportedReadOperationRow, link.operation_id)
    if not row or row.workspace_id != grant.workspace_id or row.preview_sha256 != link.preview_sha256:
        raise HTTPException(409, "Grant import provenance unavailable")
    value = _preview_value(row)
    if grant.scope_json != json.dumps({"url": value["url"]}, separators=(",", ":")):
        raise HTTPException(409, "Grant import URL identity changed")
    return {"operation_id": row.id, "preview_sha256": row.preview_sha256,
            "document_sha256": value["document_sha256"]}


def _utc(stamp):
    return stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)


def _import_view(row):
    value = _preview_value(row)
    return {"id": row.id, "preview": value, "current_url_approved": value["url"] in approved_http_urls(),
            "created_at": _utc(row.created_at), "execution_authority": False}


def persist_occurrence_event(session, occurrence):
    """Call only in the transaction inserting the exact native occurrence."""
    stamp = occurrence.created_at
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    value = {"specversion": "1.0", "id": occurrence.id,
             "source": "urn:agentic-company:workspace:" + occurrence.workspace_id,
             "type": "agentic.company.routine.occurrence.recorded",
             "time": stamp.astimezone(timezone.utc).isoformat(),
             "datacontenttype": "application/json",
             "data": {"occurrence_id": occurrence.id, "routine_id": occurrence.routine_id,
                      "routine_version": occurrence.routine_version,
                      "routine_generation": occurrence.routine_generation,
                      "version_sha256": occurrence.version_sha256,
                      "payload_sha256": occurrence.payload_sha256,
                      "trigger_kind": occurrence.trigger_kind, "state_at_recording": "blocked",
                      "execution_admitted": False}}
    raw = _canonical(value)
    session.add(CloudEventOutboxRow(id=occurrence.id, workspace_id=occurrence.workspace_id,
                                   event_json=raw, event_sha256=_sha(raw)))


def _event_view(row):
    try:
        value = strict_json(row.event_json)
        if (_canonical(value) != row.event_json or _sha(row.event_json) != row.event_sha256
                or value["id"] != row.id or value["source"] != "urn:agentic-company:workspace:" + row.workspace_id
                or value["type"] != "agentic.company.routine.occurrence.recorded"):
            raise ValueError()
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise HTTPException(409, "Outbox integrity failed") from None
    return {"event": value, "event_sha256": row.event_sha256, "created_at": _utc(row.created_at),
            "delivery_proven": False}


class Ack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consumer: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    event_sha256: str = Field(pattern=SHA)
    confirm_receipt_observed: Literal[True]


def register_interop_provenance_routes(app, factory):
    @app.post(OPERATIONS, status_code=201)
    async def import_operation(workspace_id: str, request: Request, path: str, request_id: UUID,
                               expected_preview_sha256: str = Query(pattern=SHA), confirm: bool = False):
        if not confirm:
            raise HTTPException(422, "Explicit import confirmation required")
        if (request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json"
                or request.headers.get("content-encoding", "identity").lower() != "identity"):
            raise HTTPException(415, "Send one uncompressed OpenAPI JSON document")
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_DOCUMENT:
                raise HTTPException(413, "OpenAPI document exceeds limit")
            raw.extend(part)

        def persist():
            try:
                value = preview_operation(bytes(raw), path)
            except (ValueError, UnicodeError, RecursionError, TypeError):
                raise HTTPException(422, "Unsupported OpenAPI operation or URL") from None
            if value["preview_sha256"] != expected_preview_sha256:
                raise HTTPException(409, "Review the exact operation preview")
            with factory.begin() as session:
                actor = write_actor(session, request, workspace_id, "admin")
                prior = session.scalar(select(ImportedReadOperationRow).where(
                    ImportedReadOperationRow.workspace_id == workspace_id,
                    ImportedReadOperationRow.request_id == str(request_id)))
                if prior:
                    if prior.actor != actor or prior.preview_json != _canonical(value):
                        raise HTTPException(409, "Import request identity changed")
                    return _import_view(prior)
                if session.scalar(select(ImportedReadOperationRow.id).where(
                        ImportedReadOperationRow.workspace_id == workspace_id,
                        ImportedReadOperationRow.preview_sha256 == expected_preview_sha256)):
                    raise HTTPException(409, "Exact operation already imported")
                count = session.scalar(select(func.count()).select_from(ImportedReadOperationRow).where(
                    ImportedReadOperationRow.workspace_id == workspace_id))
                if count >= MAX_IMPORTS or value["url"] not in approved_http_urls():
                    raise HTTPException(409, "Import capacity or current URL approval unavailable")
                row = ImportedReadOperationRow(id=str(uuid4()), workspace_id=workspace_id,
                    request_id=str(request_id), actor=actor, preview_sha256=expected_preview_sha256,
                    preview_json=_canonical(value))
                session.add(row)
                session.flush()
                return _import_view(row)

        return await run_in_threadpool(persist)

    @app.get(OPERATIONS)
    def imports(workspace_id: str, response: Response, after: UUID | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, workspace_id)
            query = select(ImportedReadOperationRow).where(ImportedReadOperationRow.workspace_id == workspace_id)
            if after is not None:
                query = query.where(ImportedReadOperationRow.id > str(after))
            rows = session.scalars(query.order_by(ImportedReadOperationRow.id).limit(MAX_PAGE + 1)).all()
            return {"items": [_import_view(row) for row in rows[:MAX_PAGE]],
                    "next_cursor": rows[MAX_PAGE - 1].id if len(rows) > MAX_PAGE else None}

    @app.get(OUTBOX)
    def events(workspace_id: str, response: Response, consumer: str = Query(pattern=r"^[a-z][a-z0-9_-]{0,63}$"),
               after: UUID | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, workspace_id)
            require_consumer(workspace_id, consumer)
            acked = select(CloudEventAckRow.event_id).where(
                CloudEventAckRow.workspace_id == workspace_id, CloudEventAckRow.consumer == consumer)
            query = select(CloudEventOutboxRow).where(CloudEventOutboxRow.workspace_id == workspace_id,
                                                    CloudEventOutboxRow.id.not_in(acked))
            if after is not None:
                query = query.where(CloudEventOutboxRow.id > str(after))
            rows = session.scalars(query.order_by(CloudEventOutboxRow.id).limit(MAX_PAGE + 1)).all()
            return {"items": [_event_view(row) for row in rows[:MAX_PAGE]],
                    "next_cursor": rows[MAX_PAGE - 1].id if len(rows) > MAX_PAGE else None,
                    "transport": "operator_pull", "scan_cursor_only": True,
                    "external_delivery_proven": False}

    @app.post(OUTBOX + "/{event_id}/ack")
    def acknowledge(workspace_id: str, event_id: UUID, payload: Ack, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, workspace_id, "admin")
            require_consumer(workspace_id, payload.consumer)
            row = session.get(CloudEventOutboxRow, str(event_id), populate_existing=True)
            if not row or row.workspace_id != workspace_id:
                raise HTTPException(404, "Outbox event unavailable")
            _event_view(row)
            if payload.event_sha256 != row.event_sha256:
                raise HTTPException(409, "Exact event digest required")
            key = (workspace_id, row.id, payload.consumer)
            prior = session.get(CloudEventAckRow, key)
            if prior is not None:
                if prior.event_sha256 != row.event_sha256:
                    raise HTTPException(409, "Acknowledgment integrity failed")
            else:
                count = session.scalar(select(func.count()).select_from(CloudEventAckRow).where(
                    CloudEventAckRow.workspace_id == workspace_id, CloudEventAckRow.event_id == row.id))
                if count >= 64:
                    raise HTTPException(409, "Outbox acknowledgment limit reached")
                session.add(CloudEventAckRow(workspace_id=workspace_id, event_id=row.id,
                    consumer=payload.consumer, event_sha256=row.event_sha256, actor=actor))
            return {"event_id": row.id, "event_sha256": row.event_sha256,
                    "consumer": payload.consumer, "operator_acknowledged": True,
                    "external_delivery_proven": False}
