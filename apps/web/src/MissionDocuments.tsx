import {useEffect,useRef,useState,type FormEvent} from 'react';
import {api,ApiError,type MissionDocument,type DocumentPage,type DocumentSourcePage,type DocumentCreate,type DocumentDecision,type DocumentReview} from './api';
import {matchesReviewHistory} from './reviewEvidence';
import {useAccess,ActionButton,ActionForm} from './Access';
import {readContextVersion} from './pendingReads';
import {UiButton,UiBadge} from './ui/Primitives';
import {taskPath} from './routes';
import './MissionDocuments.css';

const label:Record<DocumentDecision,string> = {
  accepted:'Accepted document revision',request_changes:'Changes requested',rejected:'Rejected document revision',
};
const uuid=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
const identity=(doc:MissionDocument)=>[doc.id,doc.revision,doc.content_sha256,doc.review_version].join(':');
async function sha256(text:string | ArrayBuffer) {
  const digest=await crypto.subtle.digest('SHA-256',typeof text === 'string' ? new TextEncoder().encode(text) : text);
  return Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
}

type Scope={workspaceId:string;missionId:string;taskId?:string};
export default function MissionDocuments({workspaceId,missionId,taskId,refreshKey}:Scope&{refreshKey?:string|number}) {
  const access=useAccess();
  const deepLink= new URLSearchParams(window.location.search).get('document');
  const requested=deepLink&&uuid.test(deepLink)?deepLink:null;
  const [page,setPage]=useState<DocumentPage|null>(null);
  const [selected,setSelected]=useState<MissionDocument|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [generation,setGeneration]=useState(0);
  const read=useRef(0);
  const inFlight=useRef(false);
  const scope=workspaceId+':'+missionId+':'+(taskId??'');
  const scopeRef=useRef(scope);
  scopeRef.current=scope;
  const currentAccess=useRef(access);
  currentAccess.current=access;

  useEffect(()=>{
    const invalidate=()=>{
      read.current++;inFlight.current=false;setPage(null);setSelected(null);setBusy(false);setError('');setGeneration(v=>v+1);
    };
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return()=>{read.current++;inFlight.current=false;window.removeEventListener('agentic_company:permissions-refresh',invalidate);window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[scope]);
  useEffect(()=>{
    read.current++;inFlight.current=false;setPage(null);setSelected(null);setBusy(false);setError('');
    if(access)void load(undefined,requested);
    return()=>{read.current++;inFlight.current=false;};
  },[scope,refreshKey,access,generation,requested]);
  const inScope=(doc:MissionDocument)=>doc.workspace_id===workspaceId&&doc.mission_id===missionId&&(!taskId||doc.task_id===taskId);
  async function load(after?:string,selectId?:string|null){
    if(inFlight.current||!currentAccess.current)return;
    const ticket=++read.current,context=readContextVersion(),boundScope=scope;
    const current=()=>ticket===read.current&&scopeRef.current===boundScope&&context===readContextVersion()&&!!currentAccess.current;
    inFlight.current=true;setBusy(true);setError('');setPage(null);setSelected(null);
    try {
      const next=await api.missionDocuments(workspaceId,missionId,taskId,after);
      if(!current())return;
      if(next.items.some(doc=>!inScope(doc)))throw new Error('Document scope differs from the requested Mission.');
      setPage(next);
      if(selectId){
        const row=await api.missionDocument(workspaceId,missionId,selectId);
        if(!current())return;
        if(!inScope(row)||row.id!==selectId)throw new Error('Requested document is unavailable in this scope.');
        setSelected(row);
      }
    }catch(cause){if(current()){setSelected(null);setError(cause instanceof Error?cause.message:'Documents unavailable.');}}
    finally{if(ticket===read.current){inFlight.current=false;setBusy(false);}}
  }
  async function selectDocument(id:string, expected?:MissionDocument){
    if(inFlight.current||!currentAccess.current)return;
    const ticket=++read.current,context=readContextVersion(),boundScope=scope;
    const current=()=>ticket===read.current&&scopeRef.current===boundScope&&context===readContextVersion()&&!!currentAccess.current;
    inFlight.current=true;setBusy(true);setError('');setSelected(null);
    try{
      const next=await api.missionDocument(workspaceId,missionId,id);
      if(current()){
        if(!inScope(next)||next.id!==id)throw new Error('Document scope changed.');
        if(expected && (identity(next)!==identity(expected) || next.artifact_id!==expected.artifact_id)){
          throw new Error('Document revision changed. Refresh documents and choose the exact revision again.');
        }
        setSelected(next);
      }
    }catch(cause){if(current())setError(cause instanceof Error?cause.message:'Document unavailable.');}
    finally{if(ticket===read.current){inFlight.current=false;setBusy(false);}}
  }
  return <section className="mission-documents" id={'documents-'+(taskId??missionId)} tabIndex={-1} aria-label="Native document delivery">
    <header className="document-heading"><div><h3>Delivered documents</h3><p>Inspect exact native response revisions and independent document decisions. Delivery is not QA or release approval.</p></div>
      <UiButton disabled={!access||busy} onClick={()=>void load(undefined,selected?.id??requested)}>Refresh documents</UiButton></header>
    {!access&&<p role="status">Documents hidden while access is checked.</p>}
    {busy&&<p role="status">Reading current document records…</p>}
    {error&&<p role="alert">{error}</p>}
    {access&&page&&<div className="document-list">
      {!page.items.length&&<p>No document records returned for this scope. Review the current plan and available native responses before creating a document.</p>}
      {page.items.map(doc=><button type="button" className="document-row" key={doc.id} aria-pressed={selected?.id===doc.id}
        disabled={busy} onClick={()=>void selectDocument(doc.id, doc)}>
        <span><strong dir="auto">{doc.title}</strong><small>Revision {doc.revision} · {doc.visibility} · {doc.media_type}</small></span>
        <span>{doc.availability==='unavailable'?'Unavailable':doc.latest_review?label[doc.latest_review.decision]:'Awaiting review'}</span>
      </button>)}
      {page.partial&&<p role="status">Candidate limit reached. Open a specific Task or document link to narrow the scope.</p>}
      {page.next_cursor&&<UiButton disabled={busy} onClick={()=>void load(page.next_cursor!)}>Next documents</UiButton>}
      <UiButton variant="quiet" disabled={busy} onClick={()=>void load()}>First page</UiButton>
    </div>}
    {access&&selected&&<DocumentDetail key={identity(selected)} document={selected} onRefresh={()=>void selectDocument(selected.id)}
      onRecorded={()=>void load(undefined,selected.id)}/>}
    {access?.edit&&<CreateDocument key={scope+':'+generation} workspaceId={workspaceId} missionId={missionId} taskId={taskId}
      onCreated={id=>void load(undefined,id)}/>}
  </section>;
}

function DocumentDetail({document:doc,onRefresh,onRecorded}:{document:MissionDocument;onRefresh:()=>void;onRecorded:()=>void}){
  const access=useAccess();
  const [preview,setPreview]=useState<string|null>(null);
  const [reviews,setReviews]=useState<DocumentReview[]|null>(null);
  const [choice,setChoice]=useState<DocumentDecision|''>('');
  const [feedback,setFeedback]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [mustRefresh,setMustRefresh]=useState(false);
  const ticket=useRef(0),running=useRef(false);
  const requestId=useRef<{payload:string;id:string}|null>(null);
  useEffect(()=>{
    const clear=()=>{ticket.current++;running.current=false;setPreview(null);setReviews(null);setChoice('');setFeedback('');setBusy(false);setMustRefresh(true);setError('Access changed. Refresh the document before inspecting it again.');};
    window.addEventListener('agentic_company:permissions-refresh',clear);
    window.addEventListener('agentic_company:session-expired',clear);
    return()=>{ticket.current++;running.current=false;window.removeEventListener('agentic_company:permissions-refresh',clear);window.removeEventListener('agentic_company:session-expired',clear);};
  },[]);
  const available=doc.availability==='available'&&!mustRefresh&&!!access;
  const criteria = feedback.split(/[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/).filter(line => line.trim());
  const invalidRequest = choice==='request_changes' && (criteria.length<1 || criteria.length>12);
  const rework = doc.latest_review?.decision==='request_changes' && doc.rework?.output_id===doc.id &&
    doc.rework.revision===doc.revision && doc.rework.content_sha256===doc.content_sha256 &&
    doc.rework.review_version===doc.review_version ? doc.rework : null;
  const supported = doc.media_type === 'text/markdown' || doc.media_type === 'text/plain';
  const exact = new URL(window.location.href);
  exact.searchParams.set('document',doc.id);
  exact.hash = 'documents-' + (exact.pathname.includes('/tasks/') && doc.task_id ? doc.task_id : doc.mission_id);
  async function download(){
    if(!available || !doc.artifact_id || running.current)return;
    const seq=++ticket.current, context=readContextVersion();
    const current=()=>seq===ticket.current && context===readContextVersion();
    running.current=true;setBusy(true);setError('');
    try {
      const row = await api.missionDocument(doc.workspace_id,doc.mission_id,doc.id);
      if(!current())return;
      if(row.workspace_id!==doc.workspace_id || row.mission_id!==doc.mission_id || row.task_id!==doc.task_id ||
         row.availability!=='available' || row.artifact_id!==doc.artifact_id || identity(row)!==identity(doc))
        throw new Error('This document changed. Refresh before downloading.');
      const response = await fetch(`/api/workspaces/${encodeURIComponent(doc.workspace_id)}/artifacts/${encodeURIComponent(doc.artifact_id)}/content`,
        {credentials:'same-origin',redirect:'error',cache:'no-store'});
      if(!current())return;
      if(!response.ok)throw new Error('Download unavailable. Refresh to check current access.');
      const bytes=await response.arrayBuffer();
      if(bytes.byteLength!==doc.size_bytes || await sha256(bytes)!==doc.content_sha256)
        throw new Error('Download does not match the recorded revision.');
      if(!current())return;
      const link=window.document.createElement('a');
      link.href=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
      link.download=doc.filename;
      try{link.click();}finally{window.setTimeout(()=>URL.revokeObjectURL(link.href),1000);}
    }catch(cause){
      if(current()){
        setPreview(null);setReviews(null);setMustRefresh(true);
        setError(cause instanceof Error?cause.message:'Download unavailable. Refresh documents.');
      }
    }finally{if(seq===ticket.current){running.current=false;setBusy(false);}}
  }
  async function readPreview(){
    if(!available||running.current)return;
    const seq=++ticket.current,context=readContextVersion(),current=()=>seq===ticket.current&&context===readContextVersion();
    running.current=true;setBusy(true);setError('');setPreview(null);
    try{
      const result=await api.missionDocumentPreview(doc.workspace_id,doc.mission_id,doc.id,doc.revision,doc.content_sha256);
      if(!current())return;
      if(result.output_id!==doc.id||result.revision!==doc.revision||result.sha256!==doc.content_sha256||
        result.size_bytes!==doc.size_bytes||result.media_type!==doc.media_type||
        new TextEncoder().encode(result.content).length!==doc.size_bytes||await sha256(result.content)!==doc.content_sha256)
        throw new Error('Preview does not match the recorded revision.');
      if(current())setPreview(result.content);
    }catch(cause){if(current()){setPreview(null);setMustRefresh(true);setError(cause instanceof Error?cause.message:'Preview unavailable.');}}
    finally{if(seq===ticket.current){running.current=false;setBusy(false);}}
  }
  async function readReviews(){
    if(!available||running.current)return;
    const seq=++ticket.current,context=readContextVersion(),current=()=>seq===ticket.current&&context===readContextVersion();
    running.current=true;setBusy(true);setError('');setReviews(null);
    try{
      const result=await api.missionDocumentReviews(doc.workspace_id,doc.mission_id,doc.id);
      if(!current())return;
      if(!matchesReviewHistory(doc,result.items))
        throw new Error('Review history differs from the recorded revision.');
      setReviews(result.items);
    }catch(cause){if(current()){setPreview(null);setMustRefresh(true);setError(cause instanceof Error?cause.message:'Review history unavailable.');}}
    finally{if(seq===ticket.current){running.current=false;setBusy(false);}}
  }
  async function review(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!available||!supported||invalidRequest||!access?.review||!choice||preview===null||running.current||
        (doc.created_by_current_user&&access.mode!=='local'&&choice==='accepted'))return;
    const payload={expected_revision:doc.revision,expected_sha256:doc.content_sha256,
      expected_review_version:doc.review_version,decision:choice,feedback:feedback.trim()};
    const serialized=JSON.stringify(payload);
    if(requestId.current?.payload!==serialized)requestId.current={payload:serialized,id:crypto.randomUUID()};
    const seq=++ticket.current,context=readContextVersion(),current=()=>seq===ticket.current&&context===readContextVersion();
    running.current=true;setBusy(true);setError('');
    try{
      const recorded=await api.reviewMissionDocument(doc.workspace_id,doc.mission_id,doc.id,{...payload,request_id:requestId.current.id});
      if(!current())return;
      if(!recorded.id||recorded.review_version!==doc.review_version+1||recorded.decision!==payload.decision||
         recorded.feedback!==payload.feedback)
        throw new ApiError(409,'Decision receipt changed. Refresh the document to check the recorded result.');
      if(current()){setPreview(null);setReviews(null);setChoice('');setFeedback('');setMustRefresh(true);onRecorded();}
    }catch(cause){if(current()){
      setError(cause instanceof Error?cause.message:'Review was not recorded.');
      if(cause instanceof ApiError&&[0,401,403,404,409].includes(cause.status)){setPreview(null);setReviews(null);setMustRefresh(true);}
    }}
    finally{if(seq===ticket.current){running.current=false;setBusy(false);}}
  }
  return <article className="document-detail" aria-label="Selected document revision">
    <header className="document-heading"><div><h4 dir="auto">{doc.title}</h4>
      <p>Native Agent response · revision {doc.revision} · {doc.size_bytes.toLocaleString()} bytes</p></div>
      <UiBadge domain="review" tone={doc.availability==='available'&&doc.latest_review?.decision==='accepted'?'success':'neutral'}>
        {doc.availability==='unavailable'?'Unavailable':doc.latest_review?label[doc.latest_review.decision]:'Awaiting review'}
      </UiBadge></header>
    <p><a href={exact.pathname+exact.search+exact.hash}>Open revision {doc.revision} directly</a>
      {doc.task_id&&<> · <a href={taskPath(doc.workspace_id,doc.mission_id,doc.task_id)+'?document='+encodeURIComponent(doc.id)+'#documents-'+doc.task_id}>Open related Task</a></>}</p>
    {available&&!supported&&<p role="status">No inline preview for {doc.media_type}. Review requires a supported preview.</p>}
    <details><summary>File, source and verification details</summary><dl><div><dt>File</dt><dd dir="auto">{doc.filename}</dd></div><div><dt>SHA-256</dt><dd><code dir="ltr">{doc.content_sha256}</code></dd></div>
      <div><dt>Review generation</dt><dd>{doc.review_version}</dd></div>
      <div><dt>Visibility</dt><dd>{doc.visibility} · {doc.created_by_current_user?'Created by you':'Shared by another member'}</dd></div>
      {available&&doc.artifact_id&&<div><dt>Artifact</dt><dd><code dir="ltr">{doc.artifact_id}</code></dd></div>}
      {available&&doc.turn_id&&<div><dt>Source turn</dt><dd><code dir="ltr">{doc.turn_id}</code></dd></div>}
      {doc.source_manifest_sha256&&<div><dt>Recorded source manifest</dt><dd><code dir="ltr">{doc.source_manifest_sha256}</code></dd></div>}</dl></details>
    {doc.availability==='unavailable'&&<p role="status">Content is unavailable: {doc.unavailable_reason?.replaceAll('_',' ')??'current source or access changed'}. No old bytes are substituted.</p>}
    {available&&<div className="document-actions">
      {supported&&<UiButton disabled={busy} onClick={()=>void readPreview()}>{preview===null?'Inspect exact content':'Recheck exact content'}</UiButton>}
      <UiButton disabled={busy} onClick={()=>void readReviews()}>Read review history</UiButton>
      {doc.artifact_id&&<UiButton disabled={busy} onClick={()=>void download()}>Download exact file · revision {doc.revision} · {doc.media_type}</UiButton>}
    </div>}
    {preview!==null&&available&&<div className="document-content" dir="auto" tabIndex={0} aria-label="Verified document content">{preview}</div>}
    {reviews&&available&&<ol className="document-history">{reviews.map(row=><li key={row.id}><strong>{label[row.decision]} · review v{row.review_version}</strong> · <time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time><p dir="auto">{row.feedback||'No feedback recorded.'}</p></li>)}</ol>}
    {available&&rework&&<section aria-label="Requested changes">
      <h5>Outstanding criteria · revision {rework.revision}</h5>
      <p>Requested by <bdi>{rework.reviewer}</bdi> · review {rework.review_version}</p>
      <ol>{rework.unresolved_criteria.map((criterion,index)=><li key={index} dir="auto">{criterion}</li>)}</ol>
    </section>}
    {doc.latest_review&&available&&!rework&&<p dir="auto"><strong>Latest decision:</strong> {label[doc.latest_review.decision]}{doc.latest_review.feedback?' · '+doc.latest_review.feedback:''}</p>}
    {access?.review&&available&&supported&&<ActionForm permission="review" className="document-form" onSubmit={review}>
      <p>Revision {doc.revision} · <code dir="ltr">{doc.content_sha256.slice(0,12)}</code>. Review applies to this immutable document only. It never approves other Task evidence, functional QA, or publication. Inspect its content first.</p>
      <label>Decision<select disabled={busy||preview===null} value={choice} onChange={event=>setChoice(event.target.value as DocumentDecision|'')}>
        <option value="">Select a decision</option>
        <option value="accepted" disabled={doc.created_by_current_user&&access.mode!=='local'}>Accept this document revision</option>
        <option value="request_changes">Request changes</option><option value="rejected">Reject this revision</option></select></label>
      <label>Review feedback<textarea required={choice==='request_changes'} disabled={busy} rows={3} maxLength={1800} dir="auto" value={feedback} onChange={event=>setFeedback(event.target.value)}/></label>
      {choice==='request_changes'&&<small role="status">List 1 to 12 outstanding criteria, one per line. Entered {criteria.length}.</small>}
      <ActionButton permission="review" disabled={busy||!choice||invalidRequest||preview===null}>Record exact decision</ActionButton>
    </ActionForm>}
    {busy&&<p role="status">Reading or recording evidence…</p>}
    {error&&<p role="alert">{error}</p>}
    {mustRefresh&&<div><p>Refresh current records before making another decision. A lost connection is not proof of failure.</p><UiButton onClick={onRefresh}>Refresh this revision</UiButton>
      {feedback&&<details><summary>Unsubmitted feedback</summary><p dir="auto">{feedback}</p></details>}</div>}
  </article>;
}

function CreateDocument({workspaceId,missionId,taskId,onCreated}:Scope&{onCreated:(id:string)=>void}){
  const access=useAccess();
  const [sources,setSources]=useState<DocumentSourcePage|null>(null);
  const [sourceId,setSourceId]=useState('');
  const [sourceContent,setSourceContent]=useState<{id:string;sha:string;content:string}|null>(null);
  const [title,setTitle]=useState('');
  const [filename,setFilename]=useState('document.md');
  const [format,setFormat]=useState<'markdown'|'text'>('markdown');
  const [visibility,setVisibility]=useState<'private'|'workspace'>('private');
  const [confirm,setConfirm]=useState(false);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [unknown,setUnknown]=useState(false);
  const sequence=useRef(0),running=useRef(false);
  const key=useRef<{payload:string;id:string}|null>(null);
  const source=sources?.items.find(row=>row.turn_id===sourceId);
  const [deliveryConfirmed,setDeliveryConfirmed]=useState(false);
  useEffect(()=>{setDeliveryConfirmed(false);},[sourceId,sourceContent,sources]);
  const inspected=!!source&&sourceContent?.id===source.turn_id&&sourceContent.sha===source.response_sha256;
  useEffect(()=>{
    const clear=()=>{sequence.current++;running.current=false;setSources(null);setSourceId('');setSourceContent(null);setTitle('');setFilename('document.md');setFormat('markdown');setVisibility('private');setConfirm(false);setBusy(false);setUnknown(false);setError('');key.current=null;};
    window.addEventListener('agentic_company:permissions-refresh',clear);
    window.addEventListener('agentic_company:session-expired',clear);
    return()=>{sequence.current++;running.current=false;window.removeEventListener('agentic_company:permissions-refresh',clear);window.removeEventListener('agentic_company:session-expired',clear);};
  },[]);
  async function loadSources(){
    if(!access?.edit||running.current)return;
    const id=++sequence.current,context=readContextVersion(),current=()=>id===sequence.current&&context===readContextVersion();
    running.current=true;setBusy(true);setSources(null);setSourceId('');setSourceContent(null);setConfirm(false);setError('');
    try{const result=await api.missionDocumentSources(workspaceId,missionId,taskId);if(current())setSources(result);}
    catch(cause){if(current())setError(cause instanceof Error?cause.message:'Sources unavailable.');}
    finally{if(id===sequence.current){running.current=false;setBusy(false);}}
  }
  async function inspectSource(){
    if(!source||!access?.edit||running.current)return;
    const seq=++sequence.current,context=readContextVersion(),current=()=>seq===sequence.current&&context===readContextVersion();
    running.current=true;setBusy(true);setError('');setSourceContent(null);setConfirm(false);
    try {
      const result=await api.missionDocumentSourcePreview(workspaceId,missionId,source.turn_id,source.response_sha256,taskId,source.task_version);
      if(!current())return;
      if(result.turn_id!==source.turn_id||result.response_sha256!==source.response_sha256||
        result.size_bytes!==source.size_bytes||new TextEncoder().encode(result.content).length!==source.size_bytes||
        await sha256(result.content)!==source.response_sha256)throw new Error('Response does not match the recorded bytes.');
      if(current())setSourceContent({id:result.turn_id,sha:result.response_sha256,content:result.content});
    }catch(cause){if(current())setError(cause instanceof Error?cause.message:'Response unavailable.');}
    finally{if(seq===sequence.current){running.current=false;setBusy(false);}}
  }
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!source||!inspected||!access?.edit||!title.trim()||!filename.trim()||running.current||
      (visibility==='workspace'&&!confirm)||(source.task_delivery&&(!deliveryConfirmed||source.task_version===undefined)))return;
    const body:Omit<DocumentCreate,'request_id'>={turn_id:source.turn_id,expected_response_sha256:source.response_sha256,
      ...(taskId?{task_id:taskId}:{}),...(source.task_delivery?{expected_task_version:source.task_version,confirm_task_delivery:deliveryConfirmed}:{}),
      title:title.trim(),filename:filename.trim(),format,visibility,confirm_workspace_visibility:confirm};
    const payload=JSON.stringify(body);
    if(unknown&&key.current?.payload!==payload){setError('The previous save may have succeeded. Refresh the document list before preparing a different request.');return;}
    if(key.current?.payload!==payload)key.current={payload,id:crypto.randomUUID()};
    const seq=++sequence.current,context=readContextVersion(),current=()=>seq===sequence.current&&context===readContextVersion();
    running.current=true;setBusy(true);setError('');
    try{
      const result=await api.createMissionDocument(workspaceId,missionId,{...body,request_id:key.current.id});
      if(current()){setTitle('');setSourceId('');setSourceContent(null);setSources(null);setConfirm(false);setUnknown(false);key.current=null;onCreated(result.id);}
    }catch(cause){if(current()){setError(cause instanceof Error?cause.message:'Document not recorded.');setUnknown(cause instanceof ApiError&&cause.status===0);}}
    finally{if(seq===sequence.current){running.current=false;setBusy(false);}}
  }
  return <details className="document-create"><summary>Create a document from a settled native response</summary>
    <p>Use your own authorized linked responses, or explicitly attach a settled response from the assigned Agent during the current active Task attempt. This copies exact recorded bytes; it does not dispatch, complete or approve work.</p>
    <UiButton disabled={busy} onClick={()=>void loadSources()}>Find eligible responses</UiButton>
    {sources&&(!sources.items.length?<p role="status">{sources.blocker==='approved_plan_required'?'Approve the current plan first.':sources.blocker==='start_task_required'?'Start the assigned Task and obtain a final native response first.':'No eligible response is available.'}</p>:<ActionForm className="document-form" onSubmit={submit}>
      <label>Source response<select required value={sourceId} disabled={busy} onChange={event=>{setSourceId(event.target.value);setSourceContent(null);setConfirm(false);}}>
        <option value="">Choose exact response</option>{sources.items.map(row=><option key={row.turn_id} value={row.turn_id}>{new Date(row.created_at).toLocaleString()} · {row.response_sha256.slice(0,12)} · {row.size_bytes} bytes{row.task_delivery?' · Current Task attempt '+row.task_attempt:''}</option>)}</select></label>
      {source&&<><p dir="auto">{source.preview}</p><p>Response digest: <code dir="ltr">{source.response_sha256}</code></p>
        <UiButton disabled={busy} onClick={()=>void inspectSource()}>{inspected?'Recheck exact response':'Inspect full response'}</UiButton>
        {inspected&&<div className="document-content" dir="auto" tabIndex={0}>{sourceContent?.content}</div>}</>}
      <label>Document title<input required maxLength={160} dir="auto" value={title} disabled={busy} onChange={event=>setTitle(event.target.value)}/></label>
      <label>Format<select disabled={busy} value={format} onChange={event=>{const value=event.target.value as 'markdown'|'text';setFormat(value);setFilename(value==='markdown'?'document.md':'document.txt');}}><option value="markdown">Markdown</option><option value="text">Plain text</option></select></label>
      <label>Filename<input required maxLength={120} dir="auto" value={filename} disabled={busy} onChange={event=>setFilename(event.target.value)}/></label>
      <label>Visibility<select disabled={busy} value={visibility} onChange={event=>{setVisibility(event.target.value as 'private'|'workspace');setConfirm(false);}}><option value="private">Private</option><option value="workspace">Workspace (within current Project scope)</option></select></label>
      {source?.task_delivery&&<label className="document-confirm"><input type="checkbox" checked={deliveryConfirmed} disabled={busy||!inspected} onChange={event=>setDeliveryConfirmed(event.target.checked)}/>Attach this exact response to Task attempt {source.task_attempt}, version {source.task_version}. This is a draft requiring separate review.</label>}
      {visibility==='workspace'&&<label className="document-confirm"><input type="checkbox" checked={confirm} disabled={busy||!inspected} onChange={event=>setConfirm(event.target.checked)}/>I reviewed the exact response and approve sharing its content with authorized Workspace members.</label>}
      <ActionButton disabled={busy||!source||!inspected||!title.trim()||(visibility==='workspace'&&!confirm)||(source.task_delivery&&!deliveryConfirmed)}>{busy?'Recording…':'Save exact document revision'}</ActionButton>
    </ActionForm>)}
    {sources?.partial&&<p>Showing bounded eligible responses; older responses may not be listed.</p>}
    {unknown&&<p role="status">Save outcome unknown. Refresh the document list first. An identical request retains its request ID.</p>}
    {error&&<p role="alert">{error}</p>}
  </details>;
}
