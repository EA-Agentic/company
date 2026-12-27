import { GuidedTextarea } from './ui/GuidedTextarea';
import { useEffect, useRef, useState } from 'react';
import {api,ApiError,type OrgAgent,type RoutineDefinition,type RoutineEvent,type RoutineRecord,type RoutineOccurrence,type RoutineOutput,type RoutineCuePage} from './api';
import {useAccess} from './Access';
import {readContextVersion} from './pendingReads';
import {UiPanel,UiButton} from './ui/Primitives';
import {conversationPath} from './routes';
import './ResourceHistory.css';
import './RoutinePanel.css';

const readiness:Record<string,string> = {
  ROUTINE_OWNER_ADMISSION_REQUIRED:'The owner must confirm each due occurrence before sending.',
  ROUTINE_AUTO_SCHEDULER_ENABLED_CHECK_LIVE_SCOPE:'Automatic schedule enabled. Each due slot still requires current access, capacity and budget.',
  ROUTINE_AUTO_SCHEDULER_DISABLED:'The operator has disabled automatic scheduling. No automatic requests can start.',
  ROUTINE_REVIEW_OR_NATIVE_PROFILE_REQUIRED:'Execution requires a reviewed native profile.'
};

function Allowance({definition:d}:{definition:RoutineDefinition}){
  return <div className="routine-allowance">
    <strong>{d.schedule.cadence === 'daily' ? 'Daily' : 'Every '+['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][d.schedule.weekday??0]} at {d.schedule.local_time} · <bdi>{d.schedule.zone}</bdi></strong>
    <p>{d.model_preset} preset · {d.input_tokens.toLocaleString()} input and {d.output_tokens.toLocaleString()} output tokens maximum.</p>
    <p>Up to {d.max_occurrences} occurrences · {d.per_occurrence_limit.toLocaleString()} per occurrence · {d.aggregate_limit.toLocaleString()} total, in millionths of {d.budget_unit === 'USD' ? 'USD' : 'a Codex credit'}.</p>
  </div>;
}

function requestId(){const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;const s=Array.from(b,n=>n.toString(16).padStart(2,'0')).join('');return [s.slice(0,8),s.slice(8,12),s.slice(12,16),s.slice(16,20),s.slice(20)].join('-');}
function initial():RoutineDefinition {
  return {title:'',objective:'',output_contract:'',agent_id:'',model_preset:'default',
    schedule:{cadence:'daily',zone:'UTC',start_on:new Date().toISOString().slice(0,10),local_time:'09:00',weekday:null},
    input_tokens:1024,output_tokens:512,budget_unit:'USD',per_occurrence_limit:10000,aggregate_limit:100000,max_occurrences:10,confirm_workspace_visibility:true,execution_profile:'review_only',confirm_automatic_provider_send:false};
}
export default function RoutinePanel({workspaceId,archived}:{workspaceId:string;archived:boolean}){
  const access=useAccess();
  if(!access)return null;
  return <Routines key={workspaceId+':'+access.role+':'+access.mode} workspaceId={workspaceId} edit={access.edit&&!archived} review={access.review&&!archived} archived={archived} local={access.mode==='local'}/>;
}
function Routines({workspaceId,edit,review,archived,local}:{workspaceId:string;edit:boolean;review:boolean;archived:boolean;local:boolean}){
  const [rows,setRows]=useState<RoutineRecord[]>([]),[next,setNext]=useState<string|null>(null),[agents,setAgents]=useState<OrgAgent[]>([]);
  const [updates,setUpdates]=useState<RoutineCuePage|null>(null);
  const [preferences,setPreferences]=useState<{generation:number;show_optional:boolean}|null>(null);
  async function loadUpdates(live:()=>boolean,after?:string){
    setUpdates(null);
    setPreferences(null);
    const [page,pref]=await Promise.all([api.routineAttention(workspaceId,after),api.routinePreferences(workspaceId)]);
    if(live()){
      setUpdates(page);
      setPreferences(pref);
    }
  }
  const [selected,setSelected]=useState<RoutineRecord|null>(null),[events,setEvents]=useState<RoutineEvent[]>([]),[moreEvents,setMoreEvents]=useState<number|null>(null);
  const [historical,setHistorical]=useState<{version:number;definition:RoutineDefinition;pins:Record<string,unknown>;content_sha256:string}|null>(null);
  const [draft,setDraft]=useState<RoutineDefinition>(initial),[formMode,setFormMode]=useState<'new'|'revise'|null>(null),[visible,setVisible]=useState(false),[note,setNote]=useState('');
  const [occurrences,setOccurrences]=useState<RoutineOccurrence[]>([]),[truncated,setTruncated]=useState(false),[confirmedOccurrence,setConfirmedOccurrence]=useState('');
  const [output,setOutput]=useState<{occurrenceId:string;value:RoutineOutput}|null>(null),[outputConsent,setOutputConsent]=useState(false),[outputNote,setOutputNote]=useState('');
  function clearOutput(){setOutput(null);setOutputConsent(false);setOutputNote('');}
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const seq=useRef(0),locked=useRef(false);
  const draftRequest=useRef<{signature:string;id:string}|null>(null);
  const [loaded,setLoaded]=useState(false);
  const draftTitle=useRef<HTMLInputElement>(null);
  const heading=useRef<HTMLHeadingElement>(null);
  useEffect(()=>{if(formMode)draftTitle.current?.focus();else if(selected)heading.current?.focus();},[formMode,selected]);
  function clear(){setPreferences(null);setLoaded(false);draftRequest.current=null;setUpdates(null);seq.current++;locked.current=false;setRows([]);setNext(null);setAgents([]);setSelected(null);setEvents([]);setMoreEvents(null);setHistorical(null);setOccurrences([]);setTruncated(false);setConfirmedOccurrence('');clearOutput();setDraft(initial());setFormMode(null);setVisible(false);setNote('');setBusy(false);setError('');setNotice('');}
  async function act(fn:(live:()=>boolean)=>Promise<void>,mutation=false){if(locked.current)return;locked.current=true;const ticket=++seq.current,ctx=readContextVersion(),live=()=>seq.current===ticket&&ctx===readContextVersion();setBusy(true);setError('');setNotice('');try{await fn(live);}catch(e){if(live()){
      if(e instanceof ApiError && [401,403].includes(e.status))clear();
      setError((e instanceof Error?e.message:'Request failed')+(mutation?' — Check saved state before resubmitting.':''));
    }}finally{if(live()){locked.current=false;setBusy(false);}}}
  async function refresh(live:()=>boolean){const [page,a]=await Promise.all([api.routines(workspaceId),edit?api.orgAgents(workspaceId):Promise.resolve([])]);if(live()){setLoaded(true);setUpdates(null);setRows(page.items);setNext(page.next_before);setAgents(a);setSelected(null);setEvents([]);setMoreEvents(null);setHistorical(null);setOccurrences([]);setTruncated(false);setConfirmedOccurrence('');clearOutput();setNote('');}}
  async function inspect(id:string,live:()=>boolean){const [r,p,o]=await Promise.all([api.routine(workspaceId,id),api.routineEvents(workspaceId,id),api.routineOccurrences(workspaceId,id)]);if(live()){setSelected(r);setEvents(p.items);setOccurrences(o.items);setTruncated(o.truncated);setConfirmedOccurrence('');clearOutput();setMoreEvents(p.next_before);setHistorical(null);setNote('');setFormMode(null);}}
  useEffect(()=>{clear();void act(refresh);const invalidate=()=>clear();window.addEventListener('agentic_company:permissions-refresh',invalidate);window.addEventListener('agentic_company:session-expired',invalidate);return()=>{seq.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);window.removeEventListener('agentic_company:session-expired',invalidate);};},[workspaceId,edit,review]);
  function patch<K extends keyof RoutineDefinition>(key:K,value:RoutineDefinition[K]){setDraft(old=>({...old,
    ...(key==='confirm_automatic_provider_send'?{}:{confirm_automatic_provider_send:false}),[key]:value}));}
  function schedule(p:Partial<RoutineDefinition['schedule']>){setDraft(old=>({...old,confirm_automatic_provider_send:false,schedule:{...old.schedule,...p}}));}
  function bind(r:RoutineRecord){return {request_id:requestId(),expected_generation:r.generation,expected_version_sha256:r.version_sha256};}
  function submit(){
    if(!visible||!edit||!formMode||draft.execution_profile==='automatic_schedule_native_v1'&&!draft.confirm_automatic_provider_send)return;
    const target=formMode==='revise'?selected:null;
    if(formMode==='revise'&&!target){
      setError('Inspect the current version before starting a revision.');
      return;
    }
    try{
      new Intl.DateTimeFormat('en',{timeZone:draft.schedule.zone});
    }catch{
      setError('Enter an IANA time zone such as America/New_York or UTC.');
      return;
    }
    if(draft.per_occurrence_limit*draft.max_occurrences>draft.aggregate_limit){
      setError('The aggregate limit must cover every occurrence at the per-occurrence limit.');
      return;
    }
    const definition={...draft,confirm_workspace_visibility:true as const};
    const signature=JSON.stringify([target?.id,target?.generation,target?.version_sha256,definition]);
    if(draftRequest.current?.signature!==signature)draftRequest.current={signature,id:requestId()};
    const request_id=draftRequest.current.id;
    void act(async live=>{
      const event=target
        ?await api.routineRevise(workspaceId,target.id,{request_id,expected_generation:target.generation,expected_version_sha256:target.version_sha256,definition})
        :await api.routineCreate(workspaceId,{request_id,definition});
      if(!live())return;
      draftRequest.current=null;
      setFormMode(null);
      setVisible(false);
      setNotice('Immutable routine version recorded. Nothing has been scheduled or executed.');
      await refresh(live);
      if(live())await inspect(event.routine_id,live);
    },true);
  }
  function decision(kind:'accepted'|'changes_required'|'pause'|'archive'){const r=selected;if(!r)return;void act(async live=>{if(kind==='accepted'||kind==='changes_required')await api.routineReview(workspaceId,r.id,{...bind(r),decision:kind,note});else await api.routineTransition(workspaceId,r.id,kind,{...bind(r),note});if(live()){await refresh(live);if(live())await inspect(r.id,live);if(live())setNotice(kind==='accepted'&&r.definition.execution_profile==='automatic_schedule_native_v1'?'Schedule reviewed. Check operator readiness and occurrence history.':'Routine decision recorded.');}},true);}
  function openOutput(id:string){const routine=selected;if(!routine)return;clearOutput();void act(async live=>{const value=await api.routineOutput(workspaceId,routine.id,id);if(live())setOutput({occurrenceId:id,value});});}
  function prepareOutput(){const routine=selected, current=output;if(!routine||!current?.value.can_prepare||!current.value.candidate_sha256||!outputConsent)return;const sha=current.value.candidate_sha256;void act(async live=>{const value=await api.routinePrepareOutput(workspaceId,routine.id,current.occurrenceId,{expected_candidate_sha256:sha,confirm_review_share:true});if(live()){setOutput({occurrenceId:current.occurrenceId,value});setOutputConsent(false);setOutputNote('');setNotice('Exact output shared with current reviewers only.');}},true);}
  function decideOutput(decision:'accepted'|'rejected'){const routine=selected,current=output;if(!routine||!current?.value.can_review||!current.value.candidate_sha256||outputNote.trim().length<10||(decision==='accepted'&&!outputConsent))return;const sha=current.value.candidate_sha256;void act(async live=>{const value=await api.routineDecideOutput(workspaceId,routine.id,current.occurrenceId,{expected_candidate_sha256:sha,decision,note:outputNote,confirm_workspace_publication:decision==='accepted'});if(live()){setOutput({occurrenceId:current.occurrenceId,value});setOutputConsent(false);setOutputNote('');setNotice('Exact output decision recorded. No new Run was started.');}},true);}
  function withdrawOutput(){const routine=selected,current=output;if(!routine||!current?.value.can_withdraw||!current.value.candidate_sha256)return;const sha=current.value.candidate_sha256;void act(async live=>{const value=await api.routineWithdrawOutput(workspaceId,routine.id,current.occurrenceId,{expected_candidate_sha256:sha,confirm_withdrawal:true});if(live()){setOutput({occurrenceId:current.occurrenceId,value});setOutputConsent(false);setOutputNote('');setNotice('Review consent withdrawn. This occurrence cannot be published.');}},true);}
  const numFields=[['input_tokens','Input token ceiling',1,10000000],['output_tokens','Output token ceiling',1,10000000],['per_occurrence_limit','Per-occurrence limit (millionths)',1,1000000000000],['aggregate_limit','Aggregate limit (millionths)',1,1000000000000],['max_occurrences','Maximum occurrences',1,366]] as const;
  return <UiPanel className="resource-history routine-panel"><h2>Routines</h2><p>Plan recurring work separately from Goal check-ins. Automatic runs require a reviewed schedule, spending consent and operator enablement.</p>
    <UiButton disabled={busy} onClick={()=>void act(live=>loadUpdates(live))}>My routine updates</UiButton>
    {updates&&<section aria-label="My routine updates">
      {preferences&&<>
        <label><input type="checkbox" checked={preferences.show_optional} disabled={busy||archived}
          onChange={event=>{
            const show=event.target.checked;
            void act(async live=>{
              try{
                await api.saveRoutinePreferences(workspaceId,preferences.generation,show);
              }finally{
                if(live())await loadUpdates(live);
              }
            },true);
          }}/> Show optional routine updates</label>
        <p>Requests for changes stay visible. This only affects your updates in this workspace.</p>
      </>}
      {updates.items.filter(item=>item.present).length===0&&<p>No visible updates on this page.</p>}
      <ul className="resource-history-list">{updates.items.filter(item=>item.present).map(item=><li key={item.cue}>
        <UiButton disabled={busy||!!formMode} onClick={()=>void act(live=>inspect(item.routine_id,live))}>
          {rows.find(row=>row.id===item.routine_id)?.title??`Routine ${item.routine_id}`}
        </UiButton>{' '}
        {{accept:'Definition accepted',changes_required:'Changes requested',pause:'Paused',archive:'Archived'}[item.kind]}
        {item.read?' · Read':<UiButton disabled={busy||archived} onClick={()=>void act(async live=>{
          try{
            await api.readRoutineCue(workspaceId,item.routine_id,item.cue);
          }catch(e){
            if(live()&&e instanceof ApiError&&[404,409].includes(e.status))await loadUpdates(live);
            throw e;
          }
          if(live())setUpdates(current=>current&&({...current,items:current.items.map(cue=>
            cue.cue===item.cue?{...cue,read:true}:cue)}));
        },true)}>Mark as read</UiButton>}
      </li>)}</ul>
      {updates.next_after&&<UiButton disabled={busy} onClick={()=>void act(live=>loadUpdates(live,updates.next_after!))}>Next updates</UiButton>}
    </section>}
    <UiButton disabled={busy||!!formMode} onClick={()=>void act(refresh)}>Refresh</UiButton>
    {edit&&<UiButton disabled={busy||!!formMode} onClick={()=>{draftRequest.current=null;setDraft(initial());setFormMode('new');setVisible(false);setSelected(null);}}>New draft</UiButton>}
    {busy&&<p role="status">Working…</p>}{error&&!formMode&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {loaded&&!busy&&!rows.length&&!formMode&&<p>No routines yet.</p>}
    <ul className="resource-history-list">{rows.map(r=><li key={r.id}><strong dir="auto">{r.title}</strong> · v{r.latest_version} · {r.state}<UiButton disabled={busy||!!formMode} onClick={()=>void act(live=>inspect(r.id,live))}>Inspect</UiButton></li>)}</ul>
    {next&&<UiButton disabled={busy} onClick={()=>void act(async live=>{const page=await api.routines(workspaceId,next);if(live()){setRows(old=>[...old,...page.items]);setNext(page.next_before);}})}>More routines</UiButton>}
    {formMode&&edit&&<form onSubmit={e=>{e.preventDefault();submit();}}><fieldset disabled={busy} className="permission-fields">
      <h3>{formMode==='new'?'New routine':'Create next draft version'}</h3>
      <label>Title<input dir="auto" ref={draftTitle} required minLength={3} maxLength={120} value={draft.title} onChange={e=>patch('title',e.target.value)}/></label>
      <label>Objective<textarea dir="auto" required minLength={10} maxLength={8000} value={draft.objective} onChange={e=>patch('objective',e.target.value)}/></label>
      <label>Output contract<textarea dir="auto" required minLength={10} maxLength={2000} value={draft.output_contract} onChange={e=>patch('output_contract',e.target.value)}/></label>
      <div className="resource-history-controls"><label>Agent<select required value={draft.agent_id} onChange={e=>patch('agent_id',e.target.value)}><option value="">Select</option>{agents.filter(a=>a.enabled).map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
      <label>Model preset<select value={draft.model_preset} onChange={e=>patch('model_preset',e.target.value as RoutineDefinition['model_preset'])}>{(['default','economy','balanced','structured_output'] as const).map(x=><option key={x}>{x}</option>)}</select></label></div>
      <p>Workspace-only, text-only, no tool capabilities. Model configuration, confirmed price/capacity and budget are checked by the server before recording.</p>
      <label>Execution profile<select value={draft.execution_profile??'review_only'} onChange={e=>setDraft(old=>({...old,execution_profile:e.target.value as RoutineDefinition['execution_profile'],confirm_automatic_provider_send:false}))}>
        <option value="review_only">Review only</option><option value="owner_admitted_native_v1">Owner-confirmed native occurrence</option><option value="automatic_schedule_native_v1">Automatic reviewed schedule</option>
      </select></label>
      {draft.execution_profile&&draft.execution_profile!=='review_only'&&<p>The input ceiling must equal the configured native model context capacity; output is bounded by the native response limit.</p>}
      {draft.execution_profile==='owner_admitted_native_v1'&&<p>Every occurrence needs its own explicit paid-send confirmation.</p>}
      <div className="resource-history-controls"><label>Cadence<select value={draft.schedule.cadence} onChange={e=>schedule(e.target.value==='daily'?{cadence:'daily',weekday:null}:{cadence:'weekly',weekday:0})}><option>daily</option><option>weekly</option></select></label>
      {draft.schedule.cadence==='weekly'&&<label>Weekday<select value={draft.schedule.weekday??0} onChange={e=>schedule({weekday:Number(e.target.value)})}>{['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((x,i)=><option key={x} value={i}>{x}</option>)}</select></label>}
      <label>IANA time zone<input required maxLength={80} value={draft.schedule.zone} onChange={e=>schedule({zone:e.target.value})}/></label><label>Start date<input type="date" required min="2000-01-01" max="2100-12-31" value={draft.schedule.start_on} onChange={e=>schedule({start_on:e.target.value})}/></label><label>Local time<input required type="time" value={draft.schedule.local_time} onChange={e=>schedule({local_time:e.target.value})}/></label></div>
      <details><summary>Token and spending limits</summary>
      <label>Budget unit<select value={draft.budget_unit} onChange={e=>patch('budget_unit',e.target.value as RoutineDefinition['budget_unit'])}><option value="USD">USD</option><option value="codex_credit">Codex credits</option></select></label>
      {numFields.map(([key,label,min,max])=><label key={key}>{label}<input required type="number" step={1} min={min} max={max} value={draft[key]} onChange={e=>patch(key,Number(e.target.value))}/></label>)}
      </details>
      <Allowance definition={draft}/>
      {draft.execution_profile==='automatic_schedule_native_v1'&&<label><input type="checkbox" required checked={draft.confirm_automatic_provider_send===true}
        onChange={e=>patch('confirm_automatic_provider_send',e.target.checked)}/>Authorize scheduled native provider requests within this exact reviewed occurrence count, per-occurrence and aggregate budget, until paused or revised. No tool or event-driven automatic admission.</label>}
      <label><input type="checkbox" required checked={visible} onChange={e=>setVisible(e.target.checked)}/> Confirm this definition is workspace-visible. Do not include credentials or private inputs.</label>
      {error&&<p role="alert">{error}</p>}
      <UiButton variant="primary" type="submit" disabled={!visible||draft.execution_profile==='automatic_schedule_native_v1'&&!draft.confirm_automatic_provider_send}>Record draft version</UiButton><UiButton onClick={()=>{setError('');setFormMode(null);}}>Cancel</UiButton></fieldset></form>}
    {selected&&!formMode&&<><h3 tabIndex={-1} ref={heading} dir="auto">{selected.title}</h3><p>State {selected.state} · v{selected.latest_version} · generation {selected.generation}</p><code>{selected.version_sha256}</code><p role="status">{selected.state==='paused'?'Paused. New slots cannot start.':selected.state==='archived'?'Archived. Review the history below.':readiness[selected.execution_blocker]??selected.execution_blocker}</p>
      <Allowance definition={selected.definition}/>
      <p><strong>Objective</strong> <bdi>{selected.definition.objective}</bdi></p>
      <p><strong>Output contract</strong> <bdi>{selected.definition.output_contract}</bdi></p>
      <h4>Schedule preview</h4><p>Skip missing and missed slots; use earliest UTC for repeated local time; one unresolved native Run at a time.</p><ul>{selected.schedule_preview.items.map(slot=><li key={slot.utc}>{slot.local} · {slot.utc}</li>)}</ul>{!selected.schedule_preview.items.length&&<p>No upcoming slots in this preview.</p>}{selected.schedule_preview.skipped_gap_dates.length>0&&<p>Skipped DST gap: {selected.schedule_preview.skipped_gap_dates.join(', ')}</p>}
      <details><summary>Exact definition and pinned model/budget</summary><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify({definition:selected.definition,pins:selected.pins},null,2)}</pre></details>
      <h4>Recorded occurrences</h4>
      {edit&&selected.state==='reviewed'&&<UiButton disabled={busy} onClick={()=>void act(async live=>{
        await api.routineMaterialize(workspaceId,selected.id,{expected_generation:selected.generation,expected_version_sha256:selected.version_sha256});
        if(live())await inspect(selected.id,live);
      },true)}>Materialize current due slot (owner only)</UiButton>}
      {!occurrences.length&&<p>No recorded occurrences.</p>}
      <ul className="resource-history-list">{occurrences.map(o=>{
        const amount=selected.pins.estimated_upper_bound;
        const eligible=edit&&!o.admission&&selected.state==='reviewed'&&selected.definition.execution_profile==='owner_admitted_native_v1'
          &&o.routine_generation===selected.generation&&o.version_sha256===selected.version_sha256&&typeof amount==='number'&&Number.isSafeInteger(amount)&&amount>0;
        return <li key={o.id}><strong>v{o.routine_version} · {o.trigger_kind} · {o.state}</strong><span>{o.scheduled_at??o.created_at}</span>
          {o.blocker&&<span>{o.blocker}</span>}
          {o.admission?.blocker&&<span>{o.admission.blocker}</span>}
          {o.admission?.state==='unknown'&&<p>Outcome unknown. Inspect the existing Run before taking further action. Do not send again.</p>}
          {o.admission?.conversation_id&&<a href={conversationPath(workspaceId,o.admission.conversation_id)}>Inspect recorded native Run</a>}
          {o.admission&&<p>Native Run: {o.admission.state} · settlement: {o.admission.settlement_state??'unavailable'}. No independently verified delivery is claimed.</p>}
          {o.admission?.recorded_response_sha256&&<p>Recorded response SHA-256: <code>{o.admission.recorded_response_sha256}</code></p>}
          {o.admission?.state==='completed'&&o.admission.settlement_state==='settled'&&<UiButton disabled={busy} onClick={()=>openOutput(o.id)}>Inspect exact output</UiButton>}
          {eligible&&typeof amount==='number'&&<>
            <label><input type="checkbox" disabled={busy} checked={confirmedOccurrence===o.id}
              onChange={e=>setConfirmedOccurrence(e.target.checked?o.id:'')}/>Send the reviewed routine text to the configured provider, reserving {amount.toLocaleString()} millionths ({selected.definition.budget_unit}).</label>
            <UiButton disabled={busy||confirmedOccurrence!==o.id} onClick={()=>void act(async live=>{
              await api.routineAdmit(workspaceId,selected.id,o.id,{expected_generation:o.routine_generation,
                expected_version_sha256:o.version_sha256,expected_payload_sha256:o.payload_sha256,
                confirm_reservation_amount:amount,budget_unit:selected.definition.budget_unit,confirm_provider_send:true});
              if(live())await inspect(selected.id,live);
            },true)}>Admit exact occurrence (owner only)</UiButton>
          </>}
        </li>;
      })}</ul>{truncated && <UiButton disabled={busy} onClick={() => void act(async live => {
        const last = occurrences[occurrences.length - 1];
        const page = await api.routineOccurrences(workspaceId, selected.id, last.id);
        if (live()) {
          setOccurrences(current => [...current, ...page.items]);
          setTruncated(page.truncated);
        }
      })}>Load older occurrences</UiButton>}
      {output&&<section aria-label="Routine occurrence output"><h4>Occurrence output</h4><p>State: {output.value.state}. A published response is not functional QA evidence.</p>
        {output.value.candidate_sha256&&<p>Candidate SHA-256: <code style={{overflowWrap:'anywhere'}}>{output.value.candidate_sha256}</code></p>}
        {output.value.output_contract&&<><h5>Reviewed output contract</h5><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{output.value.output_contract}</p></>}
        {output.value.text!==undefined&&<><h5>Exact response (untrusted text)</h5><pre dir="auto" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{output.value.text}</pre></>}
        {output.value.can_prepare&&<><label><input type="checkbox" disabled={busy} checked={outputConsent} onChange={e=>setOutputConsent(e.target.checked)}/> Share this exact response with current Workspace reviewers for a publication decision.</label><UiButton disabled={busy||!outputConsent} onClick={prepareOutput}>Share exact output for review</UiButton></>}
        {output.value.can_withdraw&&<UiButton disabled={busy} onClick={withdrawOutput}>Withdraw review consent permanently</UiButton>}
        {output.value.can_review&&<><p>{local?'Local confirmation is not independent review.':'Independent reviewer: inspect the exact response and its contract.'}</p><label>Output decision note<GuidedTextarea minimum={10} dir="auto" disabled={busy} maxLength={1000} value={outputNote} onChange={e=>setOutputNote(e.target.value)}/></label>
          <label><input type="checkbox" disabled={busy} checked={outputConsent} onChange={e=>setOutputConsent(e.target.checked)}/> Confirm publication of these exact bytes as a Workspace-visible artifact.</label>
          <UiButton disabled={busy||!outputConsent||outputNote.trim().length<10} onClick={()=>decideOutput('accepted')}>Accept and publish exact output</UiButton><UiButton disabled={busy||outputNote.trim().length<10} onClick={()=>decideOutput('rejected')}>Reject output</UiButton></>}
        {output.value.review_authority&&<p>Review authority: {output.value.review_authority}</p>}
        {output.value.publication_available&&output.value.artifact_id&&<a href={`/api/workspaces/${encodeURIComponent(workspaceId)}/artifacts/${encodeURIComponent(output.value.artifact_id)}/content`}>Download published output</a>}
        <UiButton disabled={busy} onClick={clearOutput}>Close output</UiButton>
      </section>}
      <h4>Recorded decisions</h4><ul className="resource-history-list">{events.map(ev=><li key={ev.id}>#{ev.generation} · v{ev.routine_version} · {ev.kind} ({ev.authority})<span>{ev.note}</span><UiButton disabled={busy} onClick={()=>void act(async live=>{const h=await api.routineVersion(workspaceId,selected.id,ev.routine_version);if(live()){if(h.content_sha256!==ev.version_sha256)throw Error('Version binding changed');setHistorical(h);}})}>Inspect version</UiButton></li>)}</ul>
      {moreEvents!==null&&<UiButton disabled={busy} onClick={()=>void act(async live=>{const page=await api.routineEvents(workspaceId,selected.id,moreEvents);if(live()){setEvents(old=>[...old,...page.items]);setMoreEvents(page.next_before);}})}>Older decisions</UiButton>}
      {historical&&<details open><summary>Historical v{historical.version}</summary><code>{historical.content_sha256}</code><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(historical,null,2)}</pre></details>}
      {edit&&selected.state!=='archived'&&<UiButton disabled={busy} onClick={()=>{draftRequest.current=null;setDraft({...selected.definition,confirm_automatic_provider_send:false,schedule:{...selected.definition.schedule}});setVisible(false);setFormMode('revise');}}>New version (owner only)</UiButton>}
      {((review&&selected.state==='draft')||(edit&&selected.state!=='archived'))&&<label>Decision note<GuidedTextarea minimum={10} dir="auto" disabled={busy} maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>}
      {review&&selected.state==='draft'&&<><p>{local?'Local confirmation is not independent review.':'Independent human review required.'}</p><UiButton disabled={busy||note.trim().length<10} onClick={()=>decision('accepted')}>{selected.definition.execution_profile==='automatic_schedule_native_v1'?'Approve exact schedule for automatic admission':'Accept exact definition (no automatic send)'}</UiButton><UiButton disabled={busy||note.trim().length<10} onClick={()=>decision('changes_required')}>Request changes</UiButton></>}
      {edit&&selected.state==='reviewed'&&<UiButton disabled={busy||note.trim().length<10} onClick={()=>decision('pause')}>Pause (owner only)</UiButton>}{edit&&selected.state!=='archived'&&<UiButton disabled={busy||note.trim().length<10} onClick={()=>decision('archive')}>Archive (owner only)</UiButton>}</>}
  </UiPanel>;
}
