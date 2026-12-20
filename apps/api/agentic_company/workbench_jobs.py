"""Human-authorized native Run job bridge for a separate offline runner.

The API never launches Docker, mounts a host path or accepts unsigned receipts.
An operator explicitly transfers one scoped input bundle and returns a signed
result. It is not a model tool call or a claim that a runner is online.
"""
from datetime import datetime, timezone
import json
import os
import re
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import write_actor
from agentic_company.conversations import principal
from agentic_company.db import AgentProfileRow, ConversationRow, WorkspaceRow
from agentic_company.project_scope_models import ProjectConversationRow, ProjectRunRow
from agentic_company.run_inspection import _private_run
from agentic_company.tool_models import ToolGrantRow
from agentic_company.workbench_contract import (
    WorkbenchTarget, SignedResult, RunnerReceipt, IMAGE_ENV, IMAGE_PATTERN,
    checked_source, configured_key, checked_runner, sha, b64, verify_signed_result,
)
from agentic_company.workbench_job_models import WorkbenchJobRow, WorkbenchJobResultRow


class QueueJob(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    grant_id: UUID
    expected_grant_version: int = Field(strict=True, ge=1)
    expected_run_id: UUID
    confirm_offline_runner_transfer: Literal[True]
    expected_browser_invocation_id: UUID | None = None


def _grant(session, wid, run, gid, version, actor, *, lock=False):
    query = select(ToolGrantRow).where(ToolGrantRow.workspace_id == wid, ToolGrantRow.id == gid)
    row = session.scalar((query.with_for_update() if lock else query).execution_options(populate_existing=True))
    agent = session.get(AgentProfileRow, run.agent_id, populate_existing=True)
    if (not row or row.agent_id != run.agent_id or row.tool_key != "workbench.fixed"
            or row.tool_version != 1 or row.state != "active" or row.version != version
            or not agent or agent.workspace_id != wid or not agent.enabled):
        raise HTTPException(409, "WORKBENCH_GRANT_UNAVAILABLE")
    expiry = row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
    if expiry <= datetime.now(timezone.utc):
        raise HTTPException(409, "WORKBENCH_GRANT_EXPIRED")
    try:
        target = WorkbenchTarget.model_validate_json(row.scope_json)
    except (ValueError, TypeError):
        raise HTTPException(409, "WORKBENCH_GRANT_SCOPE_INVALID") from None
    public_key, key_sha = checked_runner(target)
    source = checked_source(session, wid, actor, target, lock=lock)
    return row, target, public_key, key_sha, source


def _run(session, wid, cid, tid, actor):
    _, run = _private_run(session, wid, cid, tid, actor)
    conversation = session.get(ConversationRow, cid, populate_existing=True)
    # First profile is limited to private, non-Project native conversation work.
    if (not conversation or conversation.test_agent_version is not None
            or conversation.agent_id != run.agent_id
            or session.get(ProjectRunRow, run.id) is not None
            or session.get(ProjectConversationRow, cid) is not None
            or run.state not in ("completed", "paused")):
        raise HTTPException(409, "WORKBENCH_REQUIRES_SETTLED_OR_PAUSED_UNSCOPED_RUN")
    workspace = session.get(WorkspaceRow, wid, populate_existing=True)
    if not workspace or workspace.archived_at is not None:
        raise HTTPException(409, "WORKBENCH_WORKSPACE_UNAVAILABLE")
    return run


def _manifest(session, row, target, key_sha, source, browser_read_id):
    sandbox = {"version": 1, "workspace_id": row.workspace_id, "run_id": row.id,
               "capability": target.capability,
               "source_path": "source.html" if target.capability == "browser.screenshot" else "source.txt",
               "source_sha256": target.source_sha256, "image_id": target.image_id}
    delivery = {}
    if browser_read_id is not None:
        from agentic_company.live_browser_jobs import observation
        if target.capability != "browser.screenshot":
            raise HTTPException(409, "BROWSER_SCREENSHOT_REQUIRED")
        read = observation(session, row, source)
        if read["invocation_id"] != browser_read_id:
            raise HTTPException(409, "BROWSER_SNAPSHOT_STALE")
        # Transfer only the read identity and digest. No URL, headers or page text in the pin.
        delivery["browser_observation"] = {"id": browser_read_id, "sha256": sha(canonical_json(read))}
    if target.capability in ("document.pdf", "document.docx"):
        from agentic_company.delivery_exports import delivery_pin
        delivery["delivery"] = delivery_pin(session, row.workspace_id, row.artifact_id, row.owner, run_id=row.run_id)
    return {**delivery, "version": 1, "workspace_id": row.workspace_id, "job_id": row.id,
            "native_run_id": row.run_id, "grant_id": row.grant_id, "grant_version": row.grant_version,
            "artifact_id": row.artifact_id, "runner_key_sha256": key_sha,
            "sandbox_manifest": sandbox, "sandbox_manifest_sha256": sha(canonical_json(sandbox))}


def _current(session, wid, jid, actor, *, lock=False):
    query = select(WorkbenchJobRow).where(
        WorkbenchJobRow.workspace_id == wid, WorkbenchJobRow.id == jid, WorkbenchJobRow.owner == actor)
    row = session.scalar(query.with_for_update() if lock else query)
    if not row:
        raise HTTPException(404, "Workbench job unavailable")
    run = _run(session, wid, row.conversation_id, row.turn_id, actor)
    if run.id != row.run_id:
        raise HTTPException(409, "WORKBENCH_RUN_CHANGED")
    _, target, public_key, key_sha, source = _grant(
        session, wid, run, row.grant_id, row.grant_version, actor, lock=lock)
    try:
        read_id = json.loads(row.manifest_json).get("browser_observation", {}).get("id")
    except (ValueError, AttributeError, RecursionError):
        raise HTTPException(409, "WORKBENCH_JOB_PINS_CHANGED") from None
    manifest = _manifest(session, row, target, key_sha, source, read_id)
    raw = canonical_json(manifest)
    if (str(target.artifact_id) != row.artifact_id or raw.decode() != row.manifest_json
            or sha(raw) != row.manifest_sha256):
        raise HTTPException(409, "WORKBENCH_JOB_PINS_CHANGED")
    return row, manifest, public_key, source


def _result(session, row, manifest, public_key, source):
    result = session.get(WorkbenchJobResultRow, (row.workspace_id, row.id))
    if not result:
        return None
    try:
        receipt = RunnerReceipt.model_validate_json(result.receipt_json)
        signed = SignedResult(receipt=receipt, signature_b64=result.signature_b64, artifact_b64=b64(result.artifact))
        raw, data = verify_signed_result(signed, manifest, row.manifest_sha256, source, public_key)
        if raw.decode() != result.receipt_json or sha(raw) != result.receipt_sha256 or data != result.artifact:
            raise ValueError("Stored receipt mismatch")
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        raise HTTPException(409, "WORKBENCH_RECEIPT_INTEGRITY_FAILED") from None
    return result


def _view(row, manifest, result):
    provenance = {"delivery": manifest["delivery"]} if "delivery" in manifest else {}
    return {**provenance, "id": row.id, "run_id": row.run_id, "capability": manifest["sandbox_manifest"]["capability"],
            "manifest_sha256": row.manifest_sha256, "source_sha256": manifest["sandbox_manifest"]["source_sha256"],
            "created_at": row.created_at, "runner_mode": "operator_transfer",
            "state": "awaiting_operator_runner" if not result else json.loads(result.receipt_json)["status"],
            "receipt": json.loads(result.receipt_json) if result else None,
            "receipt_sha256": result.receipt_sha256 if result else None,
            **({"browser_snapshot_href": f"/api/workspaces/{row.workspace_id}/workbench-jobs/{row.id}/browser-snapshot"}
               if "browser_observation" in manifest else {}),
            "model_tool_invocation": False, "functional_qa": False}


def _profiles():
    key = configured_key()
    for capability, variable in IMAGE_ENV.items():
        image = os.getenv(variable, "")
        configured = bool(key and re.fullmatch(IMAGE_PATTERN, image))
        yield {"capability": capability, "configured": configured,
               "image_id": image if configured else None,
               "runner_key_sha256": key[1] if configured else None,
               "blocker": None if configured else "WORKBENCH_RUNNER_OR_IMAGE_UNCONFIGURED",
               "runner_online": None, "execution_mode": "operator_transfer"}


def register_workbench_routes(app, factory):
    root = "/api/workspaces/{workspace_id}"
    run_path = root + "/conversations/{conversation_id}/turns/{turn_id}/run/workbench-jobs"
    job_path = root + "/workbench-jobs/{job_id}"
    from agentic_company.live_browser_jobs import register_browser_snapshot
    register_browser_snapshot(app, factory, job_path, _current, _result)

    @app.get(root + "/workbench-readiness")
    def readiness(workspace_id: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            if not session.get(WorkspaceRow, workspace_id):
                raise HTTPException(404, "Workspace unavailable")
        return {"items": list(_profiles())}

    @app.post(run_path, status_code=201)
    def queue(workspace_id: str, conversation_id: str, turn_id: str, payload: QueueJob, request: Request):
        wid = workspace_id
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            run = _run(session, wid, conversation_id, turn_id, actor)
            if run.id != str(payload.expected_run_id):
                raise HTTPException(409, "WORKBENCH_RUN_CHANGED")
            grant, target, public_key, key_sha, source = _grant(session, wid, run, str(payload.grant_id),
                payload.expected_grant_version, actor, lock=True)
            existing = session.scalar(select(WorkbenchJobRow).where(
                WorkbenchJobRow.workspace_id == wid, WorkbenchJobRow.request_id == str(payload.request_id)))
            read_id = str(payload.expected_browser_invocation_id) if payload.expected_browser_invocation_id else None
            if existing:
                if (existing.owner, existing.run_id, existing.grant_id, existing.grant_version) != (
                        actor, run.id, grant.id, grant.version):
                    raise HTTPException(409, "WORKBENCH_JOB_REQUEST_CONFLICT")
                row, manifest, key, data = _current(session, wid, existing.id, actor, lock=True)
                if manifest.get("browser_observation", {}).get("id") != read_id:
                    raise HTTPException(409, "WORKBENCH_JOB_REQUEST_CONFLICT")
                return _view(row, manifest, _result(session, row, manifest, key, data))
            if grant.used_calls >= grant.max_calls:
                raise HTTPException(409, "WORKBENCH_GRANT_EXHAUSTED")
            row = WorkbenchJobRow(id=str(uuid4()), workspace_id=wid, run_id=run.id,
                conversation_id=conversation_id, turn_id=turn_id, owner=actor, request_id=str(payload.request_id),
                grant_id=grant.id, grant_version=grant.version, artifact_id=str(target.artifact_id),
                manifest_json="", manifest_sha256="")
            manifest = _manifest(session, row, target, key_sha, source, read_id)
            raw = canonical_json(manifest)
            row.manifest_json, row.manifest_sha256 = raw.decode(), sha(raw)
            grant.used_calls += 1
            session.add(row)
            session.flush()
            return _view(row, manifest, None)

    @app.get(run_path)
    def list_jobs(workspace_id: str, conversation_id: str, turn_id: str, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        actor = principal(request)
        with factory() as session:
            _, run = _private_run(session, workspace_id, conversation_id, turn_id, actor)
            rows = session.scalars(select(WorkbenchJobRow).where(
                WorkbenchJobRow.workspace_id == workspace_id, WorkbenchJobRow.run_id == run.id,
                WorkbenchJobRow.owner == actor).order_by(WorkbenchJobRow.created_at.desc(), WorkbenchJobRow.id).limit(11)).all()
            items = []
            for row in rows[:10]:
                try:
                    current, manifest, key, source = _current(session, workspace_id, row.id, actor)
                    items.append(_view(current, manifest, _result(session, current, manifest, key, source)))
                except HTTPException:
                    # Do not expose stale source/receipt metadata after revocation.
                    items.append({"id": row.id, "state": "unavailable", "model_tool_invocation": False})
            eligible = []
            security = request.app.state.security
            role = security.role(workspace_id, request.state.principal) if security.enabled else "admin"
            blocked = None
            try:
                current_run = _run(session, workspace_id, conversation_id, turn_id, actor)
                if role in ("editor", "admin"):
                    if not any(item["configured"] for item in _profiles()):
                        blocked = "WORKBENCH_RUNNER_OR_IMAGE_UNCONFIGURED"
                    grants = session.scalars(select(ToolGrantRow).where(
                        ToolGrantRow.workspace_id == workspace_id, ToolGrantRow.agent_id == current_run.agent_id,
                        ToolGrantRow.tool_key == "workbench.fixed", ToolGrantRow.state == "active",
                        ToolGrantRow.used_calls < ToolGrantRow.max_calls,
                        ToolGrantRow.expires_at > datetime.now(timezone.utc)
                    ).order_by(ToolGrantRow.created_at.desc()).limit(20)).all()
                    for grant in grants:
                        try:
                            _, target, _, _, source = _grant(session, workspace_id, current_run, grant.id, grant.version, actor)
                            extra = {}
                            if target.capability in ("document.pdf", "document.docx"):
                                from agentic_company.delivery_exports import delivery_pin
                                extra["delivery"] = delivery_pin(session, workspace_id, str(target.artifact_id),
                                                                 actor, run_id=current_run.id)
                            if target.capability == "browser.screenshot":
                                from agentic_company.live_browser_jobs import observation
                                try:
                                    pending = WorkbenchJobRow(workspace_id=workspace_id, run_id=current_run.id,
                                                              grant_id=grant.id)
                                    read = observation(session, pending, source)
                                    extra["browser_read"] = {"id": read["invocation_id"],
                                                             "observed_at": read["observed_at"]}
                                except HTTPException as error:
                                    if error.status_code != 409:
                                        raise
                                    # Legacy standalone offline rendering remains available.
                            eligible.append({**extra, "id": grant.id, "version": grant.version,
                                             "target": target.model_dump(mode="json"),
                                             "remaining_calls": grant.max_calls - grant.used_calls})
                        except HTTPException as error:
                            if error.detail == "WORKBENCH_RUNNER_OR_IMAGE_UNCONFIGURED":
                                blocked = error.detail
                            continue
                    if eligible:
                        blocked = None
            except HTTPException as error:
                blocked = str(error.detail)
            return {"run_id": run.id, "items": items, "truncated": len(rows) > 10,
                    "eligible_grants": eligible, "blocker": blocked}

    @app.get(job_path)
    def inspect(workspace_id: str, job_id: UUID, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            row, manifest, key, source = _current(session, workspace_id, str(job_id), principal(request))
            return _view(row, manifest, _result(session, row, manifest, key, source))

    @app.get(job_path + "/bundle")
    def bundle(workspace_id: str, job_id: UUID, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Disposition"] = 'attachment; filename="workbench-job.json"'
        with factory() as session:
            row, manifest, key, source = _current(session, workspace_id, str(job_id), principal(request))
            if session.get(WorkbenchJobResultRow, (workspace_id, row.id)):
                raise HTTPException(409, "WORKBENCH_JOB_ALREADY_SETTLED")
            return {"manifest": manifest, "manifest_sha256": row.manifest_sha256, "source_b64": b64(source)}

    @app.post(job_path + "/result")
    def receive(workspace_id: str, job_id: UUID, payload: SignedResult, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, workspace_id, "edit")
            row, manifest, key, source = _current(session, workspace_id, str(job_id), actor, lock=True)
            try:
                raw, artifact = verify_signed_result(payload, manifest, row.manifest_sha256, source, key)
            except (ValueError, TypeError, KeyError, RecursionError, UnicodeError):
                raise HTTPException(422, "WORKBENCH_RECEIPT_INVALID") from None
            prior = _result(session, row, manifest, key, source)
            if prior:
                if prior.receipt_json != raw.decode() or prior.artifact != artifact or prior.signature_b64 != payload.signature_b64:
                    raise HTTPException(409, "WORKBENCH_RESULT_CONFLICT")
                return _view(row, manifest, prior)
            result = WorkbenchJobResultRow(workspace_id=workspace_id, job_id=row.id,
                receipt_json=raw.decode(), receipt_sha256=sha(raw), signature_b64=payload.signature_b64, artifact=artifact)
            session.add(result)
            session.flush()
            return _view(row, manifest, result)

    @app.get(job_path + "/artifact")
    def artifact(workspace_id: str, job_id: UUID, request: Request):
        with factory() as session:
            row, manifest, key, source = _current(session, workspace_id, str(job_id), principal(request))
            result = _result(session, row, manifest, key, source)
            if not result:
                raise HTTPException(404, "Workbench artifact unavailable")
            receipt = json.loads(result.receipt_json)
            if receipt["status"] != "completed":
                raise HTTPException(404, "Workbench artifact unavailable")
            from agentic_company.delivery_exports import MEDIA_TYPES
            media_type = MEDIA_TYPES.get(receipt["capability"], "application/octet-stream")
            return Response(content=result.artifact, media_type=media_type,
                headers={"Content-Disposition": 'attachment; filename="' + receipt["artifact"]["name"] + '"',
                         "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
