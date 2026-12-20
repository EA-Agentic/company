"""Independent read-only static QA worker, no LLM/Git credentials or code execution.

This does NOT run functional tests and is never allowed to change mission state.
"""
from __future__ import annotations

import json
import logging
import os
from agentic_company.secrets import database_url as resolve_database_url
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from agentic_company.db import (
    GitWorktreeRow, MissionExecutionRow, QAAuditRow,
    RepositoryCheckoutRow, make_session_factory,
)
from agentic_company.git_workspace import worktree_location
from agentic_company.qa_evidence import ArtifactBinding, Check, QAReport, _report, _syntax_check, verify_artifact
from agentic_company.manifest_executor import candidate_root, inspect_overlay
from agentic_company.patch_manifests import MANIFEST_PREFIX, reviewed_draft
from agentic_company.qa_routes import valid_execution, verified_proposal

LOG = logging.getLogger("agentic_company.static_qa")
LEASE_SECONDS = 90


def utcnow():
    return datetime.now(timezone.utc)


def recover_expired(factory: sessionmaker, *, current=None) -> int:
    current = current or utcnow()
    with factory.begin() as session:
        rows = session.scalars(select(QAAuditRow).where(
            QAAuditRow.state == "running", QAAuditRow.lease_until < current
        )).all()
        for row in rows:
            row.state = "interrupted"
            row.error_code = "QA_INTERRUPTED"
            row.claim_token = None
            row.lease_until = None
        return len(rows)


def claim(factory: sessionmaker, *, current=None):
    current = current or utcnow()
    with factory.begin() as session:
        execution_id = session.scalar(
            select(QAAuditRow.execution_id)
            .where(QAAuditRow.state == "queued", QAAuditRow.attempts < 2)
            .order_by(QAAuditRow.created_at).limit(1)
        )
        if not execution_id:
            return None
        token = str(uuid4())
        changed = session.execute(
            update(QAAuditRow)
            .where(QAAuditRow.execution_id == execution_id,
                   QAAuditRow.state == "queued", QAAuditRow.attempts < 2)
            .values(state="running", attempts=QAAuditRow.attempts + 1,
                    claim_token=token, lease_until=current + timedelta(seconds=LEASE_SECONDS))
        )
        if changed.rowcount != 1:
            return None
        audit = session.get(QAAuditRow, execution_id)
        try:
            execution = valid_execution(session, audit.workspace_id, audit.mission_id)
            if (execution.id != execution_id or execution.worktree_id != audit.worktree_id or
                execution.plan_sha256 != audit.plan_sha256 or
                execution.file_path != audit.file_path or
                execution.replacement_sha256 != audit.applied_sha256):
                raise ValueError("Stale artifact binding")
            wt = session.get(GitWorktreeRow, execution.worktree_id)
            checkout = session.get(RepositoryCheckoutRow, wt.checkout_id)
            proposal = verified_proposal(session, execution)
        except (HTTPException, ValueError, AttributeError):
            audit.state = "invalid"
            audit.error_code = "QA_AUTHORITY_INVALID"
            audit.claim_token = None
            audit.lease_until = None
            return None
        artifact = ArtifactBinding(
            workspace_id=audit.workspace_id, mission_id=audit.mission_id,
            execution_id=execution_id, worktree_id=audit.worktree_id,
            file_path=audit.file_path, plan_sha256=audit.plan_sha256,
            applied_sha256=audit.applied_sha256,
            source_kind="model" if proposal else "manual",
            proposal_id=proposal.id if proposal else None,
            proposal_sha256=proposal.replacement_sha256 if proposal else None,
        )
        return execution_id, token, artifact, checkout.source_id


def finish(factory: sessionmaker, execution_id: str, token: str, *,
           report: QAReport | None, error: str | None = None, current=None) -> bool:
    current = current or utcnow()
    with factory.begin() as session:
        row = session.scalar(select(QAAuditRow).where(
            QAAuditRow.execution_id == execution_id,
            QAAuditRow.state == "running", QAAuditRow.claim_token == token,
            QAAuditRow.lease_until >= current
        ).with_for_update())
        if not row:
            return False
        try:
            execution = valid_execution(session, row.workspace_id, row.mission_id)
            if (execution.id != execution_id or execution.worktree_id != row.worktree_id or
                    execution.plan_sha256 != row.plan_sha256 or
                    execution.file_path != row.file_path or
                    execution.replacement_sha256 != row.applied_sha256):
                raise ValueError("Stale artifact")
            proposal = verified_proposal(session, execution)
        except (HTTPException, ValueError):
            row.state = "invalid"
            row.error_code = "QA_AUTHORITY_INVALID"
            row.claim_token = None
            row.lease_until = None
            return True
        if report:
            if (report.artifact.execution_id != row.execution_id or
                    report.artifact.mission_id != row.mission_id or
                    report.artifact.workspace_id != row.workspace_id or
                    report.artifact.worktree_id != row.worktree_id or
                    report.artifact.file_path != row.file_path or
                    report.artifact.plan_sha256 != row.plan_sha256 or
                    report.artifact.applied_sha256 != row.applied_sha256 or
                    report.artifact.source_kind != ("model" if proposal else "manual") or
                    report.artifact.proposal_id != (proposal.id if proposal else None) or
                    report.artifact.proposal_sha256 != (proposal.replacement_sha256 if proposal else None)):
                row.state = "invalid"
                row.error_code = "QA_REPORT_IDENTITY_INVALID"
            else:
                row.report_json = json.dumps(report.to_dict(), sort_keys=True)
                row.state = report.status  # blocked when only static checks pass
                row.error_code = None
        else:
            row.state = "failed"
            row.error_code = error or "QA_CHECK_FAILED"
        row.claim_token = None
        row.lease_until = None
        return True


def _verify_manifest(factory, root, artifact, source_id):
    """Independently read back all bytes in the selected execution slot."""
    with factory() as session:
        execution = valid_execution(session, artifact.workspace_id, artifact.mission_id)
        patch = verified_proposal(session, execution)
        if patch is None or execution.id != artifact.execution_id:
            raise ValueError("Missing or stale model manifest")
        tree = session.get(GitWorktreeRow, artifact.worktree_id)
        snapshot, proposal = reviewed_draft(patch, source_id=source_id, checkout_id=tree.checkout_id, revision=tree.revision_sha)
        receipt = inspect_overlay(candidate_root=candidate_root(root), claim_id=UUID(execution.id),
                                  snapshot=snapshot, proposal=proposal)
        if json.loads(execution.evidence_json).get("manifest") != receipt:
            raise ValueError("Published manifest receipt changed")
    checks = [Check("manifest_sha256", "pass", "ALL_POSTIMAGES_MATCH"),
              Check("revision", "pass", snapshot.scope.revision)]
    for item in proposal.files:
        syntax = _syntax_check(item.path, item.replacement.encode())
        checks.append(Check("source_syntax:" + item.path, syntax.status, syntax.code))
    checks.append(Check("functional_tests", "not_run", "SANDBOX_TESTS_REQUIRED"))
    return _report(artifact, tuple(checks))


def process_one(factory: sessionmaker, root: Path) -> bool:
    recover_expired(factory)
    job = claim(factory)
    if job is None:
        return False
    execution_id, token, artifact, source_id = job
    try:
        # The root is an administrator-controlled volume, never a request path.
        root = root.resolve(strict=True)
        tree = worktree_location(root, artifact.workspace_id, source_id, artifact.worktree_id)
        if tree.is_symlink() or not tree.is_dir() or not tree.resolve().is_relative_to(root):
            raise ValueError("Unsafe worktree")
        if artifact.file_path.startswith(MANIFEST_PREFIX):
            report = _verify_manifest(factory, root, artifact, source_id)
        else:
            report = verify_artifact(tree, artifact)
        if not finish(factory, execution_id, token, report=report):
            LOG.warning("Ignored stale QA result for %s", execution_id)
    except Exception:
        # Never write source bytes, user code or raw exceptions to the database.
        if not finish(factory, execution_id, token, report=None, error="QA_CHECK_FAILED"):
            LOG.warning("Ignored stale QA failure for %s", execution_id)
    return True


from agentic_company.worker_observation import observed_worker


@observed_worker('static_qa', None)
def main():
    logging.basicConfig(level=logging.INFO)
    url = resolve_database_url()
    if not url.startswith("postgresql"):
        raise RuntimeError("Independent QA worker requires PostgreSQL")
    engine, factory = make_session_factory(url, expected_role=os.getenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE"))
    root = Path(os.environ.get("AGENTIC_COMPANY_WORKSPACE_ROOT", "/var/lib/agentic_company"))
    LOG.info("Static QA worker started: read-only filesystem; no code execution")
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
