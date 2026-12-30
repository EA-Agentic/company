"""Review and merge exact native configuration candidates; never activate them."""
from __future__ import annotations

import re
import unicodedata
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import and_, or_, select, update, func
from sqlalchemy.orm import sessionmaker

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import (
    BranchName, Digest, Identifier, Initialize, ID_PATTERN, add_event, branch_or_404,
    create_commit, digest, get_commit, move_head, preview_merge, historical_tree, recovery_diff,
    replay_event, request_digest, require_workspace, tree_diff, verified_tree, write_actor,
    _ancestor_graph, _utc_timestamp,
)
from agentic_company.config_ownership import require_owners
from agentic_company.security_models import WorkspaceMemberRow
from agentic_company.version_control_models import ConfigCommentRow, WorkspaceConfigChangeRow, WorkspaceConfigReviewRow
from agentic_company.workspace_invitations import principal_for


class ChangeCreate(Initialize):
    source: BranchName
    target: BranchName
    expected_preview_sha256: Digest
    reason: str = Field(min_length=10, max_length=1000)


class CommentCreate(Initialize):
    expected_version: int = Field(strict=True, ge=1)
    expected_preview_sha256: Digest
    expected_candidate_tree_sha256: Digest
    task_id: Identifier | None = None
    body: str = Field(min_length=10, max_length=1000)


def _comment_task(session, request, wid, task_id, *, write=False):
    if not task_id:
        return None
    from agentic_company.work_discussion import _access
    from agentic_company.db import MissionTaskRow
    _access(session, request, wid, task_id, write=write)
    task = session.get(MissionTaskRow, task_id)
    return {"id": task.id, "mission_id": task.mission_id}


class ChangeReview(Initialize):
    expected_version: int = Field(strict=True, ge=1)
    expected_preview_sha256: Digest
    expected_candidate_tree_sha256: Digest
    decision: Literal["accepted", "changes_required"]
    note: str = Field(min_length=10, max_length=1000)


class ChangeMerge(Initialize):
    expected_version: int = Field(strict=True, ge=1)
    expected_preview_sha256: Digest
    expected_candidate_tree_sha256: Digest
    confirm: Literal[True]


def _bounded_note(value):
    value = unicodedata.normalize("NFC", value.strip())
    if not 10 <= len(value) <= 1000 or "\x00" in value:
        raise HTTPException(422, "A meaningful bounded reason is required")
    return value


def get_change(session, wid, cid):
    if not re.fullmatch(ID_PATTERN, cid):
        raise HTTPException(404, "Configuration change unavailable")
    row = session.get(WorkspaceConfigChangeRow, cid, populate_existing=True)
    if row is None or row.workspace_id != wid:
        raise HTTPException(404, "Configuration change unavailable")
    return row


def _bound_preview_identity(row):
    return {"schema_version": 1, "workspace_id": row.workspace_id,
            "source": {"name": row.source_name, "head_commit_id": row.source_head,
                "generation": row.source_generation, "protected": row.source_name == "main"},
            "target": {"name": row.target_name, "head_commit_id": row.target_head,
                "generation": row.target_generation, "protected": row.target_name == "main"},
            "base_commit_id": row.base_commit_id, "candidate_tree_sha256": row.candidate_tree_sha256,
            "conflicts": [], "blocker": None}


def _candidate(session, row):
    if digest(_bound_preview_identity(row)) != row.preview_sha256:
        raise HTTPException(409, "Configuration change preview binding invalid")
    return verified_tree(session, row.workspace_id, row.candidate_tree_json, row.candidate_tree_sha256)


def _stale(session, row):
    if row.state == "merged":
        return False
    source = branch_or_404(session, row.workspace_id, row.source_name)
    target = branch_or_404(session, row.workspace_id, row.target_name)
    return (source.generation != row.source_generation or source.head_commit_id != row.source_head
        or target.generation != row.target_generation or target.head_commit_id != row.target_head)


def _review_view(row):
    return {"change_id": row.change_id, "decision": row.decision, "authority": row.authority,
            "reviewer": row.reviewer, "note": row.note, "preview_sha256": row.preview_sha256,
            "candidate_tree_sha256": row.candidate_tree_sha256, "created_at": _utc_timestamp(row.created_at)}


def _summary(session, row):
    return {"id": row.id, "source": row.source_name, "target": row.target_name,
            "source_head": row.source_head, "target_head": row.target_head,
            "source_generation": row.source_generation, "target_generation": row.target_generation,
            "base_commit_id": row.base_commit_id, "preview_sha256": row.preview_sha256,
            "candidate_tree_sha256": row.candidate_tree_sha256, "state": row.state,
            "version": row.version, "stale": _stale(session, row),
            "reason": row.reason, "merge_commit_id": row.merge_commit_id,
            "created_by": row.created_by, "created_at": _utc_timestamp(row.created_at)}


def change_view(session, row):
    candidate = _candidate(session, row)
    review = session.get(WorkspaceConfigReviewRow, row.id, populate_existing=True)
    if review and (review.workspace_id != row.workspace_id or review.preview_sha256 != row.preview_sha256
            or review.candidate_tree_sha256 != row.candidate_tree_sha256):
        raise HTTPException(409, "Configuration review binding invalid")
    before, retired = historical_tree(session, row.workspace_id, row.target_head)
    return {**_summary(session, row), "candidate_tree": candidate,
            "changes": recovery_diff(before, candidate, retired),
            "review": _review_view(review) if review else None,
            "activated": False}


def _current_candidate(session, row, payload):
    if (row.version != payload.expected_version or row.preview_sha256 != payload.expected_preview_sha256
            or row.candidate_tree_sha256 != payload.expected_candidate_tree_sha256 or _stale(session, row)):
        raise HTTPException(409, "Configuration change is stale; review a new exact candidate")
    preview = preview_merge(session, row.workspace_id, row.source_name, row.target_name)
    if (preview["preview_sha256"] != row.preview_sha256
            or preview["candidate_tree_sha256"] != row.candidate_tree_sha256
            or preview["candidate_tree"] is None):
        raise HTTPException(409, "Configuration candidate changed; review again")
    candidate = _candidate(session, row)
    if canonical_json(candidate) != canonical_json(preview["candidate_tree"]):
        raise HTTPException(409, "Configuration candidate integrity failed")
    return candidate


def _reviewer_live(session, security, row):
    if not security.enabled:
        return row.reviewer == "local-operator" and row.authority == "local_confirmation"
    if row.authority != "human_reviewer":
        return False
    member = session.get(WorkspaceMemberRow, (row.workspace_id, row.reviewer), populate_existing=True)
    platform_admin = any(principal_for(security.settings.issuer, subject) == row.reviewer
                         for subject in security.settings.admin_subjects)
    return bool(platform_admin or member and member.role in ("reviewer", "admin"))


def change_contributors(session, change, candidate=None):
    """Bounded set of authors introduced by this exact change.

    A co-author cannot become independent merely because another contributor
    creates the final source commit. Include changed resource authors where
    the existing owner records them; do not infer missing legacy authors.
    """
    from agentic_company.version_control_models import AgentProfileRevisionRow, PublishedContractRow
    from agentic_company.routine_models import RoutineVersionRow
    from agentic_company.m7_evaluation_models import EvaluationSuiteRow
    from agentic_company.db import KnowledgeSourceRow, MemoryRecordRow

    wid = change.workspace_id
    source = _ancestor_graph(session, wid, change.source_head)
    target = _ancestor_graph(session, wid, change.target_head)
    authors = {change.created_by} | {
        get_commit(session, wid, cid).author for cid in source.keys() - target.keys()
    }
    candidate = _candidate(session, change) if candidate is None else candidate
    before, _ = historical_tree(session, wid, change.target_head)
    for item in tree_diff(before, candidate):
        ref = item["after"]
        if not ref:
            continue
        kind = ref["resource_kind"]
        owner = None
        if kind == "agent":
            row = session.get(AgentProfileRevisionRow, ref["revision_id"], populate_existing=True)
            owner = row.created_by if row else None
        elif kind in ("model_contract", "mcp_catalog"):
            row = session.get(PublishedContractRow, ref["revision_id"], populate_existing=True)
            if (not row or row.workspace_id != wid or row.kind != kind or row.resource_id != ref["resource_id"]
                    or row.version != ref["revision_number"] or row.content_sha256 != ref["content_sha256"]
                    or not row.author.strip()):
                raise HTTPException(409, "Published resource attribution unavailable")
            owner = row.author
        elif kind == "routine":
            row = session.get(RoutineVersionRow, (wid, ref["resource_id"], ref["revision_number"]),
                              populate_existing=True)
            owner = row.author if row else None
        elif kind == "evaluation_suite":
            row = session.get(EvaluationSuiteRow, ref["revision_id"], populate_existing=True)
            owner = row.author if row else None
        elif kind in ("knowledge_source", "memory_note"):
            row = session.get(KnowledgeSourceRow if kind == "knowledge_source" else MemoryRecordRow,
                              ref["resource_id"], populate_existing=True)
            owner = row.owner_principal_id if row else None
        if owner is not None:
            authors.add(owner)
    return authors



def _move_change(session, row, expected_version, **values):
    changed = session.execute(update(WorkspaceConfigChangeRow).where(
        WorkspaceConfigChangeRow.workspace_id == row.workspace_id, WorkspaceConfigChangeRow.id == row.id,
        WorkspaceConfigChangeRow.version == expected_version,
    ).values(**values, version=expected_version + 1))
    if changed.rowcount != 1:
        raise HTTPException(409, "Configuration change version changed")
    session.refresh(row)


def register_config_change_routes(app: FastAPI, factory: sessionmaker):
    base = "/api/workspaces/{wid}/version-control/changes"

    @app.get(base)
    def changes(wid: str, response: Response, before: str | None = Query(None, pattern=ID_PATTERN),
                limit: int = Query(20, ge=1, le=50)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            require_workspace(session, wid)
            query = select(WorkspaceConfigChangeRow).where(WorkspaceConfigChangeRow.workspace_id == wid)
            if before:
                anchor = get_change(session, wid, before)
                query = query.where(or_(WorkspaceConfigChangeRow.created_at < anchor.created_at,
                    and_(WorkspaceConfigChangeRow.created_at == anchor.created_at,
                         WorkspaceConfigChangeRow.id < anchor.id)))
            rows = session.scalars(query.order_by(WorkspaceConfigChangeRow.created_at.desc(),
                WorkspaceConfigChangeRow.id.desc()).limit(limit + 1)).all()
            return {"items": [_summary(session, row) for row in rows[:limit]],
                    "next_before": rows[limit - 1].id if len(rows) > limit else None}

    @app.post(base, status_code=201)
    def open_change(wid: str, payload: ChangeCreate, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            sha = request_digest("open_change", payload, workspace_id=wid)
            existing = session.scalar(select(WorkspaceConfigChangeRow).where(
                WorkspaceConfigChangeRow.workspace_id == wid, WorkspaceConfigChangeRow.request_id == payload.request_id))
            if existing:
                if existing.created_by != actor or existing.request_sha256 != sha:
                    raise HTTPException(409, "Configuration change request identity conflict")
                return change_view(session, existing)
            preview = preview_merge(session, wid, payload.source, payload.target)
            if (preview["preview_sha256"] != payload.expected_preview_sha256
                    or preview["candidate_tree"] is None or preview["conflicts"] or preview["blocker"]):
                raise HTTPException(409, "An exact conflict-free configuration preview is required")
            source, target = preview["source"], preview["target"]
            row = WorkspaceConfigChangeRow(workspace_id=wid, source_name=payload.source,
                target_name=payload.target, source_generation=source["generation"], target_generation=target["generation"],
                source_head=source["head_commit_id"], target_head=target["head_commit_id"],
                base_commit_id=preview["base_commit_id"], preview_sha256=preview["preview_sha256"],
                candidate_tree_sha256=preview["candidate_tree_sha256"],
                candidate_tree_json=canonical_json(preview["candidate_tree"]).decode("utf-8"),
                reason=_bounded_note(payload.reason), created_by=actor, request_id=payload.request_id,
                request_sha256=sha, state="open", version=1)
            session.add(row)
            session.flush()
            return change_view(session, row)

    @app.get(base + "/{change_id}")
    def inspect(wid: str, change_id: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return change_view(session, get_change(session, wid, change_id))

    @app.get(base + "/{change_id}/comments")
    def comments(wid: str, change_id: str, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            change = get_change(session, wid, change_id)
            _candidate(session, change)
            rows = session.scalars(select(ConfigCommentRow).where(
                ConfigCommentRow.workspace_id == wid, ConfigCommentRow.change_id == change_id
            ).order_by(ConfigCommentRow.created_at, ConfigCommentRow.id).limit(101)).all()
            if len(rows) > 100:
                raise HTTPException(409, "Discussion exceeds the supported limit")
            items = []
            links = {}
            for row in rows:
                if (row.preview_sha256 != change.preview_sha256 or
                        row.candidate_tree_sha256 != change.candidate_tree_sha256):
                    raise HTTPException(409, "Discussion binding changed")
                if row.task_id not in links:
                    try:
                        links[row.task_id] = _comment_task(session, request, wid, row.task_id)
                    except HTTPException as exc:
                        if exc.status_code != 404:
                            raise
                        links[row.task_id] = None
                if row.task_id and not links[row.task_id]:
                    continue
                items.append({"id": row.id, "author": row.author, "body": row.body,
                              "created_at": _utc_timestamp(row.created_at), "task": links[row.task_id]})
            return {"change_id": change.id, "preview_sha256": change.preview_sha256,
                    "candidate_tree_sha256": change.candidate_tree_sha256, "items": items}

    @app.post(base + "/{change_id}/comments", status_code=201)
    def comment(wid: str, change_id: str, payload: CommentCreate, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            if request.app.state.security.enabled and not getattr(request.state.principal, "session_hash", None):
                raise HTTPException(403, "Browser sign-in required for discussion")
            change = get_change(session, wid, change_id)
            _comment_task(session, request, wid, payload.task_id, write=True)
            sha = request_digest("comment", payload, workspace_id=wid, change_id=change_id)
            row = session.scalar(select(ConfigCommentRow).where(
                ConfigCommentRow.workspace_id == wid, ConfigCommentRow.author == actor,
                ConfigCommentRow.request_id == payload.request_id))
            if row:
                if row.change_id != change.id or row.request_sha256 != sha:
                    raise HTTPException(409, "Comment request changed")
            else:
                if change.state not in ("open", "approved"):
                    raise HTTPException(409, "Discussion is closed")
                _current_candidate(session, change, payload)
                count = session.scalar(select(func.count()).select_from(ConfigCommentRow).where(
                    ConfigCommentRow.workspace_id == wid, ConfigCommentRow.change_id == change.id))
                if count >= 100:
                    raise HTTPException(409, "Discussion limit reached")
                row = ConfigCommentRow(workspace_id=wid, change_id=change.id, task_id=payload.task_id,
                    author=actor, request_id=payload.request_id, request_sha256=sha, body=_bounded_note(payload.body),
                    preview_sha256=change.preview_sha256, candidate_tree_sha256=change.candidate_tree_sha256)
                session.add(row)
                session.flush()
            return {"id": row.id, "change_id": row.change_id, "preview_sha256": row.preview_sha256}

    @app.post(base + "/{change_id}/review")
    def review(wid: str, change_id: str, payload: ChangeReview, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            row = get_change(session, wid, change_id)
            sha = request_digest("review_change", payload, workspace_id=wid, change_id=change_id)
            existing = session.scalar(select(WorkspaceConfigReviewRow).where(
                WorkspaceConfigReviewRow.workspace_id == wid, WorkspaceConfigReviewRow.request_id == payload.request_id))
            if existing:
                if existing.reviewer != actor or existing.change_id != change_id or existing.request_sha256 != sha:
                    raise HTTPException(409, "Configuration review request identity conflict")
                return _review_view(existing)
            if row.state != "open" or session.get(WorkspaceConfigReviewRow, row.id):
                raise HTTPException(409, "Configuration candidate already has a decision")
            candidate = _current_candidate(session, row, payload)
            secured = request.app.state.security.enabled
            if secured and actor in change_contributors(session, row, candidate):
                raise HTTPException(403, "Independent human reviewer required")
            if payload.decision == "accepted":
                require_owners(session, row, candidate, actor)
            decision = WorkspaceConfigReviewRow(change_id=row.id, workspace_id=wid, reviewer=actor,
                authority="human_reviewer" if secured else "local_confirmation", decision=payload.decision,
                note=_bounded_note(payload.note), preview_sha256=row.preview_sha256,
                candidate_tree_sha256=row.candidate_tree_sha256, request_id=payload.request_id, request_sha256=sha)
            session.add(decision)
            _move_change(session, row, payload.expected_version,
                state="approved" if payload.decision == "accepted" else "changes_required")
            session.flush()
            return _review_view(decision)

    @app.post(base + "/{change_id}/merge")
    def merge(wid: str, change_id: str, payload: ChangeMerge, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            row = get_change(session, wid, change_id)
            sha = request_digest("merge_change", payload, workspace_id=wid, change_id=change_id)
            prior = replay_event(session, wid, actor, payload.request_id, sha)
            if prior is not None:
                return prior
            if row.state != "approved":
                raise HTTPException(409, "Exact approved configuration change required")
            candidate = _current_candidate(session, row, payload)
            review = session.get(WorkspaceConfigReviewRow, row.id, populate_existing=True)
            security = request.app.state.security
            if (not review or review.workspace_id != wid or review.decision != "accepted"
                    or review.preview_sha256 != row.preview_sha256
                    or review.candidate_tree_sha256 != row.candidate_tree_sha256
                    or not _reviewer_live(session, security, review)
                    or security.enabled and review.reviewer in change_contributors(session, row, candidate)):
                raise HTTPException(409, "Current independent review is unavailable")
            require_owners(session, row, candidate, review.reviewer)
            target = branch_or_404(session, wid, row.target_name)
            from agentic_company.m7_evaluation_pipeline import require_evaluation_ready
            # An evaluated candidate stays bound even if the global policy is
            # optional. Protected targets may require evaluation for all changes.
            require_evaluation_ready(session, security, row)
            parents = [row.target_head, row.source_head] if row.target_head else [row.source_head]
            commit = create_commit(session, wid, actor, "Merge reviewed configuration " + row.id, candidate, parents)
            move_head(session, target, commit.id, row.target_generation, row.target_head)
            _move_change(session, row, payload.expected_version, state="merged", merge_commit_id=commit.id)
            return add_event(session, target, previous=row.target_head, kind="merge", actor=actor,
                request_id=payload.request_id, request_sha=sha)
