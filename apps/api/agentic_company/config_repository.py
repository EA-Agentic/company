"""Native configuration repository for exact Agent and Skill revision references.

The repository does not replace active domain configuration, authorize a
grant, activate a release, execute a model or invoke an external Git server.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import timezone
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.authorized_routes import ROLES
from agentic_company.db import AgentProfileRow, SkillRevisionRow, WorkspaceRow
from agentic_company.resource_history import agent_ref, skill_ref, _agent_content
from agentic_company.security import request_principal
from agentic_company.security_models import WorkspaceMemberRow
from agentic_company.skills_api import SLUG
from agentic_company.version_control_models import (
    AgentProfileRevisionRow, WorkspaceConfigBranchRow, WorkspaceConfigCommitRow, WorkspaceConfigRefEventRow,
)
from agentic_company.workspace_invitations import lock_membership_workspace

MAX_ENTRIES = 64
MAX_TREE_BYTES = 262144
MAX_BRANCHES = 64
MAX_ANCESTRY = 256
ID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
BRANCH_PATTERN = r"^[a-z][a-z0-9-]{0,62}$"
Identifier = Annotated[str, Field(pattern=ID_PATTERN)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
BranchName = Annotated[str, Field(pattern=BRANCH_PATTERN)]


class RevisionRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    workspace_id: Identifier
    resource_kind: Literal["agent", "skill", "routine", "blueprint",
                           "knowledge_source", "memory_note", "evaluation_suite", "tool_contract", "model_contract", "mcp_catalog"]
    resource_id: str = Field(min_length=1, max_length=64)
    revision_id: Identifier
    revision_number: int = Field(strict=True, ge=1)
    content_sha256: Digest


class Initialize(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: Identifier


class BranchCreate(Initialize):
    name: BranchName
    source: BranchName
    expected_source_generation: int = Field(strict=True, ge=1)
    expected_source_head: Identifier | None


class CommitCreate(Initialize):
    expected_generation: int = Field(strict=True, ge=1)
    expected_head: Identifier | None
    message: str = Field(min_length=3, max_length=500)
    entries: list[RevisionRef] = Field(max_length=MAX_ENTRIES)


def digest(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def write_actor(session, request, wid, permission, *, active=True):
    """Fence a native write against membership and archive changes.

    Acquire this Workspace lock before any source, artifact, Skill or other
    subordinate write lock. Explicit archive-safe revocations may pass
    active=False; current membership and role checks remain mandatory.
    """
    actor = request_principal(request)
    lock_membership_workspace(session, wid, active=active)
    security = request.app.state.security
    if security.enabled:
        who = security.resolve(request)
        if who is None or who.id != actor:
            raise HTTPException(401, "Session expired")
        member = session.get(WorkspaceMemberRow, (wid, actor), populate_existing=True)
        role = "admin" if security.is_platform_admin(who) else member.role if member else None
        if role not in ROLES[permission]:
            raise HTTPException(403, "Current Workspace permission required")
    return actor


def require_workspace(session, wid):
    if session.get(WorkspaceRow, wid) is None:
        raise HTTPException(404, "Workspace not found")


def branch_or_404(session, wid, name):
    if not re.fullmatch(BRANCH_PATTERN, name):
        raise HTTPException(404, "Configuration branch not found")
    row = session.get(WorkspaceConfigBranchRow, (wid, name), populate_existing=True)
    if row is None:
        raise HTTPException(404, "Configuration branch not found")
    return row


def branch_view(row):
    return {"name": row.name, "head_commit_id": row.head_commit_id,
            "generation": row.generation, "protected": row.protected}


def _scope_ref(session, wid, ref):
    """Resolve the exact immutable revision through its owning domain."""
    if ref.workspace_id != wid:
        raise HTTPException(404, "Configuration revision unavailable")
    if ref.resource_kind == "agent":
        if not re.fullmatch(ID_PATTERN, ref.resource_id):
            raise HTTPException(404, "Configuration revision unavailable")
        agent = session.get(AgentProfileRow, ref.resource_id, populate_existing=True)
        row = session.get(AgentProfileRevisionRow, ref.revision_id, populate_existing=True)
        if (not agent or agent.workspace_id != wid or not row or row.workspace_id != wid
                or row.agent_id != ref.resource_id):
            raise HTTPException(404, "Configuration revision unavailable")
        actual = agent_ref(row)
        path = "agents/" + row.agent_id + ".json"
        definition = _agent_content(row)["definition"]
    elif ref.resource_kind == "skill":
        if not SLUG.fullmatch(ref.resource_id):
            raise HTTPException(404, "Configuration revision unavailable")
        row = session.get(SkillRevisionRow, ref.revision_id, populate_existing=True)
        if not row or row.workspace_id != wid or row.slug != ref.resource_id:
            raise HTTPException(404, "Configuration revision unavailable")
        actual = skill_ref(row)
        path = "skills/" + row.slug + ".json"
        definition = None
    else:
        from agentic_company.config_resource_adapters import resolve_extended_ref
        path, actual, definition = resolve_extended_ref(session, wid, ref)
    if actual != ref.model_dump(mode="json"):
        raise HTTPException(409, "Configuration revision identity changed")
    return path, actual, definition


def build_tree(session, wid, refs):
    """Validate a full typed tree and derive exact Skill dependency locks."""
    if len(refs) > MAX_ENTRIES:
        raise HTTPException(422, "Configuration tree entry limit reached")
    entries, agents, skills, extended = {}, {}, {}, {}
    for ref in refs:
        path, actual, definition = _scope_ref(session, wid, ref)
        if path in entries:
            raise HTTPException(422, "Duplicate configuration resource")
        entries[path] = actual
        if ref.resource_kind == "agent":
            agents[ref.resource_id] = definition
        elif ref.resource_kind == "skill":
            skills[ref.resource_id] = actual
        else:
            extended[path] = (ref.resource_kind, definition)
    dependencies = []
    for agent_id, definition in sorted(agents.items()):
        for slug in sorted(set(definition["skills"])):
            if not SLUG.fullmatch(slug) or slug not in skills:
                raise HTTPException(409, "Every declared Agent Skill requires an exact tree revision")
            dependencies.append({"agent_id": agent_id, "skill_revision": skills[slug]})
    tree = {"schema_version": 1, "workspace_id": wid,
            "entries": [{"path": path, "revision": entries[path]} for path in sorted(entries)],
            "dependency_lock": dependencies}
    if extended:
        from agentic_company.config_resource_adapters import extended_dependencies
        tree["resource_dependencies"] = extended_dependencies(extended, entries, skills)
    raw = canonical_json(tree)
    if len(raw) > MAX_TREE_BYTES:
        raise HTTPException(422, "Configuration tree byte limit reached")
    return tree


def commit_parents(row):
    return [parent for parent in (row.parent_id, row.merge_parent_id) if parent is not None]


def _commit_identity(row):
    return {"schema_version": 1, "workspace_id": row.workspace_id, "commit_id": row.id,
            "parents": commit_parents(row), "tree_sha256": row.tree_sha256,
            "author": row.author, "message": row.message}


def get_commit(session, wid, commit_id):
    if not isinstance(commit_id, str) or not re.fullmatch(ID_PATTERN, commit_id):
        raise HTTPException(404, "Configuration commit unavailable")
    row = session.get(WorkspaceConfigCommitRow, commit_id, populate_existing=True)
    if not row or row.workspace_id != wid:
        raise HTTPException(404, "Configuration commit unavailable")
    if (not isinstance(row.tree_json, str) or len(row.tree_json.encode("utf-8")) > MAX_TREE_BYTES
            or hashlib.sha256(row.tree_json.encode("utf-8")).hexdigest() != row.tree_sha256
            or digest(_commit_identity(row)) != row.commit_sha256):
        raise HTTPException(409, "Configuration commit integrity failed")
    return row


def read_tree(session, wid, commit_id):
    if commit_id is None:
        return build_tree(session, wid, [])
    row = get_commit(session, wid, commit_id)
    return verified_tree(session, wid, row.tree_json, row.tree_sha256)


def verified_tree(session, wid, raw, expected_sha):
    return _verified_tree(session, wid, raw, expected_sha)[0]


def _verified_tree(session, wid, raw, expected_sha, *, permit_retired=False):
    """The recovery variant is internal; it never returns retired refs to the UI."""
    try:
        if (not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_TREE_BYTES
                or hashlib.sha256(raw.encode("utf-8")).hexdigest() != expected_sha):
            raise ValueError("Invalid tree digest")
        stored = json.loads(raw)
        if not isinstance(stored, dict) or set(stored) not in ({"schema_version", "workspace_id", "entries", "dependency_lock"}, {"schema_version", "workspace_id", "entries", "dependency_lock", "resource_dependencies"}):
            raise ValueError("Invalid tree")
        if not isinstance(stored["entries"], list) or len(stored["entries"]) > MAX_ENTRIES:
            raise ValueError("Invalid entries")
        refs = [RevisionRef.model_validate(entry["revision"]) for entry in stored["entries"]]
    except (ValueError, KeyError, TypeError, ValidationError):
        raise HTTPException(409, "Configuration tree schema unavailable") from None
    retired = {}
    if permit_retired:
        from agentic_company.config_resource_adapters import CONTENT_KINDS, retired_shared_ref
        active = []
        for ref in refs:
            if retired_shared_ref(session, wid, ref):
                path = f"{CONTENT_KINDS[ref.resource_kind]}/{ref.resource_id}.json"
                if path in retired:
                    raise HTTPException(409, "Duplicate retired configuration resource")
                retired[path] = ref.model_dump(mode="json")
            else:
                active.append(ref)
        refs = active
    current = build_tree(session, wid, refs)
    if retired:
        entries = _entry_map(current)
        if entries.keys() & retired.keys():
            raise HTTPException(409, "Duplicate configuration resource")
        entries.update(retired)
        current["entries"] = [{"path": path, "revision": entries[path]} for path in sorted(entries)]
        current.setdefault("resource_dependencies", [])
    if canonical_json(current).decode("utf-8") != raw:
        raise HTTPException(409, "Configuration tree or dependency lock integrity failed")
    return current, set(retired)


def historical_tree(session, wid, commit_id):
    """Validate historical identities with opaque tombstones for retired content.

    Only server-owned recovery/diff code may use this result. The ordinary
    inspection/export/release APIs use read_tree and fail closed.
    """
    if commit_id is None:
        return build_tree(session, wid, []), set()
    row = get_commit(session, wid, commit_id)
    return _verified_tree(session, wid, row.tree_json, row.tree_sha256, permit_retired=True)


def recovery_diff(before, after, retired):
    """Show explicit removals of unavailable references without their identifiers."""
    result = []
    redacted = 0
    for change in tree_diff(before, after):
        if change["path"] in retired:
            redacted += 1
            if change["after"] is None:
                result.append({"path": f"unavailable-reference/{redacted}",
                               "before": None, "after": None, "unavailable": True})
            else:
                result.append({**change, "before": None, "unavailable": True})
        else:
            result.append(change)
    return result


def _utc_timestamp(value):
    """SQLite stores UTC timestamps without an offset; replay must not lose it."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def commit_view(session, wid, row):
    return {**_commit_identity(row), "id": row.id, "commit_sha256": row.commit_sha256,
            "created_at": _utc_timestamp(row.created_at), "tree": read_tree(session, wid, row.id)}


def create_commit(session, wid, actor, message, tree, parents):
    message = unicodedata.normalize("NFC", message.strip())
    if not 3 <= len(message) <= 500 or "\x00" in message:
        raise HTTPException(422, "A bounded commit message is required")
    if len(parents) > 2 or len(set(parents)) != len(parents):
        raise HTTPException(409, "Invalid native commit parents")
    for parent in parents:
        get_commit(session, wid, parent)
    raw = canonical_json(tree).decode("utf-8")
    row = WorkspaceConfigCommitRow(id=str(uuid4()), workspace_id=wid,
        parent_id=parents[0] if parents else None, merge_parent_id=parents[1] if len(parents) == 2 else None,
        tree_json=raw, tree_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        author=actor, message=message, commit_sha256="")
    row.commit_sha256 = digest(_commit_identity(row))
    session.add(row)
    session.flush()
    return row


def _event_view(row):
    return {"id": row.id, "branch_name": row.branch_name, "generation": row.generation,
            "previous_commit_id": row.previous_commit_id, "head_commit_id": row.head_commit_id,
            "kind": row.kind, "created_at": _utc_timestamp(row.created_at)}


def request_digest(action, payload, **scope):
    try:
        return digest({"schema_version": 1, "action": action,
                       "scope": scope, "request": payload.model_dump(mode="json")})
    except (ValueError, TypeError, UnicodeError):
        raise HTTPException(422, "Invalid configuration request encoding") from None


def replay_event(session, wid, actor, request_id, request_sha):
    row = session.scalar(select(WorkspaceConfigRefEventRow).where(
        WorkspaceConfigRefEventRow.workspace_id == wid, WorkspaceConfigRefEventRow.request_id == request_id))
    if row is None:
        return None
    if row.actor != actor or row.request_sha256 != request_sha:
        raise HTTPException(409, "Configuration request identity conflict")
    return _event_view(row)


def add_event(session, branch, *, previous, kind, actor, request_id, request_sha):
    row = WorkspaceConfigRefEventRow(workspace_id=branch.workspace_id, branch_name=branch.name,
        generation=branch.generation, previous_commit_id=previous, head_commit_id=branch.head_commit_id,
        kind=kind, actor=actor, request_id=request_id, request_sha256=request_sha)
    session.add(row)
    session.flush()
    return _event_view(row)


def require_head(branch, generation, head):
    if branch.generation != generation or branch.head_commit_id != head:
        raise HTTPException(409, "Configuration branch head changed; refresh and review")


def move_head(session, branch, new_head, expected_generation, expected_head):
    require_head(branch, expected_generation, expected_head)
    changed = session.execute(update(WorkspaceConfigBranchRow).where(
        WorkspaceConfigBranchRow.workspace_id == branch.workspace_id,
        WorkspaceConfigBranchRow.name == branch.name,
        WorkspaceConfigBranchRow.generation == expected_generation,
        WorkspaceConfigBranchRow.head_commit_id == expected_head,
    ).values(head_commit_id=new_head, generation=expected_generation + 1))
    if changed.rowcount != 1:
        raise HTTPException(409, "Configuration branch head changed; refresh and review")
    session.refresh(branch)


def _entry_map(tree):
    return {item["path"]: item["revision"] for item in tree["entries"]}


def tree_diff(before, after):
    left, right = _entry_map(before), _entry_map(after)
    return [{"path": path, "before": left.get(path), "after": right.get(path)}
            for path in sorted(left.keys() | right.keys()) if left.get(path) != right.get(path)]


def _ancestor_graph(session, wid, start):
    """A bounded ancestry projection; no traversal of external Git."""
    graph, pending = {}, [start] if start else []
    while pending:
        cid = pending.pop()
        if cid in graph:
            continue
        if len(graph) >= MAX_ANCESTRY:
            raise HTTPException(409, "Native merge ancestry limit reached")
        graph[cid] = commit_parents(get_commit(session, wid, cid))
        pending.extend(graph[cid])
    # Reject cycles, including corrupted self-parent records.
    active, completed = set(), set()
    def visit(cid):
        if cid in active:
            raise HTTPException(409, "Configuration ancestry cycle")
        if cid in completed:
            return
        active.add(cid)
        for parent in graph[cid]:
            visit(parent)
        active.remove(cid)
        completed.add(cid)
    if start:
        visit(start)
    return graph


def merge_base(session, wid, left, right):
    a, b = _ancestor_graph(session, wid, left), _ancestor_graph(session, wid, right)
    common = a.keys() & b.keys()
    if not common:
        return None
    nonmaximal, pending = set(), [parent for cid in common for parent in a[cid]]
    while pending:
        cid = pending.pop()
        if cid in nonmaximal:
            continue
        nonmaximal.add(cid)
        pending.extend(a[cid])
    maximal = common - nonmaximal
    if len(maximal) != 1:
        raise HTTPException(409, "Ambiguous native merge base; manual reconciliation required")
    return next(iter(maximal))


def preview_merge(session, wid, source_name, target_name):
    if source_name == target_name:
        raise HTTPException(422, "Choose different configuration branches")
    source, target = branch_or_404(session, wid, source_name), branch_or_404(session, wid, target_name)
    if not source.head_commit_id or source.head_commit_id == target.head_commit_id:
        raise HTTPException(409, "Source branch has no distinct candidate commit")
    base_id = merge_base(session, wid, source.head_commit_id, target.head_commit_id)
    if base_id == source.head_commit_id:
        raise HTTPException(409, "Source commit is already in target history")
    base_tree, base_retired = historical_tree(session, wid, base_id)
    source_tree, source_retired = historical_tree(session, wid, source.head_commit_id)
    target_tree, target_retired = historical_tree(session, wid, target.head_commit_id)
    retired = base_retired | source_retired | target_retired
    original, incoming, current = map(_entry_map, (base_tree, source_tree, target_tree))
    conflicts, selected = [], []
    for path in sorted(original.keys() | incoming.keys() | current.keys()):
        base, left, right = original.get(path), incoming.get(path), current.get(path)
        if left == right or right == base:
            chosen = left
        elif left == base:
            chosen = right
        else:
            if path in retired:
                # A retired identifier cannot escape in a conflict preview.
                conflicts.append({"path": f"unavailable-reference/{len(conflicts)+1}",
                                  "base": None, "source": None, "target": None,
                                  "unavailable": True})
            else:
                conflicts.append({"path": path, "base": base, "source": left, "target": right})
            continue
        if chosen is not None:
            selected.append(RevisionRef.model_validate(chosen))
    tree, blocker = None, None
    if not conflicts:
        try:
            tree = build_tree(session, wid, selected)
        except HTTPException as exc:
            if exc.status_code == 404 and retired:
                blocker = "MERGE_UNAVAILABLE_REFERENCE"
            elif exc.status_code in (409, 422):
                blocker = "MERGE_DEPENDENCY_OR_LIMIT_CONFLICT"
            else:
                raise
    identity = {"schema_version": 1, "workspace_id": wid, "source": branch_view(source),
                "target": branch_view(target), "base_commit_id": base_id,
                "candidate_tree_sha256": digest(tree) if tree is not None else None,
                "conflicts": conflicts, "blocker": blocker}
    return {**identity, "preview_sha256": digest(identity),
            "candidate_tree": tree, "changes": recovery_diff(target_tree, tree, target_retired) if tree is not None else []}


def register_config_repository_routes(app: FastAPI, factory: sessionmaker):
    base = "/api/workspaces/{wid}/version-control"

    @app.get(base + "/branches")
    def branches(wid: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            require_workspace(session, wid)
            rows = session.scalars(select(WorkspaceConfigBranchRow).where(
                WorkspaceConfigBranchRow.workspace_id == wid)
                .order_by(WorkspaceConfigBranchRow.name).limit(MAX_BRANCHES + 1)).all()
            return {"items": [branch_view(row) for row in rows[:MAX_BRANCHES]],
                    "partial": len(rows) > MAX_BRANCHES, "initialized": any(row.name == "main" for row in rows)}

    @app.post(base + "/initialize", status_code=201)
    def initialize(wid: str, payload: Initialize, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "admin")
            sha = request_digest("initialize", payload, workspace_id=wid)
            prior = replay_event(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            if session.get(WorkspaceConfigBranchRow, (wid, "main")) is not None:
                raise HTTPException(409, "Native configuration repository already initialized")
            row = WorkspaceConfigBranchRow(workspace_id=wid, name="main", generation=1,
                                           protected=True, created_by=actor)
            session.add(row)
            session.flush()
            return add_event(session, row, previous=None, kind="initialize", actor=actor,
                request_id=payload.request_id, request_sha=sha)

    @app.post(base + "/branches", status_code=201)
    def create_branch(wid: str, payload: BranchCreate, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = request_digest("branch", payload, workspace_id=wid)
            prior = replay_event(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            branch_or_404(session, wid, "main")
            if payload.name == "main" or session.get(WorkspaceConfigBranchRow, (wid, payload.name)):
                raise HTTPException(409, "Configuration branch already exists")
            count = session.scalar(select(func.count()).select_from(WorkspaceConfigBranchRow).where(
                WorkspaceConfigBranchRow.workspace_id == wid))
            if count >= MAX_BRANCHES:
                raise HTTPException(409, "Configuration branch limit reached")
            source = branch_or_404(session, wid, payload.source)
            require_head(source, payload.expected_source_generation, payload.expected_source_head)
            historical_tree(session, wid, source.head_commit_id)
            row = WorkspaceConfigBranchRow(workspace_id=wid, name=payload.name,
                head_commit_id=source.head_commit_id, generation=1, protected=False, created_by=actor)
            session.add(row)
            session.flush()
            return add_event(session, row, previous=None, kind="branch", actor=actor,
                request_id=payload.request_id, request_sha=sha)

    @app.get(base + "/branches/{name}/history")
    def branch_history(wid: str, name: str, response: Response,
                       before: int | None = Query(None, ge=1), limit: int = Query(20, ge=1, le=50)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            branch = branch_or_404(session, wid, name)
            statement = select(WorkspaceConfigRefEventRow).where(
                WorkspaceConfigRefEventRow.workspace_id == wid, WorkspaceConfigRefEventRow.branch_name == name)
            if before is not None:
                statement = statement.where(WorkspaceConfigRefEventRow.generation < before)
            rows = session.scalars(statement.order_by(WorkspaceConfigRefEventRow.generation.desc())
                                   .limit(limit + 1)).all()
            return {"branch": branch_view(branch), "items": [_event_view(row) for row in rows[:limit]],
                    "next_before": rows[limit - 1].generation if len(rows) > limit else None}

    @app.post(base + "/branches/{name}/commits", status_code=201)
    def commit(wid: str, name: str, payload: CommitCreate, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = request_digest("commit", payload, workspace_id=wid, branch=name)
            prior = replay_event(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            branch = branch_or_404(session, wid, name)
            if branch.protected:
                raise HTTPException(403, "Protected configuration branch requires reviewed merge")
            require_head(branch, payload.expected_generation, payload.expected_head)
            before, _ = historical_tree(session, wid, branch.head_commit_id)
            tree = build_tree(session, wid, payload.entries)
            if canonical_json(before) == canonical_json(tree):
                raise HTTPException(409, "No configuration tree change")
            old = branch.head_commit_id
            row = create_commit(session, wid, actor, payload.message, tree, [old] if old else [])
            move_head(session, branch, row.id, payload.expected_generation, payload.expected_head)
            return add_event(session, branch, previous=old, kind="commit", actor=actor,
                request_id=payload.request_id, request_sha=sha)

    @app.get(base + "/commits/{commit_id}")
    def inspect_commit(wid: str, commit_id: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return commit_view(session, wid, get_commit(session, wid, commit_id))

    @app.get(base + "/compare")
    def compare(wid: str, response: Response, from_id: str = Query(pattern=ID_PATTERN), to_id: str = Query(pattern=ID_PATTERN)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return {"from_commit_id": from_id, "to_commit_id": to_id,
                    "changes": tree_diff(read_tree(session, wid, from_id), read_tree(session, wid, to_id))}

    @app.get(base + "/merge-preview")
    def merge_preview(wid: str, response: Response, source: str = Query(pattern=BRANCH_PATTERN), target: str = Query(pattern=BRANCH_PATTERN)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return preview_merge(session, wid, source, target)
