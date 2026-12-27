import TaskDiscussion from './TaskDiscussion';
import { useEffect, useId, useRef, useState } from 'react';
import { ActionButton, ActionForm, useAccess } from './Access';
import { readContextVersion } from './pendingReads';
import ActionReadiness from './ui/ActionReadiness';
import { api, ApiError, type ManualTask, type ManualTaskFilters, type OrgAgent } from './api';
import './ManualTasks.css';
import ManualTaskProgress from './ManualTaskProgress';
import ManualTaskRelationshipsPanel from './ManualTaskRelationshipsPanel';
import TaskTags from './TaskTags';
import { conversationPath, manualTaskPath, workspaceAssistantPath, workspacePath } from './routes';
import { workCardState } from './workBoard';

export default function ManualTasks({workspaceId, taskId, navigate, showList=true, onCreated, onChanged, returnPath}: {
  workspaceId: string;
  taskId?: string;
  navigate: (path: string) => void;
  showList?: boolean;
  onCreated?: (taskId: string) => void;
  onChanged?: () => void;
  returnPath?: string;
}) {
  const fieldId = useId();
  const access = useAccess();
  const writeLock = useRef(false);
  const scopeGeneration = useRef(0);
  const [validation, setValidation] = useState(false);
  const errorSummary = useRef<HTMLDivElement>(null);
  const [tasks, setTasks] = useState<ManualTask[]>([]);
  const [agents, setAgents] = useState<OrgAgent[]>([]);
  const [agentsError, setAgentsError] = useState(false);
  const [cursor, setCursor] = useState<string | null>(null);
  const [title, setTitle] = useState('');
  const [result, setResult] = useState('');
  const [owner, setOwner] = useState('');
  const [priority, setPriority] = useState<ManualTask['priority']>('normal');
  const [dueOn, setDueOn] = useState('');
  const [filterPriority, setFilterPriority] = useState('');
  const [filterOwner, setFilterOwner] = useState('');
  const [filterState, setFilterState] = useState('');
  const [filterDue, setFilterDue] = useState('');
  const [filterQuery, setFilterQuery] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [editFailure, setEditFailure] = useState<{message:string; conflict:boolean} | null>(null);
  const editAlert = useRef<HTMLDivElement>(null);
  useEffect(() => { if (editFailure) editAlert.current?.focus(); }, [editFailure]);
  const [error, setError] = useState<string | null>(null);
  const [attempted, setAttempted] = useState(false);
  const [editing, setEditing] = useState<ManualTask | null>(null);
  const [editingOwner, setEditingOwner] = useState('');
  const requestId = useRef(crypto.randomUUID());
  const generation = useRef(0);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const focusedTask = useRef<string | null>(null);
  const appliedFilters = useRef<ManualTaskFilters>({});
  const titleError = validation && (editing?.title ?? title).trim().length < 3 ? 'Enter at least 3 characters.' : '';
  const resultError = validation && (editing?.expected_result ?? result).trim().length < 10 ? 'Describe the outcome in at least 10 characters.' : '';
  const validationSummary = (titleError || resultError) && <div ref={errorSummary} tabIndex={-1} role="alert" className="task-form-errors">
    <strong>Check these fields</strong>
    <ul>{titleError && <li><a href={'#' + fieldId + '-title'}>Task title · {titleError}</a></li>}
      {resultError && <li><a href={'#' + fieldId + '-result'}>Expected result · {resultError}</a></li>}</ul>
  </div>;
  function validFields(taskTitle: string, outcome: string) {
    const valid = taskTitle.trim().length >= 3 && outcome.trim().length >= 10;
    setValidation(!valid);
    if (!valid) window.requestAnimationFrame(() => (document.getElementById(fieldId + (taskTitle.trim().length < 3 ? '-title' : '-result')) ?? errorSummary.current)?.focus());
    return valid;
  }

  async function refresh(after?: string, filters: ManualTaskFilters = appliedFilters.current) {
    const ticket = ++generation.current, context = readContextVersion();
    const live = () => ticket === generation.current && context === readContextVersion();
    setLoading(true);
    if (!after) setCursor(null);
    try {
      const page = taskId ? {items:[await api.manualTask(workspaceId,taskId)],next_cursor:null} : await api.manualTasks(workspaceId, after, filters);
      if (!live()) return;
      setTasks(existing => after ? [...existing, ...page.items.filter(item => !existing.some(row => row.id === item.id))] : page.items);
      setCursor(page.next_cursor); setError(null);
    } catch (cause) { if (live()) {setTasks([]);setCursor(null);setError(cause instanceof Error ? cause.message : 'Unable to load tasks.');} }
    finally { if (live()) setLoading(false); }
  }
  useEffect(() => {
    let active = true;
    const context = readContextVersion();
    const live = () => active && context === readContextVersion();
    const invalidate = () => {
      active=false; generation.current++; scopeGeneration.current++; writeLock.current=false;
      setTasks([]); setAgents([]); setEditing(null); setEditFailure(null); setBusy(false); setError(null); setNotice('');
    };
    setTasks([]); setAgents([]); setAgentsError(false); setLoading(true); setError(null); setEditing(null); setEditFailure(null); setNotice('');
    if (!access) { writeLock.current = false; setBusy(false); }
    if (access) {
      if (taskId || showList) void refresh(); else setLoading(false);
      void api.orgAgents(workspaceId).then(items => {if (live()) setAgents(items);}).catch(() => {if (live()) setAgentsError(true);});
    }
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return () => { active = false; generation.current++; scopeGeneration.current++; window.removeEventListener('agentic_company:permissions-refresh',invalidate); window.removeEventListener('agentic_company:session-expired',invalidate); };
  }, [workspaceId,taskId,showList,access]);
  useEffect(() => {
    if (taskId && !loading && detailHeading.current && focusedTask.current !== taskId) {
      detailHeading.current.focus({ preventScroll: true });
      focusedTask.current = taskId;
    }
  }, [taskId, loading]);

  async function refreshAfterUpdate() {
    const epoch=scopeGeneration.current, context=readContextVersion();
    await refresh();
    if(epoch===scopeGeneration.current && context===readContextVersion())onChanged?.();
  }
  async function submit() {
    if (!access?.edit || writeLock.current || busy || (!attempted && !validFields(title, result))) return;
    writeLock.current=true;
    const epoch=scopeGeneration.current, context=readContextVersion();
    const live=()=>epoch===scopeGeneration.current&&context===readContextVersion();
    setBusy(true); setAttempted(true); setError(null);
    try {
      const created = await api.createManualTask(workspaceId, {request_id: requestId.current, title: title.trim(),
        expected_result: result.trim(), owner_agent_id: owner && owner !== 'self' ? owner : null, assign_to_self: owner === 'self',
        priority, due_on: dueOn || null});
      if (!live()) return;
      requestId.current = crypto.randomUUID(); setTitle(''); setResult(''); setOwner(''); setPriority('normal'); setDueOn(''); setAttempted(false);
      setNotice(`Task “${created.title}” saved. Current filters may hide it.`);
      if (showList) await refresh(); else onCreated?.(created.id);
    } catch (cause) { if(live()) setError(cause instanceof Error ? cause.message : 'Unable to create task.'); }
    finally { if(live()){writeLock.current=false;setBusy(false);} }
  }
  async function saveEdit() {
    if (!access?.edit || !editing || editFailure?.conflict || writeLock.current || busy || (editing.state === 'pending' && !validFields(editing.title, editing.expected_result))) return;
    writeLock.current=true;
    const epoch=scopeGeneration.current, context=readContextVersion();
    const live=()=>epoch===scopeGeneration.current&&context===readContextVersion();
    setBusy(true); setError(null); setEditFailure(null);
    try {
      const updated = await api.updateManualTask(workspaceId, editing.id, {expected_version: editing.version,
        title: editing.title.trim(), expected_result: editing.expected_result.trim(),
        owner_agent_id: editingOwner && editingOwner !== 'self' && editingOwner !== 'existing-human' ? editingOwner : null,
        assign_to_self: editingOwner === 'existing-human' ? null : editingOwner === 'self',
        priority: editing.priority, due_on: editing.due_on});
      if (!live()) return;
      setNotice(taskId ? `Task “${updated.title}” updated.` : `Task “${updated.title}” updated. Current filters may hide it.`); setEditing(null); setEditFailure(null); await refreshAfterUpdate();
    } catch (cause) {
      if (!live()) return;
      if (cause instanceof ApiError && [401,403,404].includes(cause.status)) {
        setEditing(null); setTasks([]); setCursor(null);
        setError('This task is no longer available. Return to Work to check your access.');
        return;
      }
      const conflict = cause instanceof ApiError && cause.status === 409;
      setEditFailure({conflict, message: conflict
        ? 'The task changed. Copy your edits before reloading the saved version.'
        : 'Save could not be confirmed. Your edits are still here. Check the saved task before trying again.'});
    }
    finally { if(live()){writeLock.current=false;setBusy(false);} }
  }
  const back=returnPath ?? workspacePath(workspaceId,'tasks');
  function dismiss() {
    if (busy || writeLock.current) return;
    if (attempted && !window.confirm('The save outcome may be unknown. Leave this request and reconcile it in the inbox?')) return;
    if (!attempted && (editing || (!taskId && (title.trim() || result.trim()))) && !window.confirm('Discard unsaved task changes?')) return;
    navigate(back);
  }
  useEffect(()=>{
    const key=(event:KeyboardEvent)=>{if(event.key==='Escape' && !event.defaultPrevented && taskId && !document.querySelector('dialog[open]')){event.preventDefault();dismiss();}};
    window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key);
  });
  if (!access) return <p role="status">{!taskId && !showList ? 'Checking workspace access…' : 'Confirm workspace access to load this task.'}</p>;
  return <section className="manual-tasks" aria-label="Standalone tasks">
    {taskId ? <a className="manual-task-back" href={back} onClick={event=>{if(event.button===0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey){event.preventDefault();dismiss();}}}>← Back to work</a> : <>
    <ActionForm noValidate className="manual-task-form manual-task-create creation-form" permission="edit" onSubmit={event => {event.preventDefault(); void submit();}}>
       <ActionReadiness workspaceId={workspaceId} action="save_task" title="Manual task readiness"/>
      <small>Task title and expected result are required. Owner, priority and due date are optional.</small>
      {validationSummary}
      <label className="manual-task-main-field">Task title <input id={fieldId + '-title'} aria-invalid={!!titleError}
        aria-describedby={titleError ? fieldId + '-title-error' : undefined} dir="auto" required minLength={3} maxLength={400} value={title} disabled={attempted} placeholder="What needs to be done?"
        onChange={event => setTitle(event.target.value)}/>{titleError && <small id={fieldId + '-title-error'}>{titleError}</small>}</label>
      <label className="manual-task-main-field">Expected result <textarea id={fieldId + '-result'} aria-invalid={!!resultError}
        aria-describedby={resultError ? fieldId + '-result-error' : undefined} dir="auto" required minLength={10} maxLength={600} rows={4} value={result} disabled={attempted} placeholder="Describe what will count as done."
        onChange={event => setResult(event.target.value)}/>{resultError && <small id={fieldId + '-result-error'}>{resultError}</small>}</label>
      <label>Owner <select value={owner} disabled={attempted} onChange={event => setOwner(event.target.value)}>
        <option value="">Assign later</option><option value="self">Me</option>{agents.filter(agent => agent.enabled).map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
      </select></label>
      <details className="manual-task-options"><summary>Priority and due date</summary><div>
      <label>Priority <select value={priority} disabled={attempted} onChange={event => setPriority(event.target.value as ManualTask['priority'])}>
        <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>
      </select></label>
      <label>Due date (optional) <input type="date" value={dueOn} disabled={attempted} onChange={event => setDueOn(event.target.value)}/></label>
      </div></details>
      {agentsError && <p role="status">Agent profiles could not be loaded; tasks can be created without an owner.</p>}
      <div className="manual-task-create-footer"><small>For an Agent run, start from a Mission or conversation.</small>{!showList&&<button type="button" disabled={busy} onClick={dismiss}>Cancel</button>}<ActionButton permission="edit" type="submit" disabled={busy}>{busy ? 'Saving…' : attempted ? 'Retry same request' : 'Create task'}</ActionButton></div>
    </ActionForm>
    {!showList && <p className="manual-task-assistant"><a href={workspaceAssistantPath(workspaceId)}>Plan work with Assistant</a>
      <span> Describe an outcome and have Assistant propose tasks or specialists.</span></p>}
    {attempted && !busy && <p>Check the task inbox before retrying. This request retains its original ID and content. <button type="button" onClick={() => {requestId.current = crypto.randomUUID(); setAttempted(false);}}>Start a new request</button></p>}
    {showList && <form className="manual-task-filters" onSubmit={event => {event.preventDefault(); appliedFilters.current={priority:filterPriority,owner:filterOwner,state:filterState,due_before:filterDue,q:filterQuery.trim()}; setTasks([]); setNotice(''); void refresh();}}>
      <label>Search tasks <input dir="auto" value={filterQuery} maxLength={100} onChange={event=>setFilterQuery(event.target.value)}/></label>
      <label>Filter priority <select value={filterPriority} onChange={event=>setFilterPriority(event.target.value)}><option value="">All priorities</option><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option></select></label>
      <label>Filter owner <select value={filterOwner} onChange={event=>setFilterOwner(event.target.value)}><option value="">All owners</option><option value="mine">Mine</option><option value="human">People</option><option value="agent">Agents</option><option value="unassigned">Unassigned</option></select></label>
      <label>Filter state <select value={filterState} onChange={event=>setFilterState(event.target.value)}><option value="">All states</option><option value="pending">Pending</option><option value="human_in_progress">Manual work in progress</option><option value="human_reported_done">Owner reports done</option></select></label>
      <label>Due on or before <input type="date" value={filterDue} onChange={event=>setFilterDue(event.target.value)}/></label>
      <button type="submit" disabled={busy}>Apply filters</button>
      <button type="button" disabled={busy} onClick={()=>{setFilterPriority('');setFilterOwner('');setFilterState('');setFilterDue('');setFilterQuery('');appliedFilters.current={};setTasks([]);setNotice('');void refresh();}}>Clear filters</button>
    </form>}
    </>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error} {showList && <button type="button" onClick={() => void refresh()}>Refresh tasks</button>}</p>}
    {(taskId || showList) && (loading ? <p role="status">Loading tasks…</p> : error ? null : !tasks.length ? <p>{taskId ? 'Task unavailable.' : 'No tasks match the current filters.'}</p> :
      <ul className="manual-task-list">{tasks.map(task => <li key={task.id}>
        <header className="manual-task-summary">
          <div className="manual-task-title-row">
            {taskId ? <h2 ref={detailHeading} tabIndex={-1} dir="auto">{task.title}</h2> : <a href={manualTaskPath(workspaceId,task.id)} onClick={event=>{if(event.button===0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey){event.preventDefault();navigate(manualTaskPath(workspaceId,task.id));}}}><strong dir="auto">{task.title}</strong></a>}
            {editing?.id !== task.id && ['pending','human_in_progress','human_reported_done'].includes(task.state) &&
              <ActionButton permission="edit" className="manual-task-edit-button" type="button" disabled={busy} onClick={() => {
                setEditingOwner(task.owner_type === 'human' ? task.owner_is_current_user ? 'self' : 'existing-human' : task.owner_agent_id ?? '');
                setValidation(false); setEditing(task);
              }}>{task.state === 'pending' ? 'Edit task' : 'Change owner'}</ActionButton>}
          </div>
          <div className="manual-task-meta">
            <span className="manual-task-state" data-state={task.state}>{workCardState(task.state, task.unfinished_prerequisites).label}</span>
            <span>Owner <strong dir="auto">{task.owner_type === 'human' ? task.owner_is_current_user ? 'You' : 'Another workspace member' : task.owner_agent_id ? agents.find(a => a.id === task.owner_agent_id)?.name ?? 'Assigned agent' : 'Unassigned'}</strong></span>
            <span className="manual-task-priority">{task.priority} priority</span>{task.due_on && <span>Due <time dateTime={task.due_on}>{task.due_on}</time></span>}
          </div>
        </header>
        <div hidden={editing?.id === task.id}>
          <section className="manual-task-result">
            <h3>Expected result</h3><p dir="auto">{task.expected_result}</p>
          </section>
          {taskId && task.origin_kind === 'conversation_response' && <p className="manual-task-origin">
            {task.origin_conversation_id ? <a href={conversationPath(workspaceId, task.origin_conversation_id)}>Open the Agent conversation</a> : 'Created from a private Agent reply.'}
          </p>}
          {taskId && <TaskTags workspaceId={workspaceId} taskId={task.id} onChanged={onChanged}/>}
          <ManualTaskProgress workspaceId={workspaceId} task={task} onChanged={refreshAfterUpdate}/>
          {taskId && <TaskDiscussion key={workspaceId + ':' + task.id} workspaceId={workspaceId} taskId={task.id}/>}
          {taskId && <ManualTaskRelationshipsPanel workspaceId={workspaceId} task={task}
            navigate={navigate} onChanged={refreshAfterUpdate}/>}
        </div>
        {editing?.id === task.id && <ActionForm noValidate className="manual-task-form manual-task-edit" permission="edit" onSubmit={event => {event.preventDefault(); void saveEdit();}}>
          {editFailure && <div role="alert" tabIndex={-1} ref={editAlert} className="task-form-errors">
            <p>{editFailure.message}</p>
            <button type="button" disabled={busy} onClick={()=>{
              if (!window.confirm('Discard your edits and reload the saved task?')) return;
              setEditing(null); setEditFailure(null); void refresh();
            }}>Reload saved task</button>
          </div>}
          {validationSummary}
          {editing.state === 'pending' && <><label className="manual-task-main-field">Edit title
            <input id={fieldId + '-title'} aria-invalid={!!titleError} aria-describedby={titleError ? fieldId + '-title-error' : undefined}
              autoFocus dir="auto" required minLength={3} maxLength={400} value={editing.title} onChange={event => setEditing({...editing, title: event.target.value})}/>
            {titleError && <small id={fieldId + '-title-error'}>{titleError}</small>}</label>
          <label className="manual-task-main-field">Edit expected result <textarea id={fieldId + '-result'} aria-invalid={!!resultError}
            aria-describedby={resultError ? fieldId + '-result-error' : undefined} dir="auto" rows={6} required minLength={10} maxLength={600}
            value={editing.expected_result} onChange={event => setEditing({...editing, expected_result: event.target.value})}/>
            {resultError && <small id={fieldId + '-result-error'}>{resultError}</small>}</label></>}
          <label>Owner <select autoFocus={editing.state !== 'pending'} value={editingOwner} onChange={event => setEditingOwner(event.target.value)}>
            {editing.state === 'pending' && <option value="">Assign later</option>}<option value="self">Me</option>{editingOwner === 'existing-human' && <option value="existing-human" disabled>Current workspace member</option>}{editing.state === 'pending' && editing.owner_agent_id && !agents.some(agent => agent.id === editing.owner_agent_id && agent.enabled) &&
              <option value={editing.owner_agent_id} disabled>Current owner unavailable</option>}
            {editing.state === 'pending' && agents.filter(agent => agent.enabled).map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
          </select></label>
          {editing.state === 'pending' && <><label>Edit priority <select value={editing.priority} onChange={event => setEditing({...editing, priority:event.target.value as ManualTask['priority']})}>
            <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>
          </select></label>
          <label>Edit due date <input type="date" value={editing.due_on ?? ''} onChange={event => setEditing({...editing,due_on:event.target.value || null})}/></label></>}
          <div className="manual-task-edit-actions">
            <button type="button" disabled={busy} onClick={() => { setEditing(null); setEditFailure(null); detailHeading.current?.focus({ preventScroll: true }); }}>Cancel</button>
            <ActionButton permission="edit" type="submit" disabled={busy || editFailure?.conflict}>Save changes</ActionButton>
          </div>
        </ActionForm>}
      </li>)}</ul>)}
    {(taskId || showList) && cursor && <button type="button" disabled={loading || busy} onClick={() => void refresh(cursor)}>Load more</button>}
  </section>;
}
