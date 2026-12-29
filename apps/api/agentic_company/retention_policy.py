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
    groups = {name: {"count": 0, "bytes": 0} for name in ("active", "archived", "revoked", "other")}
    for state, count, size in session.execute(query):
        name = state if state in ("active", "archived", "revoked") else "other"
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


def _assert_unreferenced(session, wid, aid):
    """Conservatively block any use, including retired and in-flight work."""
    from agentic_company.db import (ConversationMessageRow, KnowledgeImportRow, KnowledgeRevisionRow,
                                    MissionTaskWorkReportRow, ModelRunRow, ModelRunCallRow)
    from agentic_company.mission_delivery_models import MissionContractRevisionRow, MissionDocumentOutputRow
    from agentic_company.routine_admission_models import RoutineOutputDecisionRow
    from agentic_company.version_control_models import WorkspaceConfigReleaseRow
    from agentic_company.work_discussion_models import WorkDiscussionRevisionRow
    from agentic_company.workbench_job_models import WorkbenchJobRow

    for model in (KnowledgeImportRow, KnowledgeRevisionRow, MissionDocumentOutputRow, MissionTaskWorkReportRow,
                  RoutineOutputDecisionRow, WorkDiscussionRevisionRow, WorkbenchJobRow):
        if session.scalar(select(model.artifact_id).where(
                model.workspace_id == wid, model.artifact_id == aid).limit(1)):
            raise HTTPException(409, "Retained artifact reference")
    # Canonical UUIDs are serialized as unescaped ASCII. A match in unrelated
    # text can only block the operation. Never reveal the referencing object.
    for model, column in ((ConversationMessageRow, ConversationMessageRow.attachments_json),
                          (MissionContractRevisionRow, MissionContractRevisionRow.contract_json),
                          (ModelRunRow, ModelRunRow.reference_claims_json),
                          (ModelRunCallRow, ModelRunCallRow.context_manifest_json),
                          (WorkspaceConfigReleaseRow, WorkspaceConfigReleaseRow.manifest_json)):
        if session.scalar(select(model.workspace_id).where(
                model.workspace_id == wid, func.lower(column).contains(aid)).limit(1)):
            raise HTTPException(409, "Retained artifact reference")


def _owned(session, wid, aid, actor, *, lock):
    query = select(ManagedArtifactRow).where(ManagedArtifactRow.workspace_id == wid,
        ManagedArtifactRow.id == aid, ManagedArtifactRow.owner_principal_id == actor,
        ManagedArtifactRow.visibility == "private", ManagedArtifactRow.media_type == "text/plain",
        ManagedArtifactRow.status.in_(("active", "archived")))
    row = session.scalar(query.with_for_update() if lock else query)
    if not row:
        raise HTTPException(404, "Private text upload unavailable")
    verified_content(row)
    return row


def _decision(row, generation, action, days):
    return {"workspace_id": row.workspace_id, "artifact_id": row.id,
              "generation": generation, "content_sha256": row.sha256,
              "action": action,
              "size_bytes": row.size_bytes, "filename": row.filename, "older_than_days": days,
              "created_at": utc_timestamp(row.created_at).isoformat(), "visibility": "private",
              "bytes_deleted": 0, "backups_changed": False}


def verify_retention_history(row, events):
    """Replay redacted receipts without making the restored bytes available."""
    generation = 0
    for event in events:
        action = "restore" if generation % 2 else "archive"
        if (event.workspace_id != row.workspace_id or event.artifact_id != row.id
                or event.actor != row.owner_principal_id or event.content_sha256 != row.sha256
                or row.visibility != "private" or row.media_type != "text/plain"
                or type(event.generation) is not int or type(event.older_than_days) is not int
                or event.generation != generation + 1 or event.action != action
                or not 1 <= event.older_than_days <= 3650
                or event.review_sha256 != digest(_decision(row, generation, action, event.older_than_days))):
            raise ValueError("Invalid retention receipt")
        generation += 1
    if (row.status == "archived") != bool(generation % 2):
        raise ValueError("Archive state differs from retention history")
    return generation


def _verified_generation(session, row):
    from agentic_company.db import ArtifactRetentionEventRow as Event

    # A matching last action cannot establish that the earlier chain is intact.
    events = session.scalars(select(Event).where(Event.workspace_id == row.workspace_id,
        Event.artifact_id == row.id).order_by(Event.generation).execution_options(yield_per=128))
    try:
        return verify_retention_history(row, events)
    except ValueError:
        raise HTTPException(409, "Retention history differs from the selected upload") from None
    finally:
        events.close()


def _review(session, row, days):
    generation = _verified_generation(session, row)
    if row.status == "active" and utc_timestamp(row.created_at) > datetime.now(timezone.utc) - timedelta(days=days):
        raise HTTPException(409, "Upload is newer than the selected age")
    _assert_unreferenced(session, row.workspace_id, row.id)
    review = _decision(row, generation,
                       "restore" if row.status == "archived" else "archive", days)
    return {"review": review, "review_sha256": digest(review)}


def review_retention(session, wid, aid, actor, days):
    return _review(session, _owned(session, wid, aid, actor, lock=False), days)


def apply_retention(session, wid, aid, actor, payload):
    from agentic_company.db import ArtifactRetentionEventRow as Event

    row = _owned(session, wid, aid, actor, lock=True)
    prior = session.scalar(select(Event).where(Event.workspace_id == wid, Event.actor == actor,
                                               Event.request_id == str(payload.request_id)))
    if prior:
        if (prior.artifact_id != aid or prior.action != payload.confirm_action or
                prior.review_sha256 != payload.expected_review_sha256 or prior.older_than_days != payload.older_than_days
                or prior.content_sha256 != row.sha256):
            raise HTTPException(409, "Retention request identity already used")
        _verified_generation(session, row)
        event = prior
    else:
        current = _review(session, row, payload.older_than_days)
        if (current["review_sha256"] != payload.expected_review_sha256
                or current["review"]["action"] != payload.confirm_action):
            raise HTTPException(409, "Review the current retention decision")
        event = Event(workspace_id=wid, artifact_id=aid, actor=actor, request_id=str(payload.request_id),
                      generation=current["review"]["generation"] + 1, action=payload.confirm_action,
                      content_sha256=row.sha256, review_sha256=payload.expected_review_sha256,
                      older_than_days=payload.older_than_days)
        session.add(event)
        row.status = "archived" if event.action == "archive" else "active"
        session.flush()
    return {"workspace_id": wid, "artifact_id": aid, "generation": event.generation,
            "recorded_action": event.action, "request_id": event.request_id, "review_sha256": event.review_sha256,
            "content_sha256": event.content_sha256, "current_status": row.status,
            "bytes_deleted": 0, "backups_changed": False}
