"""Agentic Company's first real vertical slice: workspaces and blueprints."""

import asyncio
import os
from agentic_company.secrets import database_url as resolve_database_url
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agentic_company.catalog import BLUEPRINTS, BY_ID, Blueprint
from agentic_company.release import API_VERSION
from agentic_company.db import Base, RepositorySourceRow, RepositoryCheckoutRow, GitWorktreeRow, WorkspaceRow, make_session_factory
from agentic_company import work_discussion_models  # noqa: F401
from agentic_company.repositories import SourceCreate, SourceRead, repo_name
from agentic_company.git_probe import UntrustedRemote, probe_https_remote
from agentic_company.knowledge_import_jobs import register_knowledge_import_routes, run_knowledge_imports
from agentic_company.assistant_repair_automation import run_assistant_repairs
from agentic_company.process_evaluations import register_process_evaluation_routes, run_process_evaluations
from agentic_company.missions_api import register_mission_routes
from agentic_company.mission_delivery import register_delivery_routes
from agentic_company.mission_coordination import register_mission_coordination
from agentic_company.mission_patch_api import register_patch_routes
from agentic_company.qa_routes import register_qa_routes
from agentic_company.mission_tasks import register_task_routes
from agentic_company.task_interactions import register_task_interaction_routes
from agentic_company.task_delivery import register_task_delivery_routes
from agentic_company.task_qa_bridge import register_task_functional_qa_routes
from agentic_company.organization import register_organization_routes
from agentic_company.resource_history import register_resource_history_routes
from agentic_company.config_repository import register_config_repository_routes
from agentic_company.config_changes import register_config_change_routes
from agentic_company.config_releases import register_release_routes
from agentic_company.routines import register_routine_routes
from agentic_company.routine_event_ingress import register_occurrence_routes
from agentic_company.attention_preferences import register_attention_preferences
from agentic_company.tool_grants import register_tool_grant_routes
from agentic_company.run_inspection import register_run_inspection_routes
from agentic_company.work_outputs import register_work_output_routes
from agentic_company.model_unknown_close import register_unknown_close_routes
from agentic_company.workspace_overview import register_workspace_overview_routes
from agentic_company.workspace_assistant import register_workspace_assistant_routes
from agentic_company.assistant_intake import register_assistant_intake_routes
from agentic_company.action_readiness import register_action_readiness_routes
from agentic_company.plan_revision_api import register_plan_revision_routes
from agentic_company.projects import register_project_routes
from agentic_company.project_execution_api import register_project_execution_routes
from agentic_company.conversations import project_conversation_access
from agentic_company.goals import register_goal_routes
from agentic_company.goal_missions import register_goal_mission_routes
from agentic_company.goal_review import register_goal_review_routes
from agentic_company.goal_schedules import register_goal_schedule_routes
from agentic_company.skills_api import register_skill_routes
from agentic_company.oidc import SecuritySettings
from agentic_company.security import Security
from agentic_company.workspace_lifecycle import WorkspaceLifecycleUpdate, update_workspace_lifecycle, workspace_admission
from agentic_company.workspace_ops import (CheckoutCreate, CheckoutRead, WorktreeCreate, WorktreeRead,
                                   require_checkout, require_workspace, create_checkout,
                                   retry_checkout, create_worktree, retry_worktree)


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    blueprint_id: str


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: str
    blueprint_id: str
    created_at: datetime
    version: int
    archived_at: datetime | None


def create_app(database_url: str | None = None, *, security_settings: SecuritySettings | None = None,
               oidc_transport=None) -> FastAPI:
    url = database_url or resolve_database_url("sqlite:///./agentic_company.db")
    security_config = security_settings or SecuritySettings.from_env()
    security_config.validate()
    if security_config.mode == "oidc" and os.getenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "true").strip().lower() != "false":
        raise RuntimeError("OIDC mode requires AGENTIC_COMPANY_DB_BOOTSTRAP=false and explicit migrations")
    engine, factory = make_session_factory(url, expected_role=os.getenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE"))
    security = Security(security_config, factory, transport=oidc_transport)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        bootstrap_schema = os.getenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "true").strip().lower()
        if bootstrap_schema not in {"true", "false"}:
            raise RuntimeError("AGENTIC_COMPANY_DB_BOOTSTRAP must be true or false")
        if bootstrap_schema == "true":
            with engine.begin() as connection:
                if connection.dialect.name == "postgresql":
                    from agentic_company.migration_check import verify_bootstrap_columns

                    verify_bootstrap_columns(connection, Base.metadata)
                Base.metadata.create_all(connection)
                if connection.dialect.name == "postgresql":
                    # Local metadata bootstrap does not run the view migration.
                    from agentic_company.mission_plan_model import plan_model_outcome_projection

                    projection = plan_model_outcome_projection().compile(
                        dialect=connection.dialect, compile_kwargs={"literal_binds": True}
                    )
                    connection.exec_driver_sql(f"CREATE OR REPLACE VIEW mission_plan_model_outcomes AS {projection}")
        from agentic_company.routine_auto_scheduler import scheduler_enabled, run_native_routines
        auto_routines = scheduler_enabled()
        if auto_routines and engine.dialect.name != "postgresql":
            raise RuntimeError("Automatic native routines require PostgreSQL")
        stop_background = asyncio.Event()
        routine_loop = asyncio.create_task(run_native_routines(factory, security, stop_background)) if auto_routines else None
        import_loop = asyncio.create_task(run_knowledge_imports(factory, security_config, stop_background))
        evaluation_loop = asyncio.create_task(run_process_evaluations(factory, security.enabled, stop_background))
        assistant_repair_loop = asyncio.create_task(run_assistant_repairs(factory, security_config, stop_background))
        try:
            yield
        finally:
            stop_background.set()
            try:
                await asyncio.gather(import_loop, evaluation_loop, assistant_repair_loop,
                                     *([routine_loop] if routine_loop else []))
            finally:
                if security.provider:
                    security.provider.http.close()
                engine.dispose()

    app = FastAPI(title="Agentic Company API", version=API_VERSION, lifespan=lifespan,
                  dependencies=[Depends(security.authorize), Depends(project_conversation_access(factory)),
                                Depends(workspace_admission(factory))],
                  docs_url=None if security.enabled else "/docs",
                  redoc_url=None if security.enabled else "/redoc",
                  openapi_url=None if security.enabled else "/openapi.json")
    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError):
        # Never reflect private field values; malformed Unicode must not break error rendering.
        return JSONResponse(status_code=422, content={"detail": "Invalid request data. Check field formats and limits."})

    app.state.security = security
    security.register(app)

    def get_session():
        with factory() as session:
            yield session

    SessionDep = Annotated[Session, Depends(get_session)]

    @app.get("/api/health")
    def health():
        return {"status": "ok", "scope": "api-only"}

    @app.get("/api/blueprints", response_model=list[Blueprint])
    def list_blueprints():
        return list(BLUEPRINTS)

    @app.get("/api/workspaces", response_model=list[WorkspaceRead])
    def list_workspaces(request: Request, session: SessionDep):
        statement = select(WorkspaceRow).order_by(WorkspaceRow.created_at.desc())
        statement = security.visible_workspaces(statement, getattr(request.state, "principal", None))
        return session.scalars(statement).all()

    @app.post("/api/workspaces", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
    def create_workspace(payload: WorkspaceCreate, request: Request, session: SessionDep):
        if payload.blueprint_id not in BY_ID:
            raise HTTPException(status_code=422, detail="Unknown blueprint_id")
        row = WorkspaceRow(
            name=payload.name.strip(),
            description=payload.description.strip(),
            blueprint_id=payload.blueprint_id,
        )
        if len(row.name) < 2:
            raise HTTPException(status_code=422, detail="Workspace name must contain at least 2 characters")
        session.add(row)
        session.commit()
        session.refresh(row)
        request.state.audit_workspace_id = row.id
        return row

    @app.get("/api/workspaces/{workspace_id}", response_model=WorkspaceRead)
    def get_workspace(workspace_id: str, session: SessionDep):
        row = session.get(WorkspaceRow, workspace_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return row

    @app.patch("/api/workspaces/{workspace_id}/lifecycle", response_model=WorkspaceRead)
    def change_workspace(workspace_id: str, payload: WorkspaceLifecycleUpdate, session: SessionDep):
        return update_workspace_lifecycle(session, workspace_id, payload)

    @app.get("/api/workspaces/{workspace_id}/sources", response_model=list[SourceRead])
    def list_sources(workspace_id: str, session: SessionDep):
        if session.get(WorkspaceRow, workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return session.scalars(
            select(RepositorySourceRow)
            .where(RepositorySourceRow.workspace_id == workspace_id)
            .order_by(RepositorySourceRow.created_at.desc())
        ).all()

    @app.post("/api/workspaces/{workspace_id}/sources", response_model=SourceRead, status_code=201)
    def link_source(workspace_id: str, payload: SourceCreate, session: SessionDep):
        if session.get(WorkspaceRow, workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        existing = session.scalar(
            select(RepositorySourceRow.id).where(
                RepositorySourceRow.workspace_id == workspace_id,
                RepositorySourceRow.url == payload.url,
            )
        )
        if existing is not None:
            raise HTTPException(status_code=409, detail="Repository already linked")
        name = payload.name.strip() if payload.name else repo_name(payload.url)
        if not name:
            raise HTTPException(status_code=422, detail="Repository name is required")
        source = RepositorySourceRow(workspace_id=workspace_id, name=name, url=payload.url)
        session.add(source)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            raise HTTPException(status_code=409, detail="Repository already linked") from None
        session.refresh(source)
        return source

    @app.post("/api/workspaces/{workspace_id}/sources/{source_id}/verify", response_model=SourceRead)
    def verify_source(workspace_id: str, source_id: str, session: SessionDep):
        """Read-only remote HEAD check; never clone or retrieve private credentials."""
        source = session.get(RepositorySourceRow, source_id)
        if source is None or source.workspace_id != workspace_id:
            raise HTTPException(status_code=404, detail="Repository source not found")
        try:
            status = probe_https_remote(source.url)
        except UntrustedRemote as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        source.connection_state = status.state
        session.commit()
        session.refresh(source)
        return source

    @app.get("/api/workspaces/{workspace_id}/checkouts", response_model=list[CheckoutRead])
    def list_checkouts(workspace_id: str, session: SessionDep):
        require_workspace(session, workspace_id)
        rows = session.scalars(select(RepositoryCheckoutRow).where(
            RepositoryCheckoutRow.workspace_id == workspace_id).order_by(RepositoryCheckoutRow.created_at)).all()
        return [CheckoutRead.from_row(row) for row in rows]

    @app.post("/api/workspaces/{workspace_id}/sources/{source_id}/checkout", response_model=CheckoutRead, status_code=202)
    def queue_checkout(workspace_id: str, source_id: str, payload: CheckoutCreate, request: Request, session: SessionDep):
        security.authorize_git_profile(request, payload.credential_profile)
        return CheckoutRead.from_row(create_checkout(session, workspace_id, source_id, payload))

    @app.get("/api/workspaces/{workspace_id}/checkouts/{checkout_id}", response_model=CheckoutRead)
    def get_checkout(workspace_id: str, checkout_id: str, session: SessionDep):
        return CheckoutRead.from_row(require_checkout(session, workspace_id, checkout_id))

    @app.post("/api/workspaces/{workspace_id}/checkouts/{checkout_id}/retry", response_model=CheckoutRead, status_code=202)
    def retry_failed_checkout(workspace_id: str, checkout_id: str, payload: CheckoutCreate, request: Request, session: SessionDep):
        security.authorize_git_profile(request, payload.credential_profile)
        checkout = require_checkout(session, workspace_id, checkout_id)
        return CheckoutRead.from_row(retry_checkout(session, checkout, payload))

    @app.get("/api/workspaces/{workspace_id}/checkouts/{checkout_id}/worktrees", response_model=list[WorktreeRead])
    def list_worktrees(workspace_id: str, checkout_id: str, session: SessionDep):
        require_checkout(session, workspace_id, checkout_id)
        return session.scalars(select(GitWorktreeRow).where(
            GitWorktreeRow.checkout_id == checkout_id).order_by(GitWorktreeRow.created_at)).all()

    @app.post("/api/workspaces/{workspace_id}/checkouts/{checkout_id}/worktrees", response_model=WorktreeRead, status_code=202)
    def queue_worktree(workspace_id: str, checkout_id: str, payload: WorktreeCreate, session: SessionDep):
        checkout = require_checkout(session, workspace_id, checkout_id)
        return create_worktree(session, checkout, payload)

    @app.post("/api/workspaces/{workspace_id}/worktrees/{worktree_id}/retry", response_model=WorktreeRead, status_code=202)
    def retry_failed_worktree(workspace_id: str, worktree_id: str, session: SessionDep):
        row = session.get(GitWorktreeRow, worktree_id)
        if row is None or row.workspace_id != workspace_id:
            raise HTTPException(status_code=404, detail="Worktree not found")
        return retry_worktree(session, row)

    register_mission_routes(app, factory, url)
    register_mission_coordination(app, factory)
    register_delivery_routes(app, factory)
    register_patch_routes(app, factory)
    register_qa_routes(app, factory)
    register_task_routes(app, factory)
    from agentic_company.manual_tasks import register_manual_task_routes
    register_manual_task_routes(app, factory)
    from agentic_company.work_discussion import register_work_discussion_routes
    register_work_discussion_routes(app, factory)
    from agentic_company.manual_task_relationships import register_manual_task_relationship_routes
    register_manual_task_relationship_routes(app, factory)
    from agentic_company.manual_task_progress import register_manual_task_progress_routes
    register_manual_task_progress_routes(app, factory)
    from agentic_company.conversations import register_conversation_routes
    register_conversation_routes(app, factory)
    from agentic_company.conversation_turns import register_conversation_turn_routes
    register_conversation_turn_routes(app, factory)
    from agentic_company.conversation_start import register_conversation_start_routes
    register_conversation_start_routes(app, factory)
    from agentic_company.conversation_compaction import register_compaction_routes
    register_compaction_routes(app, factory)
    from agentic_company.conversation_task_origin import register_conversation_task_origin_routes
    register_conversation_task_origin_routes(app, factory)
    from agentic_company.memory_records import register_memory_routes
    register_memory_routes(app, factory)
    from agentic_company.memory_proposals import register_memory_proposal_routes
    from agentic_company.memory_studio import register_memory_studio_routes
    register_memory_proposal_routes(app, factory)
    register_memory_studio_routes(app, factory)
    from agentic_company.managed_artifacts import register_managed_artifact_routes
    register_managed_artifact_routes(app, factory)
    from agentic_company.knowledge_sources import register_knowledge_source_routes
    register_knowledge_source_routes(app, factory)
    register_knowledge_import_routes(app, factory)
    from agentic_company.knowledge_lifecycle import register_knowledge_lifecycle_routes
    register_knowledge_lifecycle_routes(app, factory)
    from agentic_company.knowledge_citations import register_knowledge_citation_routes
    register_knowledge_citation_routes(app, factory)
    from agentic_company.knowledge_improvements import register_knowledge_improvement_routes
    register_knowledge_improvement_routes(app, factory)
    from agentic_company.context_preview import register_context_preview_routes
    register_context_preview_routes(app, factory)
    from agentic_company.agent_knowledge_policy import register_agent_knowledge_policy_routes
    register_agent_knowledge_policy_routes(app, factory)
    from agentic_company.model_connections import register_model_connection_routes
    register_model_connection_routes(app, factory)
    from agentic_company.model_profiles import register_model_profile_routes
    register_model_profile_routes(app, factory)
    from agentic_company.model_discovery import register_model_discovery_routes
    register_model_discovery_routes(app, factory)
    from agentic_company.agent_model_bindings import register_agent_model_binding_routes
    register_agent_model_binding_routes(app, factory)
    from agentic_company.model_budget_policy import register_model_budget_policy_routes
    register_model_budget_policy_routes(app, factory)
    from agentic_company.model_prices import register_model_price_routes
    register_model_price_routes(app, factory)
    from agentic_company.model_capacity import register_model_capacity_routes
    register_model_capacity_routes(app, factory)
    from agentic_company.task_native_admission import register_task_native_routes
    register_task_native_routes(app, factory)
    from agentic_company.task_native_wave import register_native_wave_routes
    register_native_wave_routes(app, factory)
    register_task_interaction_routes(app, factory)
    register_task_delivery_routes(app, factory)
    from agentic_company.m6_acp_api import register_acp_routes
    register_acp_routes(app, factory)
    register_task_functional_qa_routes(app, factory)
    register_organization_routes(app, factory)
    register_resource_history_routes(app, factory)
    register_config_repository_routes(app, factory)
    register_config_change_routes(app, factory)
    from agentic_company.m7_evaluation_pipeline import register_native_evaluation_routes
    register_native_evaluation_routes(app, factory)
    register_release_routes(app, factory)
    from agentic_company.m6_native_registry import register_native_registry_routes
    register_native_registry_routes(app, factory)
    from agentic_company.m6_a2a_client import register_a2a_peer_routes
    register_a2a_peer_routes(app, factory)
    from agentic_company.registry_skill_api import register_registry_skill_routes
    register_registry_skill_routes(app, factory)
    register_routine_routes(app, factory)
    register_occurrence_routes(app, factory)
    from agentic_company.routine_admission import register_routine_admission_routes
    register_routine_admission_routes(app, factory)
    from agentic_company.routine_outputs import register_routine_output_routes
    register_routine_output_routes(app, factory)
    from agentic_company.m6_openapi import register_openapi_routes
    register_openapi_routes(app, factory)
    from agentic_company.interop_provenance import register_interop_provenance_routes
    register_interop_provenance_routes(app, factory)
    register_attention_preferences(app, factory)
    register_tool_grant_routes(app, factory)
    register_run_inspection_routes(app, factory)
    from agentic_company.m6_ag_ui import register_ag_ui_routes
    register_ag_ui_routes(app, factory)
    from agentic_company.workbench_jobs import register_workbench_routes
    register_workbench_routes(app, factory)
    register_work_output_routes(app, factory)
    from agentic_company.mission_documents import register_mission_document_routes
    register_mission_document_routes(app, factory)
    from agentic_company.mission_contracts import register_mission_contract_routes
    register_mission_contract_routes(app, factory)
    register_unknown_close_routes(app, factory)
    from agentic_company.operations_api import register_operations_routes
    register_operations_routes(app, factory)
    from agentic_company.mcp_registry import register_mcp_routes
    register_mcp_routes(app, factory)
    from agentic_company.m6_protocol_studio import register_protocol_studio_routes
    register_protocol_studio_routes(app, factory)
    register_workspace_overview_routes(app, factory)
    register_workspace_assistant_routes(app, factory)
    register_assistant_intake_routes(app, factory)
    register_action_readiness_routes(app, factory)
    from agentic_company.task_inbox import register_task_inbox_routes
    register_task_inbox_routes(app, factory)
    from agentic_company.work_search import register_work_search_routes
    register_work_search_routes(app, factory)
    register_skill_routes(app, factory)
    from agentic_company.skill_improvements import register_skill_improvement_routes
    register_skill_improvement_routes(app, factory)
    from agentic_company.m7_improvement_changes import register_improvement_change_routes
    register_improvement_change_routes(app, factory)
    from agentic_company.process_improvements import register_process_improvement_routes
    register_process_improvement_routes(app, factory)
    register_process_evaluation_routes(app, factory)
    from agentic_company.ux_api import register_ux_routes
    register_ux_routes(app, factory)
    register_plan_revision_routes(app, factory)
    register_project_routes(app, factory)
    register_project_execution_routes(app, factory)
    from agentic_company.sites import register_site_routes
    register_site_routes(app, factory)
    from agentic_company.external_operations import register_external_operation_routes
    register_external_operation_routes(app, factory)
    from agentic_company.m6_staged_mcp import register_staged_mcp_routes
    register_staged_mcp_routes(app, factory)
    from agentic_company.m6_a2ui import register_a2ui_routes
    from agentic_company.m6_review_app import register_review_app_routes
    register_a2ui_routes(app, factory)
    register_review_app_routes(app, factory)
    register_goal_routes(app, factory)
    register_goal_mission_routes(app, factory)
    register_goal_review_routes(app, factory)
    register_goal_schedule_routes(app, factory)
    return app


app = create_app()
