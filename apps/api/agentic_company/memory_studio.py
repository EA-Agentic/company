"""Live access-filtered Memory Studio graph and exact revision timeline.

Relationships are observable equality/provenance/search associations, not
inferred truth or semantic contradiction. Nothing is indexed or auto-accepted.
"""
from __future__ import annotations

import difflib
import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID
from typing import Literal

from fastapi import HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, or_, select

from agentic_company.config_repository import write_actor

from agentic_company.conversations import principal
from agentic_company.db import MemoryRecordRow, MemoryRevisionRow, WorkspaceRow
from agentic_company.knowledge_citations import CitationClaim, verify_citation
from agentic_company.knowledge_search import KnowledgeSearchError, search_visible_knowledge
from agentic_company.memory_search import MemorySearchError, search_visible_memory
from agentic_company.memory_summary import memory_revision_text, visible_summary_source

BASE = "/api/workspaces/{workspace_id}/memory-studio"
MAX_NODES = 60
MAX_EDGES = 120
MAX_TIMELINE = 20


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _readable(session, record, revision, actor):
    if (record.status != "active" or record.owner_principal_id != actor and record.visibility != "workspace"
            or revision.workspace_id != record.workspace_id or revision.record_id != record.id):
        return None
    if revision.expires_at and _utc(revision.expires_at) <= datetime.now(timezone.utc):
        return None
    value = memory_revision_text(session, record, revision, actor)
    try:
        if (not isinstance(value, str) or not value or len(value) > 2000
                or hashlib.sha256(value.encode("utf-8")).hexdigest() != revision.content_sha256):
            return None
    except UnicodeError:
        return None
    return value


def _record(session, wid, rid, actor):
    record = session.get(MemoryRecordRow, rid, populate_existing=True)
    if (not record or record.workspace_id != wid or record.status != "active"
            or record.owner_principal_id != actor and record.visibility != "workspace"):
        raise HTTPException(404, "Memory unavailable")
    return record


def _revision(session, record, number):
    row = session.scalar(select(MemoryRevisionRow).where(
        MemoryRevisionRow.workspace_id == record.workspace_id, MemoryRevisionRow.record_id == record.id,
        MemoryRevisionRow.revision == number))
    if row is None:
        raise HTTPException(404, "Revision unavailable")
    return row


def _workspace(session, wid):
    row = session.get(WorkspaceRow, wid, populate_existing=True)
    if row is None or row.archived_at is not None:
        raise HTTPException(404, "Workspace unavailable")


def _graph(session, wid, actor, query):
    stmt = select(MemoryRecordRow, MemoryRevisionRow).join(MemoryRevisionRow,
        (MemoryRevisionRow.workspace_id == MemoryRecordRow.workspace_id) &
        (MemoryRevisionRow.record_id == MemoryRecordRow.id) &
        (MemoryRevisionRow.revision == MemoryRecordRow.current_revision)).where(
            MemoryRecordRow.workspace_id == wid, MemoryRecordRow.status == "active",
            or_(MemoryRecordRow.owner_principal_id == actor, MemoryRecordRow.visibility == "workspace"),
            or_(MemoryRevisionRow.expires_at.is_(None), MemoryRevisionRow.expires_at > datetime.now(timezone.utc)))
    memory_ids, knowledge = None, []
    if query is not None:
        try:
            memory_ids = {item["record_id"] for item in search_visible_memory(session, wid, actor, query)}
            knowledge = search_visible_knowledge(session, wid, actor, query, limit=10)
        except (MemorySearchError, KnowledgeSearchError):
            raise HTTPException(409, "Current bounded relationship search unavailable") from None
        stmt = stmt.where(MemoryRecordRow.id.in_(memory_ids))
    rows = session.execute(stmt.order_by(MemoryRecordRow.id).limit(MAX_NODES + 1)).all()
    truncated = len(rows) > MAX_NODES
    nodes, edges, metadata = [], [], []
    for record, revision in rows[:MAX_NODES]:
        text = _readable(session, record, revision, actor)
        if text is None:
            continue
        key = "memory:" + record.id
        nodes.append({"id": key, "kind": "memory", "object_id": record.id, "revision": revision.revision,
                      "content_sha256": revision.content_sha256, "memory_kind": record.kind,
                      "confidence_basis": revision.confidence_basis, "visibility": record.visibility,
                      "expires_at": revision.expires_at, "snippet": text[:180],
                      "owner_is_current_user": record.owner_principal_id == actor,
                      "record_version": record.version})
        sources = set()
        # Never disclose or group by another person's private conversation IDs.
        if record.owner_principal_id == actor:
            if revision.source_turn_id:
                sources.add(("turn", revision.source_turn_id, revision.source_response_sha256))
            pinned = visible_summary_source(session, record, revision, actor)
            if pinned is not None:
                sources.update(("message", str(item.message_id), item.message_sha256) for item in pinned.excerpts)
        metadata.append((key, record.kind, revision.content_sha256, sources))
    for hit in knowledge:
        if len(nodes) >= MAX_NODES:
            truncated = True
            break
        try:
            claim = CitationClaim.model_validate(hit.claim())
            verified = verify_citation(session, wid, actor, claim)
        except (HTTPException, ValueError):
            continue
        key = "knowledge:" + verified["source_id"]
        if any(node["id"] == key for node in nodes):
            continue
        nodes.append({"id": key, "kind": "knowledge", "object_id": verified["source_id"],
                      "revision": verified["revision"], "content_sha256": verified["content_sha256"],
                      "title": verified["source_title"], "snippet": verified["quote"][:180]})
    def add(left, right, basis):
        nonlocal truncated
        if len(edges) >= MAX_EDGES:
            truncated = True
        else:
            edges.append({"source": left, "target": right, "basis": basis})
    for i, (left, left_kind, left_sha, left_sources) in enumerate(metadata):
        for right, right_kind, right_sha, right_sources in metadata[i+1:]:
            if left_sha == right_sha:
                add(left, right, "exact_equal_content")
            elif left_sources & right_sources:
                add(left, right, "same_private_source_review_difference" if left_kind == right_kind else "same_private_source")
        if query is not None:
            for node in nodes:
                if node["kind"] == "knowledge":
                    add(left, node["id"], "same_search_query")
    return {"nodes": nodes, "edges": edges, "truncated": truncated,
            "basis": "current_visible_exact_revisions_and_search", "semantic_contradiction_inferred": False,
            "execution_authority": False}


class ConsolidateSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keep_record_id: UUID
    retire_record_id: UUID


class ConsolidateConfirmation(ConsolidateSelection):
    expected_preview_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirm_forget_duplicate: Literal[True]


def _provenance(row):
    return (row.confidence_basis, row.source_turn_id, row.source_response_sha256,
            row.message_excerpts_json, _utc(row.expires_at).isoformat() if row.expires_at else None)


def _consolidate_preview(session, wid, actor, selection, *, lock=False):
    keep_id, retire_id = str(selection.keep_record_id), str(selection.retire_record_id)
    if keep_id == retire_id:
        raise HTTPException(422, "Choose two distinct memories")
    query = select(MemoryRecordRow).where(MemoryRecordRow.workspace_id == wid,
        MemoryRecordRow.owner_principal_id == actor, MemoryRecordRow.id.in_((keep_id, retire_id)))
    if lock:
        query = query.order_by(MemoryRecordRow.id).with_for_update().execution_options(populate_existing=True)
    records = {record.id: record for record in session.scalars(query)}
    if len(records) != 2 or any(record.status != "active" for record in records.values()):
        raise HTTPException(404, "Duplicate memory is unavailable")
    keep, retire = records[keep_id], records[retire_id]
    if (keep.visibility != "private" or retire.visibility != "private" or keep.kind != retire.kind
            or retire.current_revision != 1 or retire.version != 1):
        raise HTTPException(409, "Only an identical private duplicate with no previous revisions can be retired")
    first, second = _revision(session, keep, keep.current_revision), _revision(session, retire, retire.current_revision)
    first_text, second_text = _readable(session, keep, first, actor), _readable(session, retire, second, actor)
    if (first_text is None or second_text is None or first_text != second_text
            or first.content_sha256 != second.content_sha256 or _provenance(first) != _provenance(second)):
        raise HTTPException(409, "Content, provenance or expiry differs; review the memories separately")
    identity = {"profile": "private-exact-duplicate/v1", "workspace_id": wid, "owner": actor,
        "keep_record_id": keep.id, "keep_version": keep.version, "keep_revision": first.revision,
        "retire_record_id": retire.id, "retire_version": retire.version, "retire_revision": second.revision,
        "kind": keep.kind, "visibility": "private", "content_sha256": first.content_sha256,
        "provenance": _provenance(first)}
    pin = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()
    return {"keep_record_id": keep.id, "keep_version": keep.version, "keep_revision": first.revision,
        "retire_record_id": retire.id, "retire_version": retire.version, "retire_revision": second.revision,
        "content": first_text, "content_sha256": first.content_sha256, "kind": keep.kind,
        "visibility": "private", "expires_at": first.expires_at, "confidence_basis": first.confidence_basis,
        "preview_sha256": pin, "preserves_keeper": True, "invalidates_retired_references": True,
        "execution_authority": False}, retire


def register_memory_studio_routes(app, factory):
    @app.get(BASE + "/graph")
    def graph(workspace_id: str, request: Request, response: Response,
              q: str | None = Query(default=None, min_length=1, max_length=120)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, workspace_id)
            return _graph(session, workspace_id, principal(request), q)

    @app.post(BASE + "/consolidation/preview")
    def consolidation_preview(workspace_id: str, selection: ConsolidateSelection, request: Request,
                              response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, workspace_id)
            view, _ = _consolidate_preview(session, workspace_id, principal(request), selection)
            return view

    @app.post(BASE + "/consolidation/confirm")
    def consolidation_confirm(workspace_id: str, selection: ConsolidateConfirmation, request: Request,
                              response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, workspace_id, "edit")
            preview, retire = _consolidate_preview(session, workspace_id, actor, selection, lock=True)
            if preview["preview_sha256"] != selection.expected_preview_sha256:
                raise HTTPException(409, "Review the current exact duplicate before retirement")
            # Keep the original identity, version and provenance unchanged. The
            # discarded duplicate has only one exact version; use the existing
            # forget tombstone, without copying or retargeting any references.
            session.execute(delete(MemoryRevisionRow).where(MemoryRevisionRow.workspace_id == workspace_id,
                                                             MemoryRevisionRow.record_id == retire.id))
            retire.status = "forgotten"
            retire.current_revision = 0
            retire.version += 1
            session.flush()
            return {"keep_record_id": preview["keep_record_id"], "retired_record_id": retire.id,
                    "retired": True, "retired_references_invalidated": True}

    @app.get(BASE + "/{record_id}/timeline")
    def timeline(workspace_id: str, record_id: UUID, request: Request, response: Response,
                 before: int | None = Query(default=None, ge=1)):
        response.headers["Cache-Control"] = "no-store"
        actor = principal(request)
        with factory() as session:
            _workspace(session, workspace_id)
            record = _record(session, workspace_id, str(record_id), actor)
            query = select(MemoryRevisionRow).where(MemoryRevisionRow.workspace_id == workspace_id,
                                                    MemoryRevisionRow.record_id == record.id)
            if before is not None:
                query = query.where(MemoryRevisionRow.revision < before)
            rows = session.scalars(query.order_by(MemoryRevisionRow.revision.desc()).limit(MAX_TIMELINE+1)).all()
            items = []
            for row in rows[:MAX_TIMELINE]:
                available = _readable(session, record, row, actor) is not None
                items.append({"revision": row.revision, "supersedes_revision": row.supersedes_revision,
                              "content_sha256": row.content_sha256 if available else None,
                              "confidence_basis": row.confidence_basis, "available": available,
                              "expires_at": row.expires_at, "created_at": row.created_at})
            return {"record_id": record.id, "current_revision": record.current_revision, "items": items,
                    "next_before": rows[MAX_TIMELINE-1].revision if len(rows)>MAX_TIMELINE else None}

    @app.get(BASE + "/{record_id}/diff")
    def diff(workspace_id: str, record_id: UUID, request: Request, response: Response,
             from_revision: int = Query(ge=1), to_revision: int = Query(ge=1)):
        response.headers["Cache-Control"] = "no-store"
        actor = principal(request)
        with factory() as session:
            _workspace(session, workspace_id)
            record = _record(session, workspace_id, str(record_id), actor)
            before, after = _revision(session, record, from_revision), _revision(session, record, to_revision)
            old, new = _readable(session, record, before, actor), _readable(session, record, after, actor)
            if old is None or new is None:
                raise HTTPException(409, "A compared revision is expired or unavailable")
            lines = difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                fromfile="revision-"+str(from_revision), tofile="revision-"+str(to_revision))
            # Keep unterminated deletions and additions visually separate, with
            # the standard marker showing their actual newline state.
            text = "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                           for line in lines)
            if len(text.encode("utf-8")) > 24000:
                raise HTTPException(413, "Diff exceeds display bound")
            return {"record_id": record.id, "from_revision": from_revision, "to_revision": to_revision,
                    "from_sha256": before.content_sha256, "to_sha256": after.content_sha256, "diff": text}
