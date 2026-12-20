"""Stage an evaluated Agent-authored Skill improvement as a native change.

Private evaluation/source text is never published with the configuration
change. Only the explicitly approved advisory manifest is placed in the
native repository. The native candidate must receive its own evaluation and
independent review before merge; staging does not activate the Skill.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID, NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import (
    BranchName, Digest, Identifier, Initialize, add_event, branch_or_404, build_tree, create_commit,
    digest, move_head, preview_merge, read_tree, replay_event, request_digest, require_head,
    RevisionRef, write_actor,
)
from agentic_company.config_changes import _candidate, _bounded_note, get_change
from agentic_company.db import SkillImprovementRow, SkillRevisionRow, ConversationTurnRow
from agentic_company.improvement_change_models import SkillImprovementChangeRow
from agentic_company.resource_history import skill_ref
from agentic_company.skills_api import SkillManifest, add_skill_revision, fingerprint, get_revision, revision_integrity
from agentic_company.version_control_models import WorkspaceConfigChangeRow

BASE = "/api/workspaces/{workspace_id}/skill-improvements/{improvement_id}/configuration-change"


class Stage(Initialize):
    source_branch: BranchName
    expected_source_generation: int = Field(strict=True, ge=1)
    expected_source_head: Identifier
    expected_main_generation: int = Field(strict=True, ge=1)
    expected_main_head: Identifier
    expected_latest_skill_version: int = Field(strict=True, ge=1)
    review_sha256: Digest
    candidate_sha256: Digest
    reason: str = Field(min_length=10, max_length=1000)
    confirm_workspace_candidate: Literal[True]


def link_view(session, improvement):
    link = session.get(SkillImprovementChangeRow, improvement.id, populate_existing=True)
    if not link:
        return None
    if link.workspace_id != improvement.workspace_id or link.actor != improvement.requested_by:
        raise HTTPException(409, "Improvement configuration identity unavailable")
    change = get_change(session, link.workspace_id, link.change_id)
    if change.candidate_tree_sha256 != link.candidate_tree_sha256:
        raise HTTPException(409, "Improvement configuration identity changed")
    return {"change_id": change.id, "source_branch": change.source_name, "state": change.state,
            "revision_id": link.revision_id, "content_sha256": link.content_sha256,
            "candidate_tree_sha256": link.candidate_tree_sha256,
            "requires_native_evaluation": True, "runtime_activated_by_staging": False}


def _verify_link(session, change, link):
    from agentic_company.skill_improvements import (
        current_source, active_base, pinned_suite, comparison, review_digest,
        model_reply, parse_reply, SuggestedInstructions,
    )
    row = session.get(SkillImprovementRow, link.improvement_id, populate_existing=True)
    if (not row or row.workspace_id != change.workspace_id or row.requested_by != link.actor
            or row.slug != link.slug or row.applied_revision_id is not None
            or row.candidate_sha256 != link.content_sha256 or row.source_sha256 != link.source_sha256
            or row.evaluation_suite_sha256 != link.suite_sha256
            or change.candidate_tree_sha256 != link.candidate_tree_sha256):
        raise HTTPException(409, "Improvement provenance changed")
    current_source(session, row)
    if change.state != "merged":
        pointer, active = active_base(session, row.workspace_id, row.slug)
        if pointer.generation != row.base_generation or active.id != row.base_revision_id:
            raise HTTPException(409, "Improvement baseline is no longer current")
    suite = pinned_suite(row)
    if suite.sha256 != link.suite_sha256:
        raise HTTPException(409, "Improvement evaluation suite changed")
    base_revision = get_revision(session, row.workspace_id, row.slug, row.base_revision_id)
    candidate_revision = get_revision(session, row.workspace_id, row.slug, link.revision_id)
    if (not revision_integrity(base_revision) or not revision_integrity(candidate_revision)
            or candidate_revision.content_sha256 != link.content_sha256):
        raise HTTPException(409, "Improvement revision integrity failed")
    base = SkillManifest.model_validate_json(base_revision.manifest_json)
    candidate = SkillManifest.model_validate_json(candidate_revision.manifest_json)
    turn = session.get(ConversationTurnRow, row.proposal_turn_id, populate_existing=True)
    parsed = parse_reply(SuggestedInstructions, turn.response_text) if turn and model_reply(session, turn, row) else None
    if not parsed or candidate != base.model_copy(update={"instructions": parsed.instructions}):
        raise HTTPException(409, "Improvement proposal changed")
    evidence = comparison(session, row, base, candidate)
    if (evidence["improved"] is not True
            or review_digest(row, base_revision, fingerprint(candidate), evidence) != link.review_sha256):
        raise HTTPException(409, "Improvement comparison is no longer exact and passing")


def requires_improvement_evaluation(session, change):
    """Check all newly introduced staged revisions before any native merge/release.

    A second branch cannot introduce an unmerged staged revision to bypass
    its original evaluated change. An already merged revision can be reused
    as ordinary reviewed configuration history.
    """
    # Retired shared content is irrelevant to the already pinned staged Skill
    # identities. Allow only the internal historical proof for this check.
    from agentic_company.config_repository import historical_tree
    before, _ = historical_tree(session, change.workspace_id, change.target_head)
    after = _candidate(session, change)
    old_ids = {item["revision"]["revision_id"] for item in before["entries"]
               if item["revision"]["resource_kind"] == "skill"}
    new_ids = {item["revision"]["revision_id"] for item in after["entries"]
               if item["revision"]["resource_kind"] == "skill"} - old_ids
    if not new_ids:
        return False
    links = session.scalars(select(SkillImprovementChangeRow).where(
        SkillImprovementChangeRow.workspace_id == change.workspace_id,
        SkillImprovementChangeRow.revision_id.in_(new_ids))).all()
    required = False
    for link in links:
        if link.change_id != change.id:
            original = get_change(session, change.workspace_id, link.change_id)
            if original.state != "merged":
                raise HTTPException(409, "Use the original evaluated improvement change")
        else:
            _verify_link(session, change, link)
            required = True
    return required


def require_staged_skill_activation(session, wid, revision, security):
    """Staged revisions require an independently evaluated protected merge."""
    link = session.scalar(select(SkillImprovementChangeRow).where(
        SkillImprovementChangeRow.workspace_id == wid,
        SkillImprovementChangeRow.revision_id == revision.id))
    if link is None:
        return
    if security is None or link.content_sha256 != revision.content_sha256:
        raise HTTPException(409, "Current evaluated native configuration review required")
    change = get_change(session, wid, link.change_id)
    if change.state != "merged":
        raise HTTPException(409, "Merge the independently reviewed evaluated configuration first")
    main = branch_or_404(session, wid, "main")
    tree = read_tree(session, wid, main.head_commit_id)
    if not main.protected or not any(item["revision"] == skill_ref(revision) for item in tree["entries"]):
        raise HTTPException(409, "The protected configuration no longer contains this exact Skill revision")
    from agentic_company.m7_evaluation_pipeline import require_evaluation_ready
    require_evaluation_ready(session, security, change, force_required=True)


def register_improvement_change_routes(app, factory):
    from agentic_company.skill_improvements import load_improvement, detail, pinned_suite

    @app.post(BASE, status_code=201)
    def stage(workspace_id: str, improvement_id: UUID, payload: Stage, request: Request):
        try:
            with factory.begin() as session:
                actor = write_actor(session, request, workspace_id, "admin")
                row = load_improvement(session, workspace_id, improvement_id, actor, lock=True)
                sha = request_digest("stage-skill-improvement", payload, workspace_id=workspace_id,
                                     improvement_id=row.id)
                prior = session.get(SkillImprovementChangeRow, row.id)
                if prior:
                    if prior.actor != actor or prior.request_id != payload.request_id or prior.request_sha256 != sha:
                        raise HTTPException(409, "Improvement already has a configuration change")
                    return link_view(session, row)
                if row.applied_revision_id or row.evaluation_suite_id is None:
                    raise HTTPException(409, "Choose an unapplied improvement with a pinned evaluation suite")
                item = detail(session, row)
                if (item["state"] != "ready" or item["review_sha256"] != payload.review_sha256
                        or item["candidate_sha256"] != payload.candidate_sha256):
                    raise HTTPException(409, "Review the exact passing improvement")
                main = branch_or_404(session, workspace_id, "main")
                branch = branch_or_404(session, workspace_id, payload.source_branch)
                require_head(main, payload.expected_main_generation, payload.expected_main_head)
                require_head(branch, payload.expected_source_generation, payload.expected_source_head)
                if (not main.protected or branch.protected or branch.name == main.name
                        or branch.head_commit_id != main.head_commit_id):
                    raise HTTPException(409, "Choose an unprotected branch at the exact current protected head")
                before = read_tree(session, workspace_id, main.head_commit_id)
                refs = [RevisionRef.model_validate(entry["revision"]) for entry in before["entries"]]
                matches = [ref for ref in refs if ref.resource_kind == "skill" and ref.resource_id == row.slug]
                base_revision = get_revision(session, workspace_id, row.slug, row.base_revision_id)
                if len(matches) != 1 or matches[0].model_dump(mode="json") != skill_ref(base_revision):
                    raise HTTPException(409, "Native protected baseline must contain the exact evaluated Skill")
                if session.scalar(select(WorkspaceConfigChangeRow.id).where(
                    WorkspaceConfigChangeRow.workspace_id == workspace_id,
                    WorkspaceConfigChangeRow.request_id == payload.request_id)):
                    raise HTTPException(409, "Change request identity already used")
                base = SkillManifest.model_validate_json(base_revision.manifest_json)
                candidate = base.model_copy(update={"instructions": item["after"]})
                if fingerprint(candidate) != payload.candidate_sha256:
                    raise HTTPException(409, "Improvement candidate identity changed")
                revision = add_skill_revision(session, workspace_id, candidate, payload.expected_latest_skill_version)
                session.flush()
                replacement = RevisionRef.model_validate(skill_ref(revision))
                tree = build_tree(session, workspace_id, [
                    replacement if ref.resource_kind == "skill" and ref.resource_id == row.slug else ref
                    for ref in refs])
                old_head = branch.head_commit_id
                event_id = str(uuid5(NAMESPACE_URL, "skill-improvement-config:" + row.id + ":" + payload.request_id))
                if replay_event(session, workspace_id, actor, event_id, sha) is not None:
                    raise HTTPException(409, "Configuration event already recorded")
                commit = create_commit(session, workspace_id, actor,
                    "Stage evaluated Skill improvement " + row.slug, tree, [old_head])
                move_head(session, branch, commit.id, payload.expected_source_generation, payload.expected_source_head)
                add_event(session, branch, previous=old_head, kind="commit", actor=actor,
                          request_id=event_id, request_sha=sha)
                preview = preview_merge(session, workspace_id, branch.name, main.name)
                if (preview["blocker"] or preview["conflicts"] or preview["candidate_tree"] != tree
                        or preview["candidate_tree_sha256"] != digest(tree)):
                    raise HTTPException(409, "Exact native candidate preview unavailable")
                source, target = preview["source"], preview["target"]
                change = WorkspaceConfigChangeRow(id=str(uuid4()), workspace_id=workspace_id,
                    source_name=branch.name, target_name=main.name,
                    source_generation=source["generation"], target_generation=target["generation"],
                    source_head=source["head_commit_id"], target_head=target["head_commit_id"],
                    base_commit_id=preview["base_commit_id"], preview_sha256=preview["preview_sha256"],
                    candidate_tree_sha256=preview["candidate_tree_sha256"],
                    candidate_tree_json=canonical_json(tree).decode("utf-8"),
                    reason=_bounded_note(payload.reason), created_by=actor, request_id=payload.request_id,
                    request_sha256=sha, state="open", version=1)
                session.add(change)
                session.flush()
                link = SkillImprovementChangeRow(improvement_id=row.id, workspace_id=workspace_id,
                    actor=actor, request_id=payload.request_id, request_sha256=sha, change_id=change.id,
                    slug=row.slug, revision_id=revision.id, content_sha256=revision.content_sha256,
                    review_sha256=payload.review_sha256, source_sha256=row.source_sha256,
                    suite_sha256=pinned_suite(row).sha256, candidate_tree_sha256=change.candidate_tree_sha256)
                session.add(link)
                session.flush()
                return link_view(session, row)
        except IntegrityError:
            raise HTTPException(409, "Concurrent improvement or configuration change; refresh") from None
