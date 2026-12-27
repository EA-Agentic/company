import { GuidedTextarea } from './ui/GuidedTextarea';
import { useEffect, useRef, useState } from 'react';
import { ActionButton, ActionForm } from './Access';
import { api, type ManualTask, type ManualTaskProgress as ProgressEvent } from './api';

type Action = 'start' | 'pause' | 'report_done' | 'reopen';
const actionLabels: Record<string,string> = {start:'Started by owner',pause:'Returned to pending',report_done:'Owner reported completion (not independently verified)',reopen:'Reopened by owner'};
export default function ManualTaskProgress({workspaceId,task,onChanged}: {workspaceId:string;task:ManualTask;onChanged:()=>Promise<void>}) {
  const [events,setEvents]=useState<ProgressEvent[]>([]);const [cursor,setCursor]=useState<number|null>(null);
  const [open,setOpen]=useState(false);const [action,setAction]=useState<Action|null>(null);const [note,setNote]=useState('');
  const [pending,setPending]=useState(false);const [busy,setBusy]=useState(false);const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  const [activityError,setActivityError]=useState('');
  const requestId=useRef(crypto.randomUUID());const generation=useRef(0);
  async function load(after?:number) {
    const ticket=++generation.current;
    setLoading(true);setActivityError('');
    try {const page=await api.manualTaskProgress(workspaceId,task.id,after);if(ticket!==generation.current)return;
      setEvents(rows=>after?[...rows,...page.items.filter(item=>!rows.some(row=>row.id===item.id))]:page.items);setCursor(page.next_cursor);
    } catch(cause){if(ticket===generation.current)setActivityError(cause instanceof Error?cause.message:'Unable to load activity');}
    finally { if(ticket===generation.current)setLoading(false); }
  }
  useEffect(()=>{if(open)void load();return()=>{generation.current++;};},[open,workspaceId,task.id]);
  async function submit(chosen:Action) {
    if(busy || (pending && action!==chosen) || (!pending && (chosen==='start'||chosen==='report_done') && !!task.unfinished_prerequisites))return;
    setAction(chosen);setBusy(true);setPending(true);setError('');
    try {
      await api.reportManualTaskProgress(workspaceId,task.id,{request_id:requestId.current,expected_version:task.version,action:chosen,note:note.trim()});
      requestId.current=crypto.randomUUID();setPending(false);setAction(null);setNote('');await onChanged();
      if(open)void load();
    } catch(cause){setError(cause instanceof Error?cause.message:'Unable to update progress');}
    finally{setBusy(false);}
  }
  const owner=task.owner_type==='human' && task.owner_is_current_user;
  const waiting=!!task.unfinished_prerequisites;
  return <div className="manual-task-progress">
    {waiting && <p role="status">Waiting for {task.unfinished_prerequisites} prerequisite completion {task.unfinished_prerequisites===1?'report':'reports'}.</p>}
    {owner && task.state==='pending' && <ActionButton permission="edit" type="button" className="manual-task-primary-action" disabled={busy || (pending ? action!=='start' : waiting)} onClick={()=>void submit('start')}>{pending && action==='start'?'Retry start':'Start manual work'}</ActionButton>}
    {owner && task.state==='human_in_progress' && <>
      <ActionButton permission="edit" type="button" disabled={busy || (pending && action!=='pause')} onClick={()=>void submit('pause')}>{pending && action==='pause'?'Retry pause':'Return to pending'}</ActionButton>
      {!action && <ActionButton permission="edit" type="button" className="manual-task-primary-action" disabled={busy || waiting} onClick={()=>setAction('report_done')}>Report completion</ActionButton>}
    </>}
    {owner && task.state==='human_reported_done' && !action && <ActionButton permission="edit" type="button" disabled={busy} onClick={()=>setAction('reopen')}>Reopen work</ActionButton>}
    {(action==='report_done' || action==='reopen') && <ActionForm permission="edit" className="manual-task-form" onSubmit={event=>{event.preventDefault();void submit(action);}}>
      <label>{action==='report_done'?'What was completed?':'Why reopen?'}<GuidedTextarea minimum={10} dir="auto" minLength={10} maxLength={1000} required value={note} disabled={pending} onChange={event=>setNote(event.target.value)}/></label>
      <ActionButton permission="edit" type="submit" disabled={busy || (!pending && action==='report_done' && waiting) || note.trim().length<10}>{pending?'Retry same report':action==='report_done'?'Save completion report':'Reopen task'}</ActionButton>
      {!pending && <button type="button" onClick={()=>{setAction(null);setNote('');}}>Cancel</button>}
    </ActionForm>}
    {error && <p role="alert">{error}</p>}
    {pending && !busy && <p>Refresh activity before starting a new request. <button type="button" onClick={()=>{setOpen(true);void load();}}>Refresh activity</button> <button type="button" onClick={()=>{requestId.current=crypto.randomUUID();setPending(false);setAction(null);setNote('');void onChanged();}}>Start a new request</button></p>}
    <details open={open} onToggle={event=>setOpen(event.currentTarget.open)}><summary>Manual activity</summary>
      {open && activityError && <p role="alert">{activityError} <button type="button" onClick={()=>void load()}>Retry</button></p>}
      {open && (events.length ? <ol>{events.map(item=><li key={item.id}><strong>{actionLabels[item.action] ?? 'Manual update'}</strong>{item.note && <p>{item.note}</p>}<small>{item.actor_is_current_user?'You':'Workspace member'} · version {item.task_version}</small></li>)}</ol> : loading ? <p role="status">Loading activity…</p> : !activityError && <p>No manual activity yet.</p>)}
      {open && cursor && <button type="button" onClick={()=>void load(cursor)}>Load more activity</button>}
    </details>
  </div>;
}
