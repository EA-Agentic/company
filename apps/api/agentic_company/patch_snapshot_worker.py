"""No-model, read-only source snapshot worker for bounded AI patch proposals.

Only this worker mounts repository files; it cannot call an LLM and cannot
modify source code. Symlink-safe, directory-descriptor-relative file reads
limit each read to an approved, regular UTF-8 source file.
"""
from __future__ import annotations

import hashlib
import logging
import os
from agentic_company.secrets import database_url as resolve_database_url
import stat
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from agentic_company.db import (
    GitWorktreeRow, MissionApprovalRow, MissionPatchDraftRow, MissionRow,
    RepositoryCheckoutRow, make_session_factory,
)
from agentic_company.git_workspace import worktree_location
from agentic_company.patch_manifests import MANIFEST_PREFIX, Selection, Scope, canonical, capture_snapshot
from agentic_company.mission_delivery import validate_target, digest

LOG = logging.getLogger("agentic_company.patch_snapshot")
MAX_SOURCE_BYTES = 24576
LEASE_SECONDS = 90


class SnapshotError(Exception):
    pass


def now():
    return datetime.now(timezone.utc)


def read_scoped_file(root: Path, wid: str, source_id: str, worktree_id: str, relative: str):
    try:
        parts = validate_target(relative).split("/")
        resolved = root.resolve(strict=True)
        tree = worktree_location(resolved, wid, source_id, worktree_id)
        if not tree.is_dir() or tree.is_symlink() or not tree.resolve().is_relative_to(resolved):
            raise SnapshotError("WORKTREE_NOT_FOUND")

        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        directory = os.open(tree, flags)
        try:
            for name in parts[:-1]:
                next_fd = os.open(name, flags, dir_fd=directory)
                os.close(directory)
                directory = next_fd
            file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                info = os.fstat(file_fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SOURCE_BYTES:
                    raise SnapshotError("UNSUPPORTED_SOURCE")
                with os.fdopen(file_fd, "rb", closefd=False) as reader:
                    data = reader.read(MAX_SOURCE_BYTES + 1)
                if len(data) > MAX_SOURCE_BYTES or b"\x00" in data:
                    raise SnapshotError("UNSUPPORTED_SOURCE")
                try:
                    value = data.decode("utf-8")
                except UnicodeDecodeError:
                    raise SnapshotError("SOURCE_NOT_UTF8") from None
                return value, hashlib.sha256(data).hexdigest()
            finally:
                os.close(file_fd)
        finally:
            os.close(directory)
    except SnapshotError:
        raise
    except (ValueError, OSError, FileNotFoundError, RuntimeError):
        raise SnapshotError("SOURCE_READ_FAILED") from None


def recover_expired(factory: sessionmaker, *, current=None):
    current = current or now()
    with factory.begin() as session:
        rows = session.scalars(select(MissionPatchDraftRow).where(
            MissionPatchDraftRow.state == "reading",
            MissionPatchDraftRow.lease_until < current,
        )).all()
        for row in rows:
            row.state = "interrupted"
            row.error_code = "SNAPSHOT_INTERRUPTED"
            row.claim_token = None
            row.lease_until = None
        return len(rows)


def claim(factory: sessionmaker, *, current=None):
    current = current or now()
    with factory.begin() as session:
        mid = session.scalar(select(MissionPatchDraftRow.mission_id).where(
            MissionPatchDraftRow.state == "queued",
            MissionPatchDraftRow.snapshot_attempts < 2,
        ).order_by(MissionPatchDraftRow.created_at).limit(1))
        if not mid:
            return None
        token = str(uuid4())
        result = session.execute(update(MissionPatchDraftRow).where(
            MissionPatchDraftRow.mission_id == mid,
            MissionPatchDraftRow.state == "queued",
            MissionPatchDraftRow.snapshot_attempts < 2,
        ).values(
            state="reading", phase="snapshot", claim_token=token,
            snapshot_attempts=MissionPatchDraftRow.snapshot_attempts + 1,
            lease_until=current + timedelta(seconds=LEASE_SECONDS),
        ))
        if result.rowcount != 1:
            return None
        row = session.scalar(select(MissionPatchDraftRow).where(MissionPatchDraftRow.mission_id == mid))
        mission = session.get(MissionRow, mid)
        approval = session.get(MissionApprovalRow, mid)
        tree = session.get(GitWorktreeRow, row.worktree_id)
        checkout = session.get(RepositoryCheckoutRow, tree.checkout_id) if tree else None
        if not mission or mission.workspace_id != row.workspace_id or (
            mission.state != "approved" or not mission.proposal_json
        ) or not approval or approval.plan_sha256 != row.plan_sha256 or (
            digest(mission.proposal_json) != row.plan_sha256
        ) or not tree or tree.workspace_id != row.workspace_id or tree.state != "ready" or (
            not checkout or checkout.workspace_id != row.workspace_id or checkout.state != "ready"
        ):
            row.state = "invalid"
            row.error_code = "SNAPSHOT_AUTHORITY_INVALID"
            row.claim_token = None
            row.lease_until = None
            return None
        target = row.file_path
        if target.startswith(MANIFEST_PREFIX):
            try:
                target = Selection.model_validate_json(row.snapshot_text)
                if target.target != row.file_path or target.scope != Scope(
                    workspace_id=row.workspace_id, source_id=checkout.source_id,
                    worktree_id=tree.id, checkout_id=checkout.id, revision=tree.revision_sha,
                ):
                    raise ValueError("Selection changed")
            except ValueError:
                row.state = "invalid"
                row.error_code = "SNAPSHOT_SELECTION_CHANGED"
                row.claim_token = row.lease_until = None
                return None
        return mid, token, row.workspace_id, checkout.source_id, row.worktree_id, target


def finish(factory: sessionmaker, mid: str, token: str, *,
           text: str | None, sha: str | None, error: str | None = None, current=None) -> bool:
    current = current or now()
    with factory.begin() as session:
        row = session.scalar(select(MissionPatchDraftRow).where(
            MissionPatchDraftRow.mission_id == mid,
            MissionPatchDraftRow.state == "reading",
            MissionPatchDraftRow.claim_token == token,
            MissionPatchDraftRow.lease_until >= current,
        ).with_for_update())
        if not row:
            return False
        mission = session.get(MissionRow, mid)
        approval = session.get(MissionApprovalRow, mid)
        if not mission or mission.state != "approved" or (
            not mission.proposal_json or digest(mission.proposal_json) != row.plan_sha256
        ) or not approval or approval.plan_sha256 != row.plan_sha256:
            row.state = "invalid"
            row.error_code = "SNAPSHOT_AUTHORITY_INVALID"
        elif error:
            row.state = "failed"
            row.error_code = error
        elif text is not None and sha:
            row.snapshot_text = text
            row.snapshot_sha256 = sha
            row.state = "ready_for_model"
            row.phase = "model"
        else:
            row.state = "failed"
            row.error_code = "SNAPSHOT_FAILED"
        row.claim_token = None
        row.lease_until = None
        return True


def process_one(factory: sessionmaker, root: Path) -> bool:
    recover_expired(factory)
    item = claim(factory)
    if not item:
        return False
    mid, token, wid, source_id, tree_id, path = item
    try:
        if isinstance(path, Selection):
            snapshot = capture_snapshot(root, path.scope, list(path.paths))
            text, sha = canonical(snapshot).decode(), snapshot.digest
        else:
            text, sha = read_scoped_file(root, wid, source_id, tree_id, path)
        finish(factory, mid, token, text=text, sha=sha)
    except SnapshotError as exc:
        finish(factory, mid, token, text=None, sha=None, error=str(exc))
    except ValueError:
        finish(factory, mid, token, text=None, sha=None, error="MANIFEST_SNAPSHOT_INVALID")
    except Exception:
        LOG.exception("Snapshot failed, private exception not written to business state")
        finish(factory, mid, token, text=None, sha=None, error="SNAPSHOT_FAILED")
    return True


from agentic_company.worker_observation import observed_worker


@observed_worker('snapshot', None)
def main():
    logging.basicConfig(level=logging.INFO)
    url = resolve_database_url()
    if not url.startswith("postgresql"):
        raise RuntimeError("Snapshot worker requires PostgreSQL")
    engine, factory = make_session_factory(url, expected_role=os.getenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE"))
    root = Path(os.environ.get("AGENTIC_COMPANY_WORKSPACE_ROOT", "/var/lib/agentic_company"))
    try:
        while True:
            if not process_one(factory, root):
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
