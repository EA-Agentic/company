import { createPortal } from 'react-dom';
import TaskDiscussion from './TaskDiscussion';
import { ActionButton, ActionForm, useAccess } from './Access';
import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from 'react';
import { api, ApiError, type MissionDocument, type MissionTaskEvent, type TaskInteraction } from './api';
import { readContextVersion } from './pendingReads';
import { useMissionTasks } from './useMissionTasks';
import { taskEvidencePath } from './reviewLinks';
import { functionalQAState } from './workBoard';
import { taskStatus } from './taskStatus';
import { agentConfigurationPath, taskPath, workspacePath } from './routes';
import './MissionTaskBoard.css';
import TaskFunctionalQAPanel from './TaskFunctionalQAPanel';
import TaskNativeRunPanel from './TaskNativeRunPanel';
import TaskDependencyMap from './TaskDependencyMap';
import TaskTags from './TaskTags';
import TaskWorkReports, { WorkReportAttachment } from './TaskWorkReports';
import MissionDocuments from './MissionDocuments';
import { SkillImprovementDraft } from './SkillImprovements';

type Props = { ownershipSlot?: HTMLElement | null; planSha?: string | null; workspaceId: string; missionId: string; taskId?: string; navigate: (path: string) => void };

function returnSelectionKey(item: TaskInteraction) {
  return item.child_return?.evidence_kind === 'reviewed_document'
    ? `${item.collaboration_id}:${item.child_return.receipt_sha256}`
    : item.collaboration_id;
}

export default function MissionTaskBoard({ ownershipSlot, planSha, workspaceId, missionId, taskId, navigate }: Props) {
  const access = useAccess();
  const store = useMissionTasks(workspaceId, missionId);
  const { tasks, agents, collabs, loading, error, setError, refresh } = store;
  const busy = store.busy || loading || !!error;
  const [taskTitle, setTaskTitle] = useState('');
  const [expectedResult, setExpectedResult] = useState('');
  const [dependsOn, setDependsOn] = useState('');
  const [newKey, setNewKey] = useState(() => 'manual-' + crypto.randomUUID().slice(0, 12));
  const [ownerChoice, setOwnerChoice] = useState<Record<string, string>>({});
  const [capabilityChoice, setCapabilityChoice] = useState<Record<string, string>>({});
  const [specialist, setSpecialist] = useState<Record<string, string>>({});
  const [consultPurpose, setConsultPurpose] = useState<Record<string, string>>({});
  const [consultResult, setConsultResult] = useState<Record<string, string>>({});
  const consultRequests = useRef(new Map<string, { identity: string; requestKey: string }>());
  const [continuationReturn, setContinuationReturn] = useState<Record<string, string>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [reviewChoice, setReviewChoice] = useState<Record<string, { identity: string; decision: '' | 'accepted' | 'changes_required' }>>({});
  const [detailView,setDetailView]=useState<'evidence'|'relations'|'activity'>('evidence');
  useEffect(()=>setDetailView('evidence'),[taskId]);
  const [events, setEvents] = useState<Record<string, MissionTaskEvent[]>>({});
  const [delegations, setDelegations] = useState<Record<string, TaskInteraction[]>>({});
  const [delegateTarget, setDelegateTarget] = useState<Record<string, string>>({});
  const [delegatePurpose, setDelegatePurpose] = useState<Record<string, string>>({});
  const [delegateResult, setDelegateResult] = useState<Record<string, string>>({});
  const [dispatchOwnerCap, setDispatchOwnerCap] = useState<Record<string, string>>({});
  const [dispatchSpecialistCap, setDispatchSpecialistCap] = useState<Record<string, string>>({});
  const relationEpoch = useRef(0);
  const relationScope = useRef('');
  relationScope.current = [workspaceId, missionId, taskId ?? ''].join(':');
  const relationReads = useRef(new Map<string, number>());
  const relationSequence = useRef(0);
  const relationAccess = useRef(access);
  relationAccess.current = access;
  function invalidateRelations() {
    relationEpoch.current++;
    relationReads.current.clear();
    setDelegations({}); setContinuationReturn({}); setEvents({});
  }
  useEffect(() => {
    invalidateRelations();
    const invalidate = () => invalidateRelations();
    window.addEventListener('agentic_company:permissions-refresh', invalidate);
    window.addEventListener('agentic_company:session-expired', invalidate);
    return () => {
      relationEpoch.current++; relationReads.current.clear();
      window.removeEventListener('agentic_company:permissions-refresh', invalidate);
      window.removeEventListener('agentic_company:session-expired', invalidate);
    };
  }, [workspaceId, missionId, taskId]);

  async function act(action: () => Promise<unknown>) {
    await store.act(async () => { await action(); invalidateRelations(); });
  }
  const link = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
      event.preventDefault(); navigate(path);
    }
  };

  async function createManual(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (taskTitle.trim().length < 3 || expectedResult.trim().length < 10) return;
    await act(async () => {
      await api.createMissionTask(workspaceId, missionId, {
        task_key: newKey, title: taskTitle.trim(), expected_result: expectedResult.trim(),
        prerequisite_ids: dependsOn ? [dependsOn] : [],
      });
      setTaskTitle('');
      setExpectedResult('');
      setDependsOn('');
      setNewKey('manual-' + crypto.randomUUID().slice(0, 12));
    });
  }

  function relationRead(key: string) {
    const sequence = ++relationSequence.current, epoch = relationEpoch.current;
    const scope = relationScope.current, context = readContextVersion();
    relationReads.current.set(key, sequence);
    return () => !!relationAccess.current && relationEpoch.current === epoch &&
      relationScope.current === scope && context === readContextVersion() &&
      relationReads.current.get(key) === sequence;
  }
  async function loadEvents(tid: string) {
    const current = relationRead('events:' + tid);
    if (events[tid]) { setEvents(data => { const x = { ...data }; delete x[tid]; return x; }); return; }
    if (!relationAccess.current) return;
    try {
      const history = await api.taskEvents(workspaceId, missionId, tid);
      if (current()) setEvents(data => ({ ...data, [tid]: history }));
    } catch { if (current()) setError('Could not load Task transition events'); }
  }

  async function toggleDelegations(taskId: string) {
    const current = relationRead('delegations:' + taskId);
    if (delegations[taskId]) {
      setDelegations(data => { const next = { ...data }; delete next[taskId]; return next; });
      setContinuationReturn(data => { const next = { ...data }; delete next[taskId]; return next; });
      return;
    }
    if (!relationAccess.current) return;
    try {
      const rows = await api.taskInteractions(workspaceId, missionId, taskId);
      if (current()) setDelegations(data => ({ ...data, [taskId]: rows }));
    } catch (error) {
      if (current()) setError(error instanceof Error ? error.message : 'Could not load delegated work');
    }
  }

  const enabled = agents.filter(a => a.enabled);
  const names = Object.fromEntries(agents.filter(a => a.workspace_id === workspaceId).map(a => [a.id, a.name]));
  const taskNames = Object.fromEntries(tasks.map(t => [t.id, t.title]));

  // The overview and task cards must agree, even during polling and reassignment.
  const currentTasks = tasks.filter(task => planSha && task.plan_sha256 === planSha &&
    task.workspace_id === workspaceId && task.mission_id === missionId);
  const primary = currentTasks.find(task => task.owner_issue && task.state === 'pending')
    ?? currentTasks.find(task => task.state !== 'reviewed') ?? currentTasks[0];
  const selected = tasks.find(task => task.id === taskId);
  const rows = taskId ? (selected ? [selected] : []) : tasks;
  useLinkedSection('task-review-', !!selected, taskId);
  useLinkedSection('task-qa-', !!selected && detailView === 'evidence', taskId);
  useLinkedSection('task-reports-', !!selected && detailView === 'evidence', taskId);
  useLinkedSection('documents-', !!selected && detailView === 'evidence', taskId);
  return <section className="mission-task-board" aria-label={taskId ? 'Task detail' : 'Mission Tasks'}>
    {ownershipSlot && access && !loading && !error && createPortal(
      <div className="mission-ownership" aria-label="Current plan responsibility" role="group">
        {primary ? <>
          <span>Task owner · <strong><bdi>{primary.owner_agent_id ? names[primary.owner_agent_id] ?? 'Profile unavailable' : 'Not assigned'}</bdi></strong></span>
          <a href={taskPath(workspaceId, missionId, primary.id)} onClick={link(taskPath(workspaceId, missionId, primary.id))}>
            <bdi>{primary.title}</bdi></a>
          <span>{taskStatus(primary, agents).label}</span>
          <span>Independent QA · {functionalQAState(primary.functional_qa?.state)?.label ?? 'No status recorded'}</span>
          {currentTasks.length > 1 && <a href={'#tasks-' + missionId}>All {currentTasks.length} current plan tasks</a>}
        </> : <span>{planSha ? 'No tasks recorded for this plan.' : 'Current plan revision unavailable.'}</span>}
      </div>, ownershipSlot)}
    <div className="mission-task-content">
      <div className="mission-task-heading">
        <div>{taskId ? <h2>Task work & evidence</h2> : <h3>Tasks</h3>}
          <p>One accountable owner per Task. Advisory work does not require a repository.</p></div>
        <button type="button" disabled={loading || store.busy}
          onClick={() => void refresh()}>Refresh Tasks</button>
      </div>
      {error && <p className="mission-error" role="alert">{error} Refresh Tasks before deciding or retrying an action.</p>}
      {loading && <p className="mission-task-muted" role="status">Loading Tasks and owners…</p>}
      {!loading && !error && taskId && !selected && <div className="empty-state">
        <h3>Task unavailable</h3><p>This Task is not in this Mission. Return to the Mission or refresh; no other Task is selected automatically.</p>
      </div>}
      {!loading && !error && !taskId && !tasks.length && <>
        <p className="mission-task-muted">No Tasks yet. Create the approved Plan's Task graph. This does not start work.</p>
        <ActionButton permission="edit" type="button" disabled={busy} onClick={() =>
          void act(() => api.materializeMissionTasks(workspaceId, missionId))}>
          Create Tasks from approved Plan
        </ActionButton>
      </>}
      {!taskId && !loading && !error && <details className="custom-task-details"><summary>Add a custom Task</summary>
      <ActionForm permission="edit" className="mission-task-create" onSubmit={e => { void createManual(e); }}>
        <p>Use this when the approved Plan needs an additional bounded Task.</p>
        <label>Task title <input dir="auto" required maxLength={160} minLength={3} value={taskTitle}
          onChange={e => setTaskTitle(e.target.value)} placeholder="Investigate the API failure" /></label>
        <label>Expected result <input dir="auto" required maxLength={600} minLength={10} value={expectedResult}
          onChange={e => setExpectedResult(e.target.value)}
          placeholder="A grounded, reviewable recommendation or test result" /></label>
        {tasks.length > 0 && <label>Prerequisite <select value={dependsOn}
          onChange={e => setDependsOn(e.target.value)}>
          <option value="">No prerequisite</option>
          {tasks.map(t =>
            <option key={t.id} value={t.id}>{t.task_key} — {t.title.slice(0, 60)}</option>)}
        </select></label>}
        <ActionButton permission="edit" disabled={busy || taskTitle.trim().length < 3 ||
          expectedResult.trim().length < 10}>Add Task</ActionButton>
      </ActionForm></details>}
      {!taskId && !loading && !error && tasks.length > 0 && <TaskDependencyMap
        workspaceId={workspaceId} missionId={missionId} tasks={tasks} agents={agents} navigate={navigate}/>}
      <div className="mission-task-cards">
        {rows.map(task => {
          const selectedOwner = ownerChoice[task.id] ?? '';
          const consultAgent = specialist[task.id] ?? '';
          const purpose = consultPurpose[task.id] ?? ('Investigate: ' + task.title);
          const expected = consultResult[task.id] ?? task.expected_result;
          const verifiedReturns = (delegations[task.id] ?? []).filter(item =>
            item.kind === 'delegate' && item.return_status === 'verified' && (item.child_return?.evidence_kind === 'consultation' || item.child_return?.evidence_kind === 'reviewed_document'));
          const selectedReturn = continuationReturn[task.id] ?? '';
          const selectedChild = verifiedReturns.find(item => returnSelectionKey(item) === selectedReturn);
          const selectedDocument = selectedChild?.child_return?.evidence_kind === 'reviewed_document' ? selectedChild : undefined;
          const consultationLimitReached = (task.consultation_count ?? 0) >= (task.consultation_limit ?? 6);
          const note = reviewNotes[task.id] ?? '';
          const reviewIdentity = [task.id, task.version, task.plan_sha256, task.evidence_sha256].join(':');
          const decision = reviewChoice[task.id]?.identity === reviewIdentity ? reviewChoice[task.id].decision : '';
          const consultation = collabs.find(c => c.id === task.consultation_id);
          const unknownConsultation = task.consultation_error === 'CONSULTATION_OUTCOME_UNKNOWN' ||
            consultation?.state === 'unknown';
          const evidence = task.evidence_kind === 'consultation' ? collabs.find(c =>
            c.id === task.evidence_ref_id && c.mission_id === missionId && c.from_agent_id === task.owner_agent_id) : undefined;
          const availableSpecialists = enabled.filter(a => a.id !== task.owner_agent_id);
          const sendTo = delegateTarget[task.id] ?? '';
          const delegatedPurpose = delegatePurpose[task.id] ?? ('Investigate: ' + task.title);
          const delegatedResult = delegateResult[task.id] ?? task.expected_result;
          const selectedProfile = enabled.find(a => a.id === task.owner_agent_id);
          const autoText = capabilityChoice[task.id] ?? task.required_capabilities.join(', ');
          const autoCapabilities = autoText.split(',').map(value=>value.trim().toLowerCase());
          const dispatchOwner = (dispatchOwnerCap[task.id] ?? (task.required_capabilities.length?task.required_capabilities.join(', '):selectedProfile?.capabilities[0]??'')).trim();
          const ownerCapabilities = dispatchOwner.split(',').map(value=>value.trim().toLowerCase());
          const dispatchSpecialist = (dispatchSpecialistCap[task.id] ?? 'research').trim();
          const validCapability = (value: string) => /^[a-zA-Z][a-zA-Z0-9_.:-]{1,59}$/.test(value);
          const validCapabilities = (values:string[]) => values.length>=1&&values.length<=5&&new Set(values).size===values.length&&values.every(validCapability);
          const status = taskStatus(task, agents);
          const latestReport = task.work_reports?.[0];
          const qaState = functionalQAState(task.functional_qa?.state);
          const qaPath = taskEvidencePath(workspaceId, missionId, task.id, task.functional_qa);
          const path = taskPath(workspaceId, missionId, task.id);
          const setup = taskId && access?.manage && task.owner_agent_id ? agentConfigurationPath(workspaceId,task.owner_agent_id)
            + '?' + new URLSearchParams({mission:missionId, task:task.id}) : null;
          const linkedTasks = (ids: string[]) => ids.map(id => {
            const prerequisite = tasks.find(item => item.id === id);
            return prerequisite ? <li key={id}><a href={taskPath(workspaceId, missionId, id)} onClick={link(taskPath(workspaceId, missionId, id))}>{prerequisite.title}</a></li>
              : <li key={id}>Referenced work is not in the current Task list. Inspect delegation returns or refresh.</li>;
          });
          return <article key={task.id} className="mission-task-card">
            <div className="mission-task-row">
              <div>{taskId ? <h3 dir="auto">{task.title}</h3> : <a className="task-title-link" dir="auto" href={path} onClick={link(path)}>{task.title}</a>}
                <small>Accountable owner: {task.owner_agent_id
                  ? (names[task.owner_agent_id] ?? 'Profile unavailable') : 'Not assigned'}{setup && <> · <a href={setup} onClick={link(setup)}>Open agent setup</a></>}</small></div>
              <span className={'mission-state ' + status.tone}>{status.label}</span>
            </div>
            {qaState && <a href={qaPath} onClick={link(qaPath)}>{qaState.label} · View QA evidence</a>}
            <p dir="auto">{task.expected_result}</p>
            {!!task.required_capabilities.length&&<p>Required capabilities: {task.required_capabilities.join(', ')}</p>}
            <div className="task-next"><strong>Next step</strong><p>{status.next}</p></div>
            {!taskId ? <>
              {latestReport && <div className="task-work-preview">
                <p dir="auto">{latestReport.summary}</p>
                <WorkReportAttachment workspaceId={workspaceId} report={latestReport}/>
              </div>}
              <a href={path} onClick={link(path)}>Open Task →</a>
            </> : <>
            <TaskTags key={task.id} workspaceId={workspaceId} taskId={task.id}/>
            <nav className="task-detail-tabs" aria-label="Task detail sections">{(['evidence','relations','activity'] as const).map(item=><button key={item} type="button" aria-pressed={detailView===item} onClick={()=>setDetailView(item)}>{item[0].toUpperCase()+item.slice(1)}</button>)}</nav>
            {detailView === 'evidence' && <div id={'task-reports-' + task.id} tabIndex={-1}>
              <TaskWorkReports key={task.id} task={task} refresh={() => refresh(false)}/>
              <MissionDocuments key={workspaceId+':'+task.id} workspaceId={workspaceId} missionId={missionId} taskId={task.id} refreshKey={task.version}/>
            </div>}
            {(task.waiting_for_ids.length > 0 || !!task.dependency_blockers?.length) && <div><strong>Prerequisites awaiting required evidence</strong><ul>{linkedTasks(task.waiting_for_ids)}</ul>{task.dependency_blockers?.map(blocker => <p key={blocker.prerequisite_id ?? blocker.prerequisite_key ?? blocker.code}>{blocker.kind?.replaceAll('_', ' ') ?? 'Dependency'} · {blocker.code.replaceAll('_', ' ').toLowerCase()}</p>)}</div>}
            {task.waiting_for_delegated_child_ids.length > 0 && <section className="task-delegated-work" aria-label="Delegated subtasks">
              <h4>Delegated work awaiting independent review</h4>
              <ul>{task.waiting_for_delegated_child_ids.map(id => {
                const child = tasks.find(item => item.id === id);
                if (!child) return <li key={id}>Subtask unavailable. Refresh Tasks to check again.</li>;
                const childPath = taskPath(workspaceId, missionId, id);
                return <li key={id}><a href={childPath} onClick={link(childPath)} dir="auto">{child.title}</a>
                  <small>{taskStatus(child, agents).label} · {child.owner_agent_id ? names[child.owner_agent_id] ?? 'Agent unavailable' : 'Unassigned'}</small>
                </li>;
              })}</ul>
            </section>}
            {task.review_note && <div className="task-feedback"><strong>Recorded review feedback</strong><p dir="auto">{task.review_note}</p></div>}
            {task.review_note && (task.state === 'reviewed' || task.state === 'needs_changes') &&
                <SkillImprovementDraft key={task.id + ':' + task.version} workspaceId={workspaceId}
                    missionId={missionId} taskId={task.id} feedbackVersion={task.version} navigate={navigate}/>}
            {detailView==='evidence'&&<section className="task-evidence-index" aria-label="Task evidence and relationships">
              <h4>Recorded evidence</h4>
              <dl>
                <div><dt>Plan</dt><dd><a href={workspacePath(workspaceId,'missions',missionId)} onClick={link(workspacePath(workspaceId,'missions',missionId))}>Open Mission plan</a> · <span>{task.plan_sha256?'Pinned revision':'Revision unavailable'}</span></dd></div>
                <div><dt>Advice</dt><dd>{task.evidence_kind==='consultation'&&task.evidence_ref_id&&task.evidence_sha256?'Recorded consultation, evidence hash available':task.state==='active'?'Work in progress; outcome not yet known':'No advisory evidence recorded'}</dd></div>
                {task.consultation_run && <div><dt>Specialist model run</dt><dd>
                  {task.consultation_run.state} · {task.consultation_run.reservation_state ?? 'no reservation'}
                  {task.consultation_run.model_calls.map(call => <p key={call.sequence}>Call {call.sequence} · {call.state === 'not_sent' ? 'not sent' : call.state}
                    {call.state === 'recorded' && <> · {call.input_tokens} input / {call.output_tokens} output tokens</>}</p>)}
                </dd></div>}
                <div><dt>Review</dt><dd>{task.state==='reviewed'?'Advice reviewed; no release authorization':task.state==='needs_changes'?'Changes requested':task.state==='review_ready'?'Awaiting independent review':'No completed review'}</dd></div>
                <div><dt>Functional QA</dt><dd>{qaState ? <a href={qaPath} onClick={link(qaPath)}>{qaState.label}</a>
                : <a href={path + '#task-qa-' + task.id}>Inspect QA evidence for this task</a>}</dd></div>
                <div><dt>Citations</dt><dd>No citation relationship is exposed by this Task record. Open the related private conversation in its own context if applicable.</dd></div>
              </dl>
              {task.evidence_kind === 'consultation' && task.evidence_ref_id && <div className="task-advisory-evidence">
                <h4>Submitted advisory evidence</h4>
                {evidence?.response ? <><p dir="auto">{evidence.response}</p>
                  <small>Recorded consultation · {evidence.state} · Review applies to Task version {task.version}</small></> :
                  <p>The referenced response is unavailable in the current scoped records. Refresh Tasks before reviewing the evidence.</p>}
              </div>}
            </section>}
            {taskId && detailView === 'evidence' && <TaskNativeRunPanel
              key={workspaceId + ':' + missionId + ':' + task.id}
              workspaceId={workspaceId} missionId={missionId} task={task} refreshTask={refresh} />}
            {!enabled.length && <p>No enabled Agent profiles are available. <a href={workspacePath(workspaceId, 'team')} onClick={link(workspacePath(workspaceId, 'team'))}>Open Team to configure profiles →</a></p>}
            {!task.owner_agent_id && task.state === 'pending' && <div className="mission-task-actions">
              <select aria-label={'Assign ' + task.task_key} value={selectedOwner}
                onChange={e => setOwnerChoice(v => ({ ...v, [task.id]: e.target.value }))}>
                <option value="">Select accountable Agent</option>
                {enabled.filter(a=>task.required_capabilities.every(cap=>a.capabilities.map(value=>value.toLowerCase()).includes(cap))).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <ActionButton permission="edit" disabled={busy || !selectedOwner} onClick={() => void act(() =>
                api.taskAssign(workspaceId, missionId, task.id, selectedOwner, task.version))}>Assign</ActionButton>
              <input aria-label={'Auto-route ' + task.task_key} maxLength={300}
                value={autoText}
                onChange={e => setCapabilityChoice(v => ({ ...v, [task.id]: e.target.value }))}
                placeholder="Capabilities, comma separated" />
              <ActionButton permission="edit" disabled={busy || !validCapabilities(autoCapabilities)}
                onClick={() => void act(() => api.taskAutoAssign(
                  workspaceId, missionId, task.id, task.version,
                  autoCapabilities))}>
                Find matching Agent
              </ActionButton>
            </div>}
            {task.state === 'pending' && task.waiting_for_ids.length === 0 && !task.dependency_blockers?.length && <div className="mission-task-actions">
              <label>Owner capabilities <input aria-label={'Dispatch owner capability ' + task.task_key}
                value={dispatchOwner} maxLength={300}
                onChange={e => setDispatchOwnerCap(s => ({ ...s, [task.id]: e.target.value }))}
                placeholder="coding, research" /></label>
              <label>Specialist capability <input aria-label={'Dispatch specialist capability ' + task.task_key}
                value={dispatchSpecialist} maxLength={60}
                onChange={e => setDispatchSpecialistCap(s => ({ ...s, [task.id]: e.target.value }))}
                placeholder="research" /></label>
              <ActionButton permission="edit" disabled={busy || !validCapabilities(ownerCapabilities) || !validCapability(dispatchSpecialist)}
                onClick={() => void act(() => api.taskDispatch(
                  workspaceId, missionId, task.id, task.version,
                  ownerCapabilities, [dispatchSpecialist],
                ))}>Dispatch bounded Agent consultation</ActionButton>
            </div>}
            {(task.readiness === 'ready_to_start' ||
              (task.state === 'needs_changes' && task.attempts < task.attempt_limit)) &&
              <ActionButton permission="edit" disabled={busy || !selectedProfile} onClick={() => void act(() =>
                api.taskStart(workspaceId, missionId, task.id, task.version))}>
                {task.state === 'needs_changes' ? 'Start bounded rework' : 'Start Task'}
              </ActionButton>}
            {task.state === 'active' && <>
              {consultationLimitReached && <p role="status">Task consultation limit reached. Review the existing evidence or create a new, explicitly scoped Task.</p>}
              {task.consultation_id && <div className="mission-task-status">
                Specialist consultation: {consultation?.state ?? task.consultation_state ?? 'queued'}
                {unknownConsultation && <p role="status">The provider outcome is unknown. An operator must reconcile it before this work can continue.</p>}
                {task.consultation_state === 'waiting' && ['pending', 'blocked', 'interrupted'].includes(consultation?.state ?? '') &&
                  <ActionButton permission="edit" type="button" disabled={busy} onClick={() => void act(() =>
                    api.stopSpecialistConsultation(workspaceId, task.consultation_id!))}>Stop before send</ActionButton>}
                {consultation?.response && <p>Answer: <span dir="auto">{consultation.response}</span></p>}
              </div>}
              {task.consultation_state === 'waiting' && task.consultation_id &&
                ['blocked', 'interrupted'].includes(consultation?.state ?? '') &&
                <ActionButton permission="edit" disabled={busy} onClick={() => void act(() =>
                  api.retrySpecialistConsultation(workspaceId, task.consultation_id!))}>
                  Retry bounded specialist request
                </ActionButton>}
              {!unknownConsultation && !consultationLimitReached && (!task.consultation_id ||
                (task.attempts > 1 && task.consultation_state !== 'waiting') ||
                (verifiedReturns.length > 0 && task.consultation_state !== 'waiting')) &&
                <div className="mission-task-actions mission-task-consult">
                {verifiedReturns.length > 0 && <label>Reviewed child return <select
                  value={selectedReturn} onChange={e => setContinuationReturn(v => ({...v, [task.id]: e.target.value}))}>
                  <option value="">No child return</option>
                  {verifiedReturns.map(item => <option key={item.collaboration_id} value={returnSelectionKey(item)}>
                    {taskNames[item.child_task_id ?? ''] ?? item.child_task_id?.slice(0, 8) ?? 'Child'} · {item.child_return?.evidence_kind === 'reviewed_document' ? `document revision ${item.child_return.document_revision}` : 'verified consultation'}
                  </option>)}
                </select></label>}
                {selectedReturn && !selectedChild && <p role="status">The selected return changed. Choose the current reviewed return.</p>}
                {task.consultation_id && task.attempts <= 1 && !selectedReturn &&
                  <p>Choose a verified child return to continue this Task.</p>}
                <label>Specialist <select value={consultAgent} onChange={e =>
                  setSpecialist(v => ({ ...v, [task.id]: e.target.value }))}>
                  <option value="">Choose a specialist</option>
                  {availableSpecialists.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select></label>
                <label>Question <textarea dir="auto" rows={2} maxLength={800} value={purpose}
                  onChange={e => setConsultPurpose(v => ({ ...v, [task.id]: e.target.value }))}/></label>
                <label>Expected advice <textarea dir="auto" rows={2} maxLength={800} value={expected}
                  onChange={e => setConsultResult(v => ({ ...v, [task.id]: e.target.value }))}/></label>
                <ActionButton permission="edit" disabled={busy || !consultAgent ||
                  (task.consultation_id !== null && task.attempts <= 1 && !selectedReturn) ||
                  (!!selectedReturn && (!selectedChild || task.waiting_for_delegated_child_ids.length > 0)) ||
                  (!!selectedDocument && selectedDocument.to_agent_id !== consultAgent) || purpose.trim().length < 10 ||
                  expected.trim().length < 10} onClick={() => void act(async () => {
                    const identity = JSON.stringify([workspaceId, missionId, task.id, task.version,
                      consultAgent, purpose.trim(), expected.trim(), selectedReturn, selectedDocument?.child_return?.receipt_sha256]);
                    const pending = consultRequests.current.get(task.id);
                    const requestKey = pending?.identity === identity ? pending.requestKey
                      : 'task-' + crypto.randomUUID().replaceAll('-', '');
                    consultRequests.current.set(task.id, { identity, requestKey });
                    await api.taskConsult(workspaceId, missionId, task.id, {
                      expected_version: task.version,
                      request_key: requestKey,
                      to_agent_id: consultAgent, purpose: purpose.trim(),
                      expected_result: expected.trim(),
                      delegation_return_id: selectedChild?.collaboration_id,
                      expected_document_receipt_sha256: selectedDocument?.child_return?.receipt_sha256,
                    });
                    consultRequests.current.delete(task.id);
                  })}>Consult specialist</ActionButton>
              </div>}
            </>}
            {task.state === 'active' && !unknownConsultation && ['blocked', 'invalid'].includes(task.consultation_state ?? '') && <>
              <p>Consultation is unusable. Explicit rework is required; no fake response is accepted.</p>
              <label>Rework reason <textarea dir="auto" rows={2} value={note} maxLength={1000}
                onChange={e => setReviewNotes(v => ({ ...v, [task.id]: e.target.value }))}/></label>
              <ActionButton permission="edit" disabled={busy || note.trim().length < 10 ||
                task.attempts >= task.attempt_limit}
                onClick={() => void act(() => api.taskRework(
                  workspaceId, missionId, task.id, task.version, note.trim()))}>
                Request bounded rework
              </ActionButton>
            </>}
            {task.owner_agent_id && ['active', 'review_ready'].includes(task.state) && <details className="task-collaboration"><summary>Delegate additional bounded work</summary><div className="mission-task-actions">
              {(task.delegation_depth ?? 0) >= (task.delegation_hop_limit ?? 3) &&
                <p role="status">This Task has reached the delegation limit. Review its work before continuing.</p>}
              <label>Delegate to <select aria-label={'Delegate ' + task.task_key} value={sendTo}
                onChange={e => setDelegateTarget(v => ({ ...v, [task.id]: e.target.value }))}>
                <option value="">Choose an enabled Agent</option>
                {availableSpecialists.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select></label>
              <label>Child scope <textarea dir="auto" value={delegatedPurpose} maxLength={800} rows={2}
                onChange={e => setDelegatePurpose(v => ({ ...v, [task.id]: e.target.value }))}/></label>
              <label>Expected return <textarea dir="auto" value={delegatedResult} maxLength={800} rows={2}
                onChange={e => setDelegateResult(v => ({ ...v, [task.id]: e.target.value }))}/></label>
              <ActionButton permission="edit" disabled={busy || !sendTo ||
                (task.delegation_depth ?? 0) >= (task.delegation_hop_limit ?? 3) ||
                delegatedPurpose.trim().length < 10 ||
                delegatedResult.trim().length < 10}
                onClick={() => void act(() => api.taskDelegate(workspaceId, missionId, task.id, {
                  expected_version: task.version,
                  request_key: 'delegate-' + crypto.randomUUID().replaceAll('-', ''),
                  to_agent_id: sendTo,
                  purpose: delegatedPurpose.trim(), expected_result: delegatedResult.trim(),
                }))}>Request delegated Child Task</ActionButton>
            </div></details>}
            {detailView==='relations'&&<div className="mission-task-history">
              <button type="button" aria-expanded={!!delegations[task.id]} onClick={() => { void toggleDelegations(task.id); }}>
                {delegations[task.id] ? 'Hide delegation returns' : 'Show delegation returns'}
              </button>
              {delegations[task.id]?.map(item => <div key={item.collaboration_id} className="mission-task-status">
                {item.kind} · {item.state} · {item.to_agent_id ? names[item.to_agent_id] ?? item.to_agent_id.slice(0, 8) : 'missing agent'}
                {item.child_task_id && <p>Child Task: {taskNames[item.child_task_id]
                  ? <a href={taskPath(workspaceId, missionId, item.child_task_id)}
                      onClick={link(taskPath(workspaceId, missionId, item.child_task_id))} dir="auto">{taskNames[item.child_task_id]}</a>
                  : item.child_task_id.slice(0, 8)}</p>}
                {item.return_status && <p>Return: {item.return_status}</p>}
                {item.child_return && <p>Verified {item.child_return.evidence_kind==='reviewed_document'?'document':'advisory'} SHA: {item.child_return.evidence_sha256.slice(0, 16)}… ·
                  Return receipt: {item.child_return.receipt_sha256.slice(0, 16)}… · No release authorization</p>}
                {item.child_return?.evidence_kind==='reviewed_document' && <p>
                  <a href={taskPath(workspaceId, missionId, item.child_return.child_task_id)+'?document='+encodeURIComponent(item.child_return.evidence_ref_id)}
                    onClick={link(taskPath(workspaceId, missionId, item.child_return.child_task_id)+'?document='+encodeURIComponent(item.child_return.evidence_ref_id))}>
                    Open returned document revision {item.child_return.document_revision}
                  </a> · Reviewed document, not QA or a model-context grant.
                </p>}
                {access?.review && item.kind==='delegate' && item.child_task_id && item.request_state==='accepted' &&
                  (item.state==='child_created'||(item.state==='returned'&&item.return_status==='stale')) &&
                  ['active','review_ready'].includes(task.state) &&
                  tasks.find(child=>child.id===item.child_task_id) &&
                  <DocumentReturnControl key={[workspaceId,missionId,task.id,task.version,item.collaboration_id,
                    tasks.find(child=>child.id===item.child_task_id)?.version].join(':')}
                    workspaceId={workspaceId} missionId={missionId} parentId={task.id} parentVersion={task.version}
                    childId={item.child_task_id} childVersion={tasks.find(child=>child.id===item.child_task_id)!.version}
                    collaborationId={item.collaboration_id} onRecorded={()=>{invalidateRelations();void refresh();}}/>}
                {item.kind === 'delegate' && item.return_status === 'verified' && item.child_return != null &&
                  task.state === 'active' && <ActionButton permission="edit" type="button"
                    onClick={() => {setContinuationReturn(v => ({...v, [task.id]: returnSelectionKey(item)}));
                      if (item.child_return?.evidence_kind === 'reviewed_document' && item.to_agent_id) {
                        setSpecialist(v => ({...v, [task.id]: item.to_agent_id!}));
                      }
                    }}>
                    {item.child_return.evidence_kind === 'reviewed_document' ? 'Use reviewed document for parent consultation' : 'Use this return for parent consultation'}
                  </ActionButton>}
                {item.kind === 'delegate' && item.request_state === 'pending' && item.to_agent_id && <div>
                  <p>Local single-user operator action. Recipient identity is not authenticated.</p>
                  <ActionButton permission="edit" disabled={busy} onClick={() => void act(() =>
                    api.respondTaskDelegation(workspaceId, item, true))}>Accept delegation locally</ActionButton>
                  <ActionButton permission="edit" disabled={busy} onClick={() => void act(() =>
                    api.respondTaskDelegation(workspaceId, item, false))}>Decline delegation locally</ActionButton>
                </div>}
              </div>)}
            </div>}
            {taskId && <div id={'task-review-' + task.id} tabIndex={-1}>
              <ReviewRevision kind="task" revision={task.version}/>
              {task.state !== 'review_ready' && new URLSearchParams(window.location.search).get('review') === 'task' &&
                <p role="status">This task is currently {status.label.toLowerCase()}.</p>}
            </div>}
            {task.state === 'review_ready' && <>
              <p><strong>Reviewing Task version {task.version}</strong> · Plan {task.plan_sha256.slice(0, 12)}… · Advisory evidence {task.evidence_sha256?.slice(0, 12) ?? 'unavailable'}…</p>
              <p>Specialist advice only. No repository change, functional QA or release is implied.</p>
              <label>Decision for this exact evidence <select aria-label="Decision for this exact evidence" value={decision} onChange={e => setReviewChoice(v => ({ ...v, [task.id]: { identity: reviewIdentity, decision: e.target.value as '' | 'accepted' | 'changes_required' } }))}>
                <option value="">Choose a review decision</option>
                <option value="accepted">Accept advice for dependent Tasks</option>
                <option value="changes_required">Request changes</option>
              </select></label>
              <label>Review note <textarea dir="auto" aria-describedby={'task-review-help-'+task.id} rows={2} value={note} maxLength={1000}
                onChange={e => setReviewNotes(v => ({ ...v, [task.id]: e.target.value }))}/></label>
              <small id={'task-review-help-'+task.id}>Explain your decision in at least 10 characters · {note.trim().length}/1000</small>
              <div className="mission-task-actions">
                {!evidence?.response && <p role="status">Read the submitted response before deciding. Refresh Tasks to retrieve its evidence.</p>}
                {decision === 'accepted' && task.waiting_for_delegated_child_ids.length > 0 &&
                  <p role="status">Review delegated child Tasks before accepting this advice.</p>}
                <ActionButton permission="review" disabled={busy || !evidence?.response || !decision || note.trim().length < 10 || !reviewRevisionMatches('task',task.version) ||
                  (decision === 'accepted' && task.waiting_for_delegated_child_ids.length > 0)}
                  onClick={() => void act(() => api.taskReview(
                    workspaceId, missionId, task.id, task.version, decision as 'accepted' | 'changes_required', note.trim()))}>
                  {decision === 'accepted' ? 'Accept this advisory evidence' : decision === 'changes_required' ? 'Request changes to this advice' : 'Choose a decision'}
                </ActionButton>
              </div>
            </>}
            {detailView==='evidence' && <div id={'task-qa-' + task.id} tabIndex={-1}><TaskFunctionalQAPanel key={workspaceId+':'+task.id}
              workspaceId={workspaceId} missionId={missionId} taskId={task.id} taskVersion={task.version} readOnly={task.state!=='active'} /></div>}
            {task.state === 'reviewed' && <p className="mission-task-reviewed">
              Advice reviewed. Functional QA and release have separate decisions.
            </p>}
            {detailView==='activity'&&<TaskDiscussion key={workspaceId + ':' + task.id} workspaceId={workspaceId} taskId={task.id}
              artifacts={(task.work_reports ?? []).flatMap(report => report.artifact ? [report.artifact] : [])}/>}
            {detailView==='activity'&&<div className="mission-task-history">
              <button type="button" aria-expanded={!!events[task.id]} onClick={() => { void loadEvents(task.id); }}>
                {events[task.id] ? 'Hide event history' : 'Show event history'}
              </button>
              {events[task.id] && <ul>{events[task.id].map((ev, i) =>
                <li key={i}>{ev.event_kind} · {ev.from_state ?? 'new'} → {ev.to_state}
                  {' '}(v{ev.version}){ev.review_feedback && <p dir="auto">{ev.review_feedback}</p>}</li>)}</ul>}
            </div>}
            <details className="technical-details"><summary>Recorded Task details</summary>
              <p>Key: {task.task_key} · State: {task.state} · Readiness: {task.readiness}</p>
              <p>Attempt {task.attempts}/{task.attempt_limit} · Version {task.version}</p>
              <p>Plan SHA: <code dir="ltr">{task.plan_sha256}</code></p>
              {task.evidence_sha256&&<p>Evidence SHA: <code dir="ltr">{task.evidence_sha256}</code></p>}
              {task.evidence_ref_id&&<p>Evidence reference: <code dir="ltr">{task.evidence_kind} / {task.evidence_ref_id}</code></p>}
            </details>
            </>}
          </article>;
        })}
      </div>
    </div>
  </section>;
}
import ReviewRevision, {reviewRevisionMatches} from './ReviewRevision';
import { useLinkedSection } from './useLinkedSection';


/** Parent-side return decision; exact bytes and versions are checked before the explicit write. */
function DocumentReturnControl({workspaceId,missionId,parentId,parentVersion,childId,childVersion,collaborationId,onRecorded}:{
  workspaceId:string;missionId:string;parentId:string;parentVersion:number;childId:string;childVersion:number;
  collaborationId:string;onRecorded:()=>void;
}) {
  const access=useAccess();
  const [documents,setDocuments]=useState<MissionDocument[]|null>(null);
  const [selectedId,setSelectedId]=useState('');
  const [content,setContent]=useState<{identity:string;text:string}|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [unknown,setUnknown]=useState(false);
  const running=useRef(false);
  const epoch=useRef(0);
  const requestId=useRef<{identity:string;id:string}|null>(null);
  const currentAccess=useRef(access);
  currentAccess.current=access;
  const selected=documents?.find(doc=>doc.id===selectedId);
  const identity=selected?[selected.id,selected.revision,selected.review_version,selected.content_sha256,
    parentVersion,childVersion].join(':'):'';
  const inspected=!!selected&&content?.identity===identity;
  useEffect(()=>{
    const invalidate=()=>{epoch.current++;running.current=false;setDocuments(null);setSelectedId('');
      setContent(null);setConfirmed(false);setBusy(false);setError('');setUnknown(false);requestId.current=null;};
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return()=>{epoch.current++;running.current=false;
      window.removeEventListener('agentic_company:permissions-refresh',invalidate);
      window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[]);
  async function perform(action:(current:()=>boolean)=>Promise<void>){
    if(running.current||!currentAccess.current?.review)return;
    const seq=++epoch.current,context=readContextVersion();
    const current=()=>seq===epoch.current&&context===readContextVersion()&&!!currentAccess.current?.review;
    running.current=true;setBusy(true);setError('');
    try{await action(current);}catch(cause){if(current())setError(cause instanceof Error?cause.message:'Document return unavailable.');}
    finally{if(seq===epoch.current){running.current=false;setBusy(false);}}
  }
  async function find(){
    if(unknown){setError('The previous return may have succeeded. Refresh the parent Task before choosing another document.');return;}
    setDocuments(null);setSelectedId('');setContent(null);setConfirmed(false);
    await perform(async current=>{
      const page=await api.missionDocuments(workspaceId,missionId,childId);
      if(!current())return;
      if(page.items.some(doc=>doc.workspace_id!==workspaceId||doc.mission_id!==missionId||doc.task_id!==childId))
        throw new Error('Document scope differs from the delegated child.');
      setDocuments(page.items.filter(doc=>doc.visibility==='workspace'&&doc.availability==='available'&&
        doc.latest_review?.decision==='accepted'&&doc.latest_review.review_version===doc.review_version));
    });
  }
  async function preview(){
    if(!selected||!identity)return;
    setContent(null);setConfirmed(false);
    await perform(async current=>{
      const result=await api.missionDocumentPreview(workspaceId,missionId,selected.id,selected.revision,selected.content_sha256);
      const bytes=new TextEncoder().encode(result.content);
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
        byte=>byte.toString(16).padStart(2,'0')).join('');
      if(!current())return;
      if(result.output_id!==selected.id||result.revision!==selected.revision||
        result.sha256!==selected.content_sha256||result.size_bytes!==selected.size_bytes||
        bytes.length!==selected.size_bytes||digest!==selected.content_sha256)
        throw new Error('Document bytes differ from the selected reviewed revision.');
      setContent({identity,text:result.content});
    });
  }
  async function submit(){
    if(!selected||!inspected||!confirmed||!identity)return;
    if(unknown&&requestId.current?.identity!==identity){setError('Refresh the parent Task to reconcile the unknown return.');return;}
    if(requestId.current?.identity!==identity)requestId.current={identity,id:crypto.randomUUID()};
    const id=requestId.current.id;
    await perform(async current=>{
      try{
        const result=await api.returnTaskDocument(workspaceId,missionId,parentId,collaborationId,{
          request_id:id,parent_version:parentVersion,child_version:childVersion,
          output_id:selected.id,expected_revision:selected.revision,expected_review_version:selected.review_version,
          expected_sha256:selected.content_sha256,confirm:true,
        });
        if(!current())return;
        if(result.evidence_kind!=='reviewed_document'||result.child_task_id!==childId||
          result.evidence_ref_id!==selected.id||result.evidence_sha256!==selected.content_sha256||
          result.document_revision!==selected.revision||result.review_version!==selected.review_version)
          throw new Error('Recorded return identity differs. Refresh the parent Task.');
        setUnknown(false);requestId.current=null;setConfirmed(false);onRecorded();
      }catch(cause){if(current())setUnknown(cause instanceof ApiError&&cause.status===0);throw cause;}
    });
  }
  if(!access?.review)return null;
  return <details className="technical-details"><summary>Return a reviewed child document</summary>
    <p>Choose an independently accepted shared document from the current child attempt. This records a reference, not Task completion, QA or automatic model input.</p>
    <ActionButton permission="review" type="button" disabled={busy||unknown} onClick={()=>void find()}>Find reviewed documents</ActionButton>
    {documents&&<label>Exact reviewed document<select value={selectedId} disabled={busy||unknown}
      onChange={event=>{setSelectedId(event.target.value);setContent(null);setConfirmed(false);}}>
      <option value="">{documents.length?'Choose revision':'No eligible reviewed document on this page'}</option>
      {documents.map(doc=><option key={doc.id} value={doc.id}>{doc.title} · v{doc.revision} · review {doc.review_version}</option>)}
    </select></label>}
    {selected&&<><p>Document SHA: <code dir="ltr">{selected.content_sha256}</code></p>
      <ActionButton permission="review" type="button" disabled={busy} onClick={()=>void preview()}>Inspect exact document</ActionButton>
      {inspected&&<><div className="document-content" dir="auto" tabIndex={0}>{content?.text}</div>
        <label><input type="checkbox" checked={confirmed} disabled={busy}
          onChange={event=>setConfirmed(event.target.checked)}/>Return this exact document to parent Task version {parentVersion} from child version {childVersion}.</label></>}
      <ActionButton permission="review" type="button" disabled={busy||!inspected||!confirmed} onClick={()=>void submit()}>
        {busy?'Checking…':'Record document return'}
      </ActionButton></>}
    {unknown&&<p role="status">Return outcome unknown. Refresh the parent Task or retry the identical request.</p>}
    {error&&<p role="alert">{error}</p>}
  </details>;
}
