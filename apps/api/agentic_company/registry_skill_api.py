"""Bounded native Skill package storage, independent review and pending import.

Quarantine does not authorize runtime execution. Only SKILL.md text can be
mapped to a native advisory Skill; scripts and other members stay inert.
"""
from __future__ import annotations

import hashlib
import re
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer
from starlette.concurrency import run_in_threadpool

from agentic_company.config_repository import Digest, Identifier, _utc_timestamp, request_digest, write_actor
from agentic_company.m6_native_registry import _active_workspace
from agentic_company.m6_skill_archive import (
    MAX_ARCHIVE, SKILL, SkillArchiveError, export_skill_archive, import_skill_archive,
)
from agentic_company.agent_skill_portability import AgentSkillPackage, export_agent_skill, import_agent_skill
from agentic_company.registry_skill_models import RegistrySkillPackageRow, RegistrySkillImportRow
from agentic_company.signed_skill_packages import SkillTrustError, require_trust
from agentic_company.skills_api import (
    SkillManifest, add_skill_revision, fingerprint, get_revision, revision_integrity,
)

BASE = "/api/workspaces/{wid}/registry/skill-packages"
MAX_PACKAGES = 32
PackageFormat = Literal["native", "agent_skills"]


def _parse_package(raw, package_format, expected_sha256=None):
    if package_format == "native":
        return import_skill_archive(raw, expected_sha256=expected_sha256)
    if package_format == "agent_skills":
        return import_agent_skill(raw, expected_sha256=expected_sha256)
    raise SkillArchiveError("Unknown quarantine format")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


class MappingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archive_sha256: Digest
    manifest_sha256: Digest
    title: str = Field(min_length=3, max_length=100)
    description: str = Field(min_length=10, max_length=600)
    scope: Literal["consultation", "conversation", "planning"] = "consultation"


class ReviewImport(MappingRequest):
    request_id: Identifier
    native_sha256: Digest
    expected_latest_version: int = Field(strict=True, ge=0, le=1000000)
    confirm_reviewed_advisory_only: Literal[True]


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{2,63}$")
    revision_id: Identifier
    content_sha256: Digest
    license: str = Field(min_length=1, max_length=120)
    provenance: str = Field(min_length=1, max_length=500)
    confirm_selected_content: Literal[True]
    package_format: PackageFormat = "native"


def _summary(row):
    return {"id": row.id, "workspace_id": row.workspace_id, "archive_sha256": row.archive_sha256,
            "manifest_sha256": row.manifest_sha256, "size_bytes": row.size_bytes,
            "package_format": row.package_format, "signer_key_id": row.signer_key_id,
            "detached_signature_present": row.detached_signature is not None,
            "created_at": _utc_timestamp(row.created_at), "execution_authority": False}


def _receipt(row):
    return {"package_id": row.package_id, "archive_sha256": row.archive_sha256,
            "manifest_sha256": row.manifest_sha256, "slug": row.slug, "revision_id": row.revision_id,
            "revision_version": row.revision_version, "native_sha256": row.native_sha256,
            "authority": row.authority, "created_at": _utc_timestamp(row.created_at),
            "initial_evaluation_state": "pending", "runtime_activated": False}


def _package(session, wid, pid):
    _active_workspace(session, wid)
    row = session.get(RegistrySkillPackageRow, pid, populate_existing=True)
    if row is None or row.workspace_id != wid:
        raise HTTPException(404, "Skill package unavailable")
    if len(row.archive) != row.size_bytes or _sha(row.archive) != row.archive_sha256:
        raise HTTPException(409, "Quarantine archive integrity failed")
    try:
        package = _parse_package(row.archive, row.package_format, row.manifest_sha256)
    except SkillArchiveError:
        raise HTTPException(409, "Quarantine manifest integrity failed") from None
    return row, package


def _mapping(row, package, payload):
    if (row.archive_sha256 != payload.archive_sha256
            or row.manifest_sha256 != payload.manifest_sha256):
        raise HTTPException(409, "Inspect the exact quarantined package")
    try:
        instructions = (package.body if isinstance(package, AgentSkillPackage)
                        else dict(package.files)[SKILL].decode("utf-8"))
        manifest = SkillManifest(slug=package.name, title=payload.title,
                                 description=payload.description, instructions=instructions,
                                 scope=payload.scope)
        # Reject normalization that silently truncates or changes the exact
        # reviewed instructions. Native export uses canonical native text.
        if manifest.instructions != instructions:
            raise ValueError("Native instructions require exact normalized text")
        fingerprint(manifest)
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise HTTPException(422, "Package cannot be mapped to the native advisory Skill profile") from None
    return manifest


def _require_trusted_package(row):
    try:
        return require_trust(row.workspace_id, row.package_format, row.archive_sha256,
                             row.manifest_sha256, row.signer_key_id, row.detached_signature)
    except SkillTrustError:
        raise HTTPException(409, "Current Skill package signature policy is not satisfied") from None


def _store(factory, request, wid, request_id, expected_sha256, raw, package_format="native",
           signer_key_id=None, detached_signature=None):
    if _sha(raw) != expected_sha256:
        raise HTTPException(409, "Archive byte identity mismatch")
    try:
        package = _parse_package(raw, package_format)
    except SkillArchiveError:
        raise HTTPException(422, "Unsupported or invalid Skill archive") from None
    with factory.begin() as session:
        actor = write_actor(session, request, wid, "admin")
        try:
            require_trust(wid, package_format, expected_sha256, package.content_sha256,
                          signer_key_id, detached_signature)
        except SkillTrustError:
            raise HTTPException(409, "Skill package signature policy is not satisfied") from None
        existing = session.scalar(select(RegistrySkillPackageRow).where(
            RegistrySkillPackageRow.workspace_id == wid, RegistrySkillPackageRow.request_id == request_id))
        if existing:
            if (existing.owner != actor or existing.archive_sha256 != expected_sha256
                    or existing.manifest_sha256 != package.content_sha256 or existing.archive != raw
                    or existing.package_format != package_format
                    or existing.signer_key_id != signer_key_id
                    or existing.detached_signature != detached_signature):
                raise HTTPException(409, "Package request identity changed")
            return _summary(existing)
        if session.scalar(select(RegistrySkillPackageRow.id).where(
            RegistrySkillPackageRow.workspace_id == wid,
            RegistrySkillPackageRow.archive_sha256 == expected_sha256)):
            raise HTTPException(409, "Exact archive already quarantined")
        count = session.scalar(select(func.count()).select_from(RegistrySkillPackageRow).where(
            RegistrySkillPackageRow.workspace_id == wid))
        if count >= MAX_PACKAGES:
            raise HTTPException(409, "Workspace quarantine capacity reached")
        row = RegistrySkillPackageRow(workspace_id=wid, request_id=request_id, owner=actor,
            archive_sha256=expected_sha256, manifest_sha256=package.content_sha256,
            size_bytes=len(raw), archive=raw, package_format=package_format,
            signer_key_id=signer_key_id, detached_signature=detached_signature)
        session.add(row)
        session.flush()
        return _summary(row)


def register_registry_skill_routes(app: FastAPI, factory):
    @app.post(BASE, status_code=201)
    async def upload(wid: Identifier, request_id: Identifier, expected_sha256: Digest, request: Request,
                     package_format: PackageFormat = "native"):
        if (request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                not in {"application/zip", "application/octet-stream"}
                or request.headers.get("content-encoding", "identity").lower() != "identity"):
            raise HTTPException(415, "Send raw ZIP bytes without content encoding")
        length = request.headers.get("content-length")
        if length is not None and (not length.isascii() or not length.isdecimal()
                                   or len(length) > 10 or int(length) > MAX_ARCHIVE):
            raise HTTPException(413, "Archive exceeds quarantine limit")
        data = bytearray()
        async for chunk in request.stream():
            if len(chunk) > MAX_ARCHIVE - len(data):
                raise HTTPException(413, "Archive exceeds quarantine limit")
            data.extend(chunk)
        signer_headers = request.headers.getlist("x-skill-signer-key-id")
        signature_headers = request.headers.getlist("x-skill-detached-signature")
        if len(signer_headers) > 1 or len(signature_headers) > 1:
            raise HTTPException(422, "Ambiguous detached signature headers")
        signer = signer_headers[0] if signer_headers else None
        signature = signature_headers[0] if signature_headers else None
        if ((signer is None) != (signature is None) or
                (signer is not None and (len(signer) != 64 or len(signature) != 88))):
            raise HTTPException(422, "Send both bounded detached signature headers")
        return await run_in_threadpool(_store, factory, request, wid, request_id,
                                       expected_sha256, bytes(data), package_format, signer, signature)

    @app.get(BASE)
    def list_packages(wid: Identifier, response: Response, after: Identifier | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _active_workspace(session, wid)
            query = select(RegistrySkillPackageRow).options(defer(RegistrySkillPackageRow.archive)).where(
                RegistrySkillPackageRow.workspace_id == wid)
            if after is not None:
                query = query.where(RegistrySkillPackageRow.id > after)
            rows = session.scalars(query.order_by(RegistrySkillPackageRow.id).limit(21)).all()
            items = []
            for row in rows[:20]:
                receipt = session.get(RegistrySkillImportRow, (wid, row.id))
                items.append({**_summary(row), "import": _receipt(receipt) if receipt else None})
            return {"items": items, "next_cursor": rows[19].id if len(rows) > 20 else None}

    @app.get(BASE + "/{pid}")
    def inspect(wid: Identifier, pid: Identifier, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            row, package = _package(session, wid, pid)
            receipt = session.get(RegistrySkillImportRow, (wid, pid))
            try:
                signature_current = _require_trusted_package(row)
                policy_satisfied = True
            except HTTPException:
                signature_current, policy_satisfied = False, False
            return {**_summary(row), "name": package.name, "version": package.version,
                    "license": package.license, "provenance": package.provenance,
                    "frontmatter": package.frontmatter if isinstance(package, AgentSkillPackage) else None,
                    "files": [{"path": name, "size_bytes": len(content), "sha256": _sha(content)}
                              for name, content in package.files],
                    "import": _receipt(receipt) if receipt else None,
                    "trusted_signature": signature_current, "signature_policy_satisfied": policy_satisfied}

    @app.get(BASE + "/{pid}/download")
    def download(wid: Identifier, pid: Identifier):
        with factory() as session:
            row, _ = _package(session, wid, pid)
            headers = {"Content-Disposition": 'attachment; filename="quarantined-skill.zip"',
                       "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                       "X-Skill-Archive-SHA256": row.archive_sha256,
                       "X-Skill-Manifest-SHA256": row.manifest_sha256}
            if row.signer_key_id is not None or row.detached_signature is not None:
                if (not isinstance(row.signer_key_id, str) or not re.fullmatch(r"[a-f0-9]{64}", row.signer_key_id)
                        or not isinstance(row.detached_signature, str) or not re.fullmatch(r"[A-Za-z0-9+/]{86}==", row.detached_signature)):
                    raise HTTPException(409, "Quarantine signature metadata integrity failed")
                # Preserve the detached envelope; retrieval is not current trust or import authority.
                headers.update({"X-Skill-Signer-Key-Id": row.signer_key_id,
                                "X-Skill-Detached-Signature": row.detached_signature})
            return Response(row.archive, media_type="application/octet-stream", headers=headers)

    @app.post(BASE + "/{pid}/preview")
    def preview(wid: Identifier, pid: Identifier, payload: MappingRequest):
        with factory() as session:
            row, package = _package(session, wid, pid)
            signature_current = _require_trusted_package(row)
            manifest = _mapping(row, package, payload)
            return {"package_id": pid, "archive_sha256": row.archive_sha256,
                    "manifest_sha256": row.manifest_sha256, "native_manifest": manifest.model_dump(mode="json"),
                    "native_sha256": fingerprint(manifest),
                    "ignored_members": [name for name, _ in package.files if name != SKILL],
                    "package_format": row.package_format,
                    "frontmatter_grants_authority": False, "trusted_signature": signature_current,
                    "runtime_activated": False}

    @app.post(BASE + "/{pid}/import", status_code=201)
    def import_revision(wid: Identifier, pid: Identifier, payload: ReviewImport, request: Request):
        try:
            with factory.begin() as session:
                reviewer = write_actor(session, request, wid, "review")
                row, package = _package(session, wid, pid)
                _require_trusted_package(row)
                security = request.app.state.security
                if security.enabled and row.owner == reviewer:
                    raise HTTPException(403, "Independent package reviewer required")
                manifest = _mapping(row, package, payload)
                if fingerprint(manifest) != payload.native_sha256:
                    raise HTTPException(409, "Review the exact mapped native Skill")
                request_sha = request_digest("registry-skill-import", payload, workspace_id=wid, package_id=pid)
                prior = session.scalar(select(RegistrySkillImportRow).where(
                    RegistrySkillImportRow.workspace_id == wid,
                    RegistrySkillImportRow.request_id == payload.request_id))
                if prior:
                    if prior.package_id != pid or prior.reviewer != reviewer or prior.request_sha256 != request_sha:
                        raise HTTPException(409, "Import request identity changed")
                    return _receipt(prior)
                if session.get(RegistrySkillImportRow, (wid, pid)):
                    raise HTTPException(409, "Package already imported; inspect recorded provenance")
                revision = add_skill_revision(session, wid, manifest, payload.expected_latest_version)
                session.flush()
                imported = RegistrySkillImportRow(workspace_id=wid, package_id=pid,
                    request_id=payload.request_id, request_sha256=request_sha, reviewer=reviewer,
                    authority="human_reviewer" if security.enabled else "local_confirmation",
                    archive_sha256=row.archive_sha256, manifest_sha256=row.manifest_sha256,
                    slug=revision.slug, revision_id=revision.id, revision_version=revision.version,
                    native_sha256=revision.content_sha256)
                session.add(imported)
                session.flush()
                return _receipt(imported)
        except IntegrityError:
            raise HTTPException(409, "Concurrent Skill import; refresh") from None

    @app.post(BASE + "/export")
    def export(wid: Identifier, payload: ExportRequest, request: Request):
        with factory.begin() as session:
            write_actor(session, request, wid, "admin")
            row = get_revision(session, wid, payload.slug, payload.revision_id)
            if row.content_sha256 != payload.content_sha256 or not revision_integrity(row):
                raise HTTPException(409, "Exact Skill revision unavailable")
            manifest = SkillManifest.model_validate_json(row.manifest_json)
            try:
                if payload.package_format == "agent_skills":
                    raw = export_agent_skill(name=row.slug, version=str(row.version), license=payload.license,
                        provenance=payload.provenance, description=manifest.description,
                        instructions=manifest.instructions, native_sha256=row.content_sha256)
                else:
                    raw = export_skill_archive(name=row.slug, version=str(row.version), license=payload.license,
                        provenance=payload.provenance, files={SKILL: manifest.instructions.encode("utf-8")})
                package = _parse_package(raw, payload.package_format)
            except (SkillArchiveError, UnicodeError):
                raise HTTPException(422, "Skill cannot be exported in the selected package format") from None
            return Response(raw, media_type="application/octet-stream",
                headers={"Content-Disposition": ('attachment; filename="agent-skill.zip"' if payload.package_format == "agent_skills"
                                                 else 'attachment; filename="native-skill.zip"'),
                         "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                         "X-Skill-Archive-SHA256": _sha(raw), "X-Skill-Manifest-SHA256": package.content_sha256})
