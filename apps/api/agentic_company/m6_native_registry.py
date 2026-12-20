"""Workspace-private registry projection and release-to-branch installation.

The reviewed native configuration release is the catalog snapshot. Its exact
resource revisions and dependency edges are authoritative, including edges
that change between releases without changing an Agent's profile revision.
Installing creates only an unprotected native configuration candidate.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import select

from agentic_company.config_repository import (
    MAX_ENTRIES, BranchName, Digest, Identifier, Initialize, RevisionRef, _scope_ref,
    add_event, branch_or_404, branch_view, build_tree, create_commit, digest, move_head,
    read_tree, replay_event, request_digest, require_head, tree_diff, write_actor,
)
from agentic_company.config_releases import _release
from agentic_company.db import OrganizationTemplateRow, SkillRevisionRow, WorkspaceRow
from agentic_company.m6_registry_contracts import NAME, RegistryRef, RegistryContractError
from agentic_company.skills_api import SkillManifest
from agentic_company.version_control_models import WorkspaceConfigReleaseRow

BASE = "/api/workspaces/{wid}/registry"
MAX_RELEASES = 50


ResourcePath = Annotated[str, Field(min_length=1, max_length=160)]


class FullReleaseInstall(Initialize):
    release_id: Identifier
    expected_preview_sha256: Digest
    expected_generation: int = Field(strict=True, ge=1)
    expected_head: Identifier | None
    confirm: Literal[True]


class ReleaseInstall(FullReleaseInstall):
    resource_paths: list[ResourcePath] | None = Field(default=None, min_length=1, max_length=MAX_ENTRIES)


def _install_request_digest(payload, wid, name):
    # Keep historical full-release request identity stable on replay. The
    # selected resource profile binds its explicit roots as part of the body.
    if payload.resource_paths is None:
        payload = FullReleaseInstall.model_validate(payload.model_dump(exclude={"resource_paths"}))
    return request_digest("registry-release-install", payload, workspace_id=wid, branch=name)


def _active_workspace(session, wid):
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    if not workspace or workspace.archived_at is not None:
        raise HTTPException(404, "Registry workspace unavailable")
    return workspace


def _registry_ref(ref):
    kind = ref.resource_kind
    # Native resource identity, never a mutable display name.
    name = ref.resource_id if kind == "skill" else kind + "-" + ref.resource_id
    namespace = "w-" + ref.workspace_id
    if not NAME.fullmatch(name):
        # Keep legacy native slugs separate from ordinary valid registry names.
        namespace += "-legacy"
        name = "r-" + hashlib.sha256(ref.resource_id.encode("utf-8")).hexdigest()[:60]
    try:
        return RegistryRef(kind, namespace, name,
                           str(ref.revision_number), ref.content_sha256)
    except RegistryContractError:
        raise HTTPException(409, "Registry revision identity unavailable") from None


def _edges(tree):
    """Project native tree lock, not mutable active Skill pointers."""
    edges = {}
    paths = {}
    for entry in tree["entries"]:
        ref = entry["revision"]
        paths[(ref["resource_kind"], ref["resource_id"])] = entry["path"]
        edges[entry["path"]] = set()
    for edge in tree["dependency_lock"]:
        dep = edge["skill_revision"]
        source = paths.get(("agent", edge["agent_id"]))
        target = paths.get(("skill", dep["resource_id"]))
        if source is None or target is None:
            raise HTTPException(409, "Registry dependency unavailable")
        edges[source].add(target)
    for edge in tree.get("resource_dependencies", []):
        dep = edge["revision"]
        source = edge["path"]
        target = paths.get((dep["resource_kind"], dep["resource_id"]))
        if source not in edges or target is None:
            raise HTTPException(409, "Registry dependency unavailable")
        edges[source].add(target)
    return edges


def _impact(before, after):
    old_edges, new_edges = _edges(before), _edges(after)
    changes = tree_diff(before, after)
    affected = {item["path"] for item in changes}
    edge_changes = []
    for path in sorted(old_edges.keys() | new_edges.keys()):
        old, new = old_edges.get(path, set()), new_edges.get(path, set())
        if old != new:
            affected.add(path)
            edge_changes.append({"path": path, "before": sorted(old), "after": sorted(new)})
    reverse = {}
    for edges in (old_edges, new_edges):
        for source, targets in edges.items():
            for target in targets:
                reverse.setdefault(target, set()).add(source)
    pending = list(affected)
    while pending:
        for dependent in reverse.get(pending.pop(), ()):
            if dependent not in affected:
                affected.add(dependent)
                pending.append(dependent)
    return {"changes": changes, "dependency_changes": edge_changes,
            "affected_paths": sorted(affected)}


def _metadata(session, wid, tree, kind):
    edges = _edges(tree)
    items = []
    for entry in tree["entries"]:
        ref = RevisionRef.model_validate(entry["revision"])
        if ref.resource_kind not in {"agent", "skill", "blueprint", "routine"}:
            continue
        if kind != "all" and ref.resource_kind != kind:
            continue
        path, actual, definition = _scope_ref(session, wid, ref)
        if path != entry["path"]:
            raise HTTPException(409, "Registry path mismatch")
        if ref.resource_kind == "agent":
            title, description = definition["name"], definition["role"]
        elif ref.resource_kind == "skill":
            row = session.get(SkillRevisionRow, ref.revision_id, populate_existing=True)
            if not row or row.workspace_id != wid:
                raise HTTPException(404, "Registry Skill unavailable")
            manifest = SkillManifest.model_validate_json(row.manifest_json)
            title, description = manifest.title, manifest.description
        elif ref.resource_kind == "routine":
            title, description = "Routine " + ref.resource_id, "Exact reviewed routine revision"
        else:
            row = session.get(OrganizationTemplateRow, ref.revision_id, populate_existing=True)
            if not row or row.workspace_id != wid:
                raise HTTPException(404, "Registry Blueprint unavailable")
            title, description = row.name, "Workspace organization template"
        items.append({"ref": asdict(_registry_ref(ref)), "revision": actual,
                      "path": path, "title": title, "description": description,
                      "dependency_paths": sorted(edges[path]),
                      "visibility": "workspace_private"})
    return items


def _selected_install_tree(session, wid, before, release_tree, roots):
    """Resolve selected exact release resources with their complete dependency closure.

    Keep unselected branch resources. Native tree construction rechecks all
    retained and incoming identities and catches incompatible dependency pins.
    """
    if not roots or len(roots) > MAX_ENTRIES or len(set(roots)) != len(roots):
        raise HTTPException(422, "Choose distinct release resource paths")
    selected = set(roots)
    edges = _edges(release_tree)
    if not selected <= edges.keys():
        raise HTTPException(404, "Selected release resource unavailable")
    pending = list(selected)
    while pending:
        for dependency in edges[pending.pop()]:
            if dependency not in selected:
                selected.add(dependency)
                pending.append(dependency)
    entries = {entry["path"]: entry["revision"] for entry in before["entries"]}
    for entry in release_tree["entries"]:
        if entry["path"] in selected:
            entries[entry["path"]] = entry["revision"]
    tree = build_tree(session, wid, [RevisionRef.model_validate(ref) for ref in entries.values()])
    selection = {"resource_paths": sorted(roots), "dependency_paths": sorted(selected - set(roots))}
    return tree, selection


def _preview(session, security, wid, name, release_id, resource_paths=None):
    _active_workspace(session, wid)
    branch = branch_or_404(session, wid, name)
    row, release = _release(session, wid, release_id, security)
    before = read_tree(session, wid, branch.head_commit_id)
    after = release["tree"]
    selection = {}
    if resource_paths is not None:
        after, selection = _selected_install_tree(session, wid, before, after, resource_paths)
    identity = {"schema_version": 1, "workspace_id": wid, "branch": branch_view(branch),
                "release_id": row.id, "release_manifest_sha256": row.manifest_sha256,
                "previous_tree_sha256": digest(before), "proposed_tree_sha256": digest(after), **selection}
    return branch, after, {**identity, "preview_sha256": digest(identity),
                            **_impact(before, after), "runtime_activated": False,
                            "installable": not branch.protected and before != after}


def register_native_registry_routes(app: FastAPI, factory):
    @app.get(BASE + "/releases")
    def list_releases(wid: Identifier, request: Request, response: Response,
                      after: Identifier | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _active_workspace(session, wid)
            query = select(WorkspaceConfigReleaseRow).where(WorkspaceConfigReleaseRow.workspace_id == wid)
            if after is not None:
                query = query.where(WorkspaceConfigReleaseRow.id > after)
            rows = session.scalars(query.order_by(WorkspaceConfigReleaseRow.id).limit(MAX_RELEASES + 1)).all()
            items = []
            for row in rows[:MAX_RELEASES]:
                # Do not advertise a revoked or unverified reviewed release.
                try:
                    current, _ = _release(session, wid, row.id, request.app.state.security)
                except HTTPException as exc:
                    if exc.status_code not in (404, 409):
                        raise
                    continue
                items.append({"id": current.id, "tag": current.tag,
                              "manifest_sha256": current.manifest_sha256,
                              "purpose": "validation_candidate"})
            return {"items": items, "next_cursor": rows[MAX_RELEASES - 1].id
                    if len(rows) > MAX_RELEASES else None, "execution_authority": False}

    @app.get(BASE + "/releases/{rid}")
    def catalog(wid: Identifier, rid: Identifier, request: Request, response: Response,
                kind: Literal["all", "agent", "skill", "blueprint", "routine"] = "all"):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _active_workspace(session, wid)
            row, value = _release(session, wid, rid, request.app.state.security)
            return {"release_id": row.id, "manifest_sha256": row.manifest_sha256,
                    "items": _metadata(session, wid, value["tree"], kind),
                    "execution_authority": False, "runtime_activated": False}

    @app.get(BASE + "/branches/{name}/install-preview")
    def preview(wid: Identifier, name: BranchName, release_id: Identifier,
                request: Request, response: Response,
                resource_paths: Annotated[list[ResourcePath] | None, Query(min_length=1, max_length=MAX_ENTRIES)] = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _, _, view = _preview(session, request.app.state.security, wid, name, release_id, resource_paths)
            return view

    @app.post(BASE + "/branches/{name}/install", status_code=201)
    def install(wid: Identifier, name: BranchName, payload: ReleaseInstall, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = _install_request_digest(payload, wid, name)
            prior = replay_event(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                # Replay is metadata only, not a second installation.
                return {"event": prior, "runtime_activated": False}
            branch, tree, view = _preview(session, request.app.state.security, wid, name, payload.release_id, payload.resource_paths)
            require_head(branch, payload.expected_generation, payload.expected_head)
            if branch.protected:
                raise HTTPException(403, "Registry install requires an unprotected configuration branch")
            if view["preview_sha256"] != payload.expected_preview_sha256 or not view["installable"]:
                raise HTTPException(409, "Review the exact current release and branch")
            old = branch.head_commit_id
            row = create_commit(session, wid, actor,
                "Registry release " + payload.release_id + " manifest " + view["release_manifest_sha256"],
                tree, [old] if old else [])
            move_head(session, branch, row.id, payload.expected_generation, payload.expected_head)
            event = add_event(session, branch, previous=old, kind="commit", actor=actor,
                              request_id=payload.request_id, request_sha=sha)
            return {"event": event, "runtime_activated": False}
