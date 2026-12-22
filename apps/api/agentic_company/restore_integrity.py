"""Offline integrity inspection of a restored PostgreSQL database.

Run with writers stopped and an explicitly configured read-only DB credential.
This command never activates a release, repairs rows, grants access or exposes
artifact content, endpoints, credentials or identity identifiers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict, deque

from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session

from agentic_company.config_repository import get_commit
from agentic_company.config_releases import _release
from agentic_company.config_runtime_activation import _receipt
from agentic_company.db import ManagedArtifactRow, ModelConnectionRow, SkillRevisionRow
from agentic_company.managed_identity_models import ManagedMembershipRow
from agentic_company.model_connections import cipher, read_bound_envelope
from agentic_company.migration_check import verify_critical_scope_constraints
from agentic_company.registry_skill_api import _parse_package
from agentic_company.registry_skill_models import RegistrySkillImportRow, RegistrySkillPackageRow
from agentic_company.secrets import database_url
from agentic_company.service_identity_models import ServiceGrantRow
from agentic_company.signed_skill_packages import require_trust
from agentic_company.skills_api import revision_integrity
from agentic_company.version_control_models import (
    WorkspaceConfigActivationRow, WorkspaceConfigBranchRow, WorkspaceConfigChannelEventRow, WorkspaceConfigCommitRow,
    WorkspaceConfigRefEventRow, WorkspaceConfigReleaseRow,
)

MAX_ROWS = 100000


def repository_graph(rows):
    """Check all commit parents and cycles in linear time within the scan bound."""
    nodes = {(row.workspace_id, row.id): (row.parent_id, row.merge_parent_id) for row in rows}
    pending = {}
    children = defaultdict(list)
    for key, parents in nodes.items():
        parent, merge_parent = parents
        if merge_parent is not None and (parent is None or merge_parent == parent):
            raise ValueError("Invalid merge ancestry")
        refs = [(key[0], parent_id) for parent_id in parents if parent_id is not None]
        if any(ref not in nodes for ref in refs):
            raise ValueError("Commit parent unavailable in workspace")
        pending[key] = len(refs)
        for ref in refs:
            children[ref].append(key)
    ready = deque(key for key, count in pending.items() if not count)
    visited = 0
    while ready:
        key = ready.popleft()
        visited += 1
        for child in children[key]:
            pending[child] -= 1
            if not pending[child]:
                ready.append(child)
    if visited != len(nodes):
        raise ValueError("Configuration ancestry cycle")
    return nodes


def verify_ref_history(graph, branches, events):
    """Require the append-only generation chain, including earlier events."""
    heads = {(row.workspace_id, row.name): (row.generation, row.head_commit_id) for row in branches}
    current = {}
    for row in events:
        key = (row.workspace_id, row.branch_name)
        if key not in heads:
            raise ValueError("Configuration branch unavailable")
        generation, previous = current.get(key, (0, None))
        if row.generation != generation + 1 or row.previous_commit_id != previous:
            raise ValueError("Configuration branch history discontinuity")
        parents = graph.get((row.workspace_id, row.head_commit_id))
        if row.head_commit_id is not None and parents is None:
            raise ValueError("Configuration history commit unavailable")
        if generation == 0:
            expected = "initialize" if row.branch_name == "main" else "branch"
            if row.kind != expected or (expected == "initialize" and row.head_commit_id is not None):
                raise ValueError("Invalid configuration history origin")
        elif row.kind == "commit":
            if parents != (previous, None):
                raise ValueError("Configuration history commit ancestry changed")
        elif row.kind == "merge":
            if (parents is None or (previous is not None and
                    (parents[0] != previous or parents[1] is None))
                    or (previous is None and (parents[0] is None or parents[1] is not None))):
                raise ValueError("Configuration merge ancestry changed")
        else:
            raise ValueError("Unexpected configuration event")
        current[key] = (row.generation, row.head_commit_id)
    if current != heads:
        raise ValueError("Configuration branch heads differ from history")


def verify_selection_history(events, *, activation=False):
    """Check channel/activation sequence and exact historical predecessor."""
    current = {}
    for row in events:
        key = (row.workspace_id,) if activation else (row.workspace_id, row.channel)
        generation, previous = current.get(key, (0, None))
        if row.generation != generation + 1:
            raise ValueError("Configuration selection history discontinuity")
        if activation and _receipt(row)["preview"]["previous_release_id"] != previous:
            raise ValueError("Activation predecessor changed")
        current[key] = (row.generation, row.release_id)
    return current


def verify_restored(engine, expected_revision: str, *, row_limit: int = MAX_ROWS) -> dict:
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Restore integrity inspection requires PostgreSQL")
    if not 1 <= row_limit <= MAX_ROWS:
        raise ValueError("Invalid inspection row limit")
    from agentic_company.config_repository import historical_tree

    checks = {}

    with Session(engine, autoflush=False) as session, session.begin():
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        session.execute(text("SET LOCAL statement_timeout = '60s'"))
        actual = set(session.scalars(text("SELECT version_num FROM alembic_version")))
        checks["revision"] = {"pass": actual == {expected_revision}}
        if actual != {expected_revision}:
            return {"format": 1, "status": "BLOCKED", "checks": checks,
                    "live_identity_review_required": True}

        checks["critical_schema"] = {"pass": True, "constraints_checked":
                                     verify_critical_scope_constraints(session.connection())}

        def scan(name, model, validate):
            count = session.scalar(select(func.count()).select_from(model))
            if count > row_limit:
                checks[name] = {"pass": False, "rows": count, "error": "ROW_LIMIT_EXCEEDED"}
                return
            failures = 0
            for row in session.scalars(select(model).execution_options(yield_per=32)):
                try:
                    validate(row)
                except Exception:
                    failures += 1
            checks[name] = {"pass": failures == 0, "rows": count, "failures": failures}

        def ensure(ok):
            if not ok:
                raise ValueError("Integrity mismatch")

        def bounded_rows(query, *, scalars=False):
            rows = session.execute(query.limit(row_limit + 1).execution_options(yield_per=32))
            if scalars:
                rows = rows.scalars()
            for index, row in enumerate(rows):
                ensure(index < row_limit)
                yield row

        def chain_check(name, validate):
            try:
                validate()
                checks[name] = {"pass": True}
            except Exception:
                checks[name] = {"pass": False, "error": "HISTORY_INTEGRITY_UNAVAILABLE"}

        def ref_history():
            model = WorkspaceConfigCommitRow
            graph = repository_graph(bounded_rows(select(
                model.workspace_id, model.id, model.parent_id, model.merge_parent_id
            ).order_by(model.workspace_id, model.id)))
            model = WorkspaceConfigBranchRow
            branches = bounded_rows(select(
                model.workspace_id, model.name, model.generation, model.head_commit_id
            ).order_by(model.workspace_id, model.name))
            model = WorkspaceConfigRefEventRow
            events = bounded_rows(select(
                model.workspace_id, model.branch_name, model.generation, model.previous_commit_id,
                model.head_commit_id, model.kind,
            ).order_by(model.workspace_id, model.branch_name, model.generation))
            verify_ref_history(graph, branches, events)

        def channel_history():
            model = WorkspaceConfigChannelEventRow
            current = verify_selection_history(bounded_rows(select(
                model.workspace_id, model.channel, model.generation, model.release_id,
            ).order_by(model.workspace_id, model.channel, model.generation)))
            # The historical chain can contain an opaque retired resource.
            # The current selection still needs a fully readable release.
            for (wid, _channel), (_generation, release_id) in current.items():
                _release(session, wid, release_id)

        def activation_history():
            model = WorkspaceConfigActivationRow
            current = verify_selection_history(bounded_rows(
                select(model).order_by(model.workspace_id, model.generation),
                scalars=True), activation=True)
            for (wid,), (_generation, release_id) in current.items():
                _release(session, wid, release_id)

        def commit(row):
            get_commit(session, row.workspace_id, row.id)
            historical_tree(session, row.workspace_id, row.id)
            for parent in (row.parent_id, row.merge_parent_id):
                if parent is not None:
                    ensure(parent != row.id)
                    get_commit(session, row.workspace_id, parent)

        def branch(row):
            if row.head_commit_id is not None:
                get_commit(session, row.workspace_id, row.head_commit_id)
            events = select(WorkspaceConfigRefEventRow).where(
                WorkspaceConfigRefEventRow.workspace_id == row.workspace_id,
                WorkspaceConfigRefEventRow.branch_name == row.name,
            ).order_by(WorkspaceConfigRefEventRow.generation.desc())
            event = session.scalar(events.limit(1))
            ensure(event is not None and event.generation == row.generation
                   and event.head_commit_id == row.head_commit_id)

        def channel(row):
            _release(session, row.workspace_id, row.release_id, historical=True)

        def activation(row):
            release, _ = _release(session, row.workspace_id, row.release_id, historical=True)
            receipt = _receipt(row)["preview"]
            ensure(receipt["manifest_sha256"] == release.manifest_sha256)

        from agentic_company.config_publications import Publication, published
        from agentic_company.db import ArtifactRetentionEventRow as Event
        from agentic_company.retention_policy import verify_retention_history

        def retention_history():
            # Bound both tables before reading any per-file history.
            ensure(session.scalar(select(func.count()).select_from(Event)) <= row_limit)
            events = defaultdict(list)
            for event in bounded_rows(select(Event).order_by(Event.generation), scalars=True):
                events[(event.workspace_id, event.artifact_id)].append(event)
            for row in bounded_rows(select(ManagedArtifactRow).where(
                    (ManagedArtifactRow.status == "archived") |
                    ManagedArtifactRow.id.in_(select(Event.artifact_id))), scalars=True):
                verify_retention_history(row, events.pop((row.workspace_id, row.id), []))
            ensure(not events)

        def artifact(row):
            ensure(len(row.content) == row.size_bytes
                   and hashlib.sha256(row.content).hexdigest() == row.sha256)

        def package(row):
            ensure(len(row.archive) == row.size_bytes
                   and hashlib.sha256(row.archive).hexdigest() == row.archive_sha256)
            _parse_package(row.archive, row.package_format, row.manifest_sha256)
            ensure((row.signer_key_id is None) == (row.detached_signature is None))

        def imported(row):
            pkg = session.get(RegistrySkillPackageRow, row.package_id)
            revision = session.get(SkillRevisionRow, row.revision_id)
            ensure(pkg is not None and pkg.workspace_id == row.workspace_id
                   and pkg.archive_sha256 == row.archive_sha256
                   and pkg.manifest_sha256 == row.manifest_sha256
                   and revision is not None and revision.workspace_id == row.workspace_id
                   and revision.slug == row.slug and revision.version == row.revision_version
                   and revision.content_sha256 == row.native_sha256 and revision_integrity(revision))

        scan("commits", WorkspaceConfigCommitRow, commit)
        scan("branches", WorkspaceConfigBranchRow, branch)
        scan("releases", WorkspaceConfigReleaseRow,
             lambda row: _release(session, row.workspace_id, row.id, historical=True))
        scan("channels", WorkspaceConfigChannelEventRow, channel)
        scan("activations", WorkspaceConfigActivationRow, activation)
        chain_check("configuration_ref_history", ref_history)
        chain_check("configuration_channel_history", channel_history)
        chain_check("configuration_activation_history", activation_history)
        scan("artifacts", ManagedArtifactRow, artifact)
        chain_check("retention_history", retention_history)
        scan("published_contracts", Publication, published)
        scan("skills", SkillRevisionRow, lambda row: ensure(revision_integrity(row)))
        scan("packages", RegistrySkillPackageRow, package)
        scan("imports", RegistrySkillImportRow, imported)
        scan("current_package_trust", RegistrySkillPackageRow,
             lambda row: require_trust(row.workspace_id, row.package_format,
                                       row.archive_sha256, row.manifest_sha256,
                                       row.signer_key_id, row.detached_signature))
        scan("provider_envelopes", ModelConnectionRow,
             lambda row: read_bound_envelope(cipher(), row))

        # Restored authorization must not be mistaken for live authority.
        for table in ("security_sessions", "security_login_flows", "mcp_review_app_sessions"):
            if table not in inspect(session.connection()).get_table_names():
                checks[table] = {"pass": False, "error": "TABLE_UNAVAILABLE"}
            else:
                count = session.scalar(text("SELECT count(*) FROM " + table))
                checks[table] = {"pass": count == 0, "rows": count}
        grants = session.scalar(select(func.count()).select_from(ServiceGrantRow)
                                .where(ServiceGrantRow.enabled.is_(True)))
        leases = session.scalar(select(func.count()).select_from(ManagedMembershipRow))
        checks["restored_service_grants"] = {"pass": grants == 0, "rows": grants}
        checks["restored_managed_leases"] = {"pass": leases == 0, "rows": leases}
        pending_invites = session.scalar(text(
            "SELECT count(*) FROM security_workspace_invitations "
            "WHERE accepted_at IS NULL AND revoked_at IS NULL"
        ))
        checks["restored_pending_invitations"] = {"pass": pending_invites == 0, "rows": pending_invites}

    return {"format": 1, "status": "PASS" if all(x["pass"] for x in checks.values()) else "BLOCKED",
            "checks": checks, "live_identity_review_required": True,
            "release_activation_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-db-revision", required=True)
    parser.add_argument("--row-limit", type=int, default=MAX_ROWS)
    args = parser.parse_args()
    engine = None
    try:
        engine = create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)
        result = verify_restored(engine, args.expected_db_revision, row_limit=args.row_limit)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == "PASS" else 2
    except Exception:
        print(json.dumps({"format": 1, "status": "BLOCKED", "error": "INSPECTION_UNAVAILABLE"}))
        return 2
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
