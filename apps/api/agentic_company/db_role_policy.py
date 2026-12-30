"""Fail-closed PostgreSQL privileges for the API and isolated workers.

The migration owner is outside this policy. New tables receive no implicit
worker grants; the API grants are rechecked after every migration.
"""

from collections.abc import Iterable
import os


MODEL_READ = (
    "mcp_servers",
    "projects", "project_executors", "project_checkouts", "project_conversations",
    "project_model_runs", "project_model_budgets",
    "workspaces", "conversations", "conversation_messages", "conversation_turns", "native_decisions",
    "model_runs", "model_run_calls", "model_budgets", "model_budget_reservations",
    "model_price_revisions", "model_capacity_revisions", "model_profiles",
    "model_connections", "agent_model_bindings", "agent_model_presets", "organization_agents",
    "security_workspace_members", "knowledge_sources", "knowledge_revisions",
    "knowledge_chunks", "tool_grants", "tool_invocations",
    "routines", "routine_versions", "routine_events", "routine_occurrences", "routine_run_admissions", "mission_task_native_admissions", "mission_task_native_continuations",
    "memory_records", "memory_revisions", "conversation_compactions", "worker_observations", "advisory_model_handoffs",
    "active_skills", "skill_revisions",
)
MODEL_WRITE = {
    "UPDATE": ("model_budgets",
               "model_budget_reservations", "worker_observations"),
    "INSERT": ("model_run_state_events", "model_run_calls", "native_decisions", "tool_invocations", "worker_observations"),
}
EXECUTOR_READ = (
    "mission_executions", "missions", "mission_approvals", "git_worktrees",
    "repository_checkouts", "mission_patch_drafts", "worker_observations",
    "external_operations", "workspace_sites", "site_environments", "projects",
    "project_site_links", "project_executors", "workspaces",
)
EXECUTOR_WRITE = {
    "UPDATE": ("mission_executions", "missions", "worker_observations"),
    "INSERT": ("worker_observations",),
}
GIT_READ = ("repository_sources", "repository_checkouts", "git_worktrees", "worker_observations")
GIT_WRITE = {
    "UPDATE": ("repository_checkouts", "git_worktrees", "worker_observations"),
    "INSERT": ("worker_observations",),
}
QA_READ = ("workspaces", "missions", "mission_approvals", "mission_executions",
           "mission_patch_drafts", "git_worktrees", "repository_checkouts",
           "qa_static_audits", "worker_observations")
QA_WRITE = {
    "UPDATE": ("qa_static_audits", "worker_observations"),
    "INSERT": ("worker_observations",),
}
SNAPSHOT_READ = ("missions", "mission_approvals", "mission_patch_drafts",
                 "git_worktrees", "repository_checkouts", "worker_observations")
SNAPSHOT_WRITE = {
    "UPDATE": ("worker_observations",),
    "INSERT": ("worker_observations",),
}
TASK_ROLE_POLICIES = {
    "agentic_company_dispatcher": (
        ("workspaces", "missions", "mission_approvals", "mission_tasks",
         "mission_task_dependencies", "mission_task_consultations", "mission_task_dispatches",
         "mission_task_events", "organization_agents", "organization_relations",
         "collaboration_requests", "collaboration_runs", "worker_observations"),
        {"UPDATE": ("mission_task_dispatches", "mission_tasks", "worker_observations"),
         "INSERT": ("collaboration_requests", "collaboration_runs",
                    "mission_task_consultations", "mission_task_events", "worker_observations")},
        {"SELECT": ("model_connections",),
         "UPDATE": ("mission_approvals", "collaboration_requests"),
         "INSERT": ("mission_approvals",)},
    ),
    "agentic_company_task_coordinator": (
        ("workspaces", "missions", "mission_approvals", "mission_tasks",
         "mission_task_consultations", "collaboration_requests", "collaboration_runs", "worker_observations",
         "goal_schedules", "goal_check_ins", "workspace_goals"),
        {"UPDATE": ("mission_tasks", "mission_task_consultations", "worker_observations"),
         "INSERT": ("mission_task_events", "worker_observations", "manual_task_goals")},
        {"SELECT": ("model_connections", "goal_observations", "goal_observation_review_events"),
         "UPDATE": ("mission_approvals", "collaboration_requests", "goal_check_ins", "goal_schedules", "workspace_goals"),
         "INSERT": ("collaboration_requests", "goal_schedules", "goal_check_ins", "mission_tasks")},
    ),
    "agentic_company_task_delivery": (
        ("workspaces", "missions", "mission_approvals", "mission_tasks",
         "organization_agents", "mission_patch_drafts", "mission_executions",
         "qa_static_audits", "git_worktrees", "repository_checkouts",
         "mission_task_deliveries", "worker_observations"),
        {"UPDATE": ("mission_task_deliveries", "worker_observations"),
         "INSERT": ("qa_static_audits", "worker_observations")},
        {"SELECT": ("model_connections",),
         "UPDATE": ("mission_approvals", "qa_static_audits", "mission_executions"),
         "INSERT": ("mission_executions",)},
    ),
    "agentic_company_interactions": (
        ("workspaces", "missions", "mission_approvals", "mission_owners",
         "mission_tasks", "mission_task_interactions", "mission_task_delegation_returns",
         "mission_task_events", "collaboration_requests", "collaboration_runs", "organization_agents",
         "worker_observations"),
        {"UPDATE": ("mission_task_interactions", "mission_tasks", "worker_observations"),
         "INSERT": ("mission_tasks", "mission_task_events",
                    "mission_task_delegation_returns", "worker_observations")},
        {"SELECT": ("model_connections",),
         "UPDATE": ("mission_approvals", "collaboration_requests"),
         "INSERT": ("mission_approvals",)},
    ),
}
MODEL_WORKFLOW_ROLES = {
    "agentic_company_planner_worker": (
        "checkpoint_planner",
        ("workspaces", "missions", "mission_planning_jobs", "mission_plan_revisions", "worker_observations",
         "mission_plan_model_outcomes"),
        {"UPDATE": ("missions", "mission_planning_jobs", "mission_plan_revisions", "worker_observations"),
         "INSERT": ("worker_observations",)}),
    "agentic_company_advisory_worker": (
        "checkpoint_advisory",
        ("collaboration_requests", "collaboration_runs", "organization_agents",
         "active_skills", "skill_revisions", "missions", "workspaces",
         "mission_approvals", "mission_tasks", "mission_task_consultations",
         "mission_task_interactions", "mission_task_delegation_returns", "mission_task_events",
         "worker_observations", "advisory_model_handoffs"),
        {"UPDATE": ("collaboration_requests", "collaboration_runs", "worker_observations"),
         "INSERT": ("worker_observations",)}),
    "agentic_company_patch_model_worker": (
        "checkpoint_patch",
        ("mission_patch_drafts", "missions", "mission_approvals", "worker_observations"),
        {"UPDATE": ("worker_observations",),
         "INSERT": ("worker_observations",)}),
}

QA_API_TABLE_RESTRICTIONS = {
    "SELECT": ("task_qa_recipe_pins",),
    "INSERT": ("alembic_version", "task_qa_recipe_pins", "task_qa_trusted_receipts"),
    "UPDATE": ("parent_document_consultations", "alembic_version", "task_qa_recipe_pins", "task_qa_trusted_receipts", "task_qa_reviews", "task_qa_jobs", "work_discussion_revisions", "identity_policy_revisions", "identity_service_grants", "agent_profile_revisions", "workspace_config_commits", "workspace_config_ref_events", "workspace_config_branches", "workspace_config_changes", "workspace_config_reviews", "routines", "routine_versions", "routine_events", "workspace_config_releases", "workspace_config_channel_events", "workspace_config_comments", "artifact_retention_events", "published_config_contracts", "workspace_config_activations", "native_run_configuration_pins", "routine_occurrences", "routine_run_admissions", "routine_output_candidates", "routine_output_decisions", "mission_task_document_returns", "mission_task_native_admissions", "mission_task_native_continuations", "attention_preference_events", "routine_attention_reads", "workbench_jobs", "workbench_job_results", "registry_skill_packages", "registry_skill_imports", "a2a_observations", "interop_read_operations", "interop_read_grants", "interop_event_outbox", "interop_event_acks", "native_eval_suites", "native_eval_suite_reviews", "native_eval_suite_stops", "native_eval_runs", "native_eval_run_reviews", "memory_proposals", "memory_proposal_decisions", "mcp_review_app_sessions", "conversation_compactions", "skill_improvement_changes"),
    "DELETE": ("parent_document_consultations", "alembic_version", "task_qa_recipe_pins", "task_qa_trusted_receipts", "task_qa_reviews", "task_qa_jobs", "work_discussion_revisions", "identity_policy_revisions", "identity_service_grants", "agent_profile_revisions", "workspace_config_commits", "workspace_config_ref_events", "workspace_config_branches", "workspace_config_changes", "workspace_config_reviews", "routines", "routine_versions", "routine_events", "workspace_config_releases", "workspace_config_channel_events", "workspace_config_comments", "artifact_retention_events", "published_config_contracts", "workspace_config_activations", "native_run_configuration_pins", "routine_occurrences", "routine_run_admissions", "routine_output_candidates", "routine_output_decisions", "mission_task_document_returns", "mission_task_native_admissions", "mission_task_native_continuations", "attention_preference_events", "routine_attention_reads", "workbench_jobs", "workbench_job_results", "registry_skill_packages", "registry_skill_imports", "a2a_observations", "interop_read_operations", "interop_read_grants", "interop_event_outbox", "interop_event_acks", "native_eval_suites", "native_eval_suite_reviews", "native_eval_suite_stops", "native_eval_runs", "native_eval_run_reviews", "memory_proposals", "memory_proposal_decisions", "conversation_compactions", "skill_improvement_changes"),
}


def _table_privileges(cursor, tables: Iterable[str], permission: str, *, allowed: bool) -> None:
    for table in tables:
        cursor.execute("SELECT has_table_privilege(current_user, %s, %s)", (table, permission))
        if cursor.fetchone()[0] is not allowed:
            raise RuntimeError("Database role privileges do not match process policy")


def _column_privileges(cursor, table: str, permission: str, columns: dict[str, bool]) -> None:
    for column, allowed in columns.items():
        cursor.execute("SELECT has_column_privilege(current_user, %s, %s, %s)", (table, column, permission))
        if cursor.fetchone()[0] is not allowed:
            raise RuntimeError("Database role privileges do not match process policy")


def _check_patch_worker(cursor, writable_columns: tuple[str, ...]) -> None:
    _table_privileges(cursor, ("mission_patch_drafts",), "UPDATE", allowed=False)
    _column_privileges(cursor, "mission_patch_drafts", "UPDATE", {
        "requested_by_principal_id": False, "accepted_by_principal_id": False,
        **dict.fromkeys(writable_columns, True),
    })


def _check_advisory_bridge(cursor, *, model_worker: bool) -> None:
    cursor.execute("SELECT has_function_privilege(current_user, "
                   "'public.agentic_company_claim_advisory_model(text,text,text,text,text,integer,integer)', 'EXECUTE')")
    if cursor.fetchone()[0] is not model_worker:
        raise RuntimeError("Database role privileges do not match process policy")
    for column, permission, expected in (("state", "UPDATE", model_worker),
            ("model_run_id", "UPDATE", False), ("answer_json", "INSERT", False),
            ("messages_json", "INSERT", not model_worker), ("payload_sha256", "UPDATE", False),
            ("task_context_json", "INSERT", not model_worker), ("task_context_sha256", "INSERT", not model_worker),
            ("task_context_json", "UPDATE", False), ("task_context_sha256", "UPDATE", False)):
        cursor.execute("SELECT has_column_privilege(current_user, 'advisory_model_handoffs', %s, %s)",
                       (column, permission))
        if cursor.fetchone()[0] is not expected:
            raise RuntimeError("Database role privileges do not match process policy")


def _check_delegation_project_metadata(cursor):
    for table, identifier in (("project_mission_links", "mission_id"), ("project_task_links", "task_id")):
        _table_privileges(cursor, (table,), "SELECT", allowed=False)
        _column_privileges(cursor, table, "SELECT", {
            "workspace_id": True, identifier: True, "project_id": True, "created_at": False,
        })
        for permission in ("INSERT", "UPDATE", "DELETE"):
            _table_privileges(cursor, (table,), permission, allowed=False)


def check_process_role_privileges(cursor, role: str) -> None:
    """Call after current_user matches role; never print credentials or table data."""
    if role not in {"agentic_company_api", "agentic_company_model_worker", "agentic_company_executor", "agentic_company_git_worker", "agentic_company_qa_worker", "agentic_company_snapshot_worker", *TASK_ROLE_POLICIES, *MODEL_WORKFLOW_ROLES}:
        return
    cursor.execute("SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
                   "FROM pg_roles WHERE rolname = current_user")
    flags = cursor.fetchone()
    cursor.execute("SELECT COUNT(*) FROM pg_auth_members WHERE member = "
                   "(SELECT oid FROM pg_roles WHERE rolname = current_user)")
    memberships = cursor.fetchone()[0]
    cursor.execute("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
    if flags is None or any(flags) or memberships or cursor.fetchone()[0]:
        raise RuntimeError("Database role privileges do not match process policy")
    for signature, allowed in (
        ("public.agentic_company_synthesis_inputs(text,text,boolean)", False),
        ("public.agentic_company_synthesis_material(text,text)", role in {"agentic_company_api", "agentic_company_model_worker"}),
    ):
        cursor.execute("SELECT has_function_privilege(current_user, %s, 'EXECUTE')", (signature,))
        if cursor.fetchone()[0] is not allowed:
            raise RuntimeError("Database role privileges do not match native synthesis policy")
    for function, expected in (("agentic_company_native_direct_sources", False),
                               ("agentic_company_native_origin_pin", role == "agentic_company_api")):
        signature = f"public.{function}(text,text)"
        cursor.execute("SELECT has_function_privilege(current_user, %s, 'EXECUTE')", (signature,))
        if cursor.fetchone()[0] is not expected:
            raise RuntimeError("Database role privileges do not match document input policy")
    for signature, allowed_roles in (
        ('claim_advisory_without_document(text,text,text,text,text,integer,integer)', set()),
        ('parent_doc_proof(text,text,text,text)', {'agentic_company_api'}),
        ('parent_doc_context(text,text)', {'agentic_company_api','agentic_company_advisory_worker'}),
        ('parent_doc_current(text,text)', {'agentic_company_model_worker'}),
    ):
        cursor.execute("SELECT has_function_privilege(current_user, %s, 'EXECUTE')", ('public.agentic_company_'+signature,))
        if cursor.fetchone()[0] != (role in allowed_roles):
            raise RuntimeError("Database role privileges do not match document consultation policy")
    if role != 'agentic_company_api':
        for permission in ('SELECT','INSERT','UPDATE','DELETE'):
            _table_privileges(cursor, ('parent_document_consultations',), permission, allowed=False)
    if role == "agentic_company_api":
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        tables = [row[0] for row in cursor.fetchall()]
        if not tables:
            raise RuntimeError("Database role privileges do not match process policy")
        for permission, restricted in QA_API_TABLE_RESTRICTIONS.items():
            _table_privileges(cursor, (table for table in tables if table not in restricted), permission, allowed=True)
            _table_privileges(cursor, restricted, permission, allowed=False)
        _column_privileges(cursor, "mcp_review_app_sessions", "UPDATE", {
            "initialized": True, "token_sha256": False, "workspace_id": False,
            "actor": False, "scope_sha256": False, "expires_at": False,
        })
        _column_privileges(cursor, "routines", "UPDATE", {
            "generation": True, "latest_version": True, "state": True,
            "id": False, "workspace_id": False, "owner": False, "created_at": False,
        })
        _column_privileges(cursor, "workspace_config_changes", "UPDATE", {
            "state": True, "version": True, "merge_commit_id": True,
            **dict.fromkeys(("id", "workspace_id", "source_name", "target_name", "source_generation",
                             "target_generation", "source_head", "target_head", "base_commit_id",
                             "preview_sha256", "candidate_tree_json", "candidate_tree_sha256",
                             "reason", "created_by", "request_id", "request_sha256", "created_at"), False),
        })
        _column_privileges(cursor, "workspace_config_branches", "UPDATE", {
            "head_commit_id": True, "generation": True, "protected": False,
            "workspace_id": False, "name": False, "created_by": False, "created_at": False,
        })
        _column_privileges(cursor, "task_qa_recipe_pins", "SELECT", {
            "task_id": True, "execution_id": True, "test_revision_sha256": True, "recipe_sha256": True,
            "snapshot_sha256": True, "sandbox_image_id": True, "manifest_json": True,
            "artifact_size_bytes": True, "created_at": True, "artifact_archive": False,
        })
        _column_privileges(cursor, "task_qa_jobs", "UPDATE", {"state": True, "version": True, "receipt_run_id": False})
        _column_privileges(cursor, "identity_service_grants", "UPDATE", {"enabled": True, "version": True,
            "issuer": False, "client_id": False, "subject": False, "operation": False, "audience": False,
            "expires_at": False, "project_id": False, "task_id": False,
            "request_id": False, "request_sha256": False})
        cursor.execute("SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'")
        for (sequence,) in cursor.fetchall():
            cursor.execute("SELECT has_sequence_privilege(current_user, %s, 'USAGE')", (sequence,))
            if not cursor.fetchone()[0]:
                raise RuntimeError("Database role privileges do not match process policy")
        return
    # Invitation tokens and identity transitions are API-only data.
    for permission in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        _table_privileges(cursor, ("security_workspace_invitations", "work_discussion_revisions",
            "identity_policy_revisions", "identity_observations", "identity_managed_memberships",
            "identity_managed_blocks", "identity_service_grants", "identity_provider_logout_fences",
            "registry_skill_packages", "registry_skill_imports", "a2a_observations", "interop_read_operations", "interop_read_grants", "interop_event_outbox", "interop_event_acks", "native_eval_suites", "native_eval_suite_reviews", "native_eval_suite_stops", "native_eval_runs", "native_eval_run_reviews", "memory_proposals", "memory_proposal_decisions", "mcp_review_app_sessions", "skill_improvement_changes"), permission, allowed=False)
    for permission in ("INSERT", "UPDATE", "DELETE"):
        _table_privileges(cursor, ("conversation_compactions",), permission, allowed=False)
    if role != "agentic_company_model_worker":
        _table_privileges(cursor, ("conversation_compactions",), "SELECT", allowed=False)
    for permission in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        _table_privileges(cursor, ("routine_output_candidates", "routine_output_decisions", "mission_task_document_returns"), permission, allowed=False)
    for permission in ("INSERT", "UPDATE", "DELETE"):
        _table_privileges(cursor, ("routine_run_admissions", "mission_task_native_admissions", "mission_task_native_continuations"), permission, allowed=False)
    if role != "agentic_company_model_worker":
        _table_privileges(cursor, ("routine_run_admissions", "mission_task_native_admissions", "mission_task_native_continuations"), "SELECT", allowed=False)
    cursor.execute("SELECT has_function_privilege(current_user, "
                   "'public.agentic_company_task_native_current(text,text)', 'EXECUTE')")
    if cursor.fetchone()[0] is not (role == "agentic_company_model_worker"):
        raise RuntimeError("Database role privileges do not match process policy")
    cursor.execute("SELECT has_function_privilege(current_user, "
                   "'public.agentic_company_native_sources_current(text,text)', 'EXECUTE')")
    if cursor.fetchone()[0] is not (role == "agentic_company_model_worker"):
        raise RuntimeError("Database role privileges do not match process policy")
    if role == "agentic_company_model_worker":
        _check_advisory_bridge(cursor, model_worker=True)
        _table_privileges(cursor, MODEL_READ, "SELECT", allowed=True)
        for permission, tables in MODEL_WRITE.items():
            _table_privileges(cursor, tables, permission, allowed=True)
        for permission in ("INSERT", "UPDATE", "DELETE"):
            _table_privileges(cursor, ("agent_model_presets",), permission, allowed=False)
        _table_privileges(cursor, ("native_decisions",), "UPDATE", allowed=False)
        _table_privileges(cursor, ("native_decisions",), "DELETE", allowed=False)
        _table_privileges(cursor, ("model_runs",), "INSERT", allowed=False)
        _table_privileges(cursor, ("model_runs", "conversation_turns"), "UPDATE", allowed=False)
        _table_privileges(cursor, ("managed_artifacts",), "SELECT", allowed=False)
        _table_privileges(cursor, ("model_connections",), "UPDATE", allowed=False)
        _table_privileges(cursor, ("mission_approvals",), "SELECT", allowed=False)
        _table_privileges(cursor, ("external_operations",), "SELECT", allowed=False)
        _table_privileges(cursor, ("tool_invocations",), "UPDATE", allowed=False)
        _table_privileges(cursor, ("model_run_calls",), "UPDATE", allowed=False)
        _table_privileges(cursor, ("model_run_calls",), "DELETE", allowed=False)
        _table_privileges(cursor, ("knowledge_sources",), "UPDATE", allowed=False)
        protected_projects = ("projects", "project_executors", "project_checkouts",
                              "project_conversations", "project_model_runs", "project_model_budgets",
                              "workspace_sites", "site_environments", "project_site_links")
        for permission in ("INSERT", "UPDATE", "DELETE"):
            _table_privileges(cursor, protected_projects, permission, allowed=False)
        for table, permission, columns in (
            ("managed_artifacts", "SELECT", {"content": False}),
            ("model_runs", "UPDATE", {"state": True, "version": True, "dispatch_protocol": True,
                "input_tokens_used": True, "output_tokens_used": True, "usage_steps_json": True,
                "attachment_manifest_sha256": False, "context_sha256": False, "agent_id": False,
                "workspace_id": False, "config_snapshot_json": False,
                "input_token_bound": False, "output_token_bound": False,
                "native_policy_json": False, "native_policy_sha256": False,
                "stop_requested": True, "stop_reason": True,
                "resume_from_run_id": False, "resume_checkpoint_sha256": False}),
            ("conversation_turns", "UPDATE", {"state": True, "blocked_reason": True, "response_text": True,
                "grounding_state": True, "response_evidence_json": True, "run_id": False,
                "message_id": False, "conversation_id": False}),
            ("project_model_budgets", "UPDATE", {"workspace_id": False, "project_id": False,
                "limit_microusd": False, "reserved_microusd": True, "spent_microusd": True,
                "limit_microcredits": False, "reserved_microcredits": True, "spent_microcredits": True,
                "version": True}),
            ("repository_checkouts", "SELECT", {"id": True, "workspace_id": True, "state": True,
                "revision_sha": True, "credential_profile": False, "stack_json": False}),
            ("workspace_sites", "SELECT", {"name": False}),
            ("site_environments", "SELECT", {"platform_version": False}),
            ("security_workspace_members", "UPDATE", {"workspace_id": False, "principal_id": False,
                "subject": False, "role": False, "worker_lock": True}),
            ("model_run_calls", "UPDATE", {"run_id": False, "workspace_id": False, "sequence": False,
                "started_at": False, "context_manifest_json": False, "context_manifest_sha256": False,
                "state": True, "input_tokens": True, "output_tokens": True, "finished_at": True,
                "tool_call_id": True, "tool_key": True, "tool_proposal_sha256": True,
                "tool_invocation_id": True}),
        ):
            for column, expected in columns.items():
                cursor.execute("SELECT has_column_privilege(current_user, %s, %s, %s)",
                               (table, column, permission))
                if cursor.fetchone()[0] is not expected:
                    raise RuntimeError("Database role privileges do not match process policy")
        if os.getenv("AGENTIC_COMPANY_WOO_AGENT_SECRETS_DIR"):
            _column_privileges(cursor, "workspace_sites", "SELECT", dict.fromkeys(
                ("id", "workspace_id", "status", "version"), True))
            _column_privileges(cursor, "site_environments", "SELECT", dict.fromkeys(
                ("id", "workspace_id", "site_id", "kind", "status", "version", "origin"), True))
            _column_privileges(cursor, "project_site_links", "SELECT", dict.fromkeys(
                ("workspace_id", "project_id", "site_id"), True))
        for table in ("organization_agents", "model_connections", "model_profiles", "agent_model_bindings"):
            cursor.execute("SELECT has_column_privilege(current_user, %s, 'worker_lock', 'UPDATE')", (table,))
            if not cursor.fetchone()[0]:
                raise RuntimeError("Database role privileges do not match process policy")
        cursor.execute("SELECT has_column_privilege(current_user, 'model_connections', "
                       "'credential_envelope', 'UPDATE')")
        if cursor.fetchone()[0]:
            raise RuntimeError("Database role privileges do not match process policy")
        for column, allowed in (("used_calls", True), ("max_calls", False),
                                ("state", False), ("scope_json", False)):
            cursor.execute("SELECT has_column_privilege(current_user, 'tool_grants', %s, 'UPDATE')", (column,))
            if cursor.fetchone()[0] is not allowed:
                raise RuntimeError("Database role privileges do not match process policy")
        cursor.execute("SELECT has_sequence_privilege(current_user, "
                       "'model_run_state_events_id_seq', 'USAGE')")
        if not cursor.fetchone()[0]:
            raise RuntimeError("Database role privileges do not match process policy")
        cursor.execute("SELECT has_column_privilege(current_user, "
                       "'model_run_state_events', 'id', 'SELECT')")
        if not cursor.fetchone()[0]:
            raise RuntimeError("Database role privileges do not match process policy")
        return
    if role == "agentic_company_git_worker":
        _table_privileges(cursor, GIT_READ, "SELECT", allowed=True)
        for permission, tables in GIT_WRITE.items():
            _table_privileges(cursor, tables, permission, allowed=True)
        _table_privileges(cursor, ("model_connections", "mission_approvals", "conversations"), "SELECT", allowed=False)
        _table_privileges(cursor, ("repository_sources",), "UPDATE", allowed=False)
        _table_privileges(cursor, ("git_worktrees", "repository_checkouts"), "INSERT", allowed=False)
        return
    if role == "agentic_company_qa_worker":
        _table_privileges(cursor, QA_READ, "SELECT", allowed=True)
        for permission, tables in QA_WRITE.items():
            _table_privileges(cursor, tables, permission, allowed=True)
        _table_privileges(cursor, ("model_connections", "conversations"), "SELECT", allowed=False)
        _table_privileges(cursor, ("missions", "mission_executions", "mission_approvals"), "UPDATE", allowed=False)
        _table_privileges(cursor, ("qa_static_audits",), "INSERT", allowed=False)
        return
    if role == "agentic_company_snapshot_worker":
        _table_privileges(cursor, SNAPSHOT_READ, "SELECT", allowed=True)
        for permission, tables in SNAPSHOT_WRITE.items():
            _table_privileges(cursor, tables, permission, allowed=True)
        _table_privileges(cursor, ("model_connections", "conversations", "mission_executions"), "SELECT", allowed=False)
        _table_privileges(cursor, ("missions", "mission_approvals"), "UPDATE", allowed=False)
        _table_privileges(cursor, ("mission_patch_drafts",), "INSERT", allowed=False)
        _check_patch_worker(cursor, ("state", "phase", "snapshot_attempts", "snapshot_text", "snapshot_sha256",
                                     "claim_token", "lease_until", "error_code"))
        return
    if role in TASK_ROLE_POLICIES:
        readable, writable, forbidden = TASK_ROLE_POLICIES[role]
        _table_privileges(cursor, readable, "SELECT", allowed=True)
        for permission, tables in writable.items():
            _table_privileges(cursor, tables, permission, allowed=True)
        for permission, tables in forbidden.items():
            _table_privileges(cursor, tables, permission, allowed=False)
        if role in {"agentic_company_dispatcher", "agentic_company_interactions"}:
            _table_privileges(cursor, ("mission_contract_revisions",), "SELECT", allowed=False)
            _column_privileges(cursor, "mission_contract_revisions", "SELECT", {
                **dict.fromkeys(("workspace_id", "mission_id", "revision", "state",
                                "source_plan_sha256", "contract_sha256"), True),
                **dict.fromkeys(("original_request", "contract_json", "coverage_json"), False),
            })
            for permission in ("INSERT", "UPDATE", "DELETE"):
                _table_privileges(cursor, ("mission_contract_revisions",), permission, allowed=False)
        if role in {"agentic_company_dispatcher", "agentic_company_interactions"}:
            _check_delegation_project_metadata(cursor)
        if role == "agentic_company_interactions":
            _table_privileges(cursor, ("mission_task_consultations",), "SELECT", allowed=False)
            _column_privileges(cursor, "mission_task_consultations", "SELECT", {
                **dict.fromkeys(("id", "workspace_id", "mission_id", "task_id",
                                 "collaboration_id", "state"), True),
                **dict.fromkeys(("delegation_return_id", "error_code", "review_version",
                                 "context_packet_version", "created_at"), False),
            })
            for permission in ("INSERT", "UPDATE", "DELETE"):
                _table_privileges(cursor, ("mission_task_consultations",), permission, allowed=False)
        if role == "agentic_company_task_coordinator":
            for table, column, permission, allowed in (
                ("goal_schedules", "next_due_at", "UPDATE", True),
                ("goal_schedules", "version", "UPDATE", False),
                ("goal_schedules", "enabled", "UPDATE", False),
                ("goal_check_ins", "task_id", "INSERT", True),
                ("goal_check_ins", "observation_id", "INSERT", False),
                ("goal_check_ins", "observation_id", "UPDATE", False),
                ("mission_tasks", "title", "INSERT", True),
                ("mission_tasks", "mission_id", "INSERT", False),
                ("security_workspace_members", "role", "SELECT", True),
                ("security_workspace_members", "subject", "SELECT", False),
            ):
                cursor.execute("SELECT has_column_privilege(current_user, %s, %s, %s)", (table, column, permission))
                if cursor.fetchone()[0] is not allowed:
                    raise RuntimeError("Database role privileges do not match process policy")
        return
    if role in MODEL_WORKFLOW_ROLES:
        schema, readable, writable = MODEL_WORKFLOW_ROLES[role]
        cursor.execute("SELECT current_schema()")
        if cursor.fetchone()[0] != schema:
            raise RuntimeError("Database role privileges do not match process policy")
        for permission, allowed in (("USAGE", True), ("CREATE", False)):
            cursor.execute("SELECT has_schema_privilege(current_user, %s, %s)", (schema, permission))
            if cursor.fetchone()[0] is not allowed:
                raise RuntimeError("Database role privileges do not match process policy")
        for other_schema in {item[0] for item in MODEL_WORKFLOW_ROLES.values()} - {schema}:
            cursor.execute("SELECT has_schema_privilege(current_user, %s, 'USAGE')", (other_schema,))
            if cursor.fetchone()[0]:
                raise RuntimeError("Database role privileges do not match process policy")
        _table_privileges(cursor, readable, "SELECT", allowed=True)
        for permission, tables in writable.items():
            _table_privileges(cursor, tables, permission, allowed=True)
        _table_privileges(cursor, (schema + ".checkpoint_migrations",), "SELECT", allowed=True)
        _table_privileges(cursor, (schema + ".checkpoint_migrations",), "INSERT", allowed=False)
        checkpoint_tables = tuple(schema + "." + table for table in
                                  ("checkpoints", "checkpoint_blobs", "checkpoint_writes"))
        for permission in ("SELECT", "INSERT", "UPDATE"):
            _table_privileges(cursor, checkpoint_tables, permission, allowed=True)
        _table_privileges(cursor, checkpoint_tables, "DELETE", allowed=False)
        _table_privileges(cursor, ("model_connections",), "SELECT", allowed=False)
        _table_privileges(cursor, ("mission_approvals",), "UPDATE", allowed=False)
        if role == "agentic_company_planner_worker":
            _table_privileges(cursor, ("conversations", "conversation_messages", "conversation_turns",
                                       "model_runs", "model_budget_reservations"), "SELECT", allowed=False)
            _table_privileges(cursor, ("mission_plan_model_outcomes",), "UPDATE", allowed=False)
        if role == "agentic_company_advisory_worker":
            _check_delegation_project_metadata(cursor)
            _table_privileges(cursor, ("mission_task_dependencies",), "SELECT", allowed=False)
            _column_privileges(cursor, "mission_task_dependencies", "SELECT", {
                "workspace_id": True, "mission_id": True, "task_id": True, "prerequisite_id": True, "id": False,
            })
            for permission in ("INSERT", "UPDATE", "DELETE"):
                _table_privileges(cursor, ("mission_task_dependencies",), permission, allowed=False)
            _table_privileges(cursor, ("mission_contract_revisions",), "SELECT", allowed=False)
            _column_privileges(cursor, "mission_contract_revisions", "SELECT", {
                **dict.fromkeys(("workspace_id", "mission_id", "revision", "state",
                                "source_plan_sha256", "contract_sha256"), True),
                **dict.fromkeys(("original_request", "contract_json", "coverage_json"), False),
            })
            for permission in ("INSERT", "UPDATE", "DELETE"):
                _table_privileges(cursor, ("mission_contract_revisions",), permission, allowed=False)
            _check_advisory_bridge(cursor, model_worker=False)
            _table_privileges(cursor, ("model_runs", "model_budgets", "model_budget_reservations"), "SELECT", allowed=False)
        if role == "agentic_company_patch_model_worker":
            _check_patch_worker(cursor, ("state", "phase", "model_attempts", "replacement", "replacement_sha256",
                                         "rationale", "suggested_tests_json", "claim_token", "lease_until", "error_code"))
        return
    _table_privileges(cursor, EXECUTOR_READ, "SELECT", allowed=True)
    for permission, tables in EXECUTOR_WRITE.items():
        _table_privileges(cursor, tables, permission, allowed=True)
    _table_privileges(cursor, ("model_connections",), "SELECT", allowed=False)
    _table_privileges(cursor, ("mission_approvals",), "UPDATE", allowed=False)
    _table_privileges(cursor, ("mission_executions",), "INSERT", allowed=False)
    for permission in ("INSERT", "UPDATE", "DELETE"):
        _table_privileges(cursor, ("external_operations", "workspace_sites", "site_environments",
                                   "projects", "project_site_links", "project_executors"), permission, allowed=False)
    for column, allowed in (("state", True), ("version", True), ("next_check_at", True),
                            ("receipt_sha256", True), ("label", False), ("reviewer", False),
                            ("proposal_sha256", False), ("environment_id", False)):
        cursor.execute("SELECT has_column_privilege(current_user, 'external_operations', %s, 'UPDATE')", (column,))
        if cursor.fetchone()[0] is not allowed:
            raise RuntimeError("Database role privileges do not match process policy")
    cursor.execute("SELECT has_column_privilege(current_user, 'security_workspace_members', 'role', 'SELECT')")
    if not cursor.fetchone()[0]:
        raise RuntimeError("Database role privileges do not match process policy")
