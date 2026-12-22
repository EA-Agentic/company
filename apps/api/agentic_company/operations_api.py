"""Workspace-scoped summaries of durable model run state and diagnostics."""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from fastapi import HTTPException, Query, Request, Response
from sqlalchemy import func, select

from agentic_company.db import ModelRunRow, WorkspaceRow
from agentic_company.run_events import ModelRunStateEventRow
from agentic_company.conversations import principal
from agentic_company.retention_policy import MAX_ARCHIVE_ITEMS, retention_preview, review_retention, apply_retention
from agentic_company.workload_quotas import model_quota_summary


class RetentionConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    confirm_action: Literal["archive", "restore"]
    older_than_days: int = Field(strict=True, ge=1, le=3650)
    expected_review_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def register_operations_routes(app, factory):
    @app.get('/api/workspaces/{workspace_id}/operations')
    def operations(workspace_id: str, response: Response):
        now = datetime.now(timezone.utc)
        since = now - timedelta(hours=24)
        with factory() as session:
            if not session.get(WorkspaceRow, workspace_id):
                raise HTTPException(404, 'Workspace not found')
            runs = select(ModelRunRow.state, func.count()).where(
                ModelRunRow.workspace_id == workspace_id).group_by(ModelRunRow.state)
            active = {state: count for state, count in session.execute(runs.where(
                ModelRunRow.state.in_(('queued', 'dispatching', 'unknown'))))}
            recent = {state: count for state, count in session.execute(runs.where(ModelRunRow.created_at >= since))}
            oldest = session.scalar(select(func.min(ModelRunRow.created_at)).where(
                ModelRunRow.workspace_id == workspace_id, ModelRunRow.state == 'queued'))
            if oldest is not None and oldest.tzinfo is None:
                oldest = oldest.replace(tzinfo=timezone.utc)
            event = ModelRunStateEventRow
            count = func.count()
            failures = [{"reason": reason, "count": total} for reason, total in session.execute(
                select(event.reason, count).where(event.workspace_id == workspace_id, event.created_at >= since,
                    event.state.in_(('unknown', 'cancelled')), event.reason.not_in((
                        '', 'RUN_CANCELLED', 'UNKNOWN_RESERVATION_CHARGED_FULL', 'UNKNOWN_RESERVATION_RECONCILED')))
                .group_by(event.reason).order_by(count.desc(), event.reason).limit(20))]
            quota = model_quota_summary(session, workspace_id)
        response.headers['Cache-Control'] = 'no-store'
        return {'observed_at': now, 'active': active, 'recent': recent,
                'oldest_queued_at': oldest, 'failures': failures,
                'native_model_quota': quota}

    @app.get('/api/workspaces/{workspace_id}/operations/retention-preview')
    def preview_retention(workspace_id: str, request: Request, response: Response,
                          older_than_days: int = Query(default=90, ge=1, le=3650),
                          artifact_id: list[UUID] | None = Query(default=None, max_length=MAX_ARCHIVE_ITEMS)):
        actor = principal(request)
        with factory() as session:
            if not session.get(WorkspaceRow, workspace_id):
                raise HTTPException(404, 'Workspace not found')
            response.headers['Cache-Control'] = 'no-store'
            return retention_preview(session, workspace_id, actor, older_than_days, artifact_id or ())

    retention = "/api/workspaces/{workspace_id}/operations/retention/{artifact_id}"

    @app.get(retention)
    def retention_review(workspace_id: str, artifact_id: UUID, request: Request, response: Response,
                         older_than_days: int = Query(default=90, ge=1, le=3650)):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            return review_retention(session, workspace_id, str(artifact_id), principal(request), older_than_days)

    @app.post(retention)
    def retention_confirm(workspace_id: str, artifact_id: UUID, payload: RetentionConfirmation,
                          request: Request, response: Response):
        from agentic_company.config_repository import write_actor
        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            actor = write_actor(session, request, workspace_id, "admin")
            return apply_retention(session, workspace_id, str(artifact_id), actor, payload)
