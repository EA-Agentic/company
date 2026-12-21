"""Conservative owner-scoped retention inventory.

Revocation is a tombstone, not deletion. Managed bytes can be referenced by
immutable evidence and historic Run manifests. No physical purge is allowed
by this initial policy and no private artifact identifiers are returned.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException

from sqlalchemy import func, select

from agentic_company.config_repository import digest
from agentic_company.db import ManagedArtifactRow
from agentic_company.managed_artifacts import readable_artifact, verified_content

MAX_ARCHIVE_ITEMS = 16


def retention_preview(session, workspace_id: str, actor: str, older_than_days: int, artifact_ids=()):
    if type(older_than_days) is not int or not 1 <= older_than_days <= 3650:
        raise ValueError("Retention preview age is outside the supported range")
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    row = ManagedArtifactRow
    query = select(row.status, func.count(), func.coalesce(func.sum(row.size_bytes), 0)).where(
        row.workspace_id == workspace_id, row.owner_principal_id == actor,
        row.created_at <= cutoff).group_by(row.status)
    groups = {name: {"count": 0, "bytes": 0} for name in ("active", "revoked", "other")}
    for state, count, size in session.execute(query):
        name = state if state in ("active", "revoked") else "other"
        groups[name]["count"] += int(count)
        groups[name]["bytes"] += int(size)
    result = {"schema_version": 1, "scope": "current_owner_in_workspace", "cutoff_created_at": cutoff,
              "older_than_days": older_than_days, "artifacts": groups, "dry_run": True,
              "physical_purge_available": False, "bytes_reclaimable_confirmed": 0,
              "backup_retention_included": False}
    if artifact_ids:
        result["archive"] = archive_manifest(session, workspace_id, actor, cutoff, artifact_ids)
    return result


def utc_timestamp(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def archive_manifest(session, workspace_id, actor, cutoff, artifact_ids):
    """Review exact selected owner-readable artifacts before independent download.

    This does not grant future read access or revoke any source. Only the
    ordinary current artifact endpoint can return the verified bytes.
    """
    ids = [str(value) for value in artifact_ids]
    try:
        if (not 1 <= len(ids) <= MAX_ARCHIVE_ITEMS or len(set(ids)) != len(ids)
                or any(str(UUID(value)) != value for value in ids)):
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid archive selection") from None
    entries = []
    for artifact_id in sorted(ids):
        row = readable_artifact(session, workspace_id, artifact_id, actor, owner_only=True)
        if utc_timestamp(row.created_at) > cutoff:
            raise HTTPException(409, "Artifact is outside the reviewed retention age")
        verified_content(row)
        entries.append({"artifact_id": row.id, "sha256": row.sha256, "size_bytes": row.size_bytes,
                        "filename": row.filename, "media_type": row.media_type,
                        "created_at": utc_timestamp(row.created_at).isoformat(),
                        "download_href": f"/api/workspaces/{workspace_id}/artifacts/{row.id}/content"})
    manifest = {"schema_version": 1, "workspace_id": workspace_id, "scope": "current_owner_in_workspace",
                "cutoff_created_at": cutoff.isoformat(), "items": entries,
                "size_bytes": sum(item["size_bytes"] for item in entries)}
    return {"manifest": manifest, "manifest_sha256": digest(manifest), "contains_content": False,
            "downloads_reauthorize": True, "physical_purge_available": False}
