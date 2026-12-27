import { GuidedTextarea } from './ui/GuidedTextarea';
import {useEffect,useRef,useState,type ReactNode} from 'react';
import {api,type ConfigChangeDetail,type NativeEvaluationSuite,type NativeEvaluationRun,type NativeEvaluationDefinition,type NativeEvaluationRecheck} from './api';
import {useAccess} from './Access';
import {readContextVersion} from './pendingReads';
import {UiButton} from './ui/Primitives';
import './NativeEvaluationPanel.css';

const optional=['policy.authorized_read','policy.explicit_deny','policy.conflicting_scope'];
const external=['live_model_quality','runtime_scope_regression','browser_regression','functional_qa'];
const resultLabel=(state:string|undefined)=>state==='passed'?'Passed':state==='failed'?'Failed':state==='not_run'?'Not run':'Unavailable';

export default function NativeEvaluationPanel({workspaceId,change,archived}:{
  workspaceId:string;change:ConfigChangeDetail;archived:boolean;
}){
  const access=useAccess();
  if(!access)return null;
  return <Evaluation key={JSON.stringify([workspaceId,change.id,change.version,change.preview_sha256,
    change.candidate_tree_sha256,access.role,access.mode])}
    workspaceId={workspaceId} change={change} archived={archived}/>;
}

// Mount one draft per action and immutable target, including when both reviews are visible.
function DecisionNote({label,busy,children}:{
  label:string;busy:boolean;children:(note:string,blocked:boolean)=>ReactNode;
}){
  const [note,setNote]=useState('');
  return <>
    <label>{label}<GuidedTextarea minimum={10} value={note} maxLength={1000} disabled={busy}
      onChange={event=>setNote(event.target.value)}/></label>
    {children(note,busy||note.trim().length<10)}
  </>;
}

function Evaluation({workspaceId,change,archived}:{workspaceId:string;change:ConfigChangeDetail;archived:boolean}){
  const access=useAccess();
  const [suites,setSuites]=useState<NativeEvaluationSuite[]>([]);
  const [selected,setSelected]=useState('');
  const [suiteCursor,setSuiteCursor]=useState<string|null>(null);
  const [run,setRun]=useState<NativeEvaluationRun|null>(null);
  const [recheck,setRecheck]=useState<NativeEvaluationRecheck|null>(null);
  const [required,setRequired]=useState(false);
  const [loaded,setLoaded]=useState(false);
  const [history,setHistory]=useState<NativeEvaluationRun[]>([]);
  const [historyCursor,setHistoryCursor]=useState<string|null>(null);
  const [historyLoaded,setHistoryLoaded]=useState(false);
  const [name,setName]=useState('native-preview');
  const [version,setVersion]=useState(0);
  const [mode,setMode]=useState<NativeEvaluationDefinition['mode']>('isolated_preview');
  const [cohort,setCohort]=useState(100);
  const [checks,setChecks]=useState<string[]>(optional);
  const [requiredChecks,setRequiredChecks]=useState<string[]>([]);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const ticket=useRef(0), locked=useRef(false);
  const suite=suites.find(item=>item.id===selected);
  const editable=!!access?.edit&&!archived;
  const reviewable=!!access?.review&&!archived;
  const manageable=!!access?.manage&&!archived;

  function withdrawEvaluation(){
    setLoaded(false);setRun(null);setRecheck(null);
    setSuites([]);setSelected('');setSuiteCursor(null);
  }
  function clear(){
    ++ticket.current;locked.current=false;setBusy(false);withdrawEvaluation();
    setHistory([]);setHistoryLoaded(false);setHistoryCursor(null);
  }
  async function action(fn:(current:()=>boolean)=>Promise<void>){
    if(locked.current)return;locked.current=true;
    const id=++ticket.current,ctx=readContextVersion(),current=()=>id===ticket.current&&ctx===readContextVersion();
    setBusy(true);setError('');
    try{await fn(current);}catch(cause){if(current())setError(cause instanceof Error?cause.message:'Evaluation unavailable.');}
    finally{if(current()){locked.current=false;setBusy(false);}}
  }
  async function refresh(current:()=>boolean){
    const [page,detail]=await Promise.all([api.evaluationSuites(workspaceId),api.changeEvaluation(workspaceId,change.id)])
      .catch(cause=>{
        if(current())withdrawEvaluation();
        throw cause;
      });
    if(!current())return;
    if(detail.evaluation&&(detail.evaluation.change_id!==change.id||
      detail.evaluation.receipt.candidate_tree_sha256!==change.candidate_tree_sha256)){
      withdrawEvaluation();
      throw Error('Evaluation candidate changed. Refresh evaluation before reviewing.');
    }
    setSuites(page.items);setSuiteCursor(page.next_cursor);setRun(detail.evaluation);setRecheck(null);
    setSelected(old=>page.items.some(item=>item.id===old)?old:page.items.find(item=>item.available_for_preview)?.id??'');
    setRequired(detail.evaluated_changes_required);setLoaded(true);
  }
  useEffect(()=>{
    clear();void action(refresh);
    const invalidate=()=>clear();
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return()=>{++ticket.current;window.removeEventListener('agentic_company:permissions-refresh',invalidate);
      window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[workspaceId,change.id,change.version]);
  function update(fn:()=>Promise<unknown>){void action(async current=>{await fn();if(current())await refresh(current);});}
  const comparison=run?.receipt.comparison;
  const baseline=new Map(comparison?.results.baseline.cases.map(item=>[item.id,item.state] as const)??[]);
  return <section className="resource-history-evaluation" aria-label="Candidate evaluation">
    <h4>Candidate evaluation and isolated Arena</h4>
    <p>Compare the exact baseline and candidate using structural checks and fixed synthetic policy cases.
      Version 2 also exercises bounded synthetic Mission dependency validation. No provider, external tool, deployment or model-quality measurement runs here.</p>
    <UiButton disabled={busy} onClick={()=>void action(refresh)}>Refresh evaluation</UiButton>
    {busy&&<p role="status">Reading or recording evaluation…</p>}{error&&<p role="alert">{error}</p>}
    {loaded&&<p>{required?'Operator requires evaluated changes.':'Evaluation is optional until a candidate is bound.'}
      {' '}An attached evaluation cannot be bypassed through the native merge route.</p>}
    {loaded&&!run&&<p>No evaluation has run for this exact candidate.</p>}
    {manageable&&loaded&&<details>
      <summary>New immutable suite version</summary>
      <label>Name <input dir="auto" value={name} maxLength={64} disabled={busy} onChange={e=>setName(e.target.value)}/></label>
      <label>Expected latest version <input type="number" min={0} value={version} disabled={busy} onChange={e=>setVersion(Number(e.target.value))}/></label>
      <label>Mode <select value={mode} disabled={busy} onChange={e=>setMode(e.target.value as NativeEvaluationDefinition['mode'])}>
        <option value="isolated_preview">Isolated preview</option><option value="synthetic_shadow">Synthetic shadow cohort</option>
      </select></label>
      {mode==='synthetic_shadow'&&<label>Optional cohort percentage <input type="number" min={1} max={100} value={cohort} disabled={busy}
        onChange={e=>setCohort(Number(e.target.value))}/></label>}
      <p>Required native security and impacted-resource checks are always selected.</p>
      {optional.map(id=><label key={id}><input type="checkbox" checked={checks.includes(id)} disabled={busy}
        onChange={e=>setChecks(old=>e.target.checked?[...old,id]:old.filter(x=>x!==id))}/>{id}</label>)}
      <p>External requirements remain not run and block acceptance in this profile.</p>
      {external.map(id=><label key={id}><input type="checkbox" checked={requiredChecks.includes(id)} disabled={busy}
        onChange={e=>setRequiredChecks(old=>e.target.checked?[...old,id]:old.filter(x=>x!==id))}/>{id}</label>)}
      <UiButton disabled={busy||!name||!Number.isInteger(version)||version<0||!Number.isInteger(cohort)||cohort<1||cohort>100}
        onClick={()=>update(()=>api.createEvaluationSuite(workspaceId,{request_id:crypto.randomUUID(),name,
          expected_latest_version:version,definition:{mode,optional_cases:checks,required_external:requiredChecks,
            cohort_percent:mode==='isolated_preview'?100:cohort,max_checks:32}}))}>Record suite version</UiButton>
    </details>}
    {loaded&&<label>Suite version <select value={selected} disabled={busy} onChange={e=>{setSelected(e.target.value);}}>
      <option value="">Select a recorded suite</option>{suites.map(item=><option key={item.id} value={item.id}>{item.name} v{item.version}
        {' · '}{item.stopped?'stopped':item.available_for_preview?'reviewed':item.review?.decision??'awaiting review'}</option>)}
    </select></label>}
    {suiteCursor&&<UiButton disabled={busy} onClick={()=>void action(async current=>{
      const page=await api.evaluationSuites(workspaceId,suiteCursor);if(current()){setSuites(old=>[...old,...page.items.filter(item=>!old.some(x=>x.id===item.id))]);setSuiteCursor(page.next_cursor);}
    })}>More suite versions</UiButton>}
    {suite&&<><code style={{overflowWrap:'anywhere'}}>{suite.definition_sha256}</code>
      <p>{suite.engine} · {suite.definition.mode} · {suite.definition.cohort_percent}% optional cohort</p>
      {reviewable&&!suite.review&&!suite.stopped&&
        <DecisionNote key={`review:${suite.id}:${suite.definition_sha256}`} label="Suite review note" busy={busy}>
          {(note,blocked)=>(['accepted','changes_required'] as const).map(decision=>
            <UiButton key={decision} disabled={blocked}
              onClick={()=>update(()=>api.reviewEvaluationSuite(workspaceId,suite.id,{request_id:crypto.randomUUID(),
                definition_sha256:suite.definition_sha256,decision,note}))}>
              {decision==='accepted'?'Review exact suite':'Request suite changes'}
            </UiButton>)}
        </DecisionNote>}
      {reviewable&&suite.available_for_preview&&
        <details key={`stop:${suite.id}:${suite.definition_sha256}`}><summary>Stop this suite version</summary>
          <DecisionNote label="Reason" busy={busy}>
            {(reason,blocked)=><UiButton disabled={blocked}
              onClick={()=>update(()=>api.stopEvaluationSuite(workspaceId,suite.id,{request_id:crypto.randomUUID(),
                definition_sha256:suite.definition_sha256,reason,confirm:true}))}>Stop future use</UiButton>}
          </DecisionNote>
        </details>}
      {editable&&change.state==='open'&&!change.stale&&!run&&suite.available_for_preview&&
        <UiButton variant="primary" disabled={busy} onClick={()=>update(()=>api.runEvaluation(workspaceId,{
          request_id:crypto.randomUUID(),suite_id:suite.id,definition_sha256:suite.definition_sha256,change_id:change.id,
          expected_version:change.version,expected_preview_sha256:change.preview_sha256,
          expected_candidate_tree_sha256:change.candidate_tree_sha256,confirm_isolated_preview:true}))}>Evaluate exact candidate</UiButton>}
    </>}
    {run&&comparison&&<section aria-label="Evaluation receipt">
      <h5>Recorded evaluation</h5><p>{run.current_evaluation_ready?'Current reviewed evaluation ready':
        comparison.gate_passed?'Structural checks passed; independent current review required':'Required checks or regressions block evaluation'}</p>
      <p>{run.receipt.engine}</p>
      <dl>
        <dt>Baseline tree</dt><dd><code style={{overflowWrap:'anywhere'}}>{run.receipt.baseline_tree_sha256}</code></dd>
        <dt>Candidate tree</dt><dd><code style={{overflowWrap:'anywhere'}}>{run.receipt.candidate_tree_sha256}</code></dd>
        <dt>Suite definition</dt><dd><code style={{overflowWrap:'anywhere'}}>{run.receipt.definition_sha256}</code></dd>
        <dt>Receipt</dt><dd><code style={{overflowWrap:'anywhere'}}>{run.receipt_sha256}</code></dd>
      </dl>
      <p>Baseline {comparison.results.baseline.duration_ms} ms · Candidate {comparison.results.candidate.duration_ms} ms
        {' · '}No provider calls or external effects.</p>
      <table><caption>Recorded checks for this candidate</caption><thead><tr><th scope="col">Check</th><th scope="col">Baseline</th><th scope="col">Candidate</th></tr></thead><tbody>
        {comparison.results.candidate.cases.map(item=><tr key={item.id}><th scope="row">{item.id}{item.required?' (required)':''}</th>
          <td>{resultLabel(baseline.get(item.id))}</td><td data-changed={baseline.has(item.id)&&baseline.get(item.id)!==item.state}>{resultLabel(item.state)}</td></tr>)}</tbody></table>
      {!!comparison.required_blockers.length&&<p role="alert">Required blockers: {comparison.required_blockers.join(', ')}</p>}
      {!!comparison.regressions.length&&<p role="alert">Regressions: {comparison.regressions.join(', ')}</p>}
      {!!comparison.failed_checks.length&&<p role="alert">Failed checks: {comparison.failed_checks.join(', ')}</p>}
      {!!comparison.selection.excluded_optional.length&&<p>Outside the synthetic optional cohort: {comparison.selection.excluded_optional.join(', ')}</p>}
      {editable&&!change.stale&&<UiButton disabled={busy} onClick={()=>void action(async current=>{
        setRecheck(null);
        const result=await api.recheckEvaluation(workspaceId,run.id,{
          receipt_sha256:run.receipt_sha256,expected_version:change.version,
          expected_preview_sha256:change.preview_sha256,expected_candidate_tree_sha256:change.candidate_tree_sha256,
          confirm_isolated_preview:true});
        if(current()){
          if(result.run_id!==run.id||result.receipt_sha256!==run.receipt_sha256)throw Error('Evaluation recheck identity changed.');
          setRecheck(result);
        }
      })}>Recheck recorded cases</UiButton>}
      {recheck&&<p role={recheck.matches_recorded?'status':'alert'}>
        {recheck.matches_recorded?'Recheck matched the recorded cases.':'Recheck differs from recorded cases. A new reviewable candidate may be needed.'}
        {' '}{recheck.comparison.gate_passed?'Required structural and synthetic cases pass.':'Required checks or regressions still block acceptance.'}
        {' '}No new review, receipt or activation was recorded.
      </p>}
      <details><summary>Dependency impact ({comparison.impact.affected_paths.length} paths)</summary>
        <ul className="resource-history-list">{comparison.impact.edges.map(edge=><li key={edge.source}><strong>{edge.source}</strong>
          <span>Before: {edge.before.join(', ')||'none'} · After: {edge.after.join(', ')||'none'}</span></li>)}</ul></details>
      {run.review&&<p>{run.review.decision} ({run.review.authority}): {run.review.note}</p>}
      {reviewable&&!run.review&&!change.stale&&change.state!=='merged'&&
        (!comparison.gate_passed||recheck?.matches_recorded===false)&&
        <p role="status">{recheck?.matches_recorded===false
          ? 'The recheck differs from this receipt. You can request changes, but acceptance is blocked.'
          : 'Required checks block acceptance. You can still request changes.'}</p>}
      {reviewable&&!run.review&&!change.stale&&change.state!=='merged'&&
        <DecisionNote key={`evaluation:${run.id}:${run.receipt_sha256}`} label="Evaluation review note" busy={busy}>
          {(note,blocked)=>(['accepted','changes_required'] as const).map(decision=>
            <UiButton key={decision}
              disabled={blocked||decision==='accepted'&&(!comparison.gate_passed||recheck?.matches_recorded===false)}
              onClick={()=>update(()=>api.reviewEvaluation(workspaceId,run.id,{request_id:crypto.randomUUID(),
                receipt_sha256:run.receipt_sha256,decision,note}))}>
              {decision==='accepted'?'Review exact evaluation':'Request evaluation changes'}
            </UiButton>)}
        </DecisionNote>}
      <p>Native candidate review and merge remain separate. This does not activate a release.</p>
    </section>}
    <details><summary>Evaluation history</summary>
      <UiButton disabled={busy} onClick={()=>void action(async current=>{const page=await api.evaluationHistory(workspaceId);
        if(current()){setHistory(page.items);setHistoryCursor(page.next_cursor);setHistoryLoaded(true);}})}>Load history</UiButton>
      {historyLoaded&&!history.length&&<p>No evaluation receipts recorded.</p>}
      <ul className="resource-history-list">{history.map(item=><li key={item.id}>
        <strong>{item.change_id}</strong><span>{item.current_evaluation_ready?'Current reviewed':'Not ready'} · {item.receipt_sha256}</span>
      </li>)}</ul>
      {historyCursor&&<UiButton disabled={busy} onClick={()=>void action(async current=>{const page=await api.evaluationHistory(workspaceId,historyCursor);
        if(current()){setHistory(old=>[...old,...page.items.filter(item=>!old.some(x=>x.id===item.id))]);setHistoryCursor(page.next_cursor);}})}>Older receipts</UiButton>}
    </details>
  </section>;
}
