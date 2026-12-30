-- Run as the schema owner after Alembic and checkpoint provisioning, only
-- after the thirteen LOGIN roles and private credentials exist. No passwords here.
-- Rerun after every migration; new tables receive no implicit worker grant.
BEGIN;

GRANT CONNECT ON DATABASE agentic_company TO agentic_company_api, agentic_company_model_worker, agentic_company_executor, agentic_company_git_worker, agentic_company_qa_worker, agentic_company_snapshot_worker, agentic_company_dispatcher, agentic_company_task_coordinator, agentic_company_task_delivery, agentic_company_interactions, agentic_company_planner_worker, agentic_company_advisory_worker, agentic_company_patch_model_worker;
GRANT USAGE ON SCHEMA public TO agentic_company_api, agentic_company_model_worker, agentic_company_executor, agentic_company_git_worker, agentic_company_qa_worker, agentic_company_snapshot_worker, agentic_company_dispatcher, agentic_company_task_coordinator, agentic_company_task_delivery, agentic_company_interactions, agentic_company_planner_worker, agentic_company_advisory_worker, agentic_company_patch_model_worker;

-- The HTTP API is still the policy enforcement point for human/workspace access.
-- Its DB role can mutate business tables but cannot own or migrate the schema.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO agentic_company_api;
REVOKE INSERT, UPDATE, DELETE ON TABLE alembic_version FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE workspace_config_comments, artifact_retention_events, published_config_contracts FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE work_discussion_revisions, identity_policy_revisions, agent_profile_revisions, workspace_config_commits, workspace_config_ref_events, workspace_config_branches, workspace_config_changes, workspace_config_reviews FROM agentic_company_api;
GRANT UPDATE (head_commit_id, generation) ON TABLE workspace_config_branches TO agentic_company_api;
GRANT UPDATE (state, version, merge_commit_id) ON TABLE workspace_config_changes TO agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE routines, routine_versions, routine_events FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE workspace_config_releases, workspace_config_channel_events, workspace_config_activations, native_run_configuration_pins FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE routine_occurrences, attention_preference_events, routine_attention_reads FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE workbench_jobs, workbench_job_results FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE registry_skill_packages, registry_skill_imports FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE a2a_observations FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE interop_read_operations, interop_read_grants, interop_event_outbox, interop_event_acks FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE native_eval_suites, native_eval_suite_reviews, native_eval_suite_stops, native_eval_runs, native_eval_run_reviews FROM agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE memory_proposals, memory_proposal_decisions FROM agentic_company_api;
REVOKE UPDATE ON TABLE mcp_review_app_sessions FROM agentic_company_api;
GRANT UPDATE (initialized) ON TABLE mcp_review_app_sessions TO agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE conversation_compactions, skill_improvement_changes FROM agentic_company_api;
GRANT SELECT ON TABLE conversation_compactions TO agentic_company_model_worker;
REVOKE UPDATE, DELETE ON TABLE routine_run_admissions, routine_output_candidates, routine_output_decisions, mission_task_document_returns, mission_task_native_admissions, mission_task_native_continuations FROM agentic_company_api;
GRANT SELECT ON TABLE mission_task_native_admissions, mission_task_native_continuations TO agentic_company_model_worker;
REVOKE ALL ON FUNCTION public.agentic_company_task_native_current(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.agentic_company_task_native_current(text,text) TO agentic_company_model_worker;
REVOKE UPDATE, DELETE ON TABLE parent_document_consultations FROM agentic_company_api;
GRANT SELECT, INSERT ON TABLE parent_document_consultations TO agentic_company_api;
-- Protected functions regain default PUBLIC EXECUTE after a no-ACL restore.
REVOKE ALL ON FUNCTION public.agentic_company_parent_doc_proof(text,text,text,text),
  public.agentic_company_parent_doc_context(text,text),
  public.agentic_company_parent_doc_current(text,text),
  public.agentic_company_claim_advisory_without_document(text,text,text,text,text,integer,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.agentic_company_parent_doc_proof(text,text,text,text), public.agentic_company_parent_doc_context(text,text) TO agentic_company_api;
GRANT EXECUTE ON FUNCTION public.agentic_company_parent_doc_context(text,text) TO agentic_company_advisory_worker;
GRANT EXECUTE ON FUNCTION public.agentic_company_parent_doc_current(text,text) TO agentic_company_model_worker;
REVOKE ALL ON FUNCTION public.agentic_company_native_sources_current(text,text) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.agentic_company_synthesis_inputs(text,text,boolean),
  public.agentic_company_synthesis_material(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.agentic_company_synthesis_material(text,text) TO agentic_company_api, agentic_company_model_worker;
REVOKE ALL ON FUNCTION public.agentic_company_native_direct_sources(text,text) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.agentic_company_native_origin_pin(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.agentic_company_native_origin_pin(text,text) TO agentic_company_api;
GRANT EXECUTE ON FUNCTION public.agentic_company_native_sources_current(text,text) TO agentic_company_model_worker;
GRANT SELECT ON TABLE routines, routine_versions, routine_events, routine_occurrences, routine_run_admissions TO agentic_company_model_worker;
GRANT UPDATE (generation, latest_version, state) ON TABLE routines TO agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE identity_service_grants FROM agentic_company_api;
GRANT UPDATE (enabled, version) ON TABLE identity_service_grants TO agentic_company_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO agentic_company_api;
-- Only the operator may pin private archives or write signed receipts.
REVOKE ALL ON TABLE task_qa_recipe_pins FROM agentic_company_api;
GRANT SELECT (task_id, execution_id, test_revision_sha256, recipe_sha256,
  snapshot_sha256, sandbox_image_id, manifest_json, artifact_size_bytes, created_at)
  ON TABLE task_qa_recipe_pins TO agentic_company_api;
REVOKE INSERT, UPDATE, DELETE ON TABLE task_qa_trusted_receipts, task_qa_reviews FROM agentic_company_api;
GRANT INSERT ON TABLE task_qa_reviews TO agentic_company_api;
REVOKE UPDATE, DELETE ON TABLE task_qa_jobs FROM agentic_company_api;
GRANT UPDATE (state, version) ON TABLE task_qa_jobs TO agentic_company_api;

-- Knowledge origins expose revision membership only, never document bytes.
GRANT SELECT ON knowledge_document_origins TO agentic_company_api, agentic_company_model_worker;

-- The model worker reads only the context, authority, binding and budget data
-- needed to revalidate a previously admitted private chat Run.
GRANT SELECT ON TABLE
  workspaces, conversations, conversation_messages, conversation_turns,
  model_runs, model_budgets, model_budget_reservations,
  model_price_revisions, model_capacity_revisions, model_profiles,
  model_connections, agent_model_bindings, agent_model_presets, organization_agents,
  security_workspace_members, knowledge_sources, knowledge_revisions,
  knowledge_chunks, tool_grants, tool_invocations,
  memory_records, memory_revisions, worker_observations, active_skills, skill_revisions
  TO agentic_company_model_worker;
GRANT UPDATE ON TABLE
  model_budgets, model_budget_reservations,
  worker_observations TO agentic_company_model_worker;
REVOKE UPDATE ON TABLE conversation_turns, model_runs FROM agentic_company_model_worker;
GRANT UPDATE (state, blocked_reason, response_text, grounding_state, response_evidence_json)
  ON TABLE conversation_turns TO agentic_company_model_worker;
GRANT UPDATE (state, version, dispatch_protocol, input_tokens_used, output_tokens_used, usage_steps_json, stop_requested, stop_reason)
  ON TABLE model_runs TO agentic_company_model_worker;
-- PostgreSQL SELECT ... FOR UPDATE needs UPDATE on at least one column. The
-- dedicated inert column preserves row-lock conflict without config writes.
GRANT UPDATE (worker_lock) ON TABLE organization_agents TO agentic_company_model_worker;
GRANT UPDATE (worker_lock) ON TABLE model_connections TO agentic_company_model_worker;
GRANT UPDATE (worker_lock) ON TABLE model_profiles TO agentic_company_model_worker;
GRANT UPDATE (worker_lock) ON TABLE agent_model_bindings TO agentic_company_model_worker;
GRANT UPDATE (used_calls) ON TABLE tool_grants TO agentic_company_model_worker;
GRANT INSERT ON TABLE model_run_state_events, tool_invocations, worker_observations TO agentic_company_model_worker;
GRANT SELECT (id) ON TABLE model_run_state_events TO agentic_company_model_worker;
GRANT SELECT, INSERT ON TABLE model_run_calls TO agentic_company_model_worker;
GRANT SELECT, INSERT ON TABLE native_decisions TO agentic_company_model_worker;
REVOKE UPDATE, DELETE ON TABLE native_decisions FROM agentic_company_model_worker;
REVOKE INSERT, UPDATE, DELETE ON TABLE agent_model_presets FROM agentic_company_model_worker;
GRANT UPDATE (state, input_tokens, output_tokens, finished_at, tool_call_id, tool_key, tool_proposal_sha256, tool_invocation_id) ON TABLE model_run_calls TO agentic_company_model_worker;
REVOKE ALL ON FUNCTION public.agentic_company_assistant_images(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.agentic_company_assistant_images(text,text) TO agentic_company_model_worker;
GRANT USAGE, SELECT ON SEQUENCE model_run_state_events_id_seq TO agentic_company_model_worker;
GRANT SELECT ON TABLE advisory_model_handoffs TO agentic_company_model_worker;
GRANT SELECT ON TABLE mcp_servers TO agentic_company_model_worker;
GRANT UPDATE (state, answer_json, error_code, messages_json) ON TABLE advisory_model_handoffs TO agentic_company_model_worker;
-- Restoring with --no-acl restores the function's default PUBLIC EXECUTE.
REVOKE ALL ON FUNCTION public.agentic_company_claim_advisory_model(text,text,text,text,text,integer,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.agentic_company_claim_advisory_model(text,text,text,text,text,integer,integer) TO agentic_company_model_worker;
GRANT SELECT ON TABLE projects, project_executors, project_checkouts,
  project_conversations, project_model_runs, project_model_budgets TO agentic_company_model_worker;
GRANT SELECT (id, workspace_id, state, revision_sha) ON TABLE repository_checkouts TO agentic_company_model_worker;
GRANT SELECT (id, workspace_id, status, version) ON TABLE workspace_sites TO agentic_company_model_worker;
GRANT SELECT (id, workspace_id, site_id, kind, status, version, origin)
  ON TABLE site_environments TO agentic_company_model_worker;
GRANT SELECT (workspace_id, project_id, site_id) ON TABLE project_site_links TO agentic_company_model_worker;
GRANT UPDATE (reserved_microusd, spent_microusd, reserved_microcredits, spent_microcredits, version)
  ON TABLE project_model_budgets TO agentic_company_model_worker;
GRANT UPDATE (worker_lock) ON TABLE security_workspace_members TO agentic_company_model_worker;

-- The executor reads a previously approved exact edit and records byte-only
-- evidence. It has no access to model credentials or broader business writes.
GRANT SELECT ON TABLE
  mission_executions, missions, mission_approvals, git_worktrees,
  repository_checkouts, mission_patch_drafts, worker_observations
  TO agentic_company_executor;
GRANT UPDATE ON TABLE mission_executions, missions, worker_observations TO agentic_company_executor;
GRANT INSERT ON TABLE worker_observations TO agentic_company_executor;
GRANT SELECT ON TABLE external_operations, workspace_sites, site_environments,
  projects, project_site_links, project_executors, workspaces TO agentic_company_executor;
GRANT SELECT (workspace_id, principal_id, role) ON TABLE security_workspace_members TO agentic_company_executor;
GRANT UPDATE (state, version, error_code, started_at, next_check_at, reconcile_attempts,
  applied_revision, observed_revision, receipt_sha256, observed_at)
  ON TABLE external_operations TO agentic_company_executor;

-- Git checkout/worktree queue can read repository sources and update only its
-- own jobs and heartbeat. It cannot read model credentials or approve missions.
GRANT SELECT ON TABLE repository_sources, repository_checkouts, git_worktrees,
  worker_observations TO agentic_company_git_worker;
GRANT UPDATE ON TABLE repository_checkouts, git_worktrees,
  worker_observations TO agentic_company_git_worker;
GRANT INSERT ON TABLE worker_observations TO agentic_company_git_worker;

-- Static QA inspects exact approved execution evidence and a read-only
-- worktree. It can update its own audit queue but cannot alter Mission state.
GRANT SELECT ON TABLE workspaces, missions, mission_approvals,
  mission_executions, mission_patch_drafts, git_worktrees,
  repository_checkouts, qa_static_audits, worker_observations TO agentic_company_qa_worker;
GRANT UPDATE ON TABLE qa_static_audits, worker_observations TO agentic_company_qa_worker;
GRANT INSERT ON TABLE worker_observations TO agentic_company_qa_worker;

-- Snapshot worker reads an approved single-file target and writes only its
-- own draft phase/byte snapshot; it has no model credential or execution grant.
GRANT SELECT ON TABLE missions, mission_approvals, mission_patch_drafts,
  git_worktrees, repository_checkouts, worker_observations TO agentic_company_snapshot_worker;
REVOKE UPDATE ON TABLE mission_patch_drafts FROM agentic_company_snapshot_worker;
GRANT UPDATE (state, phase, snapshot_attempts, snapshot_text, snapshot_sha256,
  claim_token, lease_until, error_code) ON TABLE mission_patch_drafts TO agentic_company_snapshot_worker;
GRANT UPDATE ON TABLE worker_observations TO agentic_company_snapshot_worker;
GRANT INSERT ON TABLE worker_observations TO agentic_company_snapshot_worker;

-- Human-queued Task dispatcher can create a consultation and Task event, but
-- cannot approve a plan, mutate a collaboration answer, or alter model setup.
GRANT SELECT ON TABLE workspaces, missions, mission_approvals,
  mission_tasks, mission_task_dependencies, mission_task_consultations,
  mission_task_dispatches, mission_task_events, organization_agents,
  organization_relations, collaboration_requests, collaboration_runs,
  worker_observations TO agentic_company_dispatcher;
-- The dispatcher only needs the approved contract identity, never request or evidence bodies.
GRANT SELECT (workspace_id, mission_id, revision, state, source_plan_sha256, contract_sha256)
  ON TABLE mission_contract_revisions TO agentic_company_dispatcher;
-- The actorless dispatcher may only detect the presence of a Project link;
-- it cannot read Project contents or create/change a Project association.
GRANT SELECT (workspace_id, mission_id, project_id)
  ON TABLE project_mission_links TO agentic_company_dispatcher;
GRANT SELECT (workspace_id, task_id, project_id)
  ON TABLE project_task_links TO agentic_company_dispatcher;
GRANT UPDATE ON TABLE mission_task_dispatches, mission_tasks,
  worker_observations TO agentic_company_dispatcher;
GRANT INSERT ON TABLE collaboration_requests, collaboration_runs,
  mission_task_consultations, mission_task_events,
  worker_observations TO agentic_company_dispatcher;

-- Consultation coordinator only validates an answered advisory run and moves
-- the same Task to review-ready; it cannot generate an Agent answer.
GRANT SELECT ON TABLE workspaces, missions, mission_approvals,
  mission_tasks, mission_task_consultations, collaboration_requests,
  collaboration_runs, worker_observations TO agentic_company_task_coordinator;
GRANT UPDATE ON TABLE mission_tasks, mission_task_consultations,
  worker_observations TO agentic_company_task_coordinator;
GRANT INSERT ON TABLE mission_task_events, worker_observations TO agentic_company_task_coordinator;
GRANT SELECT ON TABLE goal_schedules, goal_check_ins, workspace_goals TO agentic_company_task_coordinator;
GRANT SELECT (workspace_id, principal_id, role) ON TABLE security_workspace_members TO agentic_company_task_coordinator;
GRANT UPDATE (next_due_at) ON TABLE goal_schedules TO agentic_company_task_coordinator;
GRANT INSERT ON TABLE manual_task_goals TO agentic_company_task_coordinator;
GRANT INSERT (id, workspace_id, goal_id, scheduled_for, schedule_version, task_id, created_at)
  ON TABLE goal_check_ins TO agentic_company_task_coordinator;
GRANT INSERT (id, workspace_id, request_key, request_sha256, task_key, title, expected_result,
  required_capabilities_json, owner_principal_id, due_on, state, attempts, version, created_at, updated_at)
  ON TABLE mission_tasks TO agentic_company_task_coordinator;

-- Delivery coordinator observes accepted patch/execution evidence and can
-- queue static QA, but cannot edit the patch, execution or Mission.
GRANT SELECT ON TABLE workspaces, missions, mission_approvals,
  mission_tasks, organization_agents, mission_patch_drafts,
  mission_executions, qa_static_audits, git_worktrees,
  repository_checkouts, mission_task_deliveries,
  worker_observations TO agentic_company_task_delivery;
GRANT UPDATE ON TABLE mission_task_deliveries, worker_observations TO agentic_company_task_delivery;
GRANT INSERT ON TABLE qa_static_audits, worker_observations TO agentic_company_task_delivery;

-- Recipient interaction coordinator may create a bounded delegated child and
-- immutable return receipt, but not an approval or model response.
GRANT SELECT ON TABLE workspaces, missions, mission_approvals,
  mission_owners, mission_tasks, mission_task_interactions,
  mission_task_delegation_returns, mission_task_events,
  collaboration_requests, collaboration_runs, organization_agents,
  worker_observations TO agentic_company_interactions;
-- The interaction worker can verify delivery of the exact Task consultation
-- without reading unrestricted consultation metadata or changing links.
GRANT SELECT (id, workspace_id, mission_id, task_id, collaboration_id, state)
  ON TABLE mission_task_consultations TO agentic_company_interactions;
-- These workers need only contract identity and Project link metadata to
-- recheck delegated child lineage. Never grant private document content.
GRANT SELECT (workspace_id, mission_id, revision, state, source_plan_sha256, contract_sha256)
  ON TABLE mission_contract_revisions TO agentic_company_interactions, agentic_company_advisory_worker;
GRANT SELECT (workspace_id, mission_id, project_id)
  ON TABLE project_mission_links TO agentic_company_interactions, agentic_company_advisory_worker;
GRANT SELECT (workspace_id, task_id, project_id)
  ON TABLE project_task_links TO agentic_company_interactions, agentic_company_advisory_worker;
GRANT UPDATE ON TABLE mission_task_interactions, mission_tasks,
  worker_observations TO agentic_company_interactions;
GRANT INSERT ON TABLE mission_tasks, mission_task_events,
  mission_task_delegation_returns, worker_observations TO agentic_company_interactions;

-- The three legacy model workflows use separate checkpoint namespaces. The
-- migration owner provisions them before grants; runtime roles have no DDL.
GRANT USAGE ON SCHEMA checkpoint_planner TO agentic_company_planner_worker;
GRANT USAGE ON SCHEMA checkpoint_advisory TO agentic_company_advisory_worker;
GRANT USAGE ON SCHEMA checkpoint_patch TO agentic_company_patch_model_worker;
ALTER ROLE agentic_company_planner_worker IN DATABASE agentic_company SET search_path = checkpoint_planner, public;
ALTER ROLE agentic_company_advisory_worker IN DATABASE agentic_company SET search_path = checkpoint_advisory, public;
ALTER ROLE agentic_company_patch_model_worker IN DATABASE agentic_company SET search_path = checkpoint_patch, public;

GRANT SELECT ON TABLE checkpoint_planner.checkpoint_migrations TO agentic_company_planner_worker;
GRANT SELECT, INSERT, UPDATE ON TABLE checkpoint_planner.checkpoints,
  checkpoint_planner.checkpoint_blobs, checkpoint_planner.checkpoint_writes TO agentic_company_planner_worker;
GRANT SELECT ON TABLE checkpoint_advisory.checkpoint_migrations TO agentic_company_advisory_worker;
GRANT SELECT, INSERT, UPDATE ON TABLE checkpoint_advisory.checkpoints,
  checkpoint_advisory.checkpoint_blobs, checkpoint_advisory.checkpoint_writes TO agentic_company_advisory_worker;
GRANT SELECT ON TABLE checkpoint_patch.checkpoint_migrations TO agentic_company_patch_model_worker;
GRANT SELECT, INSERT, UPDATE ON TABLE checkpoint_patch.checkpoints,
  checkpoint_patch.checkpoint_blobs, checkpoint_patch.checkpoint_writes TO agentic_company_patch_model_worker;

GRANT SELECT ON TABLE workspaces, missions, mission_planning_jobs,
  mission_plan_revisions, worker_observations TO agentic_company_planner_worker;
GRANT UPDATE ON TABLE missions, mission_planning_jobs,
  mission_plan_revisions, worker_observations TO agentic_company_planner_worker;
GRANT INSERT ON TABLE worker_observations TO agentic_company_planner_worker;
GRANT SELECT ON TABLE mission_plan_model_outcomes TO agentic_company_planner_worker;

GRANT SELECT ON TABLE collaboration_requests, collaboration_runs,
  organization_agents, active_skills, skill_revisions, missions,
  workspaces, mission_approvals, mission_tasks, mission_task_consultations,
  mission_task_interactions, mission_task_delegation_returns,
  mission_task_events,
  worker_observations TO agentic_company_advisory_worker;
GRANT UPDATE ON TABLE collaboration_requests, collaboration_runs,
  worker_observations TO agentic_company_advisory_worker;
GRANT INSERT ON TABLE worker_observations TO agentic_company_advisory_worker;
GRANT SELECT ON TABLE advisory_model_handoffs TO agentic_company_advisory_worker;
GRANT INSERT (id, workspace_id, collaboration_id, agent_id, agent_version, payload_sha256, messages_json, expires_at,
  task_context_json, task_context_sha256)
  ON TABLE advisory_model_handoffs TO agentic_company_advisory_worker;
GRANT SELECT (workspace_id, mission_id, task_id, prerequisite_id)
  ON TABLE mission_task_dependencies TO agentic_company_advisory_worker;

GRANT SELECT ON TABLE mission_patch_drafts, missions, mission_approvals,
  worker_observations TO agentic_company_patch_model_worker;
REVOKE UPDATE ON TABLE mission_patch_drafts FROM agentic_company_patch_model_worker;
GRANT UPDATE (state, phase, model_attempts, replacement, replacement_sha256, rationale,
  suggested_tests_json, claim_token, lease_until, error_code)
  ON TABLE mission_patch_drafts TO agentic_company_patch_model_worker;
GRANT UPDATE ON TABLE worker_observations TO agentic_company_patch_model_worker;
GRANT INSERT ON TABLE worker_observations TO agentic_company_patch_model_worker;

COMMIT;
