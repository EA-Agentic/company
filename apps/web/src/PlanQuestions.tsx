import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type PlanQuestions as Snapshot, type PlanRevisionQuote } from './api';
import { ActionButton, useAccess } from './Access';
import PlanModelRequest from './PlanModelRequest';

export default function PlanQuestions({workspaceId,missionId,editable,canRevise,fallbackQuestions,onRevision}: {
  workspaceId:string;missionId:string;editable:boolean;canRevise:boolean;
  fallbackQuestions:string[];onRevision:()=>Promise<void>;
}) {
  const access=useAccess();const plan=useRef<string|null>(null);
  const [data,setData]=useState<Snapshot|null>(null),[drafts,setDrafts]=useState<Record<number,string>>({}),[busy,setBusy]=useState(false),[error,setError]=useState(''),[revision,setRevision]=useState(0);
  const requestInFlight = useRef(false);
  const sourceHash = data?.plan_sha256;
  const answerVersions = data?.questions.map(q => q.revisions.at(-1)?.version ?? 0).join(',');
  const fetchQuote = useCallback(async (agentId: string) => {
    const quote = await api.planRevisionQuote(workspaceId, missionId, agentId);
    if (sourceHash !== quote.source_plan_sha256 || answerVersions !== quote.answer_versions.join(','))
      throw new Error('The plan or saved answers changed. Refresh clarifications before continuing.');
    return quote;
  }, [workspaceId, missionId, sourceHash, answerVersions]);
  useEffect(()=>{let active=true;void api.questions(workspaceId,missionId).then(v=>{if(active){if(plan.current&&plan.current!==v.plan_sha256){setDrafts({});}plan.current=v.plan_sha256;setData(v);setError('');}}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[workspaceId,missionId,editable,revision]);
  async function save(index:number) {
    if(!data?.plan_sha256||busy||requestInFlight.current)return;setBusy(true);setError('');const question=data.questions.find(q=>q.index===index)!;
    try{const next=await api.answerQuestion(workspaceId,missionId,{plan_sha256:data.plan_sha256,question_index:index,expected_version:question.revisions.at(-1)?.version??0,answer:drafts[index]??''});setData(next);setDrafts(current=>{const copy={...current};delete copy[index];return copy;});}
    catch(e){setError(e instanceof Error?e.message:'Clarification was not saved');}finally{setBusy(false);}
  }
  async function revise(quote: PlanRevisionQuote, requestId: string) {
    if (busy || requestInFlight.current) return;
    requestInFlight.current = true;
    setBusy(true); setError('');
    const { source_plan_sha256, clarifications_sha256, answer_versions: _versions, ...model } = quote;
    try {
      await api.revisePlan(workspaceId, missionId, {request_id: requestId, source_plan_sha256, clarifications_sha256, model});
      await onRevision();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Plan revision could not be requested');
      await onRevision();
    } finally { requestInFlight.current = false; setBusy(false); }
  }
  const allAnswered=!!data?.questions.length&&data.questions.every(q=>q.revisions.length>0);
  const hasDrafts = Object.keys(drafts).length > 0;
  return <section className="plan-clarifications" aria-label="Plan clarifications"><h4>Recorded clarifications</h4><p>Save each answer, then review the model estimate for a revised plan.</p>
    {error&&<p role="alert">{error}</p>}
    <button type="button" disabled={busy} onClick={()=>setRevision(v=>v+1)}>Refresh clarifications</button>
    {!data?.plan_sha256&&<ul>{fallbackQuestions.map((question,index)=><li key={index}>{question}</li>)}</ul>}
    {!data&&!error&&<p role="status">Loading saved answers…</p>}
    {data?.questions.map(q=>{const saved=q.revisions.at(-1);return <div className="clarification" key={q.index}><strong>{q.question}</strong><p>{saved?'Saved answer (v'+saved.version+'): '+saved.answer:'No answer recorded.'}</p>
      {editable&&access?.edit&&<><label htmlFor={'answer-'+missionId+'-'+q.index}>Clarification {q.index+1}</label><textarea dir="auto" id={'answer-'+missionId+'-'+q.index} rows={2} maxLength={2000} value={drafts[q.index]??saved?.answer??''} onChange={e=>setDrafts(v=>({...v,[q.index]:e.target.value}))}/><ActionButton type="button" disabled={busy||!drafts[q.index]?.trim()||(saved?.version??0)>=20} onClick={()=>{void save(q.index);}}>Save clarification {q.index+1}</ActionButton></>}
      {q.revisions.length>1&&<details><summary>Previous answer versions</summary>{q.revisions.slice(0,-1).map(r=><p key={r.version}>v{r.version}: {r.answer}</p>)}</details>}
    </div>;})}
    {editable && canRevise && allAnswered && !hasDrafts &&
      <PlanModelRequest key={sourceHash + ':' + answerVersions} workspaceId={workspaceId} busy={busy}
        fetchQuote={fetchQuote} onConfirm={revise} confirmLabel="Confirm reservation and request revision"/>}
    {editable && access?.edit && !canRevise && <p>Planning attempt limit reached.</p>}
  </section>;
}
