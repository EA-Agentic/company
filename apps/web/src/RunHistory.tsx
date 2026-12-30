import {useEffect,useRef,useState} from 'react';
import {api,type RunHistory as History,type RunHistoryEventPage} from './api';
import {formatModelAmount} from './budgetAmounts';
import {readContextVersion} from './pendingReads';

export default function RunHistory({workspaceId,conversationId,turnId,currentRunId}:{
  workspaceId:string;conversationId:string;turnId:string;currentRunId:string;
}) {
  const [history,setHistory]=useState<History|null>(null);
  const [selected,setSelected]=useState('');
  const [page,setPage]=useState<RunHistoryEventPage|null>(null);
  const [step,setStep]=useState(0);
  const [pageStarts,setPageStarts]=useState<number[]>([0]);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const generation=useRef(0);
  useEffect(()=>{
    const clear=()=>{generation.current++;setHistory(null);setSelected('');setPage(null);setBusy(false);setError('');};
    clear();
    window.addEventListener('agentic_company:permissions-refresh',clear);
    window.addEventListener('agentic_company:session-expired',clear);
    return()=>{generation.current++;window.removeEventListener('agentic_company:permissions-refresh',clear);window.removeEventListener('agentic_company:session-expired',clear);};
  },[workspaceId,conversationId,turnId,currentRunId]);
  async function load(){
    const ticket=++generation.current, context=readContextVersion();
    setBusy(true);setError('');setHistory(null);setSelected('');setPage(null);
    try {
      const next=await api.conversationRunHistory(workspaceId,conversationId,turnId);
      if(ticket!==generation.current||context!==readContextVersion())return;
      if(next.schema_version!==1||next.historical_only!==true||next.current_run_id!==currentRunId||
         next.replay_available!==false||next.reproduction_available!==false||
         next.attempts[0]?.id!==currentRunId||
         next.attempts.some((item,index)=>!Number.isSafeInteger(item.version)||item.version<1||
           (index>0&&item.state!=='paused')||
           (item.resume_from_run_id??null)!==(next.attempts[index+1]?.id??null))||
         next.attempts.some(item=>!item.id||item.historical_only!==true||
           item.replay_available!==false||item.reproduction_available!==false)||
         new Set(next.attempts.map(item=>item.id)).size!==next.attempts.length){setError('Current Run changed. Refresh Run details first.');return;}
      setHistory(next);
    } catch {if(ticket===generation.current&&context===readContextVersion())setError('Run history is unavailable with current access.');}
    finally{if(ticket===generation.current)setBusy(false);}
  }
  async function events(id:string,starts:number[]=[0]){
    const after=starts[starts.length-1];
    const ticket=++generation.current, context=readContextVersion();
    setBusy(true);setError('');setSelected(id);setPage(null);
    try {
      const next=await api.conversationRunHistoryEvents(workspaceId,conversationId,turnId,id,after);
      if(ticket===generation.current&&context===readContextVersion()){
        const attempt=history?.attempts.find(row=>row.id===id);
        const last=next.items.at(-1);
        if(!attempt||next.historical_only!==true||next.run_id!==id||typeof next.history_complete!=='boolean'||
          (next.next_cursor!==null&&!Number.isSafeInteger(next.next_cursor))||
          (next.next_cursor!==null&&next.next_cursor!==next.items[next.items.length-1]?.cursor)||
          next.items.some((event,i)=>!Number.isSafeInteger(event.cursor)||
          !Number.isSafeInteger(event.run_version)||event.run_version<1||event.run_version>attempt.version||
          (i>0&&event.run_version<=next.items[i-1].run_version)||
          event.run_id!==id||event.cursor<=(i?next.items[i-1].cursor:(after??0))))throw new Error('Run changed');
        if(next.history_complete&&(!last||
           (after===0&&(next.items[0].run_version!==1||next.items[0].state!=='queued'))||
           next.items.some((event,i)=>i>0&&event.run_version!==next.items[i-1].run_version+1)||
           (next.next_cursor===null&&(last.run_version!==attempt.version||last.state!==attempt.state))))
          throw new Error('Attempt changed since history loaded');
        setPageStarts(starts);setStep(0);setPage(next);
      }
    } catch {if(ticket===generation.current&&context===readContextVersion()){setHistory(null);setError('Recorded events unavailable. Refresh Run history.');}}
    finally{if(ticket===generation.current)setBusy(false);}
  }
  return <section aria-label="Recorded Run attempts">
    <h4>Recorded attempts</h4>
    <p>Inspect the current Run and paused predecessors. This read-only history never repeats a provider call, restores a grant or authorizes another execution.</p>
    <button type="button" disabled={busy} onClick={()=>void load()}>{history?'Refresh recorded attempts':'Load recorded attempts'}</button>
    {busy&&<p role="status">Reading recorded history…</p>}{error&&<p role="alert">{error}</p>}
    {history&&<ol>{history.attempts.map(run=><li key={run.id}>
      <strong>{run.id===currentRunId?'Current Run':'Previous Run'} · {run.state}</strong>
      <p dir="ltr"><code>{run.id}</code> · v{run.version}</p>
      <p>{run.input_tokens_used??'Unknown'} input / {run.output_tokens_used??'unknown'} output tokens</p>
      {run.resume_from_run_id&&<p>Continues recorded Run <code dir="ltr">{run.resume_from_run_id}</code></p>}
      {run.reservation&&<p>Reservation {run.reservation.state}: {formatModelAmount(run.reservation.reserved_microcredits??run.reservation.reserved_microusd,run.reservation.currency)}.
        Actual: {formatModelAmount(run.reservation.actual_microcredits??run.reservation.actual_microusd,run.reservation.currency)}.</p>}
      <details><summary>Recorded configuration and checkpoint</summary>
        {run.recording&&<>
          <p>Release pin <code dir="ltr">{run.recording.release_pin_sha256??'Unavailable'}</code></p>
          <p>Input digest <code dir="ltr">{run.recording.input_sha256??'Unavailable'}</code></p>
          <p>Output digest <code dir="ltr">{run.recording.output_sha256??'Unavailable'}</code></p>
          <p>Sandbox reproduction and forking require separate authorization.</p>
          {run.recording.reproduction_blockers.includes('inputs_unavailable')&&<p>Inputs cannot be verified with current access.</p>}
          {run.recording.reproduction_blockers.includes('provider_outcome_uncertain')&&<p>Provider outcome uncertain. Do not retry.</p>}
        </>}
        <p>Configuration digest: <code dir="ltr">{run.configuration_sha256}</code></p>
        <p>Price revision: <code dir="ltr">{run.price_revision_id??'Not recorded'}</code></p>
        <p>Capacity revision: <code dir="ltr">{run.capacity_revision_id??'Not recorded'}</code></p>
        {run.resume_checkpoint_sha256&&<p>Continuation digest: <code dir="ltr">{run.resume_checkpoint_sha256}</code></p>}
        <ol>{run.model_calls.map(call=><li key={call.sequence}>Call {call.sequence}: {call.state}
          {call.state==='recorded'&&<> · {call.input_tokens} input / {call.output_tokens} output tokens</>}</li>)}</ol>
      </details>
      <button type="button" disabled={busy} onClick={()=>void events(run.id)}>Read state events</button>
      {selected===run.id&&page&&<div>
        {!page.history_complete&&<p>History is incomplete. Only recorded events are shown.</p>}
        {page.items[step]&&<div role="group" aria-label="Read-only replay">
          <p role="status">Recorded step {step+1} of {page.items.length} on this page · {page.items[step].state}</p>
          <button type="button" disabled={step===0} onClick={()=>setStep(step-1)}>Previous step</button>
          <button type="button" disabled={step+1>=page.items.length} onClick={()=>setStep(step+1)}>Next step</button>
        </div>}
        {page.items.length?<ol>{page.items.map((event,index)=><li key={event.cursor} aria-current={step===index?'step':undefined}>{event.state} · v{event.run_version} · <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time>{event.reason&&<> · {event.reason}</>}</li>)}</ol>:<p>No events in this page.</p>}
        {pageStarts.length>1&&<button type="button" disabled={busy}
          onClick={()=>void events(run.id,pageStarts.slice(0,-1))}>Previous events</button>}
        {page.next_cursor!==null&&<button type="button" disabled={busy}
          onClick={()=>void events(run.id,[...pageStarts,page.next_cursor!])}>Next events</button>}
      </div>}
    </li>)}</ol>}
  </section>;
}
