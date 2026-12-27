import { GuidedTextarea } from './ui/GuidedTextarea';
import {useEffect,useRef,useState,type FormEvent} from 'react';
import {ActionForm,useAccess} from './Access';
import {api,type GoalProgress,type GoalReview,type KnowledgeHit} from './api';

const progressLabels: Record<GoalProgress['review_state'],string> = {
  no_observation:'No value has been reported.', awaiting_review:'The latest report is awaiting independent review.',
  accepted:'Independently reviewed', rejected:'The latest report was rejected.',
  evidence_stale:'The cited evidence changed or is unavailable. A fresh review is required.',
};

export function GoalProgressStatus({workspaceId,goalId,refresh}:{workspaceId:string;goalId:string;refresh:number}) {
  const [value,setValue]=useState<GoalProgress|null>(null);
  const [error,setError]=useState(false);
  useEffect(()=>{
    let current=true;
    setValue(null);setError(false);
    void api.goalProgress(workspaceId,goalId).then(result=>{if(current)setValue(result);},()=>{if(current)setError(true);});
    return()=>{current=false;};
  },[workspaceId,goalId,refresh]);
  return <section aria-label="Reviewed progress" className="goal-review-progress">
    <h3>Reviewed progress</h3>
    {error?<p role="status">Reviewed progress is unavailable.</p>:value?<>
      {value.progress_percent!==null&&<strong>{value.progress_percent}%</strong>}
      <p>{progressLabels[value.review_state]}</p>
    </>:<p role="status">Checking reviewed progress…</p>}
  </section>;
}

export default function GoalReviewPanel({workspaceId,goalId,observationId,independent,active,onSaved}:{
  workspaceId:string;goalId:string;observationId:string;independent:boolean;active:boolean;onSaved:()=>void;
}) {
  const access=useAccess();
  const [reviews,setReviews]=useState<GoalReview[]|null>(null);
  const [cursor,setCursor]=useState<number|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [verdict,setVerdict]=useState<GoalReview['verdict']>('accepted');
  const [reason,setReason]=useState('');
  const [query,setQuery]=useState('');
  const [results,setResults]=useState<KnowledgeHit[]|null>(null);
  const [citation,setCitation]=useState<KnowledgeHit|null>(null);
  const [searching,setSearching]=useState(false);
  const current=useRef(0);
  const requestId=useRef(crypto.randomUUID());

  async function load(before?:number){
    const ticket=++current.current;
    setError('');
    try{
      const page=await api.goalReviews(workspaceId,goalId,observationId,before);
      if(current.current!==ticket)return;
      setReviews(prior=>before?[...(prior??[]),...page.items]:page.items);
      setCursor(page.next_cursor);
    }catch(cause){if(current.current===ticket)setError(cause instanceof Error?cause.message:'Review history is unavailable.');}
  }
  useEffect(()=>{void load();return()=>{current.current++;};},[workspaceId,goalId,observationId]);

  async function search(){
    if(!query.trim()||searching)return;
    setSearching(true);setResults(null);setCitation(null);setError('');
    try{setResults((await api.searchKnowledge(workspaceId,query.trim(),true)).items);}
    catch{setError('Shared sources could not be searched.');}
    finally{setSearching(false);}
  }

  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!reviews||busy||reason.trim().length<20||(verdict==='accepted'&&!citation))return;
    setBusy(true);setError('');
    try{
      const evidence=verdict==='accepted'&&citation ? {
        source_id:citation.source_id,revision:citation.revision,quote:citation.quote,
        content_sha256:citation.content_sha256,start:citation.start,end:citation.end,
      }:null;
      await api.recordGoalReview(workspaceId,goalId,observationId,{request_id:requestId.current,
        expected_review_version:reviews[0]?.review_version??0,verdict,reason:reason.trim(),citation:evidence});
      requestId.current=crypto.randomUUID();
      setReason('');setCitation(null);setResults(null);setQuery('');
      await load();onSaved();
    }catch(cause){setError(cause instanceof Error?cause.message:'The review could not be recorded.');}
    finally{setBusy(false);}
  }

  return <div className="goal-review-details">
    {error&&<p role="alert">{error} <button type="button" disabled={busy} onClick={()=>void load()}>Refresh review history</button></p>}
    {!reviews ? !error&&<p role="status">Loading reviews…</p> : reviews.length ? <ol className="goal-review-history">
      {reviews.map(row=><li key={row.review_version}>
        <strong>{row.verdict==='accepted'?'Accepted':'Rejected'} · Review {row.review_version}</strong>
        <small>{row.created_at.slice(0,10)} · {row.reviewer_is_current_user?'Reviewed by you':'Independent reviewer'}</small>
        <p dir="auto">{row.reason}</p>
        {row.citation&&<blockquote dir="auto">{row.citation.quote}<footer>{row.citation.source_title} · Revision {row.citation.revision}</footer></blockquote>}
        {row.state==='evidence_stale'&&<p>The cited revision is unavailable.</p>}
      </li>)}
    </ol>:<p>No independent review recorded.</p>}
    {cursor!==null&&<button type="button" disabled={busy} onClick={()=>void load(cursor)}>Load older reviews</button>}
    {active&&independent&&access?.review&&reviews&&<ActionForm permission="review" className="goal-form" onSubmit={save}>
      <label>Decision<select value={verdict} disabled={busy} onChange={event=>setVerdict(event.target.value as GoalReview['verdict'])}>
        <option value="accepted">Accept with evidence</option><option value="rejected">Reject report</option>
      </select></label>
      <label>Reason<GuidedTextarea minimum={20} dir="auto" required rows={3} minLength={20} maxLength={1000} value={reason} disabled={busy} onChange={event=>setReason(event.target.value)}/></label>
      {verdict==='accepted'&&<div>
        <label>Find a shared citation<input dir="auto" type="search" maxLength={120} value={query} disabled={busy||searching} onChange={event=>setQuery(event.target.value)}/></label>
        <button type="button" disabled={busy||searching||!query.trim()} onClick={()=>void search()}>{searching?'Searching…':'Search shared sources'}</button>
        {!!results?.length&&<ul className="goal-review-citations">{results.map(hit=><li key={hit.source_id}>
          <button type="button" disabled={busy} aria-pressed={citation?.source_id===hit.source_id} onClick={()=>setCitation(hit)}>{hit.source_title}</button>
          <p dir="auto">{hit.quote}</p>
        </li>)}</ul>}
        {results?.length===0&&<p>No shared sources matched.</p>}
      </div>}
      <button type="submit" disabled={busy||reason.trim().length<20||(verdict==='accepted'&&!citation)}>{busy?'Saving…':'Record review'}</button>
    </ActionForm>}
  </div>;
}
