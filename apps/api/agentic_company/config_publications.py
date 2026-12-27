"""Explicit admin publication. Never resolve historical pins from mutable live rows."""
import hashlib
import json
from typing import Literal

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import Digest, Identifier, digest, write_actor
from agentic_company.config_resource_adapters import _identity
from agentic_company.db import McpServerRow, ModelProfileRow
from agentic_company.version_control_models import PublishedContractRow as Publication

SOURCES = {"model_contract": ModelProfileRow, "mcp_catalog": McpServerRow}


class Publish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["model_contract", "mcp_catalog"]
    source_id: Identifier
    version: int = Field(strict=True, ge=1)
    expected_sha256: Digest


def _definition(row):
    if isinstance(row, ModelProfileRow):
        return {"model_sha256": digest([row.workspace_id, row.model_id, row.response_model_id]),
                "image_input": row.image_input_enabled, "tool_calling": row.tool_calling_enabled,
                "structured_output": row.structured_output_enabled, "timeout_seconds": row.timeout_seconds,
                "reasoning_sha256": digest(row.reasoning_effort)}
    try:
        raw = row.catalog_json
        if not raw or len(raw) > 1048576 or hashlib.sha256(raw.encode()).hexdigest() != row.catalog_sha256:
            raise ValueError
        tools = json.loads(raw)
        if not isinstance(tools, list) or len(tools) > 32:
            raise ValueError
        # Remote names, descriptions, defaults and schema text are untrusted.
        return {"catalog_sha256": row.catalog_sha256, "tools": [
            {"name_sha256": digest([row.workspace_id, tool["name"]]),
             "schema_sha256": digest(tool["input_schema"])} for tool in tools]}
    except (KeyError, TypeError, ValueError, RecursionError):
        raise HTTPException(409, "Discover a valid catalog before publication") from None


def _review(wid, kind, resource, version, definition):
    ref = {"schema_version": 1, "workspace_id": wid, "resource_kind": kind, "resource_id": resource,
           "revision_number": version, "revision_id": _identity(wid, kind, f"{resource}:{version}")}
    ref["content_sha256"] = digest({**ref, "definition": definition})
    return {"revision": ref, "definition": definition, "execution_authority": False}


def _candidate(row, kind):
    resource = _identity(row.workspace_id, kind + "-source", row.id)
    review = _review(row.workspace_id, kind, resource, row.version, _definition(row))
    return {"source_id": row.id, "name": row.name, "review": review}


def published(row):
    review = _review(row.workspace_id, row.kind, row.resource_id, row.version, json.loads(row.definition_json))
    ref = review["revision"]
    if ref["revision_id"] != row.id or ref["content_sha256"] != row.content_sha256:
        raise HTTPException(409, "Published contract integrity check failed")
    return review


def register_publications(app, factory):
    base = "/api/workspaces/{wid}/version-control"

    @app.get(base + "/contract-candidates")
    def candidates(wid: str, response: Response,
                   source_kind: Literal["model_contract", "mcp_catalog"] | None = None,
                   after: Identifier | None = None):
        if after is not None and source_kind is None:
            raise HTTPException(400, "A continuation requires its source kind")
        response.headers["Cache-Control"] = "no-store"
        items = []
        continuations = {}
        with factory() as session:
            for kind, model in SOURCES.items():
                if source_kind and kind != source_kind:
                    continue
                query = select(model).where(model.workspace_id == wid)
                if model is McpServerRow:
                    query = query.where(model.catalog_json.is_not(None))
                if after is not None:
                    if session.scalar(query.where(model.id == after)) is None:
                        raise HTTPException(409, "Source cursor unavailable. Reload private sources.")
                    query = query.where(model.id > after)
                rows = session.scalars(query.order_by(model.id).limit(33)).all()
                if len(rows) > 32:
                    continuations[kind] = rows[31].id
                items.extend(_candidate(row, kind) for row in rows[:32])
        return {"items": items, "truncated": bool(continuations), "continuations": continuations}

    @app.get(base + "/contract-publications")
    def older(wid: str, before: Identifier, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            cursor = session.scalar(select(Publication).where(
                Publication.workspace_id == wid, Publication.id == before))
            if cursor is None:
                raise HTTPException(404, "Publication unavailable")
            published(cursor)
            rows = session.scalars(select(Publication).where(
                Publication.workspace_id == wid,
                (Publication.created_at < cursor.created_at) |
                ((Publication.created_at == cursor.created_at) & (Publication.id > cursor.id))
            ).order_by(Publication.created_at.desc(), Publication.id).limit(65)).all()
            return {"items": [published(row) for row in rows[:64]], "more": len(rows) > 64}

    @app.post(base + "/contract-publications")
    def publish(wid: str, payload: Publish, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "admin")
            model = SOURCES[payload.kind]
            row = session.scalar(select(model).where(model.workspace_id == wid,
                model.id == payload.source_id).with_for_update())
            if not row:
                raise HTTPException(404, "Contract source unavailable")
            review = _candidate(row, payload.kind)["review"]
            ref = review["revision"]
            if row.version != payload.version or ref["content_sha256"] != payload.expected_sha256:
                raise HTTPException(409, "Contract changed. Review the current definition again.")
            existing = session.get(Publication, ref["revision_id"])
            if existing:
                if published(existing) != review:
                    raise HTTPException(409, "Contract version already published with different content")
                return review
            session.add(Publication(id=ref["revision_id"], workspace_id=wid, resource_id=ref["resource_id"],
                kind=payload.kind, version=row.version, author=actor, content_sha256=ref["content_sha256"],
                definition_json=canonical_json(review["definition"]).decode()))
            return review
