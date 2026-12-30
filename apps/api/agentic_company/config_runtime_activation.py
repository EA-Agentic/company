"""Apply the Skill revisions of a reviewed release to a protected workspace runtime."""
import json
import os
from typing import Literal

from fastapi import HTTPException, Request, Response
from sqlalchemy import select

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import Digest, Identifier, Initialize, digest, request_digest, write_actor
from agentic_company.config_ownership import require_action
from agentic_company.security import request_principal
from agentic_company.config_releases import _release
from agentic_company.db import ActiveSkillRow, AgentProfileRow, SkillRevisionRow
from agentic_company.m7_improvement_changes import require_staged_skill_activation
from agentic_company.resource_history import _snapshot, skill_ref
from agentic_company.skills_api import ActivateSkill, activate_skill_revision
from agentic_company.version_control_models import WorkspaceConfigActivationRow


class ActivateRelease(Initialize):
    expected_preview_sha256: Digest
    confirm_workspace_activation: Literal[True]


def _receipt(row):
    try:
        preview = json.loads(row.preview_json)
        if (not isinstance(preview, dict) or canonical_json(preview).decode() != row.preview_json
                or digest(preview) != row.preview_sha256 or preview["workspace_id"] != row.workspace_id
                or preview["release_id"] != row.release_id or preview["generation"] + 1 != row.generation
                or not isinstance(preview["skills"], list) or not preview["skills"]):
            raise ValueError()
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise HTTPException(409, "Runtime activation receipt integrity failed") from None
    return {"generation": row.generation, "release_id": row.release_id, "actor": row.actor,
            "request_id": row.request_id, "preview_sha256": row.preview_sha256, "preview": preview}


def _preview(session, security, wid, rid, *, lock_agents=False):
    if os.getenv("AGENTIC_COMPANY_RUNTIME_ACTIVATION_WORKSPACE") != wid:
        raise HTTPException(409, "Configure an isolated runtime activation workspace for this installation")
    release, manifest = _release(session, wid, rid, security)
    if manifest["purpose"] != "validation_candidate":
        raise HTTPException(409, "Reviewed native release required")
    current = session.scalar(select(WorkspaceConfigActivationRow).where(
        WorkspaceConfigActivationRow.workspace_id == wid
    ).order_by(WorkspaceConfigActivationRow.generation.desc()).limit(1))
    steps = []
    for entry in manifest["tree"]["entries"]:
        ref = entry["revision"]
        kind, resource_id = ref["resource_kind"], ref["resource_id"]
        if kind == "agent":
            agent = session.get(AgentProfileRow, resource_id, populate_existing=True, with_for_update=lock_agents)
            if (not agent or agent.workspace_id != wid or not agent.enabled or
                    agent.version != ref["revision_number"] or _snapshot(agent)[1] != ref["content_sha256"]):
                raise HTTPException(409, "Referenced Agent differs from current enabled configuration")
            continue
        if kind != "skill":
            raise HTTPException(409, "This resource kind does not support runtime activation")
        pointer = session.get(ActiveSkillRow, (wid, resource_id), populate_existing=True,
                              with_for_update=lock_agents)
        old = session.get(SkillRevisionRow, pointer.revision_id) if pointer and pointer.revision_id else None
        new = session.get(SkillRevisionRow, ref["revision_id"])
        if (not old or old.slug != resource_id or old.workspace_id != wid or not new or
                new.evaluation_state != "schema_valid" or skill_ref(new) != ref):
            raise HTTPException(409, "Active Skill and exact evaluated target required")
        require_staged_skill_activation(session, wid, new, security)
        steps.append({"slug": resource_id, "generation": pointer.generation,
                      "before": skill_ref(old), "after": ref})
    if not steps:
        raise HTTPException(409, "The release has no runtime Skill revisions")
    if current:
        previous = _receipt(current)["preview"]["skills"]
        if {s["slug"] for s in previous} != {s["slug"] for s in steps}:
            raise HTTPException(409, "Release must cover the same protected runtime Skill set")
    return {"workspace_id": wid, "generation": current.generation if current else 0,
            "previous_release_id": current.release_id if current else None, "release_id": rid,
            "manifest_sha256": release.manifest_sha256, "skills": steps}


def register_activation_routes(app, factory):
    base = "/api/workspaces/{wid}/version-control/releases/{rid}"

    @app.get(base + "/activation-preview")
    def preview(wid: Identifier, rid: Identifier, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        require_action(wid, "activate", request_principal(request))
        with factory() as session:
            value = _preview(session, request.app.state.security, wid, rid)
            last = session.scalar(select(WorkspaceConfigActivationRow).where(
                WorkspaceConfigActivationRow.workspace_id == wid,
                WorkspaceConfigActivationRow.release_id == rid,
                WorkspaceConfigActivationRow.generation <= value["generation"]
            ).order_by(WorkspaceConfigActivationRow.generation.desc()).limit(1))
            if last and _receipt(last)["preview"]["manifest_sha256"] != value["manifest_sha256"]:
                raise HTTPException(409, "Prior activation manifest changed")
            return {"preview": value, "preview_sha256": digest(value),
                    "last_applied_generation": last.generation if last else None}

    @app.post(base + "/activate", status_code=201)
    def activate(wid: Identifier, rid: Identifier, payload: ActivateRelease, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "admin")
            sha = request_digest("runtime-activate", payload, workspace_id=wid, release_id=rid)
            prior = session.scalar(select(WorkspaceConfigActivationRow).where(
                WorkspaceConfigActivationRow.workspace_id == wid,
                WorkspaceConfigActivationRow.request_id == payload.request_id))
            if prior:
                if prior.actor != actor or prior.request_sha256 != sha:
                    raise HTTPException(409, "Activation request identity changed")
                return _receipt(prior)
            require_action(wid, "activate", actor)
            value = _preview(session, request.app.state.security, wid, rid, lock_agents=True)
            if payload.expected_preview_sha256 != digest(value):
                raise HTTPException(409, "Runtime configuration changed; review the new preview")
            changed = [s for s in value["skills"] if s["before"] != s["after"]]
            if not changed and value["previous_release_id"] == rid:
                raise HTTPException(409, "Reviewed release already active")
            for step in changed:
                ref = step["after"]
                activate_skill_revision(session, wid, step["slug"], ActivateSkill(
                    revision_id=ref["revision_id"], content_sha256=ref["content_sha256"],
                    expected_generation=step["generation"], confirm=True), security=request.app.state.security)
            row = WorkspaceConfigActivationRow(
                workspace_id=wid, generation=value["generation"] + 1, release_id=rid,
                actor=actor, request_id=payload.request_id, request_sha256=sha,
                preview_json=canonical_json(value).decode(), preview_sha256=payload.expected_preview_sha256)
            session.add(row)
            session.flush()
            return _receipt(row)
