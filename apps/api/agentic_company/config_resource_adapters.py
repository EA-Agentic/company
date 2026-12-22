"""Exact adapters over existing domain revisions, without copying private state."""
from datetime import datetime, timezone
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException
from sqlalchemy import select
from agentic_company.db import (KnowledgeRevisionRow, KnowledgeSourceRow, MemoryRecordRow,
                                 MemoryRevisionRow, OrganizationTemplateRow)
from agentic_company.organization_templates import OrganizationTemplate
from agentic_company.routine_models import RoutineRow
from agentic_company.m7_evaluation_models import EvaluationSuiteRow


def _identity(wid, kind, value):
    return str(uuid5(NAMESPACE_URL, f"agentic-company:{wid}:{kind}:{value}"))


def routine_ref(session, row, number):
    from agentic_company.routines import _version
    v, value, definition = _version(session, row, number)
    model = value["pins"]["model"]
    return ({"schema_version": 1, "workspace_id": row.workspace_id, "resource_kind": "routine",
             "resource_id": row.id, "revision_id": _identity(row.workspace_id, "routine-version", f"{row.id}:{number}"),
             "revision_number": number, "content_sha256": v.content_sha256},
            {"agent_id": definition.agent_id, "agent_version": model["agent_version"]})


def blueprint_ref(row):
    from agentic_company.config_repository import digest
    try:
        definition = OrganizationTemplate.model_validate_json(row.definition_json)
        if definition.name != row.name:
            raise ValueError("Name mismatch")
    except (ValueError, TypeError):
        raise HTTPException(409, "Blueprint revision integrity failed") from None
    content = {"workspace_id": row.workspace_id, "revision_id": row.id,
               "version": row.version, "definition": definition.model_dump(mode="json")}
    return ({"schema_version": 1, "workspace_id": row.workspace_id, "resource_kind": "blueprint",
             "resource_id": _identity(row.workspace_id, "blueprint", row.name), "revision_id": row.id,
             "revision_number": row.version, "content_sha256": digest(content)},
            {"skills": sorted({slug for role in definition.roles for slug in role.skills})})



# Only domains whose metadata is already readable by every Workspace reader
# can participate in this tree. Admin-only provider, credential, tool grant,
# directory and catalog definitions retain their existing private owners.
CONTENT_KINDS = {"knowledge_source": "knowledge-sources", "memory_note": "memory-notes"}


def _content_digest(value):
    from agentic_company.config_repository import digest
    return digest(value)


def _shared_ref(row, revision, kind, *, historical=False):
    """Reference existing shared content, never copy its bytes into history."""
    if (row.workspace_id != revision.workspace_id or row.visibility != "workspace"
            or row.status != "active" and not (historical and kind == "knowledge_source" and row.status == "revoked")):
        raise HTTPException(404, "Shared configuration reference unavailable")
    if kind == "knowledge_source":
        if revision.source_id != row.id or revision.artifact_id is not None or revision.parser_version is not None:
            raise HTTPException(404, "Direct shared Knowledge revision required")
        metadata = {"format": row.format}
    else:
        expiry = revision.expires_at
        if expiry is not None:
            expiry = expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry.astimezone(timezone.utc)
        if (revision.record_id != row.id or row.kind not in {"fact", "preference", "procedure"}
                or revision.source_turn_id is not None or revision.source_response_sha256 is not None
                or revision.message_excerpts_json is not None or revision.confidence_basis != "self_reported"
                or expiry is not None and expiry <= datetime.now(timezone.utc) and not historical):
            raise HTTPException(404, "Current explicitly shared user Memory note required")
        metadata = {"kind": row.kind, "expires_at": expiry.isoformat() if expiry else None}
    try:
        if (type(revision.revision) is not int or revision.revision < 1
                or sha256(revision.content.encode("utf-8")).hexdigest() != revision.content_sha256):
            raise ValueError()
        ref = {"schema_version": 1, "workspace_id": row.workspace_id, "resource_kind": kind,
               "resource_id": row.id, "revision_id": revision.id, "revision_number": revision.revision}
        return {**ref, "content_sha256": _content_digest({**ref, "metadata": metadata,
                                                         "content_sha256": revision.content_sha256})}
    except (ValueError, TypeError, AttributeError, UnicodeError):
        raise HTTPException(409, "Shared configuration reference integrity failed") from None


def evaluation_ref(session, row):
    # _suite owns definition canonicalization, including historical engines.
    from agentic_company.m7_evaluation_pipeline import _suite
    _suite(session, row.workspace_id, row.id)
    value = {"schema_version": 1, "workspace_id": row.workspace_id,
             "resource_kind": "evaluation_suite",
             "resource_id": _identity(row.workspace_id, "evaluation-suite", row.name),
             "revision_id": row.id, "revision_number": row.version}
    return {**value, "content_sha256": _content_digest({**value, "name": row.name,
                                                        "definition_sha256": row.definition_sha256})}



def tool_contract_review(wid, key):
    """Pin only an existing versioned built-in read function definition.

    Scope, effect and the exact schema are code-owned. Endpoint availability,
    live grants, credentials and execution authority remain in other domains.
    """
    from dataclasses import asdict
    from agentic_company.tool_registry import TOOLS, READ_TOOL_INPUTS, function_schema
    spec = TOOLS.get(key)
    if not spec or spec.effect != "read" or key not in READ_TOOL_INPUTS:
        raise HTTPException(404, "Versioned read tool contract unavailable")
    value = {"schema_version": 1, "workspace_id": wid, "resource_kind": "tool_contract",
             "resource_id": key, "revision_id": _identity(wid, "tool-contract-version", f"{key}:{spec.version}"),
             "revision_number": spec.version}
    definition = {"spec": asdict(spec), "function_schema": function_schema(key)}
    ref = {**value, "content_sha256": _content_digest({**value, **definition})}
    return {"revision": ref, "definition": definition, "execution_authority": False}


def tool_contract_ref(wid, key):
    return tool_contract_review(wid, key)["revision"]


def retired_shared_ref(session, wid, ref):
    """Internal recovery classification; never present this historical metadata.

    A forgotten Memory revision has deliberately been deleted. Its owning
    record is the durable tombstone; a cross-Workspace/missing/private record
    or malformed identity is never treated as a recoverable retirement.
    """
    if ref.resource_kind not in CONTENT_KINDS or ref.workspace_id != wid:
        return False
    model, rev_model = (KnowledgeSourceRow, KnowledgeRevisionRow) if ref.resource_kind == "knowledge_source" else (
                        MemoryRecordRow, MemoryRevisionRow)
    record = session.get(model, ref.resource_id, populate_existing=True)
    if not record or record.workspace_id != wid or record.visibility != "workspace":
        return False
    if ref.resource_kind == "memory_note" and record.status == "forgotten":
        return record.kind in {"fact", "preference", "procedure"} and record.current_revision == 0
    revision = session.get(rev_model, ref.revision_id, populate_existing=True)
    if not revision or revision.workspace_id != wid or revision.revision != ref.revision_number:
        return False
    if ref.resource_kind == "knowledge_source":
        if revision.source_id != record.id or revision.artifact_id is not None or revision.parser_version is not None:
            return False
        return record.status == "revoked" and _shared_ref(
            record, revision, ref.resource_kind, historical=True) == ref.model_dump(mode="json")
    if (record.status != "active" or revision.record_id != record.id
            or record.kind not in {"fact", "preference", "procedure"} or revision.source_turn_id is not None
            or revision.source_response_sha256 is not None or revision.message_excerpts_json is not None
            or revision.confidence_basis != "self_reported" or revision.expires_at is None):
        return False
    expiry = revision.expires_at
    expiry = expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry.astimezone(timezone.utc)
    return expiry <= datetime.now(timezone.utc) and _shared_ref(
        record, revision, ref.resource_kind, historical=True) == ref.model_dump(mode="json")


def resolve_extended_ref(session, wid, ref):
    if ref.resource_kind == "routine":
        row = session.get(RoutineRow, ref.resource_id, populate_existing=True)
        if not row or row.workspace_id != wid:
            raise HTTPException(404, "Routine revision unavailable")
        actual, definition = routine_ref(session, row, ref.revision_number)
        path = f"routines/{row.id}.json"
    elif ref.resource_kind == "blueprint":
        row = session.get(OrganizationTemplateRow, ref.revision_id, populate_existing=True)
        if not row or row.workspace_id != wid:
            raise HTTPException(404, "Blueprint revision unavailable")
        actual, definition = blueprint_ref(row)
        path = f"blueprints/{actual['resource_id']}.json"
    elif ref.resource_kind in CONTENT_KINDS:
        model, rev_model = (KnowledgeSourceRow, KnowledgeRevisionRow) if ref.resource_kind == "knowledge_source" else (
                            MemoryRecordRow, MemoryRevisionRow)
        row = session.get(model, ref.resource_id, populate_existing=True)
        revision = session.get(rev_model, ref.revision_id, populate_existing=True)
        if not row or not revision or row.workspace_id != wid or revision.workspace_id != wid:
            raise HTTPException(404, "Shared configuration reference unavailable")
        actual, definition = _shared_ref(row, revision, ref.resource_kind), {}
        path = f"{CONTENT_KINDS[ref.resource_kind]}/{row.id}.json"
    elif ref.resource_kind in {"model_contract", "mcp_catalog"}:
        from agentic_company.config_publications import Publication, published
        row = session.get(Publication, ref.revision_id, populate_existing=True)
        if not row or row.workspace_id != wid or row.kind != ref.resource_kind:
            raise HTTPException(404, "Published contract unavailable")
        actual, definition = published(row)["revision"], {}
        path = f"{row.kind}/{row.resource_id}.json"
    elif ref.resource_kind == "tool_contract":
        actual, definition = tool_contract_ref(wid, ref.resource_id), {}
        path = f"tool-contracts/{ref.resource_id}.json"
    elif ref.resource_kind == "evaluation_suite":
        row = session.get(EvaluationSuiteRow, ref.revision_id, populate_existing=True)
        if not row or row.workspace_id != wid:
            raise HTTPException(404, "Evaluation suite unavailable")
        actual, definition = evaluation_ref(session, row), {}
        path = f"evaluation-suites/{actual['resource_id']}.json"
    else:
        raise HTTPException(422, "Unsupported resource kind")
    return path, actual, definition


def extended_dependencies(resources, entries, skills):
    result = []
    for path, (kind, definition) in sorted(resources.items()):
        if kind == "routine":
            agent = entries.get(f"agents/{definition['agent_id']}.json")
            if not agent or agent["revision_number"] != definition["agent_version"]:
                raise HTTPException(409, "Routine requires its pinned Agent revision")
            result.append({"path": path, "revision": agent})
        elif kind == "blueprint":
            for slug in definition["skills"]:
                if slug not in skills:
                    raise HTTPException(409, "Blueprint requires exact Skill revisions")
                result.append({"path": path, "revision": skills[slug]})
    return result


def extended_refs(session, wid):
    routines = session.scalars(select(RoutineRow).where(RoutineRow.workspace_id == wid)
        .order_by(RoutineRow.id).limit(65)).all()
    templates = session.scalars(select(OrganizationTemplateRow).where(OrganizationTemplateRow.workspace_id == wid)
        .order_by(OrganizationTemplateRow.name, OrganizationTemplateRow.version.desc()).limit(65)).all()
    suites = session.scalars(select(EvaluationSuiteRow)
        .where(EvaluationSuiteRow.workspace_id == wid)
        .order_by(EvaluationSuiteRow.name, EvaluationSuiteRow.version.desc()).limit(65)).all()
    items = ([routine_ref(session, row, row.latest_version)[0] for row in routines[:64]]
             + [blueprint_ref(row)[0] for row in templates[:64]]
             + [evaluation_ref(session, row) for row in suites[:64]])
    from agentic_company.tool_registry import READ_TOOL_INPUTS
    reviews = [tool_contract_review(wid, key) for key in sorted(READ_TOOL_INPUTS)]
    items.extend(review["revision"] for review in reviews)
    partial = len(routines) > 64 or len(templates) > 64 or len(suites) > 64
    for model, rev_model, key, kind in (
        (KnowledgeSourceRow, KnowledgeRevisionRow, KnowledgeRevisionRow.source_id, "knowledge_source"),
        (MemoryRecordRow, MemoryRevisionRow, MemoryRevisionRow.record_id, "memory_note"),
    ):
        query = select(model, rev_model).join(rev_model,
            (key == model.id) & (rev_model.workspace_id == model.workspace_id)
            & (rev_model.revision == model.current_revision)).where(
                model.workspace_id == wid, model.visibility == "workspace", model.status == "active")
        if kind == "knowledge_source":
            query = query.where(rev_model.artifact_id.is_(None), rev_model.parser_version.is_(None))
        else:
            query = query.where(model.kind.in_(("fact", "preference", "procedure")),
                rev_model.source_turn_id.is_(None), rev_model.source_response_sha256.is_(None),
                rev_model.message_excerpts_json.is_(None), rev_model.confidence_basis == "self_reported",
                (rev_model.expires_at.is_(None)) | (rev_model.expires_at > datetime.now(timezone.utc)))
        rows = session.execute(query.order_by(model.id).limit(65)).all()
        partial = partial or len(rows) > 64
        items.extend(_shared_ref(row, revision, kind) for row, revision in rows[:64])
    from agentic_company.config_publications import Publication, published
    history = session.scalars(select(Publication).where(Publication.workspace_id == wid)
        .order_by(Publication.created_at.desc(), Publication.id).limit(65)).all()
    publications = [published(row) for row in history[:64]]
    items.extend(review["revision"] for review in publications)
    result = {"items": items, "truncated": partial or len(history) > 64, "tool_contract_reviews": reviews}
    if publications:
        result["published_contracts"] = publications
    return result
