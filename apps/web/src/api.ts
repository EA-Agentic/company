import type { AttachmentMedia } from './managedArtifactMedia';
import {coalesceRead,forgetPendingReads,invalidatePermissionReads,invalidateReadContext,readContextVersion} from './pendingReads';
import { clearAccess, permitsRequest, type Capabilities } from './accessState';
export type OperatingModel = 'company' | 'team' | 'project' | 'mission' | 'custom';

export type Blueprint = {
  id: string;
  name: string;
  operating_model: OperatingModel;
  description: string;
  starter_roles: string[];
};

export type Workspace = {
  id: string;
  name: string;
  description: string;
  blueprint_id: string;
  created_at: string;
  version?: number;
  archived_at?: string | null;
};
export type WorkspaceLifecycleUpdate = {
  expected_version: number;
  name?: string;
  description?: string;
  status?: 'active' | 'archived';
};
export type AssistantSettings = {agent_id:string|null;version:number};
export type Project = {id:string;workspace_id:string;name:string;description:string;
  aliases?:string[]|null;
  status:'active'|'archived';version:number;created_at:string;updated_at:string};
export type ProjectWork = {missions:{id:string;objective:string;state:string}[];
  tasks:{id:string;mission_id:string|null;title:string;state:string}[];
  next_mission_cursor:string|null;next_task_cursor:string|null};
export type StoreEnvironment = {
  id:string; slug:string; kind:'staging'|'production'; origin:string; status:'active'|'archived'; version:number;
  platform_version:string; commerce_version:string; theme_version:string; observed_at:string|null;
};
export type StoreSite = {id:string; slug:string; name:string; status:'active'|'archived'; version:number; environments:StoreEnvironment[]};
export type ExternalOperationProposal = {
  request_id:string; site_id:string; environment_id:string; expected_environment_version:number;
  resource_id:string; expected_revision:number; label:string;
  tool_key?:'draft.label.set'|'draft.summary.set';
};
export type ExternalOperation = {
  id:string; state:'proposed'|'queued'|'dispatching'|'verified'|'blocked'|'unknown';
  origin:string; environment_id:string; environment_version:number; resource_id:string;
  label:string; tool_key?:'draft.label.set'|'draft.summary.set'; expected_revision:number; version:number; proposal_sha256:string; error_code:string|null;
  applied_revision:number|null; observed_revision:number|null; receipt_sha256:string|null;
  reconcile_attempts:number; next_check_at:string|null;
};
export type ReviewContext = {operation_id:string;expected_version:number;proposal_sha256:string};
export type ReviewSnapshot = ReviewContext & {state:'proposed';tool_key:string;origin:string;environment_version:number;
  resource_id:string;expected_revision:number;proposed_value:string;approved_or_dispatched:false};
export type ReviewSurface = {messages:unknown[];snapshot:ReviewSnapshot};
export type PreparedReview = ReviewContext & {review_ready:true;approved_or_dispatched:false;native_confirmation_required:true};
export type ReviewAppResource = {uri:string;mime_type:string;html:string;sha256:string;surface_id:string;snapshot:ReviewSnapshot};
export type ReviewSurfaceAction = {version:'v0.9.1';action:{name:'prepare_native_review';surfaceId:string;
  sourceComponentId:'prepare';timestamp:string;context:ReviewContext}};
export type CatalogEvidence = {
  status:'found'|'not_found'; environment_id:string; origin:string; sku:string; observed_at:string; sha256:string;
  workspace_id:string; project_id:string; site_id:string; project_version:number; environment_version:number;
  product:{id:number; name:string; sku:string; type:string; status:string}|null;
  variations:{id:number;sku:string;status:string}[]; variation_count:number;
};
export type Goal = {id:string;workspace_id:string;title:string;description:string;
  metric_name:string;metric_unit:string;baseline_value:string;target_value:string;
  direction:'increase'|'decrease';horizon_on:string;status:'active'|'archived';
  version:number;owner_is_current_user:boolean;created_at:string;updated_at:string};
export type GoalObservation = {id:string;goal_id:string;measured_value:string;
  evidence_note:string;recorded_by_current_user:boolean;verification:'unverified';created_at:string};
export type GoalSchedule = {version:number;every_days:number;starts_at:string;next_due_at:string|null;enabled:boolean};
export type GoalCheckIn = {id:string;task_id:string;scheduled_for:string;schedule_version:number;observation_id:string|null};
export type GoalCitation = Pick<KnowledgeHit, 'source_id' | 'revision' | 'quote' | 'start' | 'end' | 'content_sha256'>;
export type GoalReview = {review_version:number;verdict:'accepted'|'rejected';
  state:'accepted'|'rejected'|'evidence_stale';reason:string;policy_version:string;
  citation:(GoalCitation & {source_title:string})|null;reviewer_is_current_user:boolean;created_at:string};
export type GoalProgress = {observation_id:string|null;review_state:GoalReview['state']|'no_observation'|'awaiting_review';
  review:GoalReview|null;progress_percent:string|null};

export type ManualTask = {id: string; workspace_id: string; title: string; expected_result: string;
  owner_agent_id: string | null; owner_type: 'human' | 'agent' | 'unassigned'; owner_is_current_user: boolean;
  priority: 'low' | 'normal' | 'high' | 'urgent'; due_on: string | null;
  state: string; version: number; execution_available: boolean; unfinished_prerequisites?: number;
  origin_kind?: 'conversation_response'; origin_conversation_id?: string; origin_turn_id?: string};
export type ManualTaskFilters = {priority?: string; owner?: string; state?: string; due_before?: string; q?: string; goal_id?: string};
export type ManualTaskRelationships = {
  task_version: number;
  prerequisite_limit: number;
  goal: Pick<Goal, 'id' | 'title' | 'status'> | null;
  prerequisites: {id: string; title: string | null; reported_done: boolean}[];
};
export type TaskOwnerIssue = {code: string; required_capabilities: string[]};
export type TaskQAStatus = {state: string; verdict: string | null; revision: string;
  job_id?: string; receipt_id?: string | null; version?: number};
export type WorkInboxItem = {work_readiness?: string | null; owner_issue?: TaskOwnerIssue | null; functional_qa?: TaskQAStatus | null;attention?:{cue:string;read:boolean};id:string;kind:'standalone'|'mission';mission_id:string|null;title:string;expected_result?:string;
  state:string;owner_agent_id:string|null;owner_type:'human'|'agent'|'unassigned';
  owner_is_current_user:boolean;priority:ManualTask['priority'];due_on:string|null;created_at:string;tags?:string[];
  unfinished_prerequisites?: number; projects?: {id: string; name: string}[]};
export type WorkInboxFilters = {kind?:'standalone'|'mission';owner?:'mine'|'agent'|'unassigned';
  project_id?:string;tag?:string;q?:string;attention?:'true'};
export type WorkInboxBoardCounts = Record<'todo' | 'progress' | 'review' | 'attention' | 'outcomes', number>;
export type WorkInboxRunStateCounts = {queued: number; dispatching: number; unknown: number; completed: number; cancelled: number; other: number};
export type WorkInboxSummary = {
  schema_version: 1;
  scope: {workspace_id: string; filters: WorkInboxFilters; kind: 'filtered_first_page_scan'};
  observed_at: string; scan_limit: number; scanned_count: number; matched_count: number;
  complete: boolean; total: number | null; board_counts: WorkInboxBoardCounts;
  business_state_counts: Record<string, number>; qa_state_counts: Record<string, number>;
  waiting_decisions: number; blocked_work: number; unverified_reports: number;
  recorded_outcomes: {advice_reviewed: number; manual_completion_reported: number};
  assigned_agent_profiles: {agent_id: string; enabled: boolean | null; task_count: number;
    board_counts: WorkInboxBoardCounts; model_run_counts: WorkInboxRunStateCounts & {admitted: number; running: number}}[];
  model_runs: {available: boolean; scope: string; state_counts: WorkInboxRunStateCounts; admitted: number; running: number};
};
export type WorkInboxPage = {items: WorkInboxItem[]; next_cursor: string | null; summary?: WorkInboxSummary};
export type ManualTaskProgress = {id: string; action: string; note: string; from_state: string; to_state: string; task_version: number; actor_is_current_user: boolean; created_at: string};
export type ModelConnection = {id: string; workspace_id: string; name: string; provider_kind: string;
  transport: string; base_url: string; enabled: boolean; version: number; credential_saved: boolean;
  connectivity: string; execution_available: boolean};
export type ModelProfile = {id: string; workspace_id: string; connection_id: string; name: string; model_id: string;
  reasoning_effort: string; timeout_seconds: number; enabled: boolean; version: number;
  image_input_enabled: boolean; tool_calling_enabled: boolean; structured_output_enabled: boolean;
  response_model_id: string | null;
  connection_enabled: boolean; connection_version: number; connection_version_at_registration: number;
  availability: string; execution_available: boolean};
export type AgentModelBinding = {agent_id: string; model_profile_id: string | null; version: number; execution_available: boolean;
  model_id?: string | null; consultation_readiness?: {ready: boolean; blocker: string | null;
    reservation_currency?: BudgetCurrency; max_reservation_microusd?: number; max_reservation_microcredits?: number;
    output_tokens?: number}};
export type ReadToolKey = 'knowledge.search'|'knowledge.artifact_excerpt'|'http.read'|'repository.inspect'|'woocommerce.catalog_read';
export type KnowledgeReadScope = {source_ids:string[];project_id?:string};
export type CatalogToolTarget = {project_id:string;site_id:string;environment_id:string;
  project_version:number;site_version:number;environment_version:number};
export type AgentKnowledgePolicy = {source_ids:string[];suggest_references:boolean};
export type AgentKnowledgePolicyView = {revision:number;policy:AgentKnowledgePolicy|null};
export type ToolGrant = {id:string;agent_id:string;tool_key:ReadToolKey;tool_version:number;
  scope:{visibility:'workspace';source_ids?:string[];project_id?:string}|{url:string}|{checkout_id:string;revision_sha:string}|CatalogToolTarget;max_calls:number;used_calls:number;
  status:'active'|'revoked'|'expired';version:number;expires_at:string;created_at:string};
export type ToolSpec = {key:string;version:number;effect:'read'|'write';scope:string;
  timeout_seconds:number;credential_required:boolean};
export type ProjectExecutor = {principal_id:string; enabled:boolean; version:number};
export type ProjectCheckout = {checkout_id:string; revision_sha:string; enabled:boolean; version:number};
export type ProjectExecution = {can_execute:boolean; own_executor:ProjectExecutor|null; budget_configured:boolean;
  checkouts:ProjectCheckout[]; has_more_checkouts:boolean};
export type Conversation = {id: string; workspace_id: string; title: string; agent_id: string | null; visibility: 'private'; response_available: boolean; created_at: string;
  project_id?:string; checkout_id?:string|null; checkout_revision_sha?:string|null; assistant_mode?:boolean; test_agent_version?:number|null};
export type MessageAttachmentRef = {artifact_id:string;sha256:string};
export type MessageAttachment = {artifact_id:string;available:true;filename:string;media_type:string;size_bytes:number}|
  {artifact_id:string;available:false};
export type ProjectContext = Pick<Project, 'id' | 'name'>;
export type ConversationMessage = {id: string; conversation_id: string; sequence: number; role: 'user'; content: string; created_at: string;
  attachments?:MessageAttachment[]; repair_mission_id?:string; project_context?:ProjectContext};
export type NativeDecisionOrigin = {
  workspace_id: string; conversation_id: string; turn_id: string; message_id: string;
  run_id: string; run_version: number; context_sha256: string;
  task_id: string | null; task_version: number | null;
};
export type NativeOutputReference = {
  output_ref: string; title?: string; content_sha256: string; media_type?: string;
  size_bytes?: number; availability: 'available'; verification: string;
  release_ready?: boolean; revision?: number | null;
  detail?: {route_key: string; params: Record<string,string|null>} | null;
  download?: {route_key: string; params: Record<string,string|null>} | null;
};
export type NativeTextDelivery = {content_sha256:string;size_bytes:number;
  verification:'recorded_native_task_text';delivery_verified:false};
export type NativeDecision =
  | {schema_version:1; kind:'final'; output_refs:NativeOutputReference[]; origin:NativeDecisionOrigin;
     text_delivery?: NativeTextDelivery}
  | {schema_version:1; kind:'input_required'; question:string;
     answer_schema:{type:'object';properties:Record<string,{type:'string'|'integer'|'number'|'boolean';title:string;description:string;minLength?:number;maxLength?:number;minimum?:number;maximum?:number;enum?:string[]}>;required:string[];additionalProperties:false};
     origin:NativeDecisionOrigin};
export type ConversationTurn = {id: string; conversation_id: string; message_id: string;
  state: 'blocked' | 'queued' | 'completed' | 'unknown'; blocked_reason: string;
  run_id: string | null; response_available: boolean; response_text: string | null;
  decision?: NativeDecision | null; waiting_reason?: {code:'INPUT_REQUIRED';resumable:boolean};
  task_input_target?: {mission_id:string;task_id:string;task_version:number};
  task_native_target?: {mission_id:string;task_id:string;task_version:number};
  saved_task_id?: string;
  response_origin?: 'workspace';
  grounding_state: 'cited' | 'conflicting_sources' | 'no_answer' | 'unverified' | null;
  response_evidence: ({kind:'knowledge_quote';source_id:string;revision:number;start:number;end:number;content_sha256?:string}
    | {kind:'memory_note';record_id:string;revision:number;confidence_basis:string;content_sha256?:string})[];
  created_at: string};
export type RepairIssue = {
  code: string; message: string; task_id: string | null; required_capabilities: string[];
};
export type RepairProgress = {
  project: {id: string; name: string} | null;
  plan_sha256: string | null;
  checked_at: string;
  next_step: RepairIssue | null;
  tasks: {id: string; title: string; state: string; owner_name: string | null; owner_agent_id?: string | null; owned: boolean; readiness: string | null}[];
  issues: RepairIssue[];
  execution_state: string | null;
  work_reported: boolean;
  work_report_task_id?: string | null;
  qa: (TaskQAStatus & {task_id: string}) | null;
  can_prepare: boolean;
};
export type AssistantActivity = {
  events: { id: string; kind: string; at: string; turn_id: string | null; mission_id: string | null;
    detail: string | null; state: string | null }[];
  repairs: { id: string; title: string; turn_id: string; state: Mission['state']; project_name: string | null;
    task_count: number; assigned_count: number; execution_state: string | null; qa_state: string | null; blockers: string[]; progress?: RepairProgress }[];
  latest_request: { state: string; has_run: boolean; run_state: string | null; response_available: boolean } | null;
  history_limited: boolean;
};
export type AssistantAction = {
  index:number; proposal_hash:string; agent:OrgAgent|null; target_id:string|null; consultation:ConversationTurn|null;
} & ({kind:'create_task'; title:string; expected_result:string} |
  {kind:'create_repair_mission'; title:string; expected_result:string; project_id:string|null; project_name:string|null;
   plan_prepared?:boolean; can_choose_project?:boolean; plan_sha256?:string|null; mission_state?:string|null} |
  {kind:'create_agent'; name:string; role:string} |
  {kind:'consult_agent'; agent_id:string; question:string} |
  {kind:'inspect_agent'; agent_id:string});
export type ModelCallEvidence = {sequence:number;state:'started'|'recorded'|'not_sent'|'unknown';
  started_at:string;finished_at:string|null;input_tokens:number|null;output_tokens:number|null};
export type MemberRole = 'viewer'|'editor'|'reviewer'|'admin';
export type WorkspaceMember = {principal_id: string; subject: string; role: MemberRole};
export type WorkspaceInvitation = {id:string; workspace_id:string; subject:string; principal_id:string; role:MemberRole; state:'pending'|'expired'|'revoked'|'accepted'; created_at:number; expires_at:number; accepted_at:number|null; revoked_at:number|null};
export type WorkspaceAudit = {id: string; request_id: string; principal_id: string|null; target_principal_id: string|null;
  target_role: string|null; action: string; route: string; method: string; status_code: number; created_at: number};
export type McpServer = {id:string;name:string;endpoint:string;enabled:boolean;approved:boolean;version:number;
  catalog_sha256:string|null;tools:{name:string;description:string;input_schema:Record<string,unknown>}[]};
export type ProtocolStudioSnapshot = {
  workspace_id:string;service_audience_configured:boolean;
  profiles:{protocol:string;version:string|null;source_profile:string;configuration_requirement:string;conformance:string;
    configuration_state?:'configured'|'unconfigured'|'invalid';configured_count?:number|null}[];
  observations?:{a2a_peer:{quarantined_count:number;last_observed_at:string|null;native_completion_verified:false}};
  mcp_servers:{id:string;version:number;enabled:boolean;operator_approved:boolean;transport:string;catalog_sha256:string|null}[];
  truncated:boolean;probe_mode:'non_executing';execution_authority:false;
};
export type McpReadPreview = {target:{server_id:string;server_version:number;catalog_sha256:string;tool_name:string};
  transport:string;method:string;arguments:Record<string,never>;operator_classified_read:boolean;
  requires_native_agent_grant:boolean;requires_native_run_admission:boolean;network_performed:false;
  conformance:string;execution_authority:false};
export type RetentionReview = {review_sha256:string;review:{workspace_id:string;artifact_id:string;generation:number;
  content_sha256:string;action:'archive'|'restore';size_bytes:number;filename:string;older_than_days:number;
  created_at:string;visibility:'private';bytes_deleted:0;backups_changed:false}};
export type OperationsSnapshot = {observed_at: string; active: Record<string,number>; recent: Record<string,number>;
  oldest_queued_at: string|null; failures: {reason:string;count:number}[]};
export type BudgetCurrency = 'USD'|'codex_credit';
type ReservationAmounts = {currency?:BudgetCurrency;reserved_microusd?:number;reserved_microcredits?:number;
  actual_microusd?:number|null;actual_microcredits?:number|null};
type ChargeAmounts = {currency?:BudgetCurrency;charged_microusd?:number;charged_microcredits?:number};
type UnknownChargeSource = 'conservative_declared_max'|'operator_reviewed_usage';
export type ReceiptModelCall = {sequence:number;input_tokens:number;output_tokens:number};
export type RunInspection = {test_model_id?:string;id:string;state:string;turn_state:string;blocked_reason:string;
  created_at:string;input_tokens_used:number|null;output_tokens_used:number|null;
  native?:{input_refs:{context_sha256?:string;price_revision_id?:string;capacity_revision_id?:string}};
  can_cancel?:boolean;can_pause?:boolean;stop_requested?:boolean;stop_reason?:string|null;resume_from_run_id?:string|null;resume_checkpoint_sha256?:string|null;model_calls?:ModelCallEvidence[];
  usage_steps:[number,number][];
  prompt_skills?:{scope:'conversation'|'planning';revisions:{slug:string;version:number;content_sha256:string}[]}|null;
  configuration_pin?:{sha256:string;identity:{runtime_skill_activation?:{release_id:string;generation:number;manifest_sha256:string;skills:string[]};agent:ResourceRevisionRef;skills:ResourceRevisionRef[];configuration_sha256:string;skill_pins_sha256:string}}|null;
  workbench_jobs_href?:string;
  reservation:({state:string;source:'administrator_declared_price'|UnknownChargeSource} & ReservationAmounts)|null;
  unknown_close:({created_at:string} & ChargeAmounts)|null;
  tool_calls:{id:string;tool_key:string;state:string;created_at:string;
    source_ref?:{kind:'https';url:string;body_sha256:string;captured_at:string}|
      {kind:'repository';revision_sha:string}|{kind:'knowledge';revision:number}|
      {kind:'catalog';sku:string;status:'found'|'not_found';environment_id:string;report_sha256:string}}[];
  tool_calls_truncated:boolean};
export type WorkbenchTarget = {capability:'terminal.inspect'|'browser.screenshot'|'document.pdf'|'document.docx'|'document.outline';artifact_id:string;source_sha256:string;image_id:string};
export type WorkbenchJob = {id:string;browser_snapshot_href?:string;delivery?:{document_id:string;revision:number};state:string;run_id?:string;capability?:WorkbenchTarget['capability'];manifest_sha256?:string;source_sha256?:string;receipt_sha256?:string|null;receipt?:{error_code:string|null;artifact:{name:string;sha256:string;size_bytes:number}|null}|null;model_tool_invocation:false};
export type WorkbenchJobList = {run_id:string;items:WorkbenchJob[];truncated:boolean;eligible_grants:{id:string;version:number;target:WorkbenchTarget;browser_read?:{id:string;observed_at:string};delivery?:{document_id:string;revision:number};remaining_calls:number}[];blocker:string|null};
export type RunHistoryAttempt = {recording?:{
  input_sha256:string|null;output_sha256:string|null;release_pin_sha256:string|null;
  reproduction_blockers:string[];fork_available:false;
};id:string;version:number;state:string;created_at:string;resume_from_run_id:string|null;resume_checkpoint_sha256:string|null;configuration_sha256:string;price_revision_id:string|null;capacity_revision_id:string|null;input_tokens_used:number|null;output_tokens_used:number|null;model_calls:ModelCallEvidence[];reservation:RunInspection["reservation"];historical_only:true;replay_available:false;reproduction_available:false};
export type RunHistory = {schema_version:1;current_run_id:string;attempts:RunHistoryAttempt[];historical_only:true;replay_available:false;reproduction_available:false};
export type RunHistoryEventPage = {run_id:string;items:{cursor:number;run_id:string;run_version:number;state:string;reason:string|null;occurred_at:string}[];next_cursor:number|null;history_complete:boolean;historical_only:true};
export type RunStateEvent = {id:number;run_version:number;state:string;reason:string;created_at:string};
export type RunStateEventPage = {items:RunStateEvent[];next_cursor:number|null;history_complete:boolean};
export type UnknownModelRun = {run_id:string;run_version:number;created_at:string;
  reservation_state:'reserved'|'settled';
  model?:{provider_kind:'nine_router'|'openai_compatible';model_id:string}|null;
  model_calls?:ModelCallEvidence[];
  charge_source:UnknownChargeSource|null;first_usage_recorded:boolean;
  receipt_call_limit?:number;receipt_has_call_fences?:boolean;
  reviewed_receipt?:{evidence_sha256:string;currency:BudgetCurrency;calls:ReceiptModelCall[]};
} & ReservationAmounts & ChargeAmounts;
export type ActionReadinessAction = 'save_task' | 'assistant_reply' | 'plan_mission' | 'consult_specialist' | 'execute_task' | 'review_delivery';
export type ActionReadinessScope = {
  agent_id?: string; conversation_id?: string; turn_id?: string; mission_id?: string; task_id?: string;
  tool_grant_id?: string; delivery_id?: string; revision?: number; execution_kind?: 'advisory' | 'code' | 'functional_qa';
};
export type ActionReadinessCheck = {
  code: string; status: 'passed' | 'blocked' | 'unknown'; label_key: string;
  remediation?: {kind: 'ask_admin' | 'select_agent' | 'open_route'; route_key?: string; scope?: Record<string, string>};
};
export type ActionReadinessView = {
  schema_version: 1; action: ActionReadinessAction; scope: {workspace_id: string; [key: string]: string};
  supported: boolean; authorization: 'allowed' | 'denied' | 'unknown'; readiness: 'ready' | 'blocked' | 'unknown';
  observed_at: string; stale_after: string; checks: ActionReadinessCheck[]; preflight_kind: string | null;
  execution_kind?: 'advisory' | 'code' | 'functional_qa';
};
export type HarnessName = 'fast'|'research'|'engineering'|'high_assurance';
export type SummaryReceipt = {run_id:string;message_id:string;turn_id:string;context_sha256:string;
  call_manifest_sha256:string;input_selection_sha256:string|null;input_tokens:number;output_tokens:number;response_sha256:string};
export type CompactionSource = {native_summary?:SummaryReceipt;source_sha256:string;first_recent_sequence:number;
  items:{index:number;role:'user'|'assistant';length:number;preview:string}[];execution_authority:false};
export type CompactionSelection = {summary_run_id?:string;first_recent_message_id:string;excerpts:{index:number;start:number;end:number}[];current_constraints:string};
export type CompactionPreview = {profile:string;selection_sha256:string;source_sha256:string;first_recent_sequence:number;
  older_item_count:number;selected_excerpt_count:number;recent_item_count:number;original_utf8_bytes:number;
  derived_utf8_bytes:number;context_sha256:string;derived_context:string;canonical_history_changed:false;
  model_summary_generated:boolean;producer:{receipt?:SummaryReceipt};execution_authority:false};
export type ConversationReadiness = {
  test_quote_sha256?: string; test_model_id?: string;
  details_available: boolean; recipient_name?: string; agent?: string; model?: string; connection?: string; connection_verified?: boolean;
  declared_pricing?: boolean; budget?: string; operator_attested_limits?: boolean; token_bound_verified?: boolean;
  max_reservation_microusd?: number | null; capacity_revision?: number | null; price_revision?: number | null;
  max_reservation_microcredits?: number|null; reservation_currency?: BudgetCurrency;
  output_tokens?: number;
  model_call_limit?: number | null;
  model_preset?: string; model_preset_version?: number | null;
  capability_bundle?: {sha256:string;quote_sha256:string;model_call_limit:number;
    harness_profile?:{name:HarnessName;version:number;max_model_calls:number;max_context_tokens:number;max_output_tokens:number;allowed_tools:string[]}|null;
    tools:{grant_id:string;tool_key:ReadToolKey;grant_version:number;expires_at:string;remaining_calls:number}[]};
  execution_available: boolean; ready: boolean;
  history_state?: 'available' | 'unavailable'; context_sha256?: string; omitted_prior_replies?: number;
  history_blocker?: string; compaction_sha256?:string;
  image_input?: {manifest_sha256:string; image_count:number};
  suggested_knowledge?: KnowledgeHit[];
  knowledge_suggestions_unavailable?: boolean;
  attachment_blocker?: string;
  setup_blocker?: string;
  project_blocker?: string;
};
export type OverviewWorkProject = {id:string;workspace_id:string;name:string;status:'active'|'archived';mission_ids:string[];task_ids:string[]};
export type OverviewSite = {id:string;name:string;staging_count:number;production_count:number;
  projects:{id:string;name:string;agents:{id:string;name:string}[]}[]};
export type OverviewResources = {my_conversations:number;standalone_tasks:number;visible_knowledge_sources:number;
  work_projects?:OverviewWorkProject[];project_preview_truncated?:boolean;
  task_activity?:{in_progress:number;blocked:number};sites?:{total:number;items:OverviewSite[];truncated:boolean}};
export type KnowledgeSource = {id: string; workspace_id: string; title: string; format: 'text' | 'markdown';
  visibility: 'private' | 'workspace'; status: 'active' | 'revoked'; owner_is_current_user:boolean; version: number;
  current_revision: number; content_revision?: number; content?: string; content_sha256?: string; artifact_id?: string|null; parser_version?: string|null; created_at: string};
export type ManagedArtifact = {id:string;workspace_id:string;filename:string;media_type:string;
  visibility:'private'|'workspace';status:'active';size_bytes:number;sha256:string;
  owner_is_current_user:boolean;created_at:string};
export type KnowledgeExport = {schema:'agentic-company-knowledge-source-v1';
  source:Pick<KnowledgeSource,'id'|'workspace_id'|'title'|'format'|'visibility'|'version'|'current_revision'>;
  revision:{number:number;content_sha256:string;parser_version:string|null;content:string}};
export type KnowledgeHit = {source_id:string;source_title:string;revision:number;quote:string;
  snippet:string;start:number;end:number;content_sha256:string};
export type KnowledgeImprovementProof = Pick<KnowledgeHit,'source_id'|'revision'|'quote'|'start'|'end'|'content_sha256'>
  & {stance:'supports'|'conflicts'};
export type KnowledgeImprovementReceipt = {id:string;base_revision:number;created_at:string;
  applied_revision:number|null;reverted_revision:number|null};
export type KnowledgeImprovement = KnowledgeImprovementReceipt & {
  state:'ready'|'stale'|'conflicting'|'applied'|'reverted'; review_sha256:string; evidence_available:boolean;
  before?:string;after?:string;reason?:string;evidence?:(KnowledgeImprovementProof & {source_title:string})[]};
export type KnowledgeImportJob = {id:string;title:string;state:'queued'|'processing'|'completed'|'failed'|'cancelled';
  attempts:number;source_id:string|null;error_code:string|null;created_at:string;
  target_source_id?:string|null;expected_source_version?:number|null;result_revision?:number|null};
export type MemoryNoteKind = 'fact'|'preference'|'procedure';
export type MemoryExcerpt = {message_id:string;start:number;end:number};
export type MemorySummarySelection = {conversation_id:string;excerpts:MemoryExcerpt[];expires_at:string|null};
export type MemorySummaryPreview = {content:string;summary_sha256:string;source_messages:{id:string;sequence:number}[]};
type MemorySummaryConfirmation = MemorySummarySelection & {request_id:string;expected_summary_sha256:string;confirm_private_summary:true};
export type MemoryRecord = {id:string;workspace_id:string;kind:MemoryNoteKind|'conversation_summary';
  visibility:'private'|'workspace';status:'active';version:number;current_revision:number;
  revision:number;supersedes_revision:number|null;content:string;content_sha256:string;
  confidence_basis:'self_reported'|'model_suggested'|'conversation_excerpt';
  source_kind:'user_note'|'conversation_response'|'conversation_summary';
  source_conversation_id?:string;source_messages?:{id:string;sequence:number;start:number;end:number}[];
  source_unavailable?:boolean;
  source_turn_id?:string;source_response_sha256?:string;expires_at:string|null;expired:boolean;
  owner_is_current_user:boolean;created_at:string};
export type MemoryProposal = {id:string;kind:MemoryNoteKind;
  state:'pending'|'accepted'|'edited'|'rejected'|'forgotten'|'source_unavailable';
  content:string|null;proposal_sha256:string;source_turn_id:string|null;memory_record_id:string|null;
  created_at:string;confidence_basis:'model_suggested';automatically_retrieved:false};
export type MemoryProposalDecision = {request_id:string;proposal_sha256:string;decision:'accepted'|'edited'|'rejected';
  edited_content:string|null;visibility:'private'|'workspace';confirm_workspace_visibility:boolean;
  expires_at:string|null;confirm:true};
export type MemoryStudioNode = {id:string;kind:'memory'|'knowledge';object_id:string;revision:number;
  content_sha256:string;snippet:string;title?:string;memory_kind?:MemoryRecord['kind'];
  confidence_basis?:MemoryRecord['confidence_basis'];visibility?:MemoryRecord['visibility'];expires_at?:string|null;
  owner_is_current_user?:boolean;record_version?:number};
export type MemoryStudioGraph = {nodes:MemoryStudioNode[];edges:{source:string;target:string;basis:string}[];
  truncated:boolean;basis:string;semantic_contradiction_inferred:false;execution_authority:false};
export type MemoryStudioTimeline = {record_id:string;current_revision:number;
  items:{revision:number;supersedes_revision:number|null;content_sha256:string|null;
    confidence_basis:MemoryRecord['confidence_basis'];available:boolean;expires_at:string|null;created_at:string}[];
  next_before:number|null};
export type MemoryConsolidationSelection = {keep_record_id:string;retire_record_id:string};
export type MemoryConsolidationPreview = MemoryConsolidationSelection & {keep_version:number;retire_version:number;
  keep_revision:number;retire_revision:number;content:string;content_sha256:string;kind:MemoryRecord['kind'];
  visibility:'private';expires_at:string|null;confidence_basis:MemoryRecord['confidence_basis'];preview_sha256:string;
  preserves_keeper:true;invalidates_retired_references:true;execution_authority:false};
export type MemoryConsolidationResult = {keep_record_id:string;retired_record_id:string;retired:true;retired_references_invalidated:true};
export type MemoryStudioDiff = {record_id:string;from_revision:number;to_revision:number;
  from_sha256:string;to_sha256:string;diff:string};
export type MemoryHit = {record_id:string;kind:MemoryRecord['kind'];revision:number;
  content_sha256:string;confidence_basis:MemoryRecord['confidence_basis'];visibility:MemoryRecord['visibility'];
  start:number;end:number;quote:string;snippet:string};
export type ContextPreview = {items:({kind:'knowledge_quote'|'memory_note';text:string;revision:number;
  content_sha256:string;source_id?:string;record_id?:string;confidence_basis?:MemoryRecord['confidence_basis']})[];
  utf8_bytes:number;sha256:string;model_context_granted:false};
export type SelectedReferences = {knowledge:KnowledgeHit[];memory:MemoryHit[]};

export function referenceClaims(knowledge:KnowledgeHit[],memory:MemoryHit[]) {
  return {knowledge:knowledge.map(hit=>({source_id:hit.source_id,revision:hit.revision,
    content_sha256:hit.content_sha256,start:hit.start,end:hit.end,quote:hit.quote})),
  memory:memory.map(hit=>({record_id:hit.record_id,revision:hit.revision,
    content_sha256:hit.content_sha256}))};
}
export type ModelBudget = {configured:boolean;currency:BudgetCurrency;period:'fixed';version:number;enforcement_available:boolean;
  limit_microusd?:number|null;reserved_microusd?:number;spent_microusd?:number;
  limit_microcredits?:number|null;reserved_microcredits?:number;spent_microcredits?:number};
export type TextModelRates = {input_microusd_per_million?:number|null;output_microusd_per_million?:number|null;
  input_microcredits_per_million?:number|null;output_microcredits_per_million?:number|null};
export type ModelPrice = {configured:boolean;revision:number;currency:BudgetCurrency;source:'administrator_declared';
  verified:boolean;estimation_available:boolean} & TextModelRates;
export type ModelCapacity = {configured:boolean;revision:number;context_tokens:number|null;output_tokens:number|null;source_kind:'provider_documented'|'operator_contract'|null;verified_by_provider:boolean};
export type DiscoveredModel = {model_id: string; registered: boolean; reported_context_tokens: number | null;
  reported_max_output_tokens: number | null; reported_vision: boolean | null; reported_tools: boolean | null;
  reported_reasoning: boolean | null};

export type RepositorySource = {
  id: string;
  workspace_id: string;
  name: string;
  url: string;
  connection_state: 'unverified' | 'reachable' | 'auth_required' | 'unreachable';
};

export type Checkout = {
  id: string;
  workspace_id: string;
  source_id: string;
  credential_profile: string | null;
  state: 'queued' | 'running' | 'ready' | 'failed';
  attempts: number;
  error_code: string | null;
  revision_sha: string | null;
  stack: {
    technologies: string[];
    evidence: Record<string, string[]>;
    monorepo_hint: boolean;
    scanned_entries: number;
    truncated: boolean;
    method: string;
  } | null;
};

export type GitWorktree = {
  id: string;
  workspace_id: string;
  checkout_id: string;
  task_label: string;
  branch: string;
  state: 'queued' | 'running' | 'ready' | 'failed';
  attempts: number;
  error_code: string | null;
  revision_sha: string | null;
};

export type MissionPlanQuote = {
  agent_id: string; project_id: string | null; capacity_revision_id: string; price_revision_id: string;
  currency: BudgetCurrency; maximum_reservation: number; output_tokens: number;
};
export type ContractRequirement = {id:string;statement:string;mandatory:boolean};
export type ContractCriterion = {id:string; requirement_id:string; description:string; check_id:string};
export type ReviewedContract = {
  revision:number; parent_revision:number|null; state:string; contract_sha256:string; source_plan_sha256:string; coverage_sha256:string|null;
  contract:{requirements:ContractRequirement[]; criteria:ContractCriterion[];
    native_task_policy?:{budget_unit:"USD"|"codex_credit";max_reservation_millionths:number;tool_policy:"disabled"}; [field:string]:unknown};
  clarification:{reviewer:string;question:string;requirement_ids:string[];requested_at:string}|null;
  coverage:{target_kind:string;target_id:string;check_ids:string[];task_ids:string[]}[]|null;
};
export type MissionPlanConfirmation = MissionPlanQuote & { request_key: string };
export type PlanRevisionQuote = MissionPlanQuote & {
  source_plan_sha256: string; clarifications_sha256: string; answer_versions: number[];
};
export type PlanRevisionRequest = { request_id: string; source_plan_sha256: string;
  clarifications_sha256?: string; model?: MissionPlanQuote };
export type Mission = {
  assistant_repair?: boolean;
  assistant_origin?: {conversation_id:string;turn_id:string}|null;
  id: string;
  workspace_id: string;
  goal_id?: string | null;
  objective: string;
  state: 'draft' | 'queued' | 'planning' | 'blocked' | 'failed' | 'interrupted' | 'revision_failed' | 'proposed' | 'approved' | 'execution_queued' | 'executing' | 'review_ready' | 'reviewed' | 'changes_required' | 'execution_failed' | 'execution_interrupted';
  attempts: number;
  error_code: string | null;
  plan_sha256?: string | null;
  proposal: {
    summary: string;
    steps: string[];
    acceptance_criteria: string[];
    open_questions: string[];
    tasks?: {key:string;title:string;deliverable:string;required_capabilities:string[];depends_on:string[];exclusive_outputs?:string[]}[];
  } | null;
};


export type GoalMissionSummary = Pick<Mission, 'id' | 'objective' | 'state'> & {
  latest_reviewed_task: { id: string; title: string; review_level: string; evidence_sha256: string } | null;
};

export type MissionExecution = {
  id: string;
  mission_id: string;
  workspace_id: string;
  worktree_id: string;
  file_path: string;
  expected_sha256: string;
  replacement_sha256: string;
  state: 'queued' | 'running' | 'review_ready' | 'reviewed' | 'changes_required' | 'failed' | 'interrupted' | 'cancelled' | 'invalid';
  error_code: string | null;
  attempts: number;
  control_version?: number;
  evidence_sha256?: string | null;
  evidence: {
    verification: string;
    functional_tests: string;
    after_sha256?: string;
    file_path: string;
    recovered_prior_write?: boolean;
    manifest?: { files: { path: string; after_sha256: string }[] };
    human_review?: { decision: string; note: string };
  } | null;
};

export type PatchProposal = {
  file_paths?: string[] | null;
  manifest?: {
    proposal_sha256: string;
    snapshot_sha256: string;
    scope: {revision: string; workspace_id: string; worktree_id: string};
    changes: {path: string; diff: string; before_sha256: string; after_sha256: string}[];
  } | null;
  id: string;
  mission_id: string;
  workspace_id: string;
  worktree_id: string;
  file_path: string;
  state: 'queued' | 'reading' | 'ready_for_model' | 'drafting' |
    'proposed' | 'accepted' | 'failed' | 'blocked' | 'interrupted' | 'invalid';
  phase: 'snapshot' | 'model';
  error_code: string | null;
  attempts: number;
  preimage_sha256: string | null;
  proposed_sha256: string | null;
  original: string | null;
  replacement: string | null;
  rationale: string | null;
  suggested_tests: string[];
};

export type StaticQA = {
  execution_id: string;
  mission_id: string;
  workspace_id: string;
  state: 'queued' | 'running' | 'blocked' | 'failed' | 'invalid' | 'interrupted';
  attempts: number;
  error_code: string | null;
  functional_tests: 'not_run';
  release_ready: false;
  note: string;
  report: {
    status: 'blocked' | 'failed';
    evidence_sha256: string;
    checks: { name: string; status: 'pass' | 'fail' | 'not_run'; code: string }[];
    functional_tests: 'not_run';
    release_ready: false;
  } | null;
};

export type TaskFunctionalQA = {
  source_sha256?: string;
  job_id: string;
  task_id: string;
  execution_id: string;
  state: string;
  attempts: number;
  version: number;
  evidence_run_id: string | null;
  functional_tests: string;
  task_done: boolean;
  release_ready: boolean;
  artifact?: {
    schema_version: number;
    revision_sha256: string;
    recipe_sha256: string;
    sandbox_image_id: string;
    storage: 'archived' | 'worktree_bound';
    size_bytes: number | null;
    source_path: string;
    files: { path: string; sha256: string }[];
  } | null;
  result?: { tests_collected: number; tests_passed: number; tests_failed: number; tests_skipped: number;
    result_sha256: string; receipt_sha256: string } | null;
  review?: { verdict: 'accepted' | 'changes_required'; note: string; reviewed_at: string; reviewer_ref?: string; reviewer_is_current_user?: boolean } | null;
  review_blocker?: string | null;
};
export type TaskDevelopment = {
  task_id: string;
  state: string;
  patch_id?: string;
  patch_state?: string;
  execution_state?: string | null;
  error_code?: string | null;
  execution_id: string | null;
  static_qa_state: string | null;
  functional_tests: string;
  functional_qa: TaskFunctionalQA | null;
  functional_qa_blocker?: string | null;
  reviewed_functional_evidence?: boolean;
  artifact?: {worktree_id: string; file_path: string; plan_sha256: string; source_sha256: string | null};
  release_ready: boolean;
};

export type TaskWorkReport = {
  id: string;
  kind: 'reproduction' | 'patch_candidate' | 'local_validation';
  summary: string;
  created_at: string;
  source_revision: string | null;
  task_version: number;
  artifact_sha256: string;
  artifact: { id: string; filename: string } | null;
};
export type MissionTask = {
  functional_qa?: TaskQAStatus | null;
  work_readiness?: string | null;
  owner_issue?: TaskOwnerIssue | null;
  id: string; workspace_id: string; mission_id: string; plan_sha256: string;
  task_key: string; title: string; expected_result: string;
  required_capabilities: string[];
  owner_agent_id: string | null;
  state: 'pending' | 'active' | 'review_ready' | 'reviewed' | 'needs_changes';
  readiness: string; attempts: number; attempt_limit: number; version: number;
  prerequisite_ids: string[]; waiting_for_ids: string[];
  dependency_blockers?: {prerequisite_id: string | null; prerequisite_key?: string; kind: 'advisory' | 'reviewed_document' | 'functional_qa' | null; code: string}[];
  work_reports?: TaskWorkReport[];
  waiting_for_delegated_child_ids: string[];
  delegation_depth?: number; delegation_hop_limit?: number;
  evidence_kind: string | null; evidence_ref_id: string | null;
  evidence_sha256: string | null; review_note: string | null;
  review_level: 'advisory_only' | null;
  consultation_id: string | null; consultation_state: string | null;
  consultation_error?: string | null;
  consultation_run?: {id:string;state:string;version:number;model_calls:ModelCallEvidence[];
    reservation_state:string|null;currency?:BudgetCurrency;reserved_microusd?:number|null;settled_microusd?:number|null;
    reserved_microcredits?:number|null;settled_microcredits?:number|null} | null;
  consultation_count?: number; consultation_limit?: number;
  created_at: string | null;
};
export type TaskInteraction = {
  task_id: string; collaboration_id: string;
  kind: 'delegate' | 'handoff' | 'escalate' | 'report' | null;
  to_agent_id: string | null; request_state: string;
  state: string; child_task_id: string | null; error_code: string | null;
  response: string | null; return_status: string | null;
  child_return: {
    child_task_id: string; evidence_kind: 'consultation' | 'reviewed_document';
    evidence_sha256: string; evidence_ref_id: string;
    review_version: number; receipt_sha256: string; release_ready: false;
    document_revision?: number; child_task_version?: number; generation?: number;
  } | null;
};
export type TaskNativeInputResolution = {
  run_id: string; decision_sha256: string;
  answer: Record<string, string | number | boolean>;
};
export type TaskNativeInputRequest = {
  run_id: string; decision_sha256: string; task_id: string; task_version: number; task_attempt: number;
  question: string;
  answer_schema: Extract<NativeDecision, {kind: 'input_required'}>['answer_schema'];
  output_token_bound: number; model_preset: TaskNativeQuoteRequest['model_preset']; can_answer: boolean;
};
export type TaskReleaseSelection = {
  channel:'sandbox'|'staging';expected_generation:number;release_id:string;manifest_sha256:string;
};
export type TaskConfigurationRelease = {
  schema_version:1;workspace_id:string;channel:'sandbox'|'staging';channel_generation:number;
  channel_event_id:string;release_id:string;manifest_sha256:string;commit_id:string;commit_sha256:string;
  tag:string;agent_revision:ResourceRevisionRef;skill_dependency_sha256:string;
};
export type TaskNativeQuoteRequest = {
  expected_task_version: number; output_tokens: number;
  model_preset: 'default' | 'economy' | 'balanced' | 'vision' | 'tool_use' | 'structured_output';
  input_resolution?: TaskNativeInputResolution;
  release_selection?: TaskReleaseSelection;
  resume_from_run_id?: string;
};
export type TaskNativeQuote = {
  quote_sha256: string; task_version: number; task_attempt: number; agent_id: string;
  parent_task_id: string | null; prompt: string; plan_sha256: string; contract_sha256: string;
  reservation_amount: number; budget_unit: 'USD' | 'codex_credit';
  input_token_bound: number; output_token_bound: number; model_preset: string; model_call_limit: 1;
  resume_from_run_id?: string; resume_checkpoint_sha256?: string; parent_settled_amount?: number;
  configuration_release?: TaskConfigurationRelease | null;
};
export type TaskNativeConfirmation = TaskNativeQuoteRequest & {
  request_id: string; expected_quote_sha256: string; confirm_reservation_amount: number;
  budget_unit: 'USD' | 'codex_credit'; confirm_provider_send: true;
  expected_resume_checkpoint_sha256?: string;
};
export type TaskNativeRun = {
  task_id: string; task_version: number; task_attempt: number; run_id: string;
  turn_id: string; conversation_id: string; state: string; turn_state: string;
  blocker: string | null; quote_sha256: string; reservation_amount: number;
  budget_unit: 'USD' | 'codex_credit'; settlement_state: string;
  response_sha256: string | null; delivery_verified: false;
  decision_kind?: 'input_required' | 'final' | 'plain_text' | null;
  text_delivery?: NativeTextDelivery;
  configuration_release?: TaskConfigurationRelease;
  input_request?: TaskNativeInputRequest | null;
  root_run_id?: string; resume_checkpoint_sha256?: string | null; historical_only?: boolean;
  can_pause?: boolean;
  resume_candidate?: {run_id: string; output_token_bound: number; model_preset: TaskNativeQuoteRequest['model_preset']} | null;
};
export type TaskDispatchStatus = {
  task_id: string; state: string; error_code: string | null;
  consultation_id: string | null; consultation_run_state: string | null;
};

export type MissionTaskEvent = {
  event_kind: string; from_state: string | null; to_state: string;
  review_feedback?: string | null;
  version: number; evidence_sha256: string | null; created_at: string;
};

export type SkillManifest = {
  slug: string; title: string; description: string; instructions: string;
  mode: 'advisory_prompt'; scope: 'consultation'|'conversation'|'planning';
};
export type SkillRevision = {
  id: string; workspace_id: string; slug: string; version: number;
  content_sha256: string; manifest: SkillManifest;
  evaluation_state: 'pending' | 'schema_valid' | 'rejected';
  evaluation: { kind: string; checks: Record<string, boolean>;
    human_review_required: boolean; functional_evaluation: 'not_run' } | null;
};
export type SkillSummary = {
  slug: string; latest_version: number; latest_sha256: string;
  generation: number; revision_id: string | null; active: boolean;
  latest_evaluation_state?: SkillRevision['evaluation_state'];
  active_version?: number | null; active_sha256?: string | null;
};

export type OrgAgent = {
  id: string; workspace_id: string; name: string; role: string;
  capabilities: string[]; skills: string[]; model_profile: string | null;
  enabled: boolean; version: number;
};
export type PublishedContract = {
  revision: ResourceRevisionRef; execution_authority: false; definition: Record<string,unknown>;
};
export type ContractKind = 'model_contract' | 'mcp_catalog';
export type ContractCandidate = {source_id:string;name:string;review:PublishedContract};
export type ResourceRevisionRef = {
  schema_version: 1; workspace_id: string; resource_kind: 'agent' | 'skill' | 'routine' | 'blueprint' | 'evaluation_suite' | 'knowledge_source' | 'memory_note' | 'tool_contract' | 'model_contract' | 'mcp_catalog';
  resource_id: string; revision_id: string; revision_number: number; content_sha256: string;
};
export type RoutineDefinition = {title:string;objective:string;output_contract:string;agent_id:string;model_preset:'default'|'economy'|'balanced'|'structured_output';schedule:{cadence:'daily'|'weekly';zone:string;start_on:string;local_time:string;weekday:number|null};input_tokens:number;output_tokens:number;budget_unit:'USD'|'codex_credit';per_occurrence_limit:number;aggregate_limit:number;max_occurrences:number;confirm_workspace_visibility:true;execution_profile?:'review_only'|'owner_admitted_native_v1'|'automatic_schedule_native_v1';confirm_automatic_provider_send?:boolean};
export type RoutineRecord = {id:string;owner:string;generation:number;latest_version:number;version_sha256:string;title:string;state:string;definition:RoutineDefinition;pins:Record<string,unknown>;execution_ready:false;execution_blocker:string;schedule_preview:{items:{local_date:string;utc:string;local:string}[];skipped_gap_dates:string[];gap_policy:string;fold_policy:string;missed_policy:string;overlap_limit:number;preview_only:true;evaluated_at:string}};
export type RoutineCue = {routine_id:string;generation:number;kind:'accept'|'changes_required'|'pause'|'archive';cue:string;read:boolean;present:boolean};
export type RoutineCuePage = {items:RoutineCue[];next_after:string|null};
export type RoutineEvent = {id:string;routine_id:string;routine_version:number;generation:number;version_sha256:string;kind:string;authority:string;actor:string;note:string|null;created_at:string};
export type RoutineAdmission = {state:string;turn_state?:string;reservation_amount?:number;budget_unit?:'USD'|'codex_credit';blocker:string|null;native_run_recorded?:boolean;delivery_verified?:false;settlement_state?:string;recorded_response_sha256?:string;run_id?:string;turn_id?:string;conversation_id?:string};
export type RoutineOccurrence = {id:string;routine_id:string;routine_version:number;routine_generation:number;version_sha256:string;trigger_kind:'schedule'|'event';source:string;event_id:string;payload_sha256:string;scheduled_at:string|null;created_at:string;state:string;blocker:string|null;admission:RoutineAdmission|null};
export type RoutineOutput = {state:'unavailable'|'eligible'|'pending_review'|'accepted'|'rejected'|'withdrawn';candidate_sha256?:string;response_sha256?:string;call_sha256?:string;size_bytes?:number;text?:string;output_contract?:string;can_prepare:boolean;can_review:boolean;can_withdraw?:boolean;publication_available:boolean;artifact_id?:string;review_authority?:'human_reviewer'|'local_confirmation'|'owner_withdrawal'};
export type RoutineAdmit = {expected_generation:number;expected_version_sha256:string;expected_payload_sha256:string;confirm_reservation_amount:number;budget_unit:'USD'|'codex_credit';confirm_provider_send:true};
export type RoutineBinding = {request_id:string;expected_generation:number;expected_version_sha256:string};
export type ConfigPortableManifest = {format:'agentic-company/config-refs-v1';workspace_id:string;tree:ConfigTree;tree_sha256:string};
export type ConfigImportPreview = {manifest_sha256:string;generation:number;head_commit_id:string|null;protected:boolean;changes:ConfigDelta[]};
export type ConfigGitPreview = ConfigImportPreview & {proof_sha256:string;runtime_activated:false;
  git_source:{commit_sha:string;tree_sha:string;blob_sha:string;path:string;object_format:'sha1'|'sha256';manifest_sha256:string;verification:'git_object_identity_only'}};
export type ConfigReleaseSummary = {id:string;tag:string;manifest_sha256:string;commit_id:string};
export type ConfigReleaseArtifactRef = {artifact_id:string;content_sha256:string};
export type ConfigRelease = {id:string;tag:string;manifest_sha256:string;manifest:{commit_id:string;commit_sha256:string;change_id:string;reviewer:string;review_authority:string;tree:ConfigTree;purpose:string;notes?:string;artifact_refs?:ConfigReleaseArtifactRef[]};runtime_activated:false;created_at:string};
export type RuntimeActivationPreview = {
  last_applied_generation?: number | null;
  preview_sha256: string;
  preview: {
    workspace_id: string; generation: number; release_id: string;
    previous_release_id: string | null; manifest_sha256: string;
    skills: { slug: string; generation: number; before: ResourceRevisionRef; after: ResourceRevisionRef }[];
  };
};
export type ConfigChannel = {channel:'sandbox'|'staging';generation:number;release_id:string|null;runtime_activated:false};
export type ConfigBranch = {name:string;head_commit_id:string|null;generation:number;protected:boolean};
export type ConfigTree = {schema_version:1;workspace_id:string;entries:{path:string;revision:ResourceRevisionRef}[];dependency_lock:{agent_id:string;skill_revision:ResourceRevisionRef}[];resource_dependencies?:{path:string;revision:ResourceRevisionRef}[]};
export type ConfigCommit = {id:string;commit_sha256:string;tree_sha256:string;parents:string[];message:string;tree:ConfigTree};
export type ConfigEvent = {id:string;branch_name:string;generation:number;head_commit_id:string|null;previous_commit_id:string|null;kind:string;created_at:string};
export type ConfigDelta = {path:string;before:ResourceRevisionRef|null;after:ResourceRevisionRef|null;unavailable?:boolean};
export type ConfigPreview = {source:ConfigBranch;target:ConfigBranch;preview_sha256:string;candidate_tree_sha256:string|null;candidate_tree:ConfigTree|null;conflicts:{path:string;base:ResourceRevisionRef|null;source:ResourceRevisionRef|null;target:ResourceRevisionRef|null;unavailable?:boolean}[];blocker:string|null;changes:ConfigDelta[]};
export type RegistryRelease = {id:string;tag:string;manifest_sha256:string;purpose:'validation_candidate'};
export type RegistryCatalogItem = {ref:{kind:string;namespace:string;name:string;version:string;sha256:string};
  revision:ResourceRevisionRef;path:string;title:string;description:string;dependency_paths:string[];visibility:'workspace_private'};
export type RegistryCatalog = {release_id:string;manifest_sha256:string;items:RegistryCatalogItem[];
  execution_authority:false;runtime_activated:false};
export type RegistryInstallPreview = {workspace_id:string;branch:ConfigBranch;release_id:string;release_manifest_sha256:string;
  previous_tree_sha256:string;proposed_tree_sha256:string;preview_sha256:string;resource_paths?:string[];dependency_paths?:string[];
  installable:boolean;runtime_activated:false;changes:ConfigDelta[];affected_paths:string[];
  dependency_changes:{path:string;before:string[];after:string[]}[]};
export type RegistryPackageFormat = 'native'|'agent_skills';
export type RegistrySkillMapping = {archive_sha256:string;manifest_sha256:string;title:string;description:string;
  scope:SkillManifest['scope']};
export type RegistrySkillImport = {slug:string;revision_id:string;revision_version:number;
  native_sha256:string;initial_evaluation_state:'pending';authority:string;runtime_activated:false};
export type RegistrySkillPackage = {id:string;workspace_id:string;archive_sha256:string;manifest_sha256:string;
  size_bytes:number;package_format:RegistryPackageFormat;signer_key_id:string|null;detached_signature_present:boolean;
  execution_authority:false;import?:RegistrySkillImport|null;created_at:string};
export type RegistrySkillPackageDetail = RegistrySkillPackage & {name:string;version:string;license:string;provenance:string;
  files:{path:string;size_bytes:number;sha256:string}[];signature_policy_satisfied:boolean;trusted_signature:boolean};
export type RegistrySkillPreview = {package_id:string;archive_sha256:string;manifest_sha256:string;native_manifest:SkillManifest;
  native_sha256:string;ignored_members:string[];runtime_activated:false;trusted_signature:boolean};
export type ConfigChange = {id:string;source:string;target:string;state:string;version:number;stale:boolean;reason:string;preview_sha256:string;candidate_tree_sha256:string;merge_commit_id:string|null};
export type NativeEvaluationDefinition = {mode:'isolated_preview'|'synthetic_shadow';optional_cases:string[];
  required_external:string[];cohort_percent:number;max_checks:number};
export type NativeEvaluationDecision = {decision:'accepted'|'changes_required';authority:string;note:string;created_at:string};
export type NativeEvaluationSuite = {id:string;name:string;version:number;definition_sha256:string;definition:NativeEvaluationDefinition;engine:string;
  review:NativeEvaluationDecision|null;stopped:boolean;available_for_preview:boolean;created_at:string};
export type NativeEvaluationCheck = {id:string;state:'passed'|'failed'|'not_run';required:boolean;details:Record<string,unknown>};
export type NativeEvaluationSide = {tree_sha256:string;cases:NativeEvaluationCheck[];duration_ms:number;provider_calls:number;external_effects:number};
export type NativeEvaluationRun = {id:string;change_id:string;suite_id:string;receipt_sha256:string;review:NativeEvaluationDecision|null;
  current_evaluation_ready:boolean;created_at:string;runtime_activated:false;receipt:{engine:string;candidate_tree_sha256:string;preview_sha256:string;
    baseline_tree_sha256:string;definition_sha256:string;comparison:{impact:{changed_paths:string[];affected_paths:string[];affected_kinds:string[];
      edges:{source:string;before:string[];after:string[]}[]};selection:{required:string[];cases:string[];excluded_optional:string[];cohort_percent:number};
      results:{baseline:NativeEvaluationSide;candidate:NativeEvaluationSide};required_blockers:string[];regressions:string[];failed_checks:string[];
      gate_passed:boolean;model_quality_measured:false;runtime_conformance_verified:false}}};
export type NativeEvaluationRecheck = {run_id:string;receipt_sha256:string;matches_recorded:boolean;
  comparison:NativeEvaluationRun['receipt']['comparison'];recorded_review_changed:false;runtime_activated:false};
export type ConfigDiscussion = {change_id:string;preview_sha256:string;candidate_tree_sha256:string;
  items:{id:string;author:string;created_at:string;body:string;task:{id:string;mission_id:string|null}|null}[]};
export type ConfigChangeDetail = ConfigChange & {candidate_tree:ConfigTree;changes:ConfigDelta[];review:{decision:string;authority:string;note:string}|null;activated:false};
export type AgentProfileRevision = ResourceRevisionRef & {recorded_at: string; reason: string; current: boolean};
export type SkillHistoryRevision = (ResourceRevisionRef & {available: true; active: boolean; evaluation_state: string})
  | {available: false; revision_number: number; active: false; evaluation_state: string};
export type ResourceDiff = {from: ResourceRevisionRef; to: ResourceRevisionRef;
  changes: {field: string; before: unknown; after: unknown}[]};
export type AgentRevisionDependencies = {agent_revision: ResourceRevisionRef;
  resolution: 'current_not_historical_lock'; items: {slug: string; state: 'active' | 'unavailable'; revision: ResourceRevisionRef | null}[]};
export type OrgTeam = {
  id: string; workspace_id: string; name: string; member_ids: string[];
  template?: { name: string; version: number };
};
export type OrgRelation = {
  id: string; source_id: string; target_id: string;
  kind: 'reports_to' | 'consults' | 'delegates_to' | 'escalates_to' | 'reviews_for' | 'peers';
};
export type OrgTemplateDefinition = {
  name: string; team_name: string;
  roles: { key: string; title: string; capabilities: string[]; skills: string[] }[];
  edges: { source: string; target: string; kind: OrgRelation['kind'] }[];
};
export type OrgTemplate = { id: string; builtin: boolean; version?: number; definition: OrgTemplateDefinition };
export type OrgTemplateImport =
  | { action: 'existing' | 'saved'; template_id: string; version: number }
  | {
    action: 'create' | 'revise';
    version: number;
    definition: OrgTemplateDefinition;
    changes: { field: string; before: unknown; after: unknown }[];
    plan_sha256: string;
  };
export type OrgTemplatePreview = {
  template_id: string;
  version: number;
  team_name: string;
  agents: { key: string; name: string; title: string; capabilities: string[]; skills: string[];
    suggested_model_preset?: string; suggested_guidance?: string; setup_required?: string[] }[];
  relations: { source: string; target: string; kind: OrgRelation['kind'] }[];
  plan_sha256: string;
  conflicts: string[];
  upgrade?: {
    team_id: string;
    from_version: number;
    changes: { field: string; before: unknown; after: unknown;
      action: 'add' | 'update' | 'conflict' | 'already_present' | 'retain_member' }[];
  };
};
export type OrgCollaboration = {
  id: string; mission_id: string | null; parent_id: string | null;
  from_agent_id: string; to_agent_id: string;
  kind: 'consult' | 'delegate' | 'handoff' | 'escalate' | 'report';
  purpose: string; expected_result: string; state: string; response: string | null; hops: number;
};

export type AuthSession = {
  mode: 'local' | 'oidc'; authenticated: boolean; platform_admin?: boolean;
  display_name?: string; identity_id?: string; csrf_token?: string | null; login_url?: string;
};
export type BrowserSession = { id: string; created_at: number | null; expires_at: number };
export type BrowserSessionPage = {
  current: BrowserSession; other_sessions: BrowserSession[]; next_cursor: string | null;
};
let csrfToken: string | null = null;
let sessionPaused = false;
if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
  window.addEventListener('agentic_company:session-expired', invalidateReadContext);
  window.addEventListener('agentic_company:permissions-refresh', invalidatePermissionReads);
}
export function setCSRFToken(value: string | null) { csrfToken = value; sessionPaused = false; }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); this.name = 'ApiError'; }
}
async function request<T>(path: string, init?: RequestInit, binary = false): Promise<T> {
  if (sessionPaused && path !== '/auth/session') throw new ApiError(401, 'Requests are paused until you sign in again. No action was retried.');
  const mutating = !['GET', 'HEAD', 'OPTIONS'].includes(init?.method ?? 'GET');
  if (mutating && typeof window !== 'undefined') window.dispatchEvent(new Event('agentic_company:action-readiness-invalidated'));
  if (mutating && /^\/workspaces\/[^/]+\//.test(path) && !permitsRequest(init?.method ?? 'GET', '/api' + path)) throw new ApiError(403, 'This action is unavailable for your current access. Refresh access before trying again.');
  const contextVersion = readContextVersion();
  let response: Response;
  try { response = await fetch(`/api${path}`, {
    ...init,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json',
      ...(mutating && csrfToken ? { 'X-CSRF-Token': csrfToken } : {}), ...(init?.headers ?? {}) },
  });
  } catch { if(mutating) { forgetPendingReads(); if (typeof window !== 'undefined') window.dispatchEvent(new Event('agentic_company:action-readiness-invalidated')); } throw new ApiError(0, mutating ? 'Connection lost. The operation outcome may be unknown. Refresh saved state before retrying; unsaved text remains in this tab.' : 'Connection unavailable. Refresh to retrieve current state.'); }
  if (mutating) { forgetPendingReads(); if (typeof window !== 'undefined') window.dispatchEvent(new Event('agentic_company:action-readiness-invalidated')); }
  if (!mutating && contextVersion !== readContextVersion()) {
    throw new ApiError(0, 'Access context changed. Refresh to retrieve current state.');
  }
  if (!response.ok) {
    if (response.status === 401) {
      setCSRFToken(null); sessionPaused = true; clearAccess(); window.dispatchEvent(new Event('agentic_company:session-expired'));
    } else if (response.status === 403 && mutating) window.dispatchEvent(new Event('agentic_company:permissions-refresh'));
    let detail = response.status === 401 ? 'Your session expired. Your form remains in this tab; sign in again before retrying.' :
      response.status === 403 ? 'Permission denied. The action was not retried.' :
      response.status === 409 ? 'The saved state changed. Refresh and inspect it before retrying.' : `Request failed (${response.status}). No automatic retry was made.`;
    try { const body = await response.json(); if (typeof body.detail === 'string' && ![401,403].includes(response.status)) detail += ' ' + body.detail; } catch { /* Keep the safe status message. */ }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) return undefined as T;
  const value = (binary ? await response.blob() : await response.json()) as T;
  if ((!mutating || binary) && contextVersion !== readContextVersion()) {
    throw new ApiError(0, 'Access context changed. Refresh to retrieve current state.');
  }
  return value;
}

function metadataRead<T>(path: string): Promise<T> {
  return coalesceRead(path, () => request<T>(path));
}

export type WorkDiscussionComment = {
  id: string; version: number; author_name: string; author_is_current_user: boolean;
  body: string | null; tombstone: boolean; created_at: string; updated_at: string;
  artifact: {id: string; filename: string; sha256: string} | null; reference_unavailable: boolean;
};
export type WorkDiscussionPage = {items: WorkDiscussionComment[]; next_cursor: string | null};
type WorkCommentPayload = {request_id: string; body: string; artifact_id: string | null};

export type WorkSearchResults = {
  coverage: 'bounded';
  task_next_cursor?:string|null;document_next_cursor?:string|null;knowledge_next_cursor?:string|null;task_partial?:boolean;document_partial?:boolean;
  tasks: {id:string; mission_id:string|null; title:string; state:string; version:number}[];
  knowledge: {source_id:string; source_title:string; revision:number; content_sha256:string; start:number; end:number; quote:string}[];
  knowledge_available:boolean;
  documents: {id:string; task_id:string|null; mission_id:string; title:string; filename:string; revision:number; content_sha256:string; artifact_id:string}[];
};
export type ServiceGrant = {id:string;client_id:string;subject:string;service_principal_id:string;audience:string;operation:"workspace.metadata.read"|"project.task.read";project_id:string|null;task_id:string|null;purpose:string;version:number;enabled:boolean;created_at:number;expires_at:number;expired:boolean};
export type ServiceGrantPage = {audience:string;scope:string;token_max_seconds:number;items:ServiceGrant[];next_cursor:string|null};
export type ServiceGrantCreate = {request_id:string;client_id:string;subject:string;operation:ServiceGrant["operation"];project_id:string|null;task_id:string|null;purpose:string;expires_in_seconds:number};
export type ManagedMappingConfig = {issuer:string;version:number;enabled:boolean;rules:unknown[];proposal_sha256:string|null;supported_managed_roles:string[];freshness_seconds:number};
export type ManagedMember = {principal_id:string;source:"managed";manual_role:MemberRole|null;policy_version:number|null;expires_at:number|null;eligible_lease:boolean;blocked:boolean;block_version:number};
export type ManagedMemberPage = {items:ManagedMember[];next_cursor:string|null};
export type IdentityMappingPreviewResult = {version:number;proposal_sha256:string;outcome:"denied"|"conflict"|"matched"|"unmapped";proposed_role:MemberRole|null;matched_rule_indexes:number[];authoritative:false;applied:false};
export type DocumentDecision = 'accepted'|'request_changes'|'rejected';
export type MissionDocument = {id:string;workspace_id:string;mission_id:string;task_id:string|null;turn_id:string|null;run_id:string|null;
  artifact_id:string|null;created_by_current_user:boolean;producer_kind:'native_agent_response';visibility:'workspace'|'private';
  revision:number;title:string;filename:string;media_type:'text/markdown'|'text/plain';content_sha256:string;size_bytes:number;
  review_version:number;availability:'available'|'unavailable';unavailable_reason:string|null;source_manifest_sha256:string|null;
  rework?:{output_id:string;revision:number;content_sha256:string;review_version:number;reviewer:string;unresolved_criteria:string[]}|null;
  latest_review:{review_version:number;decision:DocumentDecision;feedback:string;created_at:string}|null;created_at:string};
export type DocumentPage = {items:MissionDocument[];next_cursor:string|null;partial:boolean};
export type DocumentSource = {turn_id:string;response_sha256:string;size_bytes:number;created_at:string;preview:string;task_delivery?:boolean;task_version?:number;task_attempt?:number};
export type DocumentSourcePage = {items:DocumentSource[];partial:boolean;blocker:string|null};
export type DocumentPreview = {output_id:string;revision:number;sha256:string;media_type:string;size_bytes:number;content:string};
export type DocumentReview = {id:string;review_version:number;expected_revision:number;artifact_sha256:string;decision:DocumentDecision;feedback:string;created_at:string};
export type DocumentCreate = {request_id:string;turn_id:string;expected_response_sha256:string;task_id?:string;expected_task_version?:number;confirm_task_delivery?:boolean;title:string;filename:string;format:'markdown'|'text';visibility:'private'|'workspace';confirm_workspace_visibility:boolean};
export type DocumentReviewCreate = {request_id:string;expected_revision:number;expected_sha256:string;expected_review_version:number;decision:DocumentDecision;feedback:string};
const documentPath = (wid:string,mid:string,id?:string) => `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/documents${id?'/'+encodeURIComponent(id):''}`;
export const api = {
  missionDocuments: (wid:string,mid:string,tid?:string,after?:string) => request<DocumentPage>(documentPath(wid,mid)+'?'+new URLSearchParams({...(tid?{task_id:tid}:{}),...(after?{after}:{})})),
  missionDocument: (wid:string,mid:string,id:string) => request<MissionDocument>(documentPath(wid,mid,id)),
  missionDocumentSources: (wid:string,mid:string,tid?:string) => request<DocumentSourcePage>(documentPath(wid,mid)+'/sources'+(tid?'?task_id='+encodeURIComponent(tid):'')),
  missionDocumentSourcePreview: (wid:string,mid:string,turnId:string,sha:string,tid?:string,taskVersion?:number) =>
    request<{turn_id:string;response_sha256:string;size_bytes:number;content:string}>(documentPath(wid,mid)+'/sources/'+encodeURIComponent(turnId)+'?'+new URLSearchParams({sha256:sha,...(tid?{task_id:tid}:{}),...(taskVersion!==undefined?{expected_task_version:String(taskVersion)}:{})})),
  createMissionDocument: (wid:string,mid:string,body:DocumentCreate) => request<MissionDocument>(documentPath(wid,mid),{method:'POST',body:JSON.stringify(body)}),
  missionDocumentPreview: (wid:string,mid:string,id:string,revision:number,sha:string) => request<DocumentPreview>(documentPath(wid,mid,id)+'/preview?'+new URLSearchParams({revision:String(revision),sha256:sha})),
  missionDocumentReviews: (wid:string,mid:string,id:string) => request<{items:DocumentReview[]}>(documentPath(wid,mid,id)+'/reviews'),
  reviewMissionDocument: (wid:string,mid:string,id:string,body:DocumentReviewCreate) => request<{id:string;review_version:number;decision:DocumentDecision;feedback:string}>(documentPath(wid,mid,id)+'/reviews',{method:'POST',body:JSON.stringify(body)}),

  serviceGrants: (wid:string,after?:string) => request<ServiceGrantPage>(`/workspaces/${encodeURIComponent(wid)}/identity/service-grants${after?"?after="+encodeURIComponent(after):""}`),
  createServiceGrant: (wid:string,payload:ServiceGrantCreate) => request<ServiceGrant>(`/workspaces/${encodeURIComponent(wid)}/identity/service-grants`,{method:"POST",body:JSON.stringify(payload)}),
  revokeServiceGrant: (wid:string,id:string,version:number) => request<ServiceGrant>(`/workspaces/${encodeURIComponent(wid)}/identity/service-grants/${encodeURIComponent(id)}/revoke`,{method:"POST",body:JSON.stringify({expected_version:version})}),
  managedMapping: (wid:string) => request<ManagedMappingConfig>(`/workspaces/${encodeURIComponent(wid)}/identity/managed-mapping`),
  activateManagedMapping: (wid:string,payload:unknown) => request<{version:number;enabled:boolean;requires_new_login:boolean}>(`/workspaces/${encodeURIComponent(wid)}/identity/managed-mapping`,{method:"PUT",body:JSON.stringify(payload)}),
  managedMembers: (wid:string,after?:string) => request<ManagedMemberPage>(`/workspaces/${encodeURIComponent(wid)}/identity/managed-mapping/members${after?"?after="+encodeURIComponent(after):""}`),
  changeManagedMemberBlock: (wid:string,pid:string,payload:{expected_version:number;blocked:boolean}) => request<{version:number;blocked:boolean;requires_new_login:boolean}>(`/workspaces/${encodeURIComponent(wid)}/identity/managed-mapping/members/${encodeURIComponent(pid)}`,{method:"PUT",body:JSON.stringify(payload)}),
  identityMappingConfiguration: (wid:string) => request<{issuer:string;mode:"preview_only";managed_membership_enabled:false}>(`/workspaces/${encodeURIComponent(wid)}/identity/mapping-preview`),
  previewIdentityMapping: (wid:string,payload:unknown) => request<IdentityMappingPreviewResult>(`/workspaces/${encodeURIComponent(wid)}/identity/mapping-preview`,{method:"POST",body:JSON.stringify(payload)}),
  workSearch: (wid:string, query:string, cursors?:{tasks_after?:string;documents_after?:string;knowledge_after?:string}) => request<WorkSearchResults>(`/workspaces/${encodeURIComponent(wid)}/work-search?${new URLSearchParams({q:query,...(cursors?.tasks_after?{tasks_after:cursors.tasks_after}:{}),...(cursors?.documents_after?{documents_after:cursors.documents_after}:{}),...(cursors?.knowledge_after?{knowledge_after:cursors.knowledge_after}:{})})}`),
  workDiscussion: (wid: string, tid: string, after?: string) => request<WorkDiscussionPage>(
    `/workspaces/${encodeURIComponent(wid)}/tasks/${encodeURIComponent(tid)}/discussion${after ? '?after=' + encodeURIComponent(after) : ''}`),
  createWorkComment: (wid: string, tid: string, payload: WorkCommentPayload) => request<WorkDiscussionComment>(
    `/workspaces/${encodeURIComponent(wid)}/tasks/${encodeURIComponent(tid)}/discussion`, {method: 'POST', body: JSON.stringify(payload)}),
  changeWorkComment: (wid: string, tid: string, cid: string, payload: WorkCommentPayload & {expected_version: number; tombstone?: boolean}) =>
    request<WorkDiscussionComment>(`/workspaces/${encodeURIComponent(wid)}/tasks/${encodeURIComponent(tid)}/discussion/${encodeURIComponent(cid)}`,
      {method: 'PUT', body: JSON.stringify(payload)}),

  goals: (wid:string,after?:string,includeArchived=false) => request<{items:Goal[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/goals?include_archived=${includeArchived}${after?'&after='+encodeURIComponent(after):''}`),
  goal: (wid:string,gid:string) => request<Goal>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}`),
  goalMissions: (wid: string, gid: string, after?: string) =>
    request<{ items: GoalMissionSummary[]; next_cursor: string | null }>(
      `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/missions${after ? '?after=' + encodeURIComponent(after) : ''}`),
  createGoalMission: (wid: string, gid: string, objective: string, requestId: string) =>
    request<Mission>(`/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/missions`,
      { method: 'POST', body: JSON.stringify({ objective, request_id: requestId }) }),
  linkGoalMission: (wid: string, gid: string, mid: string) =>
    request<Mission>(`/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/missions/${encodeURIComponent(mid)}`,
      { method: 'PUT' }),
  createGoal: (wid:string,body:{request_id:string;title:string;description:string;metric_name:string;
    metric_unit:string;baseline_value:string;target_value:string;direction:'increase'|'decrease';horizon_on:string}) =>
    request<Goal>(`/workspaces/${encodeURIComponent(wid)}/goals`,{method:'POST',body:JSON.stringify(body)}),
  updateGoalStatus: (wid:string,gid:string,expectedVersion:number,status:Goal['status']) => request<Goal>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/status`,
    {method:'PUT',body:JSON.stringify({expected_version:expectedVersion,status})}),
  goalObservations: (wid:string,gid:string,after?:string) => request<{items:GoalObservation[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/observations${after?'?after='+encodeURIComponent(after):''}`),
  goalObservation: (wid:string,gid:string,id:string) => request<GoalObservation>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/observations/${encodeURIComponent(id)}`),
  goalProgress: (wid:string,gid:string) => request<GoalProgress>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/progress`),
  goalSchedule: (wid:string,gid:string) => request<GoalSchedule|null>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/schedule`),
  saveGoalSchedule: (wid:string,gid:string,body:{expected_version:number;every_days:number;starts_at:string;enabled:boolean}) =>
    request<GoalSchedule>(`/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/schedule`,
      {method:'PUT',body:JSON.stringify(body)}),
  goalCheckIns: (wid:string,gid:string,after?:string) => request<{items:GoalCheckIn[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/schedule/check-ins${after?'?after='+encodeURIComponent(after):''}`),
  reportGoalCheckIn: (wid:string,gid:string,id:string,body:{request_id:string;measured_value:string;evidence_note:string}) =>
    request<GoalObservation>(`/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/schedule/check-ins/${encodeURIComponent(id)}/report`,
      {method:'POST',body:JSON.stringify(body)}),
  goalReviews: (wid:string,gid:string,oid:string,before?:number) => request<{items:GoalReview[];next_cursor:number|null}>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/observations/${encodeURIComponent(oid)}/reviews${before ? '?before='+before : ''}`),
  recordGoalReview: (wid:string,gid:string,oid:string,body:{request_id:string;expected_review_version:number;
    verdict:GoalReview['verdict'];reason:string;citation:GoalCitation|null}) => request<GoalReview>(
    `/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/observations/${encodeURIComponent(oid)}/reviews`,
    {method:'POST',body:JSON.stringify(body)}),
  addGoalObservation: (wid:string,gid:string,body:{request_id:string;measured_value:string;evidence_note:string}) =>
    request<GoalObservation>(`/workspaces/${encodeURIComponent(wid)}/goals/${encodeURIComponent(gid)}/observations`,
      {method:'POST',body:JSON.stringify(body)}),
  projects: (wid:string, after?:string, includeArchived=false) => request<{items:Project[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/projects?include_archived=${includeArchived}${after?'&after='+encodeURIComponent(after):''}`),
  project: (wid:string,pid:string) => request<Project>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}`),
  projectExecution: (wid:string,pid:string) => request<ProjectExecution>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/execution`),
  projectBudget: (wid:string,pid:string,currency:BudgetCurrency='USD') => request<ModelBudget>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/execution/budget${currency==='USD'?'':'?currency=codex_credit'}`),
  setProjectBudget: (wid:string,pid:string,expectedVersion:number,limit:number,currency:BudgetCurrency='USD') => request<ModelBudget>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/execution/budget`,
    {method:'PUT',body:JSON.stringify({expected_version:expectedVersion,[currency==='USD'?'limit_microusd':'limit_microcredits']:limit})}),
  setProjectExecutor: (wid:string,pid:string,actor:string,expectedVersion:number,enabled:boolean) => request<ProjectExecutor>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/execution/executors/${encodeURIComponent(actor)}`,
    {method:'PUT',body:JSON.stringify({expected_version:expectedVersion,enabled})}),
  setProjectCheckout: (wid:string,pid:string,cid:string,expectedVersion:number,enabled:boolean,sha:string) => request<ProjectCheckout>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/execution/checkouts/${encodeURIComponent(cid)}`,
    {method:'PUT',body:JSON.stringify({expected_version:expectedVersion,enabled,expected_sha:sha})}),
  workspaceSites: (wid:string,after?:string) => request<{items:StoreSite[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/sites${after ? '?after='+encodeURIComponent(after) : ''}`),
  linkProjectSite: (wid:string,pid:string,sid:string) => request<{linked:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/sites/${encodeURIComponent(sid)}`, {method:'PUT'}),
  projectSites: (wid:string,pid:string,after?:string) => request<{items:StoreSite[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/sites${after ? '?after='+encodeURIComponent(after) : ''}`),
  externalOperations: (wid:string,pid:string,after?:string) => request<{items:ExternalOperation[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/external-operations${after ? '?after='+encodeURIComponent(after) : ''}`),
  proposeExternalOperation: (wid:string,pid:string,body:ExternalOperationProposal) => request<ExternalOperation>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/external-operations`,
    {method:'POST',body:JSON.stringify(body)}),
  reviewExternalOperation: (wid:string,pid:string,operation:ExternalOperation,action:'approve'|'reconcile') => request<ExternalOperation>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/external-operations/${encodeURIComponent(operation.id)}/${action}`,
    {method:'POST',body:JSON.stringify({expected_version:operation.version,proposal_sha256:operation.proposal_sha256})}),
  operationReviewSurface: (wid:string,pid:string,oid:string) => request<ReviewSurface>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/external-operations/${encodeURIComponent(oid)}/a2ui`),
  prepareOperationReview: (wid:string,pid:string,oid:string,body:ReviewSurfaceAction) => request<PreparedReview>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/external-operations/${encodeURIComponent(oid)}/a2ui/action`,
    {method:'POST',body:JSON.stringify(body)}),
  operationReviewApp: (wid:string,pid:string,oid:string) => request<ReviewAppResource>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/external-operations/${encodeURIComponent(oid)}/review-app-resource`),
  catalogStatus: (wid:string,pid:string,sid:string,eid:string) => request<{status:'configured'|'unconfigured'}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/sites/${encodeURIComponent(sid)}/environments/${encodeURIComponent(eid)}/catalog`),
  inspectCatalog: (wid:string,pid:string,sid:string,eid:string,sku:string,environmentVersion:number,projectVersion:number) => request<CatalogEvidence>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/sites/${encodeURIComponent(sid)}/environments/${encodeURIComponent(eid)}/catalog`,
    {method:'POST',body:JSON.stringify({sku,expected_environment_version:environmentVersion,expected_project_version:projectVersion})}),
  createProject: (wid:string,body:{request_id:string;name:string;description:string}) => request<Project>(
    `/workspaces/${encodeURIComponent(wid)}/projects`,{method:'POST',body:JSON.stringify(body)}),
  updateProject: (wid:string,pid:string,body:{expected_version:number;name:string;description:string;aliases?:string[];status:Project['status']}) => request<Project>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}`,{method:'PUT',body:JSON.stringify(body)}),
  projectWork: (wid:string,pid:string,kind?:'mission'|'task',after?:string) => {
    const query=new URLSearchParams();if(kind&&after)query.set(kind+'_after',after);
    return request<ProjectWork>(`/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/work${query.size?'?'+query:''}`);
  },
  linkProjectTask: (wid:string,pid:string,tid:string) => request<{linked:true}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/tasks/${encodeURIComponent(tid)}`,{method:'PUT'}),
  unlinkProjectTask: (wid:string,pid:string,tid:string) => request<void>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/tasks/${encodeURIComponent(tid)}`,{method:'DELETE'}),
  linkProjectMission: (wid:string,pid:string,mid:string) => request<{linked:true}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/missions/${encodeURIComponent(mid)}`,{method:'PUT'}),
  unlinkProjectMission: (wid:string,pid:string,mid:string) => request<void>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/missions/${encodeURIComponent(mid)}`,{method:'DELETE'}),
  uploadArtifact: (wid:string,file:File,mediaType:AttachmentMedia,requestId:string,visibility:'private'|'workspace') => request<ManagedArtifact>(
    `/workspaces/${encodeURIComponent(wid)}/artifacts?request_id=${encodeURIComponent(requestId)}&filename=${encodeURIComponent(file.name)}&visibility=${visibility}&confirm_workspace_visibility=${visibility==='workspace'}`,
    {method:'POST',headers:{'Content-Type':mediaType},body:file}),
  importTextArtifact: (wid:string,artifactId:string,requestId:string,title:string) => request<KnowledgeSource>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/from-artifact`,
    {method:'POST',body:JSON.stringify({request_id:requestId,artifact_id:artifactId,title})}),
  revokeTextArtifact: (wid:string,artifactId:string) => request<void>(
    `/workspaces/${encodeURIComponent(wid)}/artifacts/${encodeURIComponent(artifactId)}`,{method:'DELETE'}),
  previewReferences: (wid:string,knowledge:KnowledgeHit[],memory:MemoryHit[]) => request<ContextPreview>(
    `/workspaces/${encodeURIComponent(wid)}/context-preview`,{method:'POST',body:JSON.stringify({
      ...referenceClaims(knowledge,memory)})}),
  searchKnowledge: (wid: string, query: string, workspaceOnly = false) => request<{items: KnowledgeHit[]}>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/search?q=${encodeURIComponent(query)}${workspaceOnly ? '&workspace_only=true' : ''}`),
  searchConversationKnowledge: (wid:string,cid:string,query:string) => request<{items:KnowledgeHit[]}>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/knowledge/search?q=${encodeURIComponent(query)}`),
  previewConversationReferences: (wid:string,cid:string,references:SelectedReferences) => request<ContextPreview>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/knowledge/preview`,
    {method:'POST',body:JSON.stringify(referenceClaims(references.knowledge,references.memory))}),
  knowledgeImportJobs: (wid:string) => request<{items:KnowledgeImportJob[]}>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/import-jobs`),
  queueKnowledgeImport: (wid:string,artifactId:string,requestId:string,title:string, replacement?: {target_source_id:string;expected_source_version:number}) => request<KnowledgeImportJob>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/import-jobs`,{method:'POST',
      body:JSON.stringify({artifact_id:artifactId,request_id:requestId,title,...replacement})}),
  cancelKnowledgeImport: (wid:string,jobId:string) => request<KnowledgeImportJob>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/import-jobs/${encodeURIComponent(jobId)}/cancel`,{method:'POST'}),
  verifyKnowledgeCitation: (wid:string,hit:KnowledgeHit) => request<{verified:true;source_id:string;revision:number;quote:string}>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/citations/verify`,{method:'POST',body:JSON.stringify({
      source_id:hit.source_id,revision:hit.revision,content_sha256:hit.content_sha256,
      start:hit.start,end:hit.end,quote:hit.quote})}),
  knowledgeSources: (wid: string, after?: string) => request<{items:KnowledgeSource[];next_cursor:string|null}>(`/workspaces/${encodeURIComponent(wid)}/knowledge/sources${after ? '?after='+encodeURIComponent(after) : ''}`),
  knowledgeSource: (wid: string, sid: string, revision?: number) => request<KnowledgeSource>(`/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}${revision ? '/revisions/'+revision : ''}`),
  createKnowledgeSource: (wid: string, body: {request_id:string;title:string;content:string;format:'text'|'markdown';visibility:'private'|'workspace'}) => request<KnowledgeSource>(`/workspaces/${encodeURIComponent(wid)}/knowledge/sources`,{method:'POST',body:JSON.stringify(body)}),
  reviseKnowledgeSource: (wid: string, sid: string, body: {request_id:string;expected_version:number;content:string}) => request<KnowledgeSource>(`/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/revisions`,{method:'POST',body:JSON.stringify(body)}),
  knowledgeImprovements: (wid:string,sid:string,offset=0) => request<{items:KnowledgeImprovementReceipt[];has_more:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/improvements?offset=${offset}`),
  knowledgeImprovement: (wid:string,sid:string,id:string) => request<KnowledgeImprovement>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/improvements/${encodeURIComponent(id)}`),
  proposeKnowledgeImprovement: (wid:string,sid:string,body:{request_id:string;expected_version:number;
    expected_revision:number;content:string;reason:string;evidence:KnowledgeImprovementProof[]}) => request<{id:string}>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/improvements`,
    {method:'POST',body:JSON.stringify(body)}),
  decideKnowledgeImprovement: (wid:string,sid:string,id:string,action:'apply'|'revert',review_sha256:string) =>
    request<KnowledgeImprovementReceipt>(
      `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/improvements/${encodeURIComponent(id)}/${action}`,
      {method:'POST',body:JSON.stringify({review_sha256,confirm:true})}),
  revokeKnowledgeSource: (wid: string, sid: string, version: number) => request<void>(`/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}?expected_version=${version}`,{method:'DELETE'}),
  exportKnowledgeSource: (wid:string,sid:string,version:number,revision:number) => request<KnowledgeExport>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/export?expected_version=${version}&expected_revision=${revision}`),
  reindexKnowledgeSource: (wid:string,sid:string,version:number,revision:number) => request<{
    source_id:string;source_version:number;indexed_revision:number;content_sha256:string;parser_version:string;chunk_count:number}>(
    `/workspaces/${encodeURIComponent(wid)}/knowledge/sources/${encodeURIComponent(sid)}/reindex`,
    {method:'POST',body:JSON.stringify({expected_version:version,expected_revision:revision})}),
  discoverModels: (wid: string, cid: string, version: number) => request<{items:DiscoveredModel[];listing:string;availability:string;execution_available:boolean}>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/discover-models`,{method:'POST',body:JSON.stringify({expected_connection_version:version})}),
  manualTask: (wid: string, tid: string) => request<ManualTask>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks/${encodeURIComponent(tid)}`),
  manualTaskRelationships: (wid: string, tid: string) => request<ManualTaskRelationships>(
    `/workspaces/${encodeURIComponent(wid)}/manual-tasks/${encodeURIComponent(tid)}/relationships`),
  updateManualTaskRelationships: (wid: string, tid: string, body: {expected_version: number; goal_id: string | null; prerequisite_ids: string[]}) =>
    request<ManualTaskRelationships>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks/${encodeURIComponent(tid)}/relationships`,
      {method: 'PUT', body: JSON.stringify(body)}),
  manualTaskProgress: (wid: string, tid: string, after?: number) => request<{items:ManualTaskProgress[];next_cursor:number|null}>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks/${encodeURIComponent(tid)}/progress${after ? '?after='+after : ''}`),
  reportManualTaskProgress: (wid: string, tid: string, body: {request_id:string;expected_version:number;action:string;note:string}) => request<ManualTask>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks/${encodeURIComponent(tid)}/progress`, {method:'POST',body:JSON.stringify(body)}),
  actionReadiness: (wid: string, action: ActionReadinessAction, scope: ActionReadinessScope = {}) => {
    const params = new URLSearchParams({action});
    for (const [key, value] of Object.entries(scope)) if (value !== undefined && value !== null) params.set(key, String(value));
    return request<ActionReadinessView>(`/workspaces/${encodeURIComponent(wid)}/action-readiness?${params}`);
  },
  compactionSource: (wid:string,cid:string,target:string,firstRecent:string) => request<CompactionSource>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/compaction/${encodeURIComponent(target)}/source/${encodeURIComponent(firstRecent)}`),
  previewCompaction: (wid:string,cid:string,target:string,body:CompactionSelection) => request<CompactionPreview>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/compaction/${encodeURIComponent(target)}/preview`,{method:'POST',body:JSON.stringify(body)}),
  confirmCompaction: (wid:string,cid:string,target:string,body:CompactionSelection & {request_id:string;expected_selection_sha256:string;confirm_current_constraints:true}) => request<CompactionPreview>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/compaction/${encodeURIComponent(target)}`,{method:'POST',body:JSON.stringify(body)}),
  conversationReadiness: (wid: string, cid: string, toolGrantId?: string, turnId?: string, outputTokens?: number, toolGrantIds?: string[], modelPreset?: string, harnessProfile?: HarnessName) => {
    const params = new URLSearchParams();
    if (toolGrantId) params.set('tool_grant_id', toolGrantId);
    for (const id of toolGrantIds ?? []) params.append('tool_grant_ids', id);
    if (turnId) params.set('turn_id', turnId);
    if (outputTokens !== undefined) params.set('output_tokens', String(outputTokens));
    if (modelPreset) params.set('model_preset', modelPreset);
    if (harnessProfile) params.set('harness_profile', harnessProfile);
    const query = params.toString();
    return request<ConversationReadiness>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/readiness${query ? '?' + query : ''}`);
  },
  workspaceInvitations: (wid:string,after?:string) => request<{items:WorkspaceInvitation[];next_cursor:string|null}>(`/workspaces/${encodeURIComponent(wid)}/invitations${after?'?after='+encodeURIComponent(after):''}`),
  createWorkspaceInvitation: (wid:string, body:{request_id:string;subject:string;role:MemberRole;expires_in_seconds:number}) =>
    request<WorkspaceInvitation & {invite_link:string}>(`/workspaces/${encodeURIComponent(wid)}/invitations`,{method:'POST',body:JSON.stringify(body)}),
  revokeWorkspaceInvitation: (wid:string,id:string) => request<WorkspaceInvitation>(`/workspaces/${encodeURIComponent(wid)}/invitations/${encodeURIComponent(id)}/revoke`,{method:'POST'}),
  acceptWorkspaceInvitation: (invitation_id:string,token:string) =>
    request<{workspace_id:string;principal_id:string;role:MemberRole}>('/auth/workspace-invitations/accept',{method:'POST',body:JSON.stringify({invitation_id,token})}),
  workspaceMembers: (wid:string) => request<WorkspaceMember[]>(`/workspaces/${encodeURIComponent(wid)}/members`),
  setWorkspaceMember: (wid:string, subject:string, role:MemberRole) => request<Pick<WorkspaceMember,'principal_id'|'role'>>(
    `/workspaces/${encodeURIComponent(wid)}/members`,{method:'PUT',body:JSON.stringify({subject,role})}),
  removeWorkspaceMember: (wid:string,id:string) => request<void>(
    `/workspaces/${encodeURIComponent(wid)}/members/${encodeURIComponent(id)}`,{method:'DELETE'}),
  workspaceAuditPage: (wid: string, action: string, after?: string) => {
    const query = new URLSearchParams();
    if (action) query.set('action', action);
    if (after) query.set('after', after);
    return request<{items: WorkspaceAudit[]; next_cursor: string | null}>(
      `/workspaces/${encodeURIComponent(wid)}/security-audit/events?${query}`,
    );
  },
  exportWorkspaceAudit: async (wid: string, action: string | null, after?: string) => {
    const context = readContextVersion();
    const path = `/workspaces/${encodeURIComponent(wid)}/security-audit/export`;
    const result = await request<{
      workspace_id: string; request_id: string; exported_at: number; action: string | null;
      limit: number; truncated: boolean; items: WorkspaceAudit[];
    }>(path, {method: 'POST', body: JSON.stringify({action, after})});
    if (context !== readContextVersion() || !permitsRequest('POST', '/api' + path)) {
      throw new ApiError(403, 'Access changed before the audit file could be downloaded.');
    }
    return result;
  },
  protocolStudio: (wid:string) => request<ProtocolStudioSnapshot>(`/workspaces/${encodeURIComponent(wid)}/interop/studio`),
  previewMcpRead: (wid:string,server:McpServer,tool:string) => request<McpReadPreview>(
    `/workspaces/${encodeURIComponent(wid)}/interop/studio/mcp-read-preview`,
    {method:'POST',body:JSON.stringify({server_id:server.id,server_version:server.version,catalog_sha256:server.catalog_sha256,tool_name:tool})}),
  mcpServers: (wid:string) => request<McpServer[]>(`/workspaces/${encodeURIComponent(wid)}/mcp-servers`),
  addMcpServer: (wid:string,name:string,endpoint:string) => request<McpServer>(
    `/workspaces/${encodeURIComponent(wid)}/mcp-servers`,{method:'POST',body:JSON.stringify({name,endpoint})}),
  setMcpState: (wid:string,server:McpServer) => request<McpServer>(
    `/workspaces/${encodeURIComponent(wid)}/mcp-servers/${encodeURIComponent(server.id)}`,
    {method:'PATCH',body:JSON.stringify({enabled:!server.enabled,expected_version:server.version})}),
  discoverMcpTools: (wid:string,server:McpServer) => request<McpServer>(
    `/workspaces/${encodeURIComponent(wid)}/mcp-servers/${encodeURIComponent(server.id)}/discover`,
    {method:'POST',body:JSON.stringify({expected_version:server.version})}),
  retentionReview: (wid:string,id:string,days:number) => request<RetentionReview>(
    `/workspaces/${encodeURIComponent(wid)}/operations/retention/${encodeURIComponent(id)}?older_than_days=${days}`),
  confirmRetention: (wid:string,review:RetentionReview,key:string) => request<{
    workspace_id:string;artifact_id:string;generation:number;request_id:string;review_sha256:string;
    recorded_action:'archive'|'restore';current_status:'active'|'archived';content_sha256:string}>(
    `/workspaces/${encodeURIComponent(wid)}/operations/retention/${encodeURIComponent(review.review.artifact_id)}`,
    {method:'POST',body:JSON.stringify({request_id:key,confirm_action:review.review.action,
      expected_review_sha256:review.review_sha256,older_than_days:review.review.older_than_days})}),
  operationsSnapshot: (wid:string) => request<OperationsSnapshot>(`/workspaces/${encodeURIComponent(wid)}/operations`),
  unknownModelRuns: (wid:string, after?:string) => request<{items:UnknownModelRun[];next_cursor:string|null}>(`/workspaces/${encodeURIComponent(wid)}/model-runs/unknown${after?'?after='+encodeURIComponent(after):''}`),
  researchBrief: (wid:string, cid:string, tid:string) => request<{filename:string;markdown:string;sha256:string}>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/research-brief`),
  closeUnknownModelRun: (wid:string,runId:string,body:{request_id:string;expected_run_version:number;confirm_charge_full_reservation:true}) =>
    request<{run_id:string;state:'unknown';reservation_state:'settled';source:'conservative_declared_max';version:number;created_at:string} & ChargeAmounts>(`/workspaces/${encodeURIComponent(wid)}/model-runs/${encodeURIComponent(runId)}/close-unknown`,{method:'POST',body:JSON.stringify(body)}),
  reconcileUnknownModelRun: (wid:string,runId:string,body:{request_id:string;expected_run_version:number;
    currency:BudgetCurrency;evidence_sha256:string;calls:ReceiptModelCall[];confirm_reviewed_receipt:true}) =>
    request<{source:'operator_reviewed_usage'} & ChargeAmounts>(`/workspaces/${encodeURIComponent(wid)}/model-runs/${encodeURIComponent(runId)}/reconcile-unknown`,{method:'POST',body:JSON.stringify(body)}),
  overviewResources: (wid:string) => metadataRead<OverviewResources>(`/workspaces/${encodeURIComponent(wid)}/overview/resources`),
  assistantSettings: (wid:string) => request<AssistantSettings>(`/workspaces/${encodeURIComponent(wid)}/assistant/settings`),
  updateAssistantSettings: (wid:string, body:{agent_id:string|null;expected_version:number}) =>
    request<AssistantSettings>(`/workspaces/${encodeURIComponent(wid)}/assistant/settings`, {method:'PUT', body:JSON.stringify(body)}),
  submitAssistantRequest: (wid:string, body:{request_id:string; content:string; conversation_id?:string;
    attachments?:MessageAttachmentRef[]; context_project_id?:string; repair_mission_id?:string; expected_repair_plan_sha256?:string; expected_repair_project_id?:string}) =>
    request<{conversation:Conversation; message:ConversationMessage; turn:ConversationTurn; repair_reference?:{id:string;title:string;project_id:string|null;plan_sha256:string|null}|null}>(
      `/workspaces/${encodeURIComponent(wid)}/assistant/requests`,{method:'POST',body:JSON.stringify(body)}),
  assistantActions: (wid:string,tid:string) => request<{items:AssistantAction[];repair_pending?:boolean;task_pending?:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/assistant/turns/${encodeURIComponent(tid)}/actions`),
  assistantActivity: (wid:string,cid:string, signal?:AbortSignal) => request<AssistantActivity>(
    `/workspaces/${encodeURIComponent(wid)}/assistant/conversations/${encodeURIComponent(cid)}/activity`, {signal}),
  applyAssistantAction: (wid:string,tid:string,index:number,proposal_hash:string,
    repair?:{prepare_repair_plan:true;repair_project_id?:string}) => request<{target_id:string;coordination?:string}>(
    `/workspaces/${encodeURIComponent(wid)}/assistant/turns/${encodeURIComponent(tid)}/actions/${index}`,
    {method:'POST',body:JSON.stringify({proposal_hash,...repair})}),
  repairReadiness: (wid:string,mid:string, signal?:AbortSignal) => request<{
    state:string;tasks:{title:string;state:string;owner_name:string|null}[];blockers:string[];progress?:RepairProgress;
  }>(`/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/coordinate`, {signal}),
  coordinateRepair: (wid:string,mid:string,planSha:string,projectId:string) => request<{
    mission_id:string;project_name:string;plan_sha256:string;
    tasks:{title:string;state:string;owner_name:string|null}[];blockers:string[];
  }>(`/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/coordinate`, {
    method:'POST',body:JSON.stringify({expected_plan_sha256:planSha,expected_project_id:projectId}),
  }),
  conversationTurns: (wid: string, cid: string, after?: string, signal?: AbortSignal) => request<{items: ConversationTurn[]; next_cursor: string | null}>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns${after ? '?after=' + encodeURIComponent(after) : ''}`, {signal}),
  inspectConversationRun: (wid:string,cid:string,tid:string) => request<RunInspection>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run`),
  workbenchJobs: (wid:string,cid:string,tid:string) => request<WorkbenchJobList>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/workbench-jobs`),
  workbenchQueue: (wid:string,cid:string,tid:string,body:{request_id:string;grant_id:string;expected_grant_version:number;expected_run_id:string;expected_browser_invocation_id?:string;confirm_offline_runner_transfer:true}) => request<WorkbenchJob>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/workbench-jobs`,{method:'POST',body:JSON.stringify(body)}),
  browserObservation: (wid:string,id:string) => request<{
    workspace_id:string;native_run_id:string;job_id:string;source_sha256:string;manifest_sha256:string;
    receipt_sha256:string;screenshot_sha256:string;generation:string;handoff:string;functional_qa:false;
    untrusted_page:true;observed_at:string;target:string;profile:string;image_id:string;redirect_chain:string[];
    source_landmarks:{ordinal:number;tag:string;ref:string}[];
  }>(`/workspaces/${encodeURIComponent(wid)}/workbench-jobs/${encodeURIComponent(id)}/browser-snapshot`),
  workbenchResult: (wid:string,id:string,body:unknown) => request<WorkbenchJob>(`/workspaces/${encodeURIComponent(wid)}/workbench-jobs/${encodeURIComponent(id)}/result`,{method:'POST',body:JSON.stringify(body)}),
  cancelConversationRun: (wid:string,cid:string,tid:string) => request<ConversationTurn>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/cancel`,
    {method:'POST'}),
  pauseConversationRun: (wid:string,cid:string,tid:string) => request<ConversationTurn>(
    `/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/pause`,
    {method:'POST'}),
  conversationRunHistory: (wid:string,cid:string,tid:string) => request<RunHistory>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/history`),
  conversationRunHistoryEvents: (wid:string,cid:string,tid:string,rid:string,after?:number) => request<RunHistoryEventPage>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/history/${encodeURIComponent(rid)}/events${after?"?after="+after:""}`),
  conversationRunEvents: (wid:string,cid:string,tid:string,after?:number) => request<RunStateEventPage>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/run/events${after?'?after='+after:''}`),
  createConversationTurn: (wid: string, cid: string, body: {request_id: string; message_id: string}) => request<ConversationTurn>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns`, {method:'POST', body:JSON.stringify(body)}),
  startConversationTurn: (wid: string, cid: string, tid: string, body: {expected_capacity_revision:number;expected_price_revision:number;model_preset?:string;expected_model_preset_version?:number;confirm_max_reservation_microusd?:number;confirm_max_reservation_microcredits?:number;output_tokens?:number;expected_context_sha256?:string;expected_test_quote_sha256?:string;confirm_image_manifest_sha256?:string;selected_references?:SelectedReferences;confirm_reference_send?:boolean;tool_grant_id?:string;tool_grant_ids?:string[];harness_profile?:HarnessName;expected_capability_sha256?:string;expected_native_quote_sha256?:string;confirm_workspace_read?:boolean;prepare_repair_plan?:boolean;save_proposed_task?:boolean;start_repair_after_scope?:boolean}) => request<ConversationTurn>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/start`, {method:'POST', body:JSON.stringify({...body,
    selected_references:body.selected_references?referenceClaims(body.selected_references.knowledge,body.selected_references.memory):undefined})}),
  createTaskFromReply: (wid:string,cid:string,tid:string,body:{request_id:string;title:string;expected_result:string;owner_agent_id:null;assign_to_self:true;priority:'normal';due_on:null;confirm_workspace_visibility:true}) => request<ManualTask>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/turns/${encodeURIComponent(tid)}/task`,{method:'POST',body:JSON.stringify(body)}),
  memoryProposals: (wid:string,after?:string) => request<{items:MemoryProposal[];next_cursor:string|null}>(`/workspaces/${encodeURIComponent(wid)}/memory-proposals${after?'?after='+encodeURIComponent(after):''}`),
  proposeMemory: (wid:string,body:{request_id:string;source_turn_id:string;source_response_sha256:string;kind:MemoryNoteKind;start:number;end:number}) =>
    request<MemoryProposal>(`/workspaces/${encodeURIComponent(wid)}/memory-proposals`,{method:'POST',body:JSON.stringify(body)}),
  decideMemoryProposal: (wid:string,id:string,body:MemoryProposalDecision) =>
    request<MemoryProposal>(`/workspaces/${encodeURIComponent(wid)}/memory-proposals/${encodeURIComponent(id)}/decision`,{method:'POST',body:JSON.stringify(body)}),
  memoryStudioGraph: (wid:string,query?:string) => request<MemoryStudioGraph>(`/workspaces/${encodeURIComponent(wid)}/memory-studio/graph${query?'?q='+encodeURIComponent(query):''}`),
  previewMemoryConsolidation: (wid:string,body:MemoryConsolidationSelection) => request<MemoryConsolidationPreview>(
    `/workspaces/${encodeURIComponent(wid)}/memory-studio/consolidation/preview`,{method:'POST',body:JSON.stringify(body)}),
  confirmMemoryConsolidation: (wid:string,body:MemoryConsolidationSelection & {expected_preview_sha256:string;confirm_forget_duplicate:true}) => request<MemoryConsolidationResult>(
    `/workspaces/${encodeURIComponent(wid)}/memory-studio/consolidation/confirm`,{method:'POST',body:JSON.stringify(body)}),
  memoryStudioTimeline: (wid:string,id:string,before?:number) => request<MemoryStudioTimeline>(`/workspaces/${encodeURIComponent(wid)}/memory-studio/${encodeURIComponent(id)}/timeline${before?'?before='+before:''}`),
  memoryStudioDiff: (wid:string,id:string,from:number,to:number) => request<MemoryStudioDiff>(`/workspaces/${encodeURIComponent(wid)}/memory-studio/${encodeURIComponent(id)}/diff?from_revision=${from}&to_revision=${to}`),
  memoryRecords: (wid:string,after?:string) => request<{items:MemoryRecord[];next_cursor:string|null}>(`/workspaces/${encodeURIComponent(wid)}/memory${after?'?after='+encodeURIComponent(after):''}`),
  searchMemory: (wid:string,query:string) => request<{items:MemoryHit[]}>(
    `/workspaces/${encodeURIComponent(wid)}/memory/search?q=${encodeURIComponent(query)}`),
  memoryRecord: (wid:string,id:string,revision?:number) => request<MemoryRecord>(`/workspaces/${encodeURIComponent(wid)}/memory/${encodeURIComponent(id)}${revision?'/revisions/'+revision:''}`),
  previewMemorySummary: (wid:string,body:MemorySummarySelection) => request<MemorySummaryPreview>(
    `/workspaces/${encodeURIComponent(wid)}/memory/summaries/preview`,{method:'POST',body:JSON.stringify(body)}),
  createMemorySummary: (wid:string,body:MemorySummaryConfirmation) => request<MemoryRecord>(
    `/workspaces/${encodeURIComponent(wid)}/memory/summaries`,{method:'POST',body:JSON.stringify(body)}),
  reviseMemorySummary: (wid:string,id:string,body:MemorySummaryConfirmation & {expected_version:number}) => request<MemoryRecord>(
    `/workspaces/${encodeURIComponent(wid)}/memory/summaries/${encodeURIComponent(id)}/revisions`,{method:'POST',body:JSON.stringify(body)}),
  createMemory: (wid:string,body:{request_id:string;kind:MemoryNoteKind;content:string;visibility:MemoryRecord['visibility'];confirm_workspace_visibility:boolean;source_turn_id:string|null;expires_at:string|null}) => request<MemoryRecord>(`/workspaces/${encodeURIComponent(wid)}/memory`,{method:'POST',body:JSON.stringify(body)}),
  reviseMemory: (wid:string,id:string,body:{request_id:string;expected_version:number;content:string;source_turn_id:string|null;expires_at:string|null}) => request<MemoryRecord>(`/workspaces/${encodeURIComponent(wid)}/memory/${encodeURIComponent(id)}/revisions`,{method:'POST',body:JSON.stringify(body)}),
  forgetMemory: (wid:string,id:string,version:number) => request<void>(`/workspaces/${encodeURIComponent(wid)}/memory/${encodeURIComponent(id)}?expected_version=${version}`,{method:'DELETE'}),
  modelPrice: (wid: string, cid: string, pid: string) => request<ModelPrice>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}/pricing`),
  setModelPrice: (wid: string, cid: string, pid: string, body: {expected_revision: number; expected_connection_version: number; expected_model_version: number} & TextModelRates) => request<ModelPrice>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}/pricing`, {method:'PUT', body:JSON.stringify(body)}),
  modelCapacity: (wid:string,cid:string,pid:string) => request<ModelCapacity>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}/capacity`),
  setModelCapacity: (wid:string,cid:string,pid:string,body:{expected_revision:number;expected_connection_version:number;expected_model_version:number;context_tokens:number;output_tokens:number;source_kind:'provider_documented'|'operator_contract'}) => request<ModelCapacity>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}/capacity`,{method:'PUT',body:JSON.stringify(body)}),
  modelBudget: (wid: string, currency:BudgetCurrency='USD') => request<ModelBudget>(`/workspaces/${encodeURIComponent(wid)}/model-connections/budget-policy/current${currency==='USD'?'':'?currency=codex_credit'}`),
  setModelBudget: (wid: string, limit: number, expected_version: number, currency:BudgetCurrency='USD') => request<ModelBudget>(`/workspaces/${encodeURIComponent(wid)}/model-connections/budget-policy/current`, {method:'PUT', body:JSON.stringify({[currency==='USD'?'limit_microusd':'limit_microcredits']:limit, expected_version})}),
  conversations: (wid: string, after?: string, assistant?:boolean) => {
    const query = new URLSearchParams();
    if (after) query.set('after',after);
    if (assistant !== undefined) query.set('assistant',String(assistant));
    return request<{items:Conversation[]; next_cursor:string|null}>(
      `/workspaces/${encodeURIComponent(wid)}/conversations${query.size ? '?' + query : ''}`);
  },
  conversation: (wid: string, cid: string) => request<Conversation>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}`),
  createConversation: (wid: string, body: {request_id: string; title: string; agent_id: string | null; project_id?: string; checkout_id?: string; test_agent_version?:number}) => request<Conversation>(`/workspaces/${encodeURIComponent(wid)}/conversations`, {method:'POST', body:JSON.stringify(body)}),
  conversationMessages: (wid: string, cid: string, after?: number) => request<{items: ConversationMessage[]; next_cursor: number | null}>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/messages${after ? '?after=' + after : ''}`),
  createConversationMessage: (wid: string, cid: string, body: {request_id: string; content: string;attachments?:MessageAttachmentRef[]}) => request<ConversationMessage>(`/workspaces/${encodeURIComponent(wid)}/conversations/${encodeURIComponent(cid)}/messages`, {method:'POST', body:JSON.stringify(body)}),
  agentModelPresets: (wid:string,aid:string) => request<{
    default: {preset_key:'default';model_profile_id:string;model_name:string;model_id:string;profile_version:number;
      connection_id:string;connection_version:number;required_capabilities:string[];enabled:boolean;version:0}|null;
    preset_keys:string[];
    items:{id:string;agent_id:string;preset_key:string;model_profile_id:string;model_name:string;model_id:string;
      profile_version:number;connection_id:string;connection_version:number;required_capabilities:string[];
      enabled:boolean;version:number;execution_available:boolean}[];
  }>(`/workspaces/${encodeURIComponent(wid)}/model-connections/agent-bindings/${encodeURIComponent(aid)}/presets`),
  setAgentModelPreset: (wid:string,aid:string,key:string,body:{expected_version:number;model_profile_id:string;
      expected_model_version:number;expected_connection_version:number;enabled:boolean}) =>
    request(`/workspaces/${encodeURIComponent(wid)}/model-connections/agent-bindings/${encodeURIComponent(aid)}/presets/${encodeURIComponent(key)}`,
      {method:'PUT',body:JSON.stringify(body)}),
  agentModelBinding: (wid: string, aid: string, includeReadiness = false) => request<AgentModelBinding>(
    `/workspaces/${encodeURIComponent(wid)}/model-connections/agent-bindings/${encodeURIComponent(aid)}${includeReadiness ? '?include_consultation_readiness=true' : ''}`),
  updateAgentModelBinding: (wid: string, aid: string, body: {expected_version: number; model_id: string | null; expected_model_version?: number; expected_connection_version?: number}) =>
    request<AgentModelBinding>(`/workspaces/${encodeURIComponent(wid)}/model-connections/agent-bindings/${encodeURIComponent(aid)}`, {method:'PUT', body:JSON.stringify(body)}),
  modelConnections: (wid: string) => request<ModelConnection[]>(`/workspaces/${encodeURIComponent(wid)}/model-connections`),
  createModelConnection: (wid: string, body: {request_id: string; name: string; provider_kind: string; transport: string; base_url: string; api_key: string}) =>
    request<ModelConnection>(`/workspaces/${encodeURIComponent(wid)}/model-connections`, {method: 'POST', body: JSON.stringify(body)}),
  replaceModelConnection: (wid: string, id: string, body: {expected_version: number; name: string; provider_kind: string; transport: string; base_url: string; api_key: string}) =>
    request<ModelConnection>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(id)}`, {method: 'PUT', body: JSON.stringify(body)}),
  setModelConnectionEnabled: (wid: string, id: string, version: number, enabled: boolean) =>
    request<ModelConnection>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(id)}/${enabled ? 'enable' : 'disable'}`,
      {method: 'POST', body: JSON.stringify({expected_version: version})}),
  modelProfiles: (wid: string, cid: string, after?: string) => request<{items: ModelProfile[]; next_cursor: string | null}>(
    `/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models${after ? '?after=' + encodeURIComponent(after) : ''}`),
  createModelProfile: (wid: string, cid: string, body: {request_id: string; expected_connection_version: number; name: string; model_id: string; reasoning_effort: string; timeout_seconds: number; tool_calling_enabled?:boolean; structured_output_enabled?:boolean; image_input_enabled?:boolean}) =>
    request<ModelProfile>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models`, {method:'POST', body:JSON.stringify(body)}),
  updateModelProfile: (wid: string, cid: string, pid: string, body: {expected_version: number; expected_connection_version: number; name: string; reasoning_effort: string; timeout_seconds: number; image_input_enabled?: boolean; tool_calling_enabled?:boolean; structured_output_enabled?:boolean; response_model_id?: string | null}) =>
    request<ModelProfile>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}`, {method:'PUT', body:JSON.stringify(body)}),
  reconfirmModelProfile: (wid: string, cid: string, pid: string, version: number, connectionVersion: number) =>
    request<ModelProfile>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}/reconfirm`, {
      method:'POST', body:JSON.stringify({expected_version:version, expected_connection_version:connectionVersion, confirm:true}),
    }),
  setModelProfileEnabled: (wid: string, cid: string, pid: string, version: number, connectionVersion: number, enabled: boolean) =>
    request<ModelProfile>(`/workspaces/${encodeURIComponent(wid)}/model-connections/${encodeURIComponent(cid)}/models/${encodeURIComponent(pid)}/${enabled ? 'enable' : 'disable'}`,
      {method:'POST', body:JSON.stringify({expected_version:version, expected_connection_version:connectionVersion})}),
  manualTasks: (wid: string, after?: string, filters: ManualTaskFilters = {}) => {
    const params = new URLSearchParams();
    if (after) params.set('after', after);
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
    const query = params.toString();
    return request<{items: ManualTask[]; next_cursor: string | null}>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks${query ? '?' + query : ''}`);
  },
  workInbox: (wid:string, after?:string, filters:WorkInboxFilters = {}, includeSummary = false) => {
    const params = new URLSearchParams();
    if (after) params.set('after', after);
    for (const [key,value] of Object.entries(filters)) if (value) params.set(key,value);
    if (includeSummary && !after) params.set('include_summary', 'true');
    const query = params.toString();
    return metadataRead<WorkInboxPage>(`/workspaces/${encodeURIComponent(wid)}/work-inbox${query?'?'+query:''}`);
  },
  workTags: (wid:string) => request<{items:string[]}>(`/workspaces/${encodeURIComponent(wid)}/work-tags`),
  markTaskAttentionRead: (wid:string, tid:string, cue:string) => request<{cue:string;read:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/work-inbox/${encodeURIComponent(tid)}/attention-read`,
    {method:'PUT',body:JSON.stringify({cue})}),
  taskTags: (wid:string, tid:string) => request<{tags:string[]}>(`/workspaces/${encodeURIComponent(wid)}/work-inbox/${encodeURIComponent(tid)}/tags`),
  addTaskTag: (wid:string, tid:string, label:string) => request<{tags:string[]}>(
    `/workspaces/${encodeURIComponent(wid)}/work-inbox/${encodeURIComponent(tid)}/tags`,
    {method:'PUT',body:JSON.stringify({label})}),
  removeTaskTag: (wid:string, tid:string, label:string) => request<{tags:string[]}>(
    `/workspaces/${encodeURIComponent(wid)}/work-inbox/${encodeURIComponent(tid)}/tags?tag=${encodeURIComponent(label)}`,
    {method:'DELETE'}),
  createManualTask: (wid: string, body: {request_id: string; title: string; expected_result: string; owner_agent_id: string | null; assign_to_self?: boolean; priority?: ManualTask['priority']; due_on?: string | null}) =>
    request<ManualTask>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks`, {method: 'POST', body: JSON.stringify(body)}),
  updateManualTask: (wid: string, tid: string, body: {expected_version: number; title: string; expected_result: string; owner_agent_id: string | null; assign_to_self?: boolean | null; priority?: ManualTask['priority']; due_on?: string | null}) =>
    request<ManualTask>(`/workspaces/${encodeURIComponent(wid)}/manual-tasks/${encodeURIComponent(tid)}`, {method: 'PUT', body: JSON.stringify(body)}),
  capabilities: (wid: string) => request<Capabilities>(`/workspaces/${wid}/capabilities`),
  setup: (wid: string) => request<SetupStatus>(`/workspaces/${wid}/setup`),
  reviews: (wid: string, offset=0) => metadataRead<ReviewInbox>(`/workspaces/${wid}/reviews?offset=${offset}`),
  skillImprovements: (wid: string, offset: number) => request<{items: SkillImprovementSummary[]; has_more: boolean}>(
    `/workspaces/${wid}/skill-improvements?offset=${offset}`),
  skillImprovement: (wid: string, id: string) => request<SkillImprovement>(`/workspaces/${wid}/skill-improvements/${id}`),
  proposeSkillImprovement: (wid: string, body: {
    request_id: string; mission_id: string; task_id: string; feedback_version: number; slug: string; shared_summary: string;
  }) => request<{id: string}>(`/workspaces/${wid}/skill-improvements`, {method: 'POST', body: JSON.stringify(body)}),
  skillEvaluationSuites: (wid:string) => request<{items:SkillEvaluationSuite[]}>(`/workspaces/${encodeURIComponent(wid)}/skill-evaluation-suites`),
  evaluateSkillImprovement: (wid: string, id: string, evaluator_id: string, candidate_sha256: string, suite?:SkillEvaluationSuite) =>
    request<{baseline_turn_id: string; candidate_turn_id: string}>(`/workspaces/${wid}/skill-improvements/${id}/evaluate`, {
      method: 'POST', body: JSON.stringify({evaluator_id, candidate_sha256,...(suite?{suite_id:suite.suite_id,suite_sha256:suite.sha256}:{})}),
    }),
  stageSkillImprovement: (wid:string,id:string,body:SkillImprovementStage) => request<SkillImprovementChange>(`/workspaces/${encodeURIComponent(wid)}/skill-improvements/${encodeURIComponent(id)}/configuration-change`,{method:'POST',body:JSON.stringify(body)}),
  applySkillImprovement: (wid: string, id: string, review_sha256: string) =>
    request<{revision_id: string}>(`/workspaces/${wid}/skill-improvements/${id}/apply`, {
      method: 'POST', body: JSON.stringify({review_sha256, confirm: true}),
    }),
  processImprovements: (wid: string, pid: string) => request<ProcessImprovementReview>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/process-improvements`),
  saveProcessImprovement: (wid: string, pid: string, evidence_sha256: string) => request<ProcessImprovement>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/process-improvements`,
    {method: 'POST', body: JSON.stringify({evidence_sha256})}),
  processEvaluation: (wid:string,pid:string,id:string) => request<ProcessEvaluation & {candidates:ProcessEvaluationMission[]}>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/process-improvements/${encodeURIComponent(id)}/evaluation`),
  scheduleProcessEvaluation: (wid:string,pid:string,id:string,body:{mission_id:string;plan_sha256:string;interval_days:number;max_checks:number;confirm:true}) =>
    request<ProcessEvaluation>(`/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/process-improvements/${encodeURIComponent(id)}/evaluation`,
      {method:'PUT',body:JSON.stringify(body)}),
  stopProcessEvaluation: (wid:string,pid:string,id:string) => request<void>(
    `/workspaces/${encodeURIComponent(wid)}/projects/${encodeURIComponent(pid)}/process-improvements/${encodeURIComponent(id)}/evaluation`,
    {method:'DELETE'}),
  questions: (wid: string, mid: string) => request<PlanQuestions>(`/workspaces/${wid}/missions/${mid}/questions`),
  answerQuestion: (wid: string, mid: string, body: {plan_sha256: string; question_index: number; expected_version: number; answer: string}) => request<PlanQuestions>(`/workspaces/${wid}/missions/${mid}/questions`, {method:'PUT', body:JSON.stringify(body)}),
  missionContracts: (wid:string, mid:string) => request<{items:ReviewedContract[]}>(`/workspaces/${wid}/missions/${mid}/contracts`),
  requestContractChanges: (wid:string, mid:string, rev:ReviewedContract, ids:string[], question:string) =>
    request(`/workspaces/${wid}/missions/${mid}/contracts/${rev.revision}/request-changes`, {method:'POST',
      body:JSON.stringify({expected_contract_sha256:rev.contract_sha256, requirement_ids:ids, question})}),
  confirmContractCoverage: (wid:string, mid:string, rev:ReviewedContract, items:NonNullable<ReviewedContract["coverage"]>) =>
    request(`/workspaces/${wid}/missions/${mid}/contracts/${rev.revision}/coverage`, {method:'POST',
      body:JSON.stringify({expected_contract_sha256:rev.contract_sha256, items})}),
  approveMissionContract: (wid:string, mid:string, rev:ReviewedContract) =>
    request(`/workspaces/${wid}/missions/${mid}/contracts/${rev.revision}/approve`, {method:'POST',
      body:JSON.stringify({expected_contract_sha256:rev.contract_sha256, expected_coverage_sha256:rev.coverage_sha256})}),
  reviseMissionContract: (wid:string, mid:string, rev:ReviewedContract, change:string, contract:ReviewedContract['contract'], requestId:string) =>
    request(`/workspaces/${wid}/missions/${mid}/contracts`, {method:'POST', body:JSON.stringify({request_id:requestId,
      expected_revision:rev.revision, parent_revision:rev.parent_revision, source_plan_sha256:rev.source_plan_sha256, change_summary:change, contract})}),
  planRevisions: (wid: string, mid: string) => request<{items: PlanRevision[]}>(`/workspaces/${wid}/missions/${mid}/plan/revisions`),
  planRevisionQuote: (wid: string, mid: string, agentId: string) => request<PlanRevisionQuote>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/plan/revisions/readiness?agent_id=${encodeURIComponent(agentId)}`),
  revisePlan: (wid: string, mid: string, body: PlanRevisionRequest) => request<Mission>(`/workspaces/${wid}/missions/${mid}/plan/revisions`, {method:'POST', body:JSON.stringify(body)}),
  authSession: () => request<AuthSession>('/auth/session'),
  browserSessions: (after: string | null = null) => request<BrowserSessionPage>(
    '/auth/sessions' + (after ? '?after=' + encodeURIComponent(after) : ''),
  ),
  revokeBrowserSession: (sessionId: string) => request<void>(
    '/auth/sessions/' + encodeURIComponent(sessionId), { method: 'DELETE' },
  ),
  logout: () => { invalidateReadContext(); return request<void>('/auth/logout', { method: 'POST' }); },
  blueprints: () => request<Blueprint[]>('/blueprints'),
  skills: (wid: string) => request<SkillSummary[]>(
    `/workspaces/${encodeURIComponent(wid)}/skills`),
  skillRevisions: (wid: string, slug: string) => request<SkillRevision[]>(
    `/workspaces/${encodeURIComponent(wid)}/skills/${encodeURIComponent(slug)}/revisions`),
  proposeSkill: (wid: string, manifest: SkillManifest, expected_latest_version: number) =>
    request<SkillRevision>(`/workspaces/${encodeURIComponent(wid)}/skills/revisions`, {
      method: 'POST', body: JSON.stringify({ manifest, expected_latest_version }),
    }),
  evaluateSkill: (wid: string, revision: SkillRevision) => request<SkillRevision>(
    `/workspaces/${encodeURIComponent(wid)}/skills/${encodeURIComponent(revision.slug)}/revisions/${encodeURIComponent(revision.id)}/evaluate`,
    { method: 'POST' },
  ),
  activateSkill: (wid: string, revision: SkillRevision, expected_generation: number) =>
    request<{ slug: string; generation: number; active: boolean; revision_id: string }>(
      `/workspaces/${encodeURIComponent(wid)}/skills/${encodeURIComponent(revision.slug)}/activate`,
      { method: 'POST', body: JSON.stringify({
        revision_id: revision.id, content_sha256: revision.content_sha256,
        expected_generation, confirm: true,
      }) },
    ),
  deactivateSkill: (wid: string, slug: string, expected_generation: number) =>
    request<{ slug: string; generation: number; active: boolean; revision_id: null }>(
      `/workspaces/${encodeURIComponent(wid)}/skills/${encodeURIComponent(slug)}/deactivate`,
      { method: 'POST', body: JSON.stringify({ expected_generation, confirm: true }) },
    ),
  skillHistory: (wid: string, slug: string) => request<{
    kind: string; from_revision_id: string | null; to_revision_id: string | null;
    from_generation: number; to_generation: number; timestamp: string;
  }[]>(`/workspaces/${encodeURIComponent(wid)}/skills/${encodeURIComponent(slug)}/history`),
  orgTemplates: (wid: string) => request<OrgTemplate[]>(`/workspaces/${encodeURIComponent(wid)}/organization/templates`),
  orgImportTemplate: (wid: string, portable: unknown, expectedPlanSha256?: string) => request<OrgTemplateImport>(
    `/workspaces/${encodeURIComponent(wid)}/organization/templates`,
    { method: 'POST', body: JSON.stringify({ portable, expected_plan_sha256: expectedPlanSha256 }) },
  ),
  orgPreviewTemplate: (wid: string, templateId: string, upgradeTeamId?: string) => request<OrgTemplatePreview>(
    `/workspaces/${encodeURIComponent(wid)}/organization/templates/${encodeURIComponent(templateId)}/apply`,
    { method: 'POST', body: JSON.stringify({ dry_run: true, upgrade_team_id: upgradeTeamId }) },
  ),
  orgApplyTemplate: (wid: string, templateId: string, expectedPlanSha256?: string, upgradeTeamId?: string) => request<{ team_id: string }>(
    `/workspaces/${encodeURIComponent(wid)}/organization/templates/${encodeURIComponent(templateId)}/apply`,
    { method: 'POST', body: JSON.stringify({ expected_plan_sha256: expectedPlanSha256, upgrade_team_id: upgradeTeamId }) },
  ),
  orgAgents: (wid: string) => metadataRead<OrgAgent[]>(`/workspaces/${encodeURIComponent(wid)}/organization/agents`),
  agentProfileHistory: (wid:string, aid:string, before?:number) => request<{items:AgentProfileRevision[];current_profile_version:number;current_recorded:boolean;next_before_version:number|null}>(
    `/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/revisions${before===undefined?'':'?before_version='+before}`),
  agentProfileRevision: (wid:string, aid:string, version:number) => request<AgentProfileRevision & {definition:Record<string,unknown>}>(
    `/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/revisions/${version}`),
  agentProfileDiff: (wid:string, aid:string, from:number, to:number) => request<ResourceDiff>(
    `/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/revision-diff?from_version=${from}&to_version=${to}`),
  agentRevisionDependencies: (wid:string, aid:string, version:number) => request<AgentRevisionDependencies>(
    `/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/revision-dependencies?version=${version}`),
  skillResourceHistory: (wid:string, slug:string, before?:number) => request<{items:SkillHistoryRevision[];next_before_version:number|null}>(
    `/workspaces/${encodeURIComponent(wid)}/version-control/skills/${encodeURIComponent(slug)}/revisions${before===undefined?'':'?before_version='+before}`),
  skillResourceDiff: (wid:string, slug:string, from:string, to:string) => request<ResourceDiff>(
    `/workspaces/${encodeURIComponent(wid)}/version-control/skills/${encodeURIComponent(slug)}/revision-diff?${new URLSearchParams({from_revision:from,to_revision:to})}`),
  routines: (wid:string,before?:string) => request<{items:RoutineRecord[];next_before:string|null}>(`/workspaces/${encodeURIComponent(wid)}/routines${before?'?before='+encodeURIComponent(before):''}`),
  routinePreferences: (wid:string) => request<{generation:number;show_optional:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/attention-preferences`),
  saveRoutinePreferences: (wid:string,expected_generation:number,show_optional:boolean) =>
    request<{generation:number;show_optional:boolean}>(`/workspaces/${encodeURIComponent(wid)}/attention-preferences`,
      {method:'PUT',body:JSON.stringify({expected_generation,show_optional})}),
  routineAttention: (wid:string,after?:string) => request<RoutineCuePage>(
    `/workspaces/${encodeURIComponent(wid)}/routine-attention?limit=20${after?'&after='+encodeURIComponent(after):''}`),
  readRoutineCue: (wid:string,rid:string,cue:string) => request<{cue:string;read:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/routine-attention/${encodeURIComponent(rid)}/read`,
    {method:'PUT',body:JSON.stringify({cue})}),
  routine: (wid:string,id:string) => request<RoutineRecord>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}`),
  routineVersion: (wid:string,id:string,version:number) => request<{version:number;definition:RoutineDefinition;pins:Record<string,unknown>;content_sha256:string}>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/versions/${version}`),
  routineEvents: (wid:string,id:string,before?:number) => request<{items:RoutineEvent[];next_before:number|null}>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/events${before===undefined?'':'?before='+before}`),
  routineCreate: (wid:string,body:{request_id:string;definition:RoutineDefinition}) => request<RoutineEvent>(`/workspaces/${encodeURIComponent(wid)}/routines`,{method:'POST',body:JSON.stringify(body)}),
  routineRevise: (wid:string,id:string,body:RoutineBinding&{definition:RoutineDefinition}) => request<RoutineEvent>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/versions`,{method:'POST',body:JSON.stringify(body)}),
  routineReview: (wid:string,id:string,body:RoutineBinding&{decision:'accepted'|'changes_required';note:string}) => request<RoutineEvent>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/review`,{method:'POST',body:JSON.stringify(body)}),
  routineOccurrences: (wid:string,id:string,after?:string) => request<{items:RoutineOccurrence[];truncated:boolean}>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences${after ? `?after=${encodeURIComponent(after)}` : ''}`),
  routineMaterialize: (wid:string,id:string,body:Pick<RoutineBinding,'expected_generation'|'expected_version_sha256'>) => request<RoutineOccurrence>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences/materialize`,{method:'POST',body:JSON.stringify(body)}),
  routineOutput: (wid:string,id:string,occurrence:string) => request<RoutineOutput>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences/${encodeURIComponent(occurrence)}/output`),
  routinePrepareOutput: (wid:string,id:string,occurrence:string,body:{expected_candidate_sha256:string;confirm_review_share:true}) => request<RoutineOutput>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences/${encodeURIComponent(occurrence)}/output/prepare`,{method:'POST',body:JSON.stringify(body)}),
  routineDecideOutput: (wid:string,id:string,occurrence:string,body:{expected_candidate_sha256:string;decision:'accepted'|'rejected';note:string;confirm_workspace_publication:boolean}) => request<RoutineOutput>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences/${encodeURIComponent(occurrence)}/output/decision`,{method:'POST',body:JSON.stringify(body)}),
  routineWithdrawOutput: (wid:string,id:string,occurrence:string,body:{expected_candidate_sha256:string;confirm_withdrawal:true}) => request<RoutineOutput>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences/${encodeURIComponent(occurrence)}/output/withdraw`,{method:'POST',body:JSON.stringify(body)}),
  routineAdmit: (wid:string,id:string,occurrence:string,body:RoutineAdmit) => request<RoutineAdmission>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/occurrences/${encodeURIComponent(occurrence)}/admit`,{method:'POST',body:JSON.stringify(body)}),
  routineTransition: (wid:string,id:string,kind:'pause'|'archive',body:RoutineBinding&{note:string}) => request<RoutineEvent>(`/workspaces/${encodeURIComponent(wid)}/routines/${encodeURIComponent(id)}/${kind}`,{method:'POST',body:JSON.stringify(body)}),
  configBranches: (wid:string) => request<{items:ConfigBranch[];initialized:boolean;partial:boolean}>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches`),
  configInitialize: (wid:string, request_id:string) => request<ConfigEvent>(`/workspaces/${encodeURIComponent(wid)}/version-control/initialize`, {method:'POST',body:JSON.stringify({request_id})}),
  configBranchCreate: (wid:string, body:{request_id:string;name:string;source:string;expected_source_generation:number;expected_source_head:string|null}) => request<ConfigEvent>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches`, {method:'POST',body:JSON.stringify(body)}),
  configHistory: (wid:string,name:string,before?:number) => request<{branch:ConfigBranch;items:ConfigEvent[];next_before:number|null}>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches/${encodeURIComponent(name)}/history${before===undefined?'':'?before='+before}`),
  configCommit: (wid:string,name:string,body:{request_id:string;expected_generation:number;expected_head:string|null;message:string;entries:ResourceRevisionRef[]}) => request<ConfigEvent>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches/${encodeURIComponent(name)}/commits`, {method:'POST',body:JSON.stringify(body)}),
  configCommitDetail: (wid:string,id:string) => request<ConfigCommit>(`/workspaces/${encodeURIComponent(wid)}/version-control/commits/${encodeURIComponent(id)}`),
  contractCandidates: (wid:string, page?:{source_kind:ContractKind;after:string}) =>
    request<{items:ContractCandidate[];truncated:boolean;continuations?:Partial<Record<ContractKind,string>>}>(
      `/workspaces/${encodeURIComponent(wid)}/version-control/contract-candidates${page?'?'+new URLSearchParams(page):''}`),
  olderPublications: (wid:string,before:string) => request<{items:PublishedContract[];more:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/version-control/contract-publications?before=${encodeURIComponent(before)}`),
  publishContract: (wid:string,item:ContractCandidate) => request<PublishedContract>(
    `/workspaces/${encodeURIComponent(wid)}/version-control/contract-publications`,{method:'POST',body:JSON.stringify({
      source_id:item.source_id,kind:item.review.revision.resource_kind,version:item.review.revision.revision_number,
      expected_sha256:item.review.revision.content_sha256})}),
  configExtendedResources: (wid:string) => request<{items:ResourceRevisionRef[];truncated:boolean;
    published_contracts?:PublishedContract[];
    tool_contract_reviews?:{revision:ResourceRevisionRef;execution_authority:false;
      definition:{spec:{key:string;scope:string;effect:'read';timeout_seconds:number;credential_required:boolean};
        function_schema:{function:{description:string;parameters:unknown}}}}[]}>(`/workspaces/${encodeURIComponent(wid)}/version-control/extended-resources`),
  configPortable: (wid:string,id:string) => request<{manifest:ConfigPortableManifest;manifest_sha256:string}>(`/workspaces/${encodeURIComponent(wid)}/version-control/commits/${encodeURIComponent(id)}/portable`),
  configGitPreview: (wid:string,name:string,proof:unknown) => request<ConfigGitPreview>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches/${encodeURIComponent(name)}/git-import-preview`,{method:'POST',body:JSON.stringify(proof)}),
  configGitImport: (wid:string,name:string,body:{request_id:string;proof:unknown;expected_proof_sha256:string;expected_generation:number;expected_head:string|null;message:string}) => request<ConfigEvent>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches/${encodeURIComponent(name)}/git-import`,{method:'POST',body:JSON.stringify(body)}),
  configImportPreview: (wid:string,name:string,manifest:ConfigPortableManifest) => request<ConfigImportPreview>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches/${encodeURIComponent(name)}/import-preview`,{method:'POST',body:JSON.stringify(manifest)}),
  configImport: (wid:string,name:string,body:{request_id:string;manifest:ConfigPortableManifest;expected_manifest_sha256:string;expected_generation:number;expected_head:string|null;message:string}) => request<ConfigEvent>(`/workspaces/${encodeURIComponent(wid)}/version-control/branches/${encodeURIComponent(name)}/import`,{method:'POST',body:JSON.stringify(body)}),
  registryReleases: (wid:string,after?:string) => request<{items:RegistryRelease[];next_cursor:string|null;execution_authority:false}>(
    `/workspaces/${encodeURIComponent(wid)}/registry/releases${after?'?after='+encodeURIComponent(after):''}`),
  registryCatalog: (wid:string,release:string) => request<RegistryCatalog>(
    `/workspaces/${encodeURIComponent(wid)}/registry/releases/${encodeURIComponent(release)}`),
  registryInstallPreview: (wid:string,branch:string,release:string,paths:string[]) => {
    const params=new URLSearchParams({release_id:release});
    paths.forEach(path=>params.append('resource_paths',path));
    return request<RegistryInstallPreview>(`/workspaces/${encodeURIComponent(wid)}/registry/branches/${encodeURIComponent(branch)}/install-preview?${params}`);
  },
  registryInstall: (wid:string,preview:RegistryInstallPreview,requestId:string) => request<{event:ConfigEvent;runtime_activated:false}>(
    `/workspaces/${encodeURIComponent(wid)}/registry/branches/${encodeURIComponent(preview.branch.name)}/install`,
    {method:'POST',body:JSON.stringify({request_id:requestId,release_id:preview.release_id,
      expected_preview_sha256:preview.preview_sha256,expected_generation:preview.branch.generation,
      expected_head:preview.branch.head_commit_id,resource_paths:preview.resource_paths,confirm:true})}),
  registryPackages: (wid:string,after?:string) => request<{items:RegistrySkillPackage[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/registry/skill-packages${after?'?after='+encodeURIComponent(after):''}`),
  registryPackage: (wid:string,id:string) => request<RegistrySkillPackageDetail>(
    `/workspaces/${encodeURIComponent(wid)}/registry/skill-packages/${encodeURIComponent(id)}`),
  registryUpload: (wid:string,file:Blob,format:RegistryPackageFormat,sha:string,requestId:string,signature?:{key:string;value:string}) =>
    request<RegistrySkillPackage>(`/workspaces/${encodeURIComponent(wid)}/registry/skill-packages?${new URLSearchParams({
      request_id:requestId,package_format:format,expected_sha256:sha})}`,
      {method:'POST',body:file,headers:{'Content-Type':'application/zip',
        ...(signature?{'X-Skill-Signer-Key-Id':signature.key,'X-Skill-Detached-Signature':signature.value}:{})}}),
  registrySkillPreview: (wid:string,id:string,body:RegistrySkillMapping) => request<RegistrySkillPreview>(
    `/workspaces/${encodeURIComponent(wid)}/registry/skill-packages/${encodeURIComponent(id)}/preview`,
    {method:'POST',body:JSON.stringify(body)}),
  registrySkillImport: (wid:string,id:string,body:RegistrySkillMapping,sha:string,previousVersion:number,requestId:string) =>
    request<RegistrySkillImport>(`/workspaces/${encodeURIComponent(wid)}/registry/skill-packages/${encodeURIComponent(id)}/import`,
      {method:'POST',body:JSON.stringify({...body,native_sha256:sha,request_id:requestId,expected_latest_version:previousVersion,
        confirm_reviewed_advisory_only:true})}),
  registrySkillExport: (wid:string,revision:SkillRevision,format:RegistryPackageFormat,license:string,provenance:string) =>
    request<Blob>(`/workspaces/${encodeURIComponent(wid)}/registry/skill-packages/export`,
      {method:'POST',body:JSON.stringify({slug:revision.slug,revision_id:revision.id,content_sha256:revision.content_sha256,
        package_format:format,license,provenance,confirm_selected_content:true})},true),
  configReleases: (wid:string,before?:string) => request<{items:ConfigReleaseSummary[];truncated:boolean}>(`/workspaces/${encodeURIComponent(wid)}/version-control/releases${before?'?before='+encodeURIComponent(before):''}`),
  configRelease: (wid:string,id:string) => request<ConfigRelease>(`/workspaces/${encodeURIComponent(wid)}/version-control/releases/${encodeURIComponent(id)}`),
  configPublish: (wid:string,body:{request_id:string;tag:string;change_id:string;commit_id:string;expected_commit_sha256:string;notes?:string;artifact_refs?:ConfigReleaseArtifactRef[]}) => request<ConfigRelease>(`/workspaces/${encodeURIComponent(wid)}/version-control/releases`,{method:'POST',body:JSON.stringify(body)}),
  configChannel: (wid:string,channel:'sandbox'|'staging') => request<ConfigChannel>(`/workspaces/${encodeURIComponent(wid)}/version-control/channels/${channel}`),
  configRuntimePreview: (wid:string, rid:string) =>
    request<RuntimeActivationPreview>(`/workspaces/${encodeURIComponent(wid)}/version-control/releases/${encodeURIComponent(rid)}/activation-preview`),
  configActivateRuntime: (wid:string, rid:string, body:{request_id:string;expected_preview_sha256:string;confirm_workspace_activation:true}) =>
    request<RuntimeActivationPreview & {generation:number;release_id:string;request_id:string}>(`/workspaces/${encodeURIComponent(wid)}/version-control/releases/${encodeURIComponent(rid)}/activate`,{method:'POST',body:JSON.stringify(body)}),
  configSelectChannel: (wid:string,channel:'sandbox'|'staging',body:{request_id:string;release_id:string;manifest_sha256:string;expected_generation:number}) => request<ConfigChannel>(`/workspaces/${encodeURIComponent(wid)}/version-control/channels/${channel}`,{method:'POST',body:JSON.stringify(body)}),
  configPreview: (wid:string,source:string,target:string) => request<ConfigPreview>(`/workspaces/${encodeURIComponent(wid)}/version-control/merge-preview?${new URLSearchParams({source,target})}`),
  evaluationSuites: (wid:string,after?:string) => request<{items:NativeEvaluationSuite[];next_cursor:string|null;evaluated_changes_required:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/evaluation/suites${after?'?after='+encodeURIComponent(after):''}`),
  createEvaluationSuite: (wid:string,body:{request_id:string;name:string;expected_latest_version:number;definition:NativeEvaluationDefinition}) =>
    request<NativeEvaluationSuite>(`/workspaces/${encodeURIComponent(wid)}/evaluation/suites`,{method:'POST',body:JSON.stringify(body)}),
  reviewEvaluationSuite: (wid:string,sid:string,body:{request_id:string;definition_sha256:string;decision:'accepted'|'changes_required';note:string}) =>
    request<NativeEvaluationDecision>(`/workspaces/${encodeURIComponent(wid)}/evaluation/suites/${encodeURIComponent(sid)}/review`,{method:'POST',body:JSON.stringify(body)}),
  stopEvaluationSuite: (wid:string,sid:string,body:{request_id:string;definition_sha256:string;reason:string;confirm:true}) =>
    request<{suite_id:string;stopped:true}>(`/workspaces/${encodeURIComponent(wid)}/evaluation/suites/${encodeURIComponent(sid)}/stop`,{method:'POST',body:JSON.stringify(body)}),
  changeEvaluation: (wid:string,cid:string) => request<{evaluation:NativeEvaluationRun|null;evaluated_changes_required:boolean}>(
    `/workspaces/${encodeURIComponent(wid)}/evaluation/changes/${encodeURIComponent(cid)}`),
  runEvaluation: (wid:string,body:{request_id:string;suite_id:string;definition_sha256:string;change_id:string;expected_version:number;
    expected_preview_sha256:string;expected_candidate_tree_sha256:string;confirm_isolated_preview:true}) =>
    request<NativeEvaluationRun>(`/workspaces/${encodeURIComponent(wid)}/evaluation/runs`,{method:'POST',body:JSON.stringify(body)}),
  reviewEvaluation: (wid:string,rid:string,body:{request_id:string;receipt_sha256:string;decision:'accepted'|'changes_required';note:string}) =>
    request<NativeEvaluationDecision>(`/workspaces/${encodeURIComponent(wid)}/evaluation/runs/${encodeURIComponent(rid)}/review`,{method:'POST',body:JSON.stringify(body)}),
  recheckEvaluation: (wid:string,rid:string,body:{receipt_sha256:string;expected_version:number;expected_preview_sha256:string;
    expected_candidate_tree_sha256:string;confirm_isolated_preview:true}) =>
    request<NativeEvaluationRecheck>(`/workspaces/${encodeURIComponent(wid)}/evaluation/runs/${encodeURIComponent(rid)}/recheck`,{method:'POST',body:JSON.stringify(body)}),
  evaluationHistory: (wid:string,after?:string) => request<{items:NativeEvaluationRun[];next_cursor:string|null}>(
    `/workspaces/${encodeURIComponent(wid)}/evaluation/runs${after?'?after='+encodeURIComponent(after):''}`),
  configChanges: (wid:string,before?:string) => request<{items:ConfigChange[];next_before:string|null}>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes${before?'?before='+encodeURIComponent(before):''}`),
  configComments: (wid:string,id:string) => request<ConfigDiscussion>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes/${encodeURIComponent(id)}/comments`),
  configComment: (wid:string,id:string,body:{request_id:string;expected_version:number;expected_preview_sha256:string;expected_candidate_tree_sha256:string;task_id:string|null;body:string}) =>
    request<{id:string;change_id:string;preview_sha256:string}>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes/${encodeURIComponent(id)}/comments`,{method:'POST',body:JSON.stringify(body)}),
  configChangeDetail: (wid:string,id:string) => request<ConfigChangeDetail>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes/${encodeURIComponent(id)}`),
  configOpenChange: (wid:string,body:{request_id:string;source:string;target:string;expected_preview_sha256:string;reason:string}) => request<ConfigChangeDetail>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes`,{method:'POST',body:JSON.stringify(body)}),
  configReview: (wid:string,id:string,body:{request_id:string;expected_version:number;expected_preview_sha256:string;expected_candidate_tree_sha256:string;decision:'accepted'|'changes_required';note:string}) => request<{decision:string}>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes/${encodeURIComponent(id)}/review`,{method:'POST',body:JSON.stringify(body)}),
  configMerge: (wid:string,id:string,body:{request_id:string;expected_version:number;expected_preview_sha256:string;expected_candidate_tree_sha256:string;confirm:true}) => request<ConfigEvent>(`/workspaces/${encodeURIComponent(wid)}/version-control/changes/${encodeURIComponent(id)}/merge`,{method:'POST',body:JSON.stringify(body)}),
  toolCatalog: (wid:string) => request<{items:ToolSpec[]}>(`/workspaces/${encodeURIComponent(wid)}/tool-catalog`),
  toolGrants: (wid:string,aid:string) => request<{items:ToolGrant[]}>(`/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/tool-grants`),
  agentKnowledgePolicy: (wid:string,aid:string,projectId:string) => request<AgentKnowledgePolicyView>(
    `/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/knowledge-policy${projectId?'?project_id='+encodeURIComponent(projectId):''}`),
  saveAgentKnowledgePolicy: (wid:string,aid:string,projectId:string,body:AgentKnowledgePolicy&{expected_revision:number}) =>
    request<AgentKnowledgePolicyView>(
      `/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/knowledge-policy${projectId?'?project_id='+encodeURIComponent(projectId):''}`,
      {method:'PUT',body:JSON.stringify(body)}),
  createToolGrant: (wid:string,aid:string,body:{request_id:string;tool_key:ReadToolKey;max_calls:number;expires_in_minutes:number;confirm_workspace_data_to_agent:true;approved_url?:string;approved_checkout_id?:string;expected_checkout_sha?:string;knowledge_scope?:KnowledgeReadScope;catalog_target?:CatalogToolTarget}) =>
    request<ToolGrant>(`/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/tool-grants`,{method:'POST',body:JSON.stringify(body)}),
  revokeToolGrant: (wid:string,aid:string,gid:string,expected_version:number) =>
    request<ToolGrant>(`/workspaces/${encodeURIComponent(wid)}/organization/agents/${encodeURIComponent(aid)}/tool-grants/${encodeURIComponent(gid)}/revoke`,{method:'POST',body:JSON.stringify({expected_version})}),
  orgCreateAgent: (wid: string, name: string, role: string, skills: string[] = []) => request<OrgAgent>(
    `/workspaces/${encodeURIComponent(wid)}/organization/agents`,
    { method: 'POST', body: JSON.stringify({ name, role, skills }) },
  ),
  orgTeams: (wid: string) => metadataRead<OrgTeam[]>(`/workspaces/${encodeURIComponent(wid)}/organization/teams`),
  orgRelations: (wid: string) => metadataRead<OrgRelation[]>(`/workspaces/${encodeURIComponent(wid)}/organization/relations`),
  orgAddRelation: (wid: string, source_id: string, target_id: string, kind: OrgRelation['kind']) =>
    request<OrgRelation>(`/workspaces/${encodeURIComponent(wid)}/organization/relations`,
      { method: 'POST', body: JSON.stringify({ source_id, target_id, kind }) }),
  orgRemoveRelation: (wid: string, relationId: string) =>
    request<void>(`/workspaces/${encodeURIComponent(wid)}/organization/relations/${encodeURIComponent(relationId)}`,
      { method: 'DELETE' }),
  orgCollaborations: (wid: string) =>
    request<OrgCollaboration[]>(`/workspaces/${encodeURIComponent(wid)}/organization/collaborations`),
  retrySpecialistConsultation: (wid: string, cid: string) =>
    request<{ collaboration_id: string; state: string; attempts: number }>(
      `/workspaces/${encodeURIComponent(wid)}/organization/collaborations/${encodeURIComponent(cid)}/retry`,
      { method: 'POST' },
    ),
  stopSpecialistConsultation: (wid: string, cid: string) =>
    request<{ collaboration_id: string; state: 'cancelled'; attempts: number }>(
      `/workspaces/${encodeURIComponent(wid)}/organization/collaborations/${encodeURIComponent(cid)}/stop`,
      { method: 'POST' },
    ),
  orgCreateCollaboration: (
    wid: string, from_agent_id: string, to_agent_id: string,
    kind: OrgCollaboration['kind'], purpose: string, expected_result: string,
    mission_id: string | null,
  ) => request<OrgCollaboration>(
    `/workspaces/${encodeURIComponent(wid)}/organization/collaborations`,
    { method: 'POST', body: JSON.stringify({
      request_key: crypto.randomUUID().replaceAll('-', ''), from_agent_id, to_agent_id,
      kind, purpose, expected_result, mission_id,
    }) },
  ),
  orgAutoConsult: (
    wid: string, from_agent_id: string, required_capabilities: string[],
    purpose: string, expected_result: string, mission_id: string | null,
  ) => request<OrgCollaboration>(
    `/workspaces/${encodeURIComponent(wid)}/organization/collaborations/auto-consult`,
    { method: 'POST', body: JSON.stringify({
      request_key: crypto.randomUUID().replaceAll('-', ''),
      from_agent_id, required_capabilities, purpose, expected_result, mission_id,
    }) },
  ),
  orgAssignMission: (wid: string, mid: string, agent_id: string) =>
    request<{ mission_id: string; agent_id: string }>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/owner`,
      { method: 'POST', body: JSON.stringify({ agent_id }) },
    ),

  taskDevelopment: (wid: string, mid: string, tid: string) =>
    request<TaskDevelopment | null>(`/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/develop`),
  taskFunctionalQA: (wid: string, mid: string, tid: string) =>
    request<TaskFunctionalQA | null>(`/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/functional-qa`),
  queueTaskFunctionalQA: (wid: string, mid: string, tid: string, version: number) =>
    request<TaskFunctionalQA>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/functional-qa`,
      { method: 'POST', body: JSON.stringify({ expected_version: version, confirm: true }) },
    ),
  reviewTaskFunctionalQA: (wid: string, mid: string, tid: string, body: {
    job_id: string; evidence_run_id: string; expected_version: number;
    verdict: 'accepted' | 'changes_required'; note: string; confirm: true;
  }) => request<TaskFunctionalQA>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/functional-qa/review`,
    { method: 'POST', body: JSON.stringify(body) },
  ),
  missionTasks: (wid: string, mid: string) => request<MissionTask[]>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks`),
  recordTaskWork: (wid: string, mid: string, tid: string, body: {
    request_id: string; expected_plan_sha256: string; expected_version: number;
    kind: TaskWorkReport['kind']; summary: string; source_revision?: string;
    artifact_id: string; artifact_sha256: string;
  }) => request<TaskWorkReport>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/work-reports`,
    { method: 'POST', body: JSON.stringify(body) }),
  materializeMissionTasks: (wid: string, mid: string) => request<MissionTask[]>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/from-plan`,
    { method: 'POST', body: JSON.stringify({ confirm: true }) },
  ),
  createMissionTask: (wid: string, mid: string, body: {
    task_key: string; title: string; expected_result: string;
    owner_agent_id?: string | null; prerequisite_ids?: string[];
  }) => request<MissionTask>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks`,
    { method: 'POST', body: JSON.stringify(body) },
  ),
  taskInteractions: (wid: string, mid: string, tid: string) =>
    request<TaskInteraction[]>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/interactions`),
  returnTaskDocument: (wid: string, mid: string, tid: string, cid: string, payload: {
    request_id: string; parent_version: number; child_version: number; output_id: string;
    expected_revision: number; expected_review_version: number; expected_sha256: string; confirm: true;
  }) => request<NonNullable<TaskInteraction['child_return']>>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/interactions/${encodeURIComponent(cid)}/document-return`,
    {method:'POST',body:JSON.stringify(payload)}),
  taskDelegate: (wid: string, mid: string, tid: string, payload: {
    expected_version: number; request_key: string; to_agent_id: string;
    purpose: string; expected_result: string;
  }) => request<TaskInteraction>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/interactions`,
      { method: 'POST', body: JSON.stringify({ ...payload, kind: 'delegate' }) },
    ),
  respondTaskDelegation: (wid: string, interaction: TaskInteraction, accepted: boolean) =>
    request<OrgCollaboration>(
      `/workspaces/${encodeURIComponent(wid)}/organization/collaborations/${encodeURIComponent(interaction.collaboration_id)}/respond`,
      { method: 'POST', body: JSON.stringify({
        actor_agent_id: interaction.to_agent_id, accepted,
        result: accepted
          ? 'Local operator confirms recipient acceptance; no work is certified.'
          : 'Local operator declines the delegation; no work was performed.',
      }) },
    ),
  taskNativeRun: (wid: string, mid: string, tid: string) => request<TaskNativeRun | null>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/native-run`),
  taskNativeQuote: (wid: string, mid: string, tid: string, body: TaskNativeQuoteRequest) => request<TaskNativeQuote>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/native-run/quote`,
    {method: 'POST', body: JSON.stringify(body)}),
  taskNativeAdmit: (wid: string, mid: string, tid: string, body: TaskNativeConfirmation) => request<TaskNativeRun>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/native-run`,
    {method: 'POST', body: JSON.stringify(body)}),
  taskNativePause: (wid: string, mid: string, tid: string, body: {
    expected_task_version: number; run_id: string; confirm: true;
  }) => request<TaskNativeRun>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/native-run/pause`,
    {method: 'POST', body: JSON.stringify(body)}),
  taskNativeRework: (wid: string, mid: string, tid: string, body: {
    expected_task_version: number; run_id: string; note: string; confirm: true;
  }) => request<{task_id: string; task_version: number; task_attempt: number; state: string; prior_run_id: string}>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/native-run/rework`,
    {method: 'POST', body: JSON.stringify(body)}),
  taskDispatch: (wid: string, mid: string, tid: string, version: number,
                 ownerCaps: string[], specialistCaps: string[]) => request<TaskDispatchStatus>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/dispatch`,
      { method: 'POST', body: JSON.stringify({
        confirm: true, expected_version: version,
        owner_capabilities: ownerCaps, specialist_capabilities: specialistCaps,
      }) },
    ),
  taskEvents: (wid: string, mid: string, tid: string) => request<MissionTaskEvent[]>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/events`),
  taskAssign: (wid: string, mid: string, tid: string, agent_id: string, expected_version: number) =>
    request<MissionTask>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/assign`,
      { method: 'POST', body: JSON.stringify({ agent_id, expected_version }) },
    ),
  taskAutoAssign: (wid: string, mid: string, tid: string,
                   expected_version: number, required_capabilities: string[]) =>
    request<MissionTask>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/auto-assign`,
      { method: 'POST', body: JSON.stringify({ expected_version, required_capabilities }) },
    ),
  taskStart: (wid: string, mid: string, tid: string, expected_version: number) =>
    request<MissionTask>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/start`,
      { method: 'POST', body: JSON.stringify({ expected_version }) },
    ),
  taskConsult: (wid: string, mid: string, tid: string, payload: {
    expected_version: number; request_key: string; to_agent_id: string;
    purpose: string; expected_result: string; delegation_return_id?: string; expected_document_receipt_sha256?: string;
  }) => request<{ collaboration_id: string; state: string }>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/consult`,
    { method: 'POST', body: JSON.stringify(payload) },
  ),
  taskReview: (wid: string, mid: string, tid: string, expected_version: number,
               decision: 'accepted' | 'changes_required', note: string) =>
    request<MissionTask>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/review`,
      { method: 'POST', body: JSON.stringify({ expected_version, decision, note }) },
    ),
  taskRework: (wid: string, mid: string, tid: string, expected_version: number, note: string) =>
    request<MissionTask>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/request-rework`,
      { method: 'POST', body: JSON.stringify({
        expected_version, decision: 'changes_required', note,
      }) },
    ),
  taskAddDependency: (wid: string, mid: string, tid: string, expected_version: number, prerequisite_id: string) =>
    request<MissionTask>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/tasks/${encodeURIComponent(tid)}/dependencies`,
      { method: 'POST', body: JSON.stringify({ expected_version, prerequisite_id }) },
    ),
  missions: (wid: string) => metadataRead<Mission[]>(`/workspaces/${encodeURIComponent(wid)}/missions`),
  createMission: (wid: string, objective: string) => request<Mission>(
    `/workspaces/${encodeURIComponent(wid)}/missions`,
    { method: 'POST', body: JSON.stringify({ objective }) },
  ),

  approveMission: (wid: string, mid: string, expected_plan_sha256: string, expected_project_id?: string) => request<{ mission_id: string; plan_sha256: string }>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/approve`,
    { method: 'POST', body: JSON.stringify({ expected_plan_sha256, expected_project_id }) },
  ),
  patchStatus: (wid: string, mid: string) => request<PatchProposal | null>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/patch-draft`,
  ),
  requestPatch: (wid: string, mid: string, worktree_id: string, files: string[], instruction: string) =>
    request<PatchProposal>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/patch-draft`,
      { method: 'POST', body: JSON.stringify({
        worktree_id, ...(files.length === 1 ? {file_path: files[0]} : {file_paths: files}),
        instruction, consent_send_source_to_model: true,
      }) },
    ),
  acceptPatch: (wid: string, mid: string, proposal_id: string, expected_proposal_sha256: string) =>
    request<{ execution_id: string; state: string; proposal_id: string; proposal_sha256: string }>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/patch-draft/accept`,
      { method: 'POST', body: JSON.stringify({ proposal_id, expected_proposal_sha256, confirm: true }) },
    ),
  retryPatch: (wid: string, mid: string) => request<PatchProposal>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/patch-draft/retry`,
    { method: 'POST' },
  ),
  queueExecution: (
    wid: string, mid: string, worktree_id: string,
    file_path: string, expected_sha256: string, replacement: string,
  ) => request<MissionExecution>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution`,
    { method: 'POST', body: JSON.stringify({
      worktree_id, file_path, expected_sha256, replacement, confirm: true,
    }) },
  ),
  controlExecution: (wid:string,mid:string,action:'cancel'|'retry',execution:MissionExecution) => request<MissionExecution>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution/${action}`,
    {method:'POST',body:JSON.stringify({execution_id:execution.id,replacement_sha256:execution.replacement_sha256,
      expected_attempts:execution.attempts,expected_control_version:execution.control_version})}),
  qaStatus: (wid: string, mid: string) => request<StaticQA | null>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution/qa`,
  ),
  requestStaticQA: (wid: string, mid: string) => request<StaticQA>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution/qa`,
    { method: 'POST' },
  ),
  retryStaticQA: (wid: string, mid: string) => request<StaticQA>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution/qa/retry`,
    { method: 'POST' },
  ),
  executionStatus: (wid: string, mid: string) => request<MissionExecution | null>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution`,
  ),
  reviewExecution: (wid: string, mid: string, decision: 'accepted' | 'changes_required', note: string, execution: MissionExecution) =>
    request<MissionExecution>(
      `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/execution/review`,
      { method: 'POST', body: JSON.stringify({ decision, note, execution_id: execution.id, expected_control_version: execution.control_version, expected_evidence_sha256: execution.evidence_sha256 }) },
    ),
  missionPlanQuote: (wid: string, mid: string, agent: string) => request<MissionPlanQuote>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/plan/readiness?agent_id=${encodeURIComponent(agent)}`,
  ),
  planMission: (wid: string, mid: string, confirmation: MissionPlanConfirmation) => request<Mission>(
    `/workspaces/${encodeURIComponent(wid)}/missions/${encodeURIComponent(mid)}/plan`,
    { method: 'POST', body: JSON.stringify(confirmation) },
  ),
  sources: (workspaceId: string) => request<RepositorySource[]>(`/workspaces/${encodeURIComponent(workspaceId)}/sources`),
  verifySource: (workspaceId: string, sourceId: string) => request<RepositorySource>(
    `/workspaces/${encodeURIComponent(workspaceId)}/sources/${encodeURIComponent(sourceId)}/verify`,
    { method: 'POST' },
  ),
  checkouts: (wid: string) => request<Checkout[]>(`/workspaces/${encodeURIComponent(wid)}/checkouts`),
  checkout: (wid: string, sourceId: string, profile: string | null) => request<Checkout>(
    `/workspaces/${encodeURIComponent(wid)}/sources/${encodeURIComponent(sourceId)}/checkout`,
    { method: 'POST', body: JSON.stringify({ credential_profile: profile }) },
  ),
  retryCheckout: (wid: string, checkoutId: string, profile: string | null) => request<Checkout>(
    `/workspaces/${encodeURIComponent(wid)}/checkouts/${encodeURIComponent(checkoutId)}/retry`,
    { method: 'POST', body: JSON.stringify({ credential_profile: profile }) },
  ),
  worktrees: (wid: string, checkoutId: string) => request<GitWorktree[]>(
    `/workspaces/${encodeURIComponent(wid)}/checkouts/${encodeURIComponent(checkoutId)}/worktrees`,
  ),
  addWorktree: (wid: string, checkoutId: string, taskLabel: string) => request<GitWorktree>(
    `/workspaces/${encodeURIComponent(wid)}/checkouts/${encodeURIComponent(checkoutId)}/worktrees`,
    { method: 'POST', body: JSON.stringify({ task_label: taskLabel }) },
  ),
  retryWorktree: (wid: string, treeId: string) => request<GitWorktree>(
    `/workspaces/${encodeURIComponent(wid)}/worktrees/${encodeURIComponent(treeId)}/retry`,
    { method: 'POST' },
  ),
  linkSource: (workspaceId: string, url: string) => request<RepositorySource>(
    `/workspaces/${encodeURIComponent(workspaceId)}/sources`,
    { method: 'POST', body: JSON.stringify({ url }) },
  ),
  workspaces: () => request<Workspace[]>('/workspaces'),
  workspace: (id: string) => request<Workspace>(`/workspaces/${encodeURIComponent(id)}`),
  updateWorkspace: (id: string, input: WorkspaceLifecycleUpdate) => request<Workspace>(
    `/workspaces/${encodeURIComponent(id)}/lifecycle`,
    { method: 'PATCH', body: JSON.stringify(input) },
  ),
  createWorkspace: (input: { name: string; description: string; blueprint_id: string }) =>
    request<Workspace>('/workspaces', { method: 'POST', body: JSON.stringify(input) }),
};


export type SetupStatus = {enabled_agents: number; ready_checkouts: number; ready_worktrees: number; workers: {kind: string; observation: string; seen_at: number|null; model_configuration: string}[]; provider_connectivity: string; execution_isolation: string; release_ready: false};
export type ReviewItem = {kind: string; mission_id: string; task_id: string|null; title: string; state: string;
  review_id?: string; receipt_id?: string; qa_version?: number; projects?: {id:string;name:string}[]; recorded_at?: string;
  evidence_sha256?: string|null; task_version?: number|null};
export type ReviewInbox = {items: ReviewItem[]; total: number; offset: number; truncated: boolean; release_ready: false};
export type SkillImprovementSummary = {id: string; slug: string; applied: boolean};
type ProcessEvidence = {task_id:string;mission_id:string;receipt_run_id:string;report_id:string};
export type ProcessImprovement = {
  id?:string;version?:number;state?:'proposed'|'stale';evidence_sha256:string;
  proposed_change?:string;evidence?:ProcessEvidence[];
};
export type ProcessImprovementReview = {suggestions:ProcessImprovement[];proposals:ProcessImprovement[]};
export type ProcessEvaluationMission = {mission_id:string;title:string;plan_sha256:string};
export type ProcessEvaluation = {
  schedule:{mission_id:string;plan_sha256:string;interval_days:number;max_checks:number;remaining_checks:number;next_due_at:string|null}|null;
  checks:{due_at:string;recorded_at:string;passed_tasks:number;failed_tasks:number;
    outcome:'review_needed'|'insufficient_evidence'|'no_recurrence_observed'|'sample_limit_reached'|'scope_changed'}[];
};
export type SkillEvaluationSuite = {suite_id:'visual-intake-v1'|'writing-research-v1'|'incident-review-v1';sha256:string;
  cases:{id:string;scenario:string;expected:string;required:boolean}[];choices:string[]};
export type SkillComparisonResult = {
  turn: ConversationTurn; outcomes: Record<string,string> | null; score: number | null; checks?:Record<string,boolean>|null;
};
export type SkillImprovementChange = {change_id:string;source_branch:string;state:string;revision_id:string;content_sha256:string;candidate_tree_sha256:string;requires_native_evaluation:true;runtime_activated_by_staging:false};
export type SkillImprovementStage = {request_id:string;source_branch:string;expected_source_generation:number;expected_source_head:string;expected_main_generation:number;expected_main_head:string;expected_latest_skill_version:number;review_sha256:string;candidate_sha256:string;reason:string;confirm_workspace_candidate:true};
export type SkillImprovement = {
  suite_pinned?:boolean;latest_skill_version?:number;configuration_change?:SkillImprovementChange|null;
  id: string; slug: string; state: 'source_changed' | 'skill_changed' | 'no_proposal' | 'awaiting_proposal'
    | 'proposed' | 'evaluating' | 'proposal_changed' | 'evaluation_inconclusive' | 'ready' | 'applied';
  applied_revision_id: string | null; applied_at: string | null;
  task_id?: string; mission_id?: string; feedback_version?: number; base_version?: number;
  proposal_turn?: ConversationTurn; proposer_id?: string; review_sha256?: string | null;
  before?: string; after?: string; reason?: string; candidate_sha256?: string;
  evaluation?: {baseline: SkillComparisonResult; candidate: SkillComparisonResult; comparable: boolean; improved: boolean;
    scenarios: Record<string,string>; policy?:string;suite_sha256?:string;case_count?:number;expected?:Record<string,string>};
};
export type PlanQuestions = {plan_sha256: string|null; questions: {index: number; question: string; revisions: {answer: string; version: number}[]}[]};
export type PlanRevision = {number:number;state:string;source_plan_sha256:string;result_plan_sha256:string|null;source:NonNullable<Mission['proposal']>;answers:{index:number;question:string;answer:string;answer_version:number}[];result:Mission['proposal']};
