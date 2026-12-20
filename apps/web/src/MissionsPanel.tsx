import PlanQuestions from './PlanQuestions';
import PlanModelRequest from './PlanModelRequest';
import PlanRevisionHistory from './PlanRevisionHistory';
import { ActionButton, ReadOnlyWorkspaceBoundary, useAccess } from './Access';
import { useCallback, useEffect, useState } from 'react';
import { api, ApiError, type Mission, type MissionExecution } from './api';
import type { MissionStore } from './useMissions';
import { missionStatus } from './missionStatus';
import {persianSpeechLanguage} from './persianSpeechLanguage';
import { goalPath, workspaceAssistantPath, workspacePath } from './routes';
import MissionContractReview from './MissionContractReview';
import ReviewRevision, {reviewRevisionMatches} from './ReviewRevision';
import { useLinkedSection } from './useLinkedSection';
import PatchProposalPanel from './PatchProposalPanel';
import StaticQAPanel from './StaticQAPanel';
import MissionTaskBoard from './MissionTaskBoard';
import MissionResults from './MissionResults';
import MissionDocuments from './MissionDocuments';
import {Icon} from './ui/Icon';
import RepairProgressCard from './RepairProgressCard';
import {useVisibleRead} from './useVisibleRead';
import './MissionsPanel.css';

type MissionPanelProps = {
  workspaceId: string; store: MissionStore; missionId?: string; taskId?: string; navigate: (path: string) => void; onOpen: (id: string) => void; returnPath?:string;
};

export default function MissionsPanel({archived, ...props}: MissionPanelProps & {archived?: boolean}) {
  const panel = <MissionSurface {...props}/>;
  return archived ? <ReadOnlyWorkspaceBoundary>{panel}</ReadOnlyWorkspaceBoundary> : panel;
}

function MissionSurface({ workspaceId, store, missionId, taskId, navigate, onOpen, returnPath }: MissionPanelProps) {
  const selected = missionId ? store.missions.find(m => m.id === missionId) : undefined;
  const rows = missionId ? (selected ? [selected] : []) : store.missions;
  const [ownershipSlot, setOwnershipSlot] = useState<HTMLDivElement | null>(null);
  const [workRevision,setWorkRevision] = useState(0);
  const access = useAccess();
  const repairMissionId = selected?.assistant_repair && !taskId && access ? selected.id : null;
  const readRepair = useCallback((signal: AbortSignal) => api.repairReadiness(workspaceId, repairMissionId ?? '', signal),
    [workspaceId, repairMissionId, access]);
  const [repairRevision, setRepairRevision] = useState(0);
  const {data: repairReport, error: repairError, loading: repairLoading} =
    useVisibleRead(repairMissionId ? readRepair : null, `${selected?.state}:${selected?.plan_sha256}:${workRevision}:${repairRevision}`, shouldPollRepair);
  const progress = repairReport?.progress;
  const needsProject = progress?.next_step?.code === 'choose_project';
  useLinkedSection('plan-', !!selected && !taskId, missionId);
  useLinkedSection('delivery-', !!selected && !taskId, missionId);
  useLinkedSection('documents-', !!selected && !taskId, missionId);
  useLinkedSection('tasks-', !!selected && !taskId, missionId);
  useLinkedSection('results-', !!selected && !taskId, missionId);
  const assistantOrigin = selected?.assistant_origin;
  const originLink = assistantOrigin && workspaceAssistantPath(workspaceId, assistantOrigin.conversation_id)
    + '#assistant-turn-' + assistantOrigin.turn_id;
  if (taskId) {
    if (!selected) return <p role="status">Loading the current Mission…</p>;
    const hasWork = ['approved', 'execution_queued', 'executing', 'review_ready', 'reviewed', 'execution_failed', 'execution_interrupted', 'changes_required'].includes(selected.state);
    const documentId = new URLSearchParams(window.location.search).get('document');
    const parentPath = workspacePath(workspaceId, 'missions', selected.id) + (documentId
      ? '?document=' + encodeURIComponent(documentId) + '#documents-' : '#tasks-') + selected.id;
    const back=returnPath ?? workspacePath(workspaceId,'tasks');
    return <section aria-label="Mission Task details" className="task-detail-view">
      <a className="task-parent-link" href={parentPath} onClick={event => {
        if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) { event.preventDefault(); navigate(parentPath); }
      }}>{documentId ? '← Mission document' : '← Mission plan & all Tasks'}</a>
      {' · '}<a className="task-parent-link" href={back} onClick={event=>{
        if(event.button===0&&!event.metaKey&&!event.ctrlKey&&!event.shiftKey&&!event.altKey){event.preventDefault();navigate(back);}
      }}>Back to Work inbox</a>
      {originLink && <> · <a className="task-parent-link" href={originLink}>Open Assistant conversation</a></>}
      {hasWork ? <MissionTaskBoard workspaceId={workspaceId} missionId={selected.id} taskId={taskId} navigate={navigate}/> :
        <p role="status">Tasks are unavailable until this Mission has an approved plan.</p>}
      <details className="technical-details"><summary>Mission context</summary><p>{selected.objective}</p>
        <p>{missionStatus(selected).label}</p></details>
    </section>;
  }

  return <section className="missions-panel" aria-label="Workspace missions">
    {!selected && !missionId && <div className="mission-heading"><div><h2>Your missions</h2>
      <p>Open a mission to review its plan, Tasks and evidence.</p></div>
      <button className="mission-refresh" disabled={!!store.busy} onClick={() => { void store.refresh(); }}>Refresh status</button></div>}
    {store.loading && <p role="status" className="quiet">Loading missions…</p>}
    {!missionId && !store.loading && !store.error && !rows.length && <div className="mission-empty"><span aria-hidden="true"><Icon name="mission"/></span><h3>Give the team an outcome</h3><p>A mission holds its goal, proposed plan, tasks, evidence and review in one place. You approve the plan before work begins.</p><ActionButton permission="edit" type="button" onClick={()=>navigate(workspacePath(workspaceId,'missions','new'))}>Start a mission</ActionButton></div>}
    <div className={selected ? 'mission-list mission-detail-list' : 'mission-list'}>{rows.map(mission => {
      const status = missionStatus(mission);
      const hasWork = ['approved', 'execution_queued', 'executing', 'review_ready', 'reviewed', 'execution_failed', 'execution_interrupted', 'changes_required'].includes(mission.state);
      const previousPlan = !hasWork && mission.state !== 'proposed' && !!mission.proposal;
      const leadWithEvidence = ['review_ready', 'reviewed', 'changes_required', 'execution_interrupted', 'execution_failed'].includes(mission.state);
      const evidence = hasWork && <section id={'delivery-' + mission.id} tabIndex={-1}>
        <MissionEvidence key={mission.plan_sha256} workspaceId={workspaceId} mission={mission} onStateChange={store.refresh}/>
      </section>;
      const canRequestPlan = !mission.proposal && ['draft', 'failed', 'blocked', 'interrupted'].includes(mission.state) &&
        mission.attempts < 3 && mission.error_code !== 'PLAN_MODEL_LINK_INVALID';
      const approvalProject = mission.assistant_repair && mission.plan_sha256 === progress?.plan_sha256 ? progress?.project : null;
      const hasRepairReadiness = mission.assistant_repair && mission.plan_sha256 && ['approved','proposed'].includes(mission.state);
      const nextLink = mission.error_code === 'PLAN_MODEL_OUTCOME_UNKNOWN' ? ['mission-details', 'Inspect recorded reason']
        : mission.state === 'proposed' && mission.proposal ? ['plan', 'Review plan']
        : hasRepairReadiness ? ['repair', 'View repair readiness']
        : mission.state === 'approved' ? ['tasks', 'Open tasks']
        : hasWork ? ['delivery', 'Open work evidence']
        : canRequestPlan && mission.state === 'draft' ? ['plan-request', 'Plan this mission']
        : mission.proposal ? ['plan', 'Open plan']
        : mission.error_code ? ['mission-details', 'Inspect recorded reason']
        : null;
      const objective = selected ? Array.from(mission.objective.replace(/\s+/g, ' ').trim()) : [];
      const longObjective = objective.length > 100;
      const excerpt = objective.slice(0, 100).join('');
      const brief = longObjective ? (excerpt.replace(/\s+\S*$/, '') || excerpt) + '…' : mission.objective;
      return <article key={mission.id} className="mission-card">
        <div className="mission-card-top">{selected
          ? <h2 dir="auto" lang={persianSpeechLanguage(brief)}>{brief}</h2>
          : <strong dir="auto">{mission.objective}</strong>}
          <span className={'mission-state ' + status.tone}>{status.label}</span></div>
        {selected ? <>
          {progress ? <section className="repair-work-status" id={'next-' + mission.id} aria-label="Repair work status">
            <RepairProgressCard workspaceId={workspaceId} missionId={mission.id} title={mission.objective}
              progress={progress} missionView stale={repairError} projectQuestionHref={originLink ?? undefined}/>
            <div className="mission-current-actions">
              <button className="mission-refresh" disabled={!!store.busy} type="button" onClick={() => {
                setRepairRevision(value => value + 1);
                void store.refresh();
              }}>Refresh status</button>
            </div>
          </section> : <section className="mission-next mission-current" aria-labelledby={'next-' + mission.id}>
            <div><h3 id={'next-' + mission.id}>Next step</h3><p role="status">{repairLoading ? 'Checking repair work…' : repairError ? 'Repair work status unavailable.' : status.next}</p></div>
            <div className="mission-current-actions">
              {!repairLoading && !repairError && nextLink && <a href={`#${nextLink[0]}-${mission.id}`} onClick={() => {
                if (['mission-details', 'plan'].includes(nextLink[0])) {
                  const details = document.getElementById(`${nextLink[0]}-${mission.id}`);
                  if (details instanceof HTMLDetailsElement) details.open = true;
                }
              }}>{nextLink[1]} ↓</a>}
              <button className="mission-refresh" disabled={!!store.busy} onClick={() => { setRepairRevision(value => value + 1); void store.refresh(); }}>Refresh status</button>
            </div>
          </section>}
          {hasWork && <div ref={setOwnershipSlot}/>}
          {mission.error_code && status.tone === 'attention' && <p className="mission-blocker">
            Recorded reason · <code dir="ltr">{mission.error_code}</code></p>}
          {longObjective && <details className="mission-objective"><summary>Full objective</summary><p dir="auto">{mission.objective}</p></details>}
          {originLink && <a className="workspace-back-link" href={originLink}>Open Assistant conversation</a>}
          {mission.goal_id && <a className="workspace-back-link" href={goalPath(workspaceId, mission.goal_id)} onClick={event => {
            if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && mission.goal_id) {
              event.preventDefault();
              navigate(goalPath(workspaceId, mission.goal_id));
            }
          }}>← Linked goal</a>}
          <ol className="mission-stages" aria-label="Mission stages">{['Goal', 'Plan', 'Work & evidence', 'Review'].map((label, index) => {
            const current = ['review_ready', 'reviewed', 'changes_required'].includes(mission.state) ? 3 : hasWork ? 2 : mission.state === 'draft' ? 0 : 1;
            return <li key={label} aria-current={index === current ? 'step' : undefined}>{label}</li>;
          })}</ol>
          <nav className="mission-section-links" aria-label="Mission sections">
            <a href={'#next-' + mission.id}>Overview</a>
            {mission.proposal && <a href={'#plan-' + mission.id} onClick={()=>{const plan=document.getElementById('plan-'+mission.id);if(plan instanceof HTMLDetailsElement)plan.open=true;}}>Plan and criteria</a>}
            {hasWork && <><a href={'#tasks-' + mission.id}>Tasks</a><a href={'#results-' + mission.id}>Results</a><a href={'#documents-' + mission.id}>Documents</a><a href={'#delivery-' + mission.id}>Execution evidence</a></>}
          </nav>
          {hasRepairReadiness && <div id={'repair-' + mission.id} tabIndex={-1}>
            <CoordinateRepairPanel key={`${mission.id}:${mission.plan_sha256}:${mission.state}`} workspaceId={workspaceId} mission={mission}
              report={repairReport} loading={repairLoading} errorReading={repairError} onRefresh={() => { setRepairRevision(value => value + 1); void store.refresh(); }} onPrepared={()=>{
              setWorkRevision(value=>value+1);
              void store.refresh();
            }}/></div>}
          {leadWithEvidence && evidence}
          {hasWork && <MissionResults workspaceId={workspaceId} missionId={mission.id}
            planSha={mission.plan_sha256 ?? null} revision={`${mission.state}:${workRevision}:${repairRevision}`}
            navigate={navigate}/>}
          {hasWork && <MissionDocuments key={workspaceId+':'+mission.id} workspaceId={workspaceId} missionId={mission.id}
            refreshKey={`${mission.plan_sha256}:${mission.state}:${workRevision}`}/>}
          {mission.proposal && <details className="mission-proposal" id={'plan-' + mission.id} tabIndex={-1}
            open={!hasWork || undefined}>
            <summary>Plan and acceptance criteria</summary>
            <h3>{previousPlan ? 'Previous plan (revision pending or failed)' : hasWork ? 'Approved plan' : 'Proposed plan'}</h3><p dir="auto">{mission.proposal.summary}</p>
            <ReviewRevision kind="plan" revision={mission.plan_sha256}/>
            {mission.plan_sha256 && <p>Plan revision <code dir="ltr" title={mission.plan_sha256}>{mission.plan_sha256.slice(0,12)}</code></p>}
            <ol>{mission.proposal.steps.map((step, i) => <li key={i} dir="auto">{step}</li>)}</ol>
            {!!mission.proposal.tasks?.length&&<><h4>Task graph in this plan</h4><ul>{mission.proposal.tasks.map(task=><li key={task.key}>
              <strong>{task.title}</strong> · {task.deliverable}
              <small> · Needs: {task.required_capabilities.join(', ')||'general'} · After: {task.depends_on.join(', ')||'none'}</small>
              {!!task.exclusive_outputs?.length && <small> · Exclusive outputs: {task.exclusive_outputs.join(', ')}</small>}
            </li>)}</ul></>}
            <h4>Acceptance criteria</h4><ul>{mission.proposal.acceptance_criteria.map((item, i) => <li key={i} dir="auto">{item}</li>)}</ul>
            {mission.proposal.open_questions.length > 0 && <div className="mission-questions"><h4>Questions to resolve</h4>
              <PlanQuestions key={mission.id} workspaceId={workspaceId} missionId={mission.id} canRevise={mission.attempts < 3} editable={['proposed','revision_failed','interrupted'].includes(mission.state)} fallbackQuestions={mission.proposal.open_questions} onRevision={store.refresh}/></div>}
            {hasWork && selected && <MissionContractReview key={workspaceId+mission.id} workspaceId={workspaceId} missionId={mission.id}/>}
            <PlanRevisionHistory workspaceId={workspaceId} missionId={mission.id} planState={mission.state}/>
            {mission.state === 'proposed' && (!mission.assistant_repair || approvalProject) && !needsProject && !repairLoading && !repairError && <>
              {approvalProject && <p>Project · <bdi>{approvalProject.name}</bdi></p>}
              <p>Approval accepts this exact plan. It does not run code, start QA or approve a release.</p>
              {!mission.plan_sha256 && <p role="status">Refresh to load the exact plan version before approval.</p>}
              <ActionButton permission="review" className="mission-approve" disabled={!!store.busy || !mission.plan_sha256 || !reviewRevisionMatches('plan',mission.plan_sha256)} onClick={() => { if(!reviewRevisionMatches('plan',mission.plan_sha256))return; void store.approve(mission, approvalProject?.id).then(() => setRepairRevision(value => value + 1)); }}>{store.busy === mission.id ? 'Approving…' : 'Approve this plan'}</ActionButton>
            </>}
          </details>}
          {canRequestPlan && <div id={'plan-request-' + mission.id} tabIndex={-1}>
            <MissionPlanRequest key={mission.id} workspaceId={workspaceId} mission={mission} store={store}/>
          </div>}
          {hasWork && <>
            <details className="mission-code-setup"><summary>Repository setup for code work</summary>
              <p className="quiet">Code work needs a prepared repository and worktree. Research and advisory tasks can start without one.</p>
              <a className="text-button" href={workspacePath(workspaceId, 'settings')}>Open repository setup →</a>
            </details>
            <section id={'tasks-' + mission.id} tabIndex={-1}><MissionTaskBoard key={mission.plan_sha256 + ":" + workRevision} ownershipSlot={ownershipSlot} planSha={mission.plan_sha256} workspaceId={workspaceId} missionId={mission.id} navigate={navigate}/></section>
            {!leadWithEvidence && evidence}
          </>}
          <details className="technical-details" id={'mission-details-' + mission.id}><summary>Technical details</summary><p>Recorded state: {mission.state} · Attempts: {mission.attempts}/3</p>
            {mission.error_code && <p>Reason code: {mission.error_code}</p>}</details>
          {mission.state === 'blocked' && mission.error_code !== 'MODEL_NOT_CONFIGURED' && <p className="quiet">Ask an administrator to inspect the recorded reason before retrying.</p>}
        </> : <>
          <p className="mission-list-next">{status.next}</p><a className="mission-open" href={workspacePath(workspaceId, 'missions', mission.id)} onClick={event => {
            if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) { event.preventDefault(); onOpen(mission.id); }
          }}>Open mission →</a>
        </>}
      </article>;
    })}</div>
  </section>;
}

type RepairReadiness = Awaited<ReturnType<typeof api.repairReadiness>>;

function shouldPollRepair(report: RepairReadiness) {
  return !['reviewed', 'execution_failed'].includes(report.state);
}

function CoordinateRepairPanel({workspaceId, mission, report, loading, errorReading, onRefresh, onPrepared}: {
  workspaceId: string; mission: Mission; report: RepairReadiness | null; loading: boolean;
  errorReading: boolean; onRefresh: () => void; onPrepared: () => void;
}) {
  const access = useAccess();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const project = report?.progress?.project;
  const scopeMatches = !!project && !!mission.plan_sha256 && report?.progress?.plan_sha256 === mission.plan_sha256;

  async function prepare() {
    if (!scopeMatches || !project || !mission.plan_sha256 || busy) return;
    setBusy(true);
    setError('');
    try {
      await api.coordinateRepair(workspaceId,mission.id,mission.plan_sha256,project.id);
      onPrepared();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) onRefresh();
      setError(cause instanceof Error ? cause.message : 'Could not prepare repair work.');
    } finally {
      setBusy(false);
    }
  }
  if (!access) return null;
  const canPrepare = scopeMatches && report && !errorReading && access.edit && (mission.state !== 'proposed' || access.review)
    && report.progress?.can_prepare;
  return <section className="mission-next" aria-label="Repair readiness">
    <strong>Repair readiness</strong>
    {loading && <p role="status">Checking repair readiness…</p>}
    {errorReading && <p role="status">Could not refresh repair readiness.</p>}
    {!loading && report && !report.progress && <>
      <p role="status">{report.blockers[0] ??
        'Project access, checkout and assignments are in place. See Work & evidence for execution and QA.'}</p>
      {report.blockers.length > 1 && <details>
        <summary>{report.blockers.length - 1} more {report.blockers.length === 2 ? 'blocker' : 'blockers'}</summary>
        <ul>{report.blockers.slice(1).map(blocker=><li key={blocker} dir="auto">{blocker}</li>)}</ul>
      </details>}
      {report.tasks.length > 0 && <details>
        <summary>Assignments · {report.tasks.filter(task=>task.owner_name).length} of {report.tasks.length} owned</summary>
        <ul>{report.tasks.map((task, index) => <li key={index} dir="auto">{task.title} · {task.owner_name ?? 'Unassigned'}</li>)}</ul>
      </details>}
    </>}
    {report?.progress?.issues.length ? <details>
      <summary>Recorded blockers</summary>
      <ul>{report.progress.issues.map(issue => <li key={`${issue.code}:${issue.task_id}`} dir="auto">{issue.message}</li>)}</ul>
    </details> : null}
    <div className="repair-readiness-actions">
      {!report?.progress && <button type="button" disabled={loading || busy} onClick={onRefresh}>Refresh readiness</button>}
      {scopeMatches && canPrepare && <small>Target project · <bdi>{project?.name}</bdi></small>}
      {canPrepare && <ActionButton type="button" disabled={loading || busy} onClick={()=>void prepare()}>
        {busy ? 'Preparing…' : mission.state==='proposed' ? 'Approve and assign tasks' : 'Assign available specialists'}
      </ActionButton>}
    </div>
    {error && <p role="alert">{error}</p>}
  </section>;
}

function MissionPlanRequest({ workspaceId, mission, store }: {workspaceId: string; mission: Mission; store: MissionStore}) {
  const fetchQuote = useCallback((agentId: string) => api.missionPlanQuote(workspaceId, mission.id, agentId),
    [workspaceId, mission.id]);
  return <PlanModelRequest workspaceId={workspaceId} busy={!!store.busy} fetchQuote={fetchQuote}
    confirmLabel="Confirm reservation and request plan"
    onConfirm={(quote, request_key) => store.requestPlan(mission, { ...quote, request_key })}/>;
}

function MissionEvidence({ workspaceId, mission, onStateChange }: { workspaceId: string; mission: Mission; onStateChange: () => Promise<void> }) {
  const [loaded, setLoaded] = useState(false);
  const [execution, setExecution] = useState<MissionExecution | null>(null);
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [reviewChoice,setReviewChoice]=useState<{identity:string;decision:'accepted'|'changes_required'}|null>(null);
  const executionIdentity=execution?[execution.id,execution.replacement_sha256,execution.evidence_sha256,execution.control_version,execution.state].join(':'):'';
  const selectedDecision=reviewChoice?.identity===executionIdentity?reviewChoice.decision:'';

  async function reload() {
    setLoaded(false);
    setReviewChoice(null);
    try {
      const result = await api.executionStatus(workspaceId, mission.id);
      setExecution(result); setError(null);
    } catch (cause) {
      setExecution(null);
      setError(cause instanceof Error ? cause.message : 'Could not load execution evidence');
    } finally { setLoaded(true); }
  }

  useEffect(() => {
    let mounted = true; setLoaded(false);setReviewChoice(null);
    void api.executionStatus(workspaceId, mission.id)
      .then(value => { if (mounted) { setExecution(value); setError(null); } })
      .catch((cause) => { if (mounted) {setExecution(null);setError(cause instanceof ApiError && cause.status===403 ? 'Permission denied. This execution is unavailable for your access.' : 'Could not retrieve execution status');} })
      .finally(() => { if (mounted) setLoaded(true); });
    return () => { mounted = false; };
  }, [workspaceId, mission.id, mission.state]);

  async function review(decision: 'accepted' | 'changes_required') {
    if (execution?.evidence?.after_sha256 !== execution?.replacement_sha256 || note.trim().length < 5 || busy || !loaded || error || selectedDecision!==decision || execution?.state!=='review_ready' || !execution.evidence_sha256 || execution.control_version===undefined || !reviewRevisionMatches('execution',execution.replacement_sha256)) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.reviewExecution(workspaceId, mission.id, decision, note.trim(), execution);
      setExecution(result);
      await onStateChange();
    } catch (cause) {
      await Promise.allSettled([reload(), onStateChange()]);
      setError(cause instanceof Error ? cause.message : 'Review was not recorded');
    } finally { setBusy(false); }
  }

  async function control(action: 'cancel' | 'retry') {
    if (!execution || busy || error || !loaded) return;
    setBusy(true);
    try {
      setExecution(await api.controlExecution(workspaceId, mission.id, action, execution));
      await onStateChange();
    } catch (cause) {
      await Promise.allSettled([reload(), onStateChange()]);
      setError(cause instanceof Error ? cause.message : 'Could not change the execution state');
    } finally {
      setBusy(false);
    }
  }

  return <div className="mission-evidence">
    <div className="mission-evidence-heading">
      <strong>Delivery evidence</strong>
      <button type="button" disabled={!loaded || busy} onClick={() => { void reload(); }}>Refresh evidence</button>
    </div>
    {error && <p className="mission-error" role="alert">{error} Refresh evidence before making another decision.</p>}
    {!loaded && <p role="status">Loading execution evidence…</p>}
    {loaded && !error && !execution && <p className="quiet">No execution has been requested. Plan approval alone never edits code.</p>}
    {loaded && !error && mission.state === "approved" && !execution && <PatchProposalPanel workspaceId={workspaceId} missionId={mission.id} onQueued={() => { void onStateChange(); }} />}
    {loaded&&execution && <>
      <ReviewRevision kind="execution" revision={execution.replacement_sha256}/>
      <p><strong>Status:</strong> {execution.state.replaceAll('_', ' ')}</p>
      <p><strong>Target:</strong> {execution.file_path.startsWith('/manifest-v1/') ? 'Private multi-file candidate' : execution.file_path}</p>
      {execution.evidence?.manifest && <details className="technical-details">
        <summary>Verified candidate files · source unchanged</summary>
        {execution.evidence.manifest.files.map(item => <p key={item.path}><bdi>{item.path}</bdi> · <code>{item.after_sha256}</code></p>)}
      </details>}
      {execution.control_version !== undefined && execution.state === 'queued' && <ActionButton permission="edit" type="button" disabled={busy || !!error}
        onClick={() => void control('cancel')}>Cancel queued edit</ActionButton>}
      {execution.state === 'cancelled' &&
        <p role="status">The edit stopped before the worker claimed it.</p>}
      {(execution.state === 'cancelled' || (execution.state === 'interrupted' && execution.error_code === 'EXECUTION_PREIMAGE_PRESENT'))
        && execution.control_version !== undefined && execution.attempts < 2 && <ActionButton permission="edit" type="button" disabled={busy || !!error}
          onClick={() => void control('retry')}>Queue the same approved edit</ActionButton>}
      {execution.error_code && execution.state !== 'cancelled' && <p role="alert">Execution error: {execution.error_code}</p>}
      {execution.evidence?.human_review&&<section className="task-feedback" aria-label="Recorded execution review"><strong>Recorded execution review</strong>
        <p>{execution.evidence.human_review.decision==='accepted'?'Evidence accepted; no release authorization.':execution.evidence.human_review.decision==='changes_required'?'Changes requested.':'Review decision recorded.'}</p>
        <p dir="auto">{execution.evidence.human_review.note}</p></section>}
      {execution.evidence?.after_sha256 && <>
        <p><strong>Change hash:</strong> <code>{execution.evidence.after_sha256.slice(0, 16)}…</code></p>
        <p><strong>Verification:</strong> byte integrity only. Functional tests not run.</p>
        <details className="technical-details"><summary>Exact reviewed change</summary><p>Execution: <code dir="ltr">{execution.id}</code></p><p>Expected content: <code dir="ltr">{execution.replacement_sha256}</code></p><p>Recorded content: <code dir="ltr">{execution.evidence.after_sha256}</code></p></details>
      </>}
      {execution.state === 'interrupted' && execution.evidence?.verification === 'preimage_present' &&
        <p role="status">Readback found the original file content.</p>}
      {['review_ready', 'reviewed'].includes(execution.state) && execution.evidence &&
        <StaticQAPanel key={execution.id} workspaceId={workspaceId} missionId={mission.id}
          executionId={execution.id} />}
      {execution.state === 'review_ready' && execution.evidence && <>
        {execution.evidence.after_sha256!==execution.replacement_sha256&&<p role="alert">The recorded content hash does not match the expected change. Refresh evidence before reviewing.</p>}
        <label>Decision for this execution <select aria-label="Decision for this execution" value={selectedDecision} onChange={event=>setReviewChoice(event.target.value?{identity:executionIdentity,decision:event.target.value as 'accepted'|'changes_required'}:null)}><option value="">Choose a review decision</option><option value="accepted">Accept recorded evidence</option><option value="changes_required">Request changes</option></select></label>
        <label htmlFor={`review-${mission.id}`}>Review note (required)</label>
        <textarea id={`review-${mission.id}`} dir="auto" aria-describedby={`review-help-${mission.id}`} maxLength={1000} value={note} onChange={event => setNote(event.target.value)} rows={2}
          placeholder="Explain what you checked; byte-integrity is not functional QA."/>
        <small id={`review-help-${mission.id}`}>Explain your decision in at least 5 characters · {note.trim().length}/1000</small>
        <div className="mission-review-actions">
          <ActionButton permission="review" disabled={busy || !!error || !selectedDecision || note.trim().length < 5 || !execution.evidence_sha256 || execution.control_version===undefined || !reviewRevisionMatches('execution',execution.replacement_sha256) || execution.evidence.after_sha256!==execution.replacement_sha256} onClick={() => { if(selectedDecision)void review(selectedDecision); }}>{selectedDecision==='accepted'?'Accept this execution evidence':selectedDecision==='changes_required'?'Request changes to this execution':'Choose a decision'}</ActionButton>
        </div>
      </>}
    </>}
  </div>;
}
