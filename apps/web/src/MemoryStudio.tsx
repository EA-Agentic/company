import {useEffect,useRef,useState} from 'react';
import {ActionButton,useAccess} from './Access';
import {api,type MemoryNoteKind,type MemoryProposal,type MemoryProposalDecision,type MemoryRecord,
  type MemoryStudioGraph,type MemoryStudioTimeline,type MemoryStudioDiff,type MemoryConsolidationPreview} from './api';

function message(cause:unknown){return cause instanceof Error?cause.message:'Request could not be completed.';}

function useRequestGuard(){
  const sequence=useRef(0);
  const [reset,setReset]=useState(0);
  useEffect(()=>{
    const invalidate=()=>{sequence.current++;setReset(value=>value+1);};
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return()=>{sequence.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);
      window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[]);
  return {sequence,reset};
}

export function MemoryProposalFromReply({workspaceId,turnId,responseText}:{workspaceId:string;turnId:string;responseText:string}){
  const access=useAccess();
  if(!access?.edit)return null;
  return <ReplyProposal key={workspaceId+':'+turnId+':'+responseText} workspaceId={workspaceId} turnId={turnId} responseText={responseText}/>;
}
function ReplyProposal({workspaceId,turnId,responseText}:{workspaceId:string;turnId:string;responseText:string}){
  const characters=Array.from(responseText);
  const [start,setStart]=useState(0),[end,setEnd]=useState(Math.min(2000,characters.length));
  const [kind,setKind]=useState<MemoryNoteKind>('fact');
  const [result,setResult]=useState<MemoryProposal|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const key=useRef<{intent:string;id:string}|null>(null);
  const {sequence,reset}=useRequestGuard();
  useEffect(()=>{setResult(null);setBusy(false);setError('');key.current=null;},[reset]);
  const valid=Number.isInteger(start)&&Number.isInteger(end)&&start>=0&&end<=characters.length&&end-start>0&&end-start<=2000;
  async function submit(){
    if(!valid||busy||!characters.slice(start,end).join('').trim())return;
    const ticket=++sequence.current;setBusy(true);setError('');setResult(null);
    try{
      const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(responseText));
      if(ticket!==sequence.current)return;
      const sha=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
      const body={source_turn_id:turnId,source_response_sha256:sha,kind,start,end};
      const intent=JSON.stringify(body);
      if(key.current?.intent!==intent)key.current={intent,id:crypto.randomUUID()};
      const proposal=await api.proposeMemory(workspaceId,{...body,request_id:key.current.id});
      if(ticket===sequence.current)setResult(proposal);
    }catch(cause){if(ticket===sequence.current)setError(message(cause));}
    finally{if(ticket===sequence.current)setBusy(false);}
  }
  return <details><summary>Stage a private memory proposal</summary>
    <p>Choose exact character offsets from this reply (maximum 2,000 characters). A proposal is not a saved memory.</p>
    <label>Kind<select disabled={busy} value={kind} onChange={event=>setKind(event.target.value as MemoryNoteKind)}>
      <option value="fact">Fact</option><option value="preference">Preference</option><option value="procedure">Procedure</option></select></label>
    <label>Start (inclusive)<input type="number" min={0} max={characters.length-1} value={start} disabled={busy} onChange={event=>setStart(Number(event.target.value))}/></label>
    <label>End (exclusive)<input type="number" min={1} max={characters.length} value={end} disabled={busy} onChange={event=>setEnd(Number(event.target.value))}/></label>
    {valid&&<pre dir="auto">{characters.slice(start,end).join('')}</pre>}
    <ActionButton type="button" disabled={busy||!valid||!characters.slice(start,end).join('').trim()} onClick={()=>void submit()}>Create private proposal</ActionButton>
    {error&&<p role="alert">{error}</p>}
    {result&&<p role="status">Proposal {result.state.replaceAll('_',' ')}. Review pending proposals in Knowledge → Memory Studio.</p>}
  </details>;
}

function ProposalReview({workspaceId,proposal,onDecision}:{workspaceId:string;proposal:MemoryProposal;onDecision:(value:MemoryProposal)=>void}){
  const access=useAccess();
  const [edited,setEdited]=useState(proposal.content??''),[sharing,setSharing]=useState(false);
  const [confirm,setConfirm]=useState(false),[expiry,setExpiry]=useState('');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const key=useRef<{intent:string;id:string}|null>(null);
  const {sequence,reset}=useRequestGuard();
  useEffect(()=>{setEdited('');setSharing(false);setConfirm(false);setExpiry('');setBusy(false);setError('');key.current=null;},[reset]);
  useEffect(()=>{setEdited(proposal.content??'');},[proposal.id,proposal.content]);
  async function decide(decision:MemoryProposalDecision['decision']){
    if(busy||!access?.edit)return;
    const reject=decision==='rejected';
    if(!reject&&(proposal.state!=='pending'||(sharing&&!confirm)))return;
    const ticket=++sequence.current;setBusy(true);setError('');
    try{
      const body:Omit<MemoryProposalDecision,'request_id'>={proposal_sha256:proposal.proposal_sha256,decision,
        edited_content:decision==='edited'?edited:null,visibility:!reject&&sharing?'workspace':'private',
        confirm_workspace_visibility:!reject&&sharing&&confirm,expires_at:!reject&&expiry?new Date(expiry).toISOString():null,confirm:true};
      const intent=JSON.stringify(body);
      if(key.current?.intent!==intent)key.current={intent,id:crypto.randomUUID()};
      const next=await api.decideMemoryProposal(workspaceId,proposal.id,{...body,request_id:key.current.id});
      if(ticket===sequence.current)onDecision(next);
    }catch(cause){if(ticket===sequence.current)setError(message(cause));}
    finally{if(ticket===sequence.current)setBusy(false);}
  }
  if(!access)return null;
  const pending=proposal.state==='pending';
  return <li><strong>{proposal.kind} · {proposal.state.replaceAll('_',' ')}</strong>
    <p>Model suggestion · not independently verified</p>
    {pending&&<pre dir="auto">{proposal.content}</pre>}
    {access.edit&&(pending||proposal.state==='source_unavailable')&&<>
      {pending&&<>
        <label>Optional correction<textarea dir="auto" maxLength={2000} value={edited} disabled={busy} onChange={event=>setEdited(event.target.value)}/></label>
        <label><input type="checkbox" checked={sharing} disabled={busy} onChange={event=>{setSharing(event.target.checked);setConfirm(false);}}/>Share saved memory with Workspace</label>
        {sharing&&<label><input type="checkbox" checked={confirm} disabled={busy} onChange={event=>setConfirm(event.target.checked)}/>I explicitly approve sharing this source-derived note.</label>}
        <label>Expires (optional)<input type="datetime-local" value={expiry} disabled={busy} onChange={event=>setExpiry(event.target.value)}/></label>
        <ActionButton type="button" disabled={busy||(sharing&&!confirm)} onClick={()=>void decide('accepted')}>Accept original</ActionButton>
        <ActionButton type="button" disabled={busy||!edited.trim()||edited===proposal.content||(sharing&&!confirm)} onClick={()=>void decide('edited')}>Accept correction</ActionButton>
      </>}
      <ActionButton type="button" disabled={busy} onClick={()=>void decide('rejected')}>Reject proposal</ActionButton>
    </>}
    {error&&<p role="alert">{error}</p>}
  </li>;
}

function DuplicateReview({workspaceId,graph,onSaved}:{workspaceId:string;graph:MemoryStudioGraph;onSaved:(id:string)=>void}){
  const access=useAccess();
  const [keeper,setKeeper]=useState(''),[duplicate,setDuplicate]=useState('');
  const [preview,setPreview]=useState<MemoryConsolidationPreview|null>(null),[confirm,setConfirm]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const {sequence}=useRequestGuard();
  const available=graph.nodes.filter(node=>node.kind==='memory'&&node.owner_is_current_user&&node.visibility==='private');
  const candidatesFor=(id:string)=>available.filter(node=>node.object_id!==id&&node.record_version===1&&
    available.some(left=>left.object_id===id&&left.content_sha256===node.content_sha256&&left.memory_kind===node.memory_kind));
  const candidates=available.filter(node=>candidatesFor(node.object_id).length>0);
  if(!access?.edit||!candidates.length)return null;
  const invalidate=()=>{setPreview(null);setConfirm(false);setError('');};
  async function review(){
    if(busy||!keeper||!duplicate)return;
    const ticket=++sequence.current;setBusy(true);invalidate();
    try{
      const value=await api.previewMemoryConsolidation(workspaceId,{keep_record_id:keeper,retire_record_id:duplicate});
      if(ticket===sequence.current)setPreview(value);
    }catch(cause){if(ticket===sequence.current)setError(message(cause));}
    finally{if(ticket===sequence.current)setBusy(false);}
  }
  async function retire(){
    if(busy||!preview||!confirm)return;
    const ticket=++sequence.current;setBusy(true);setError('');
    try{
      const value=await api.confirmMemoryConsolidation(workspaceId,{keep_record_id:preview.keep_record_id,
        retire_record_id:preview.retire_record_id,expected_preview_sha256:preview.preview_sha256,confirm_forget_duplicate:true});
      if(ticket===sequence.current)onSaved(value.keep_record_id);
    }catch(cause){if(ticket===sequence.current){setError(message(cause));setPreview(null);setConfirm(false);}}
    finally{if(ticket===sequence.current)setBusy(false);}
  }
  return <details><summary>Review identical private memories</summary>
    <p>Retire only an exact duplicate that has no earlier revisions. The retained memory and its sources stay unchanged.</p>
    <label>Memory to retain<select value={keeper} disabled={busy} onChange={event=>{setKeeper(event.target.value);setDuplicate('');invalidate();}}>
      <option value="">Choose memory</option>{candidates.map(node=><option key={node.id} value={node.object_id}>{node.object_id.slice(0,8)} · {node.snippet.slice(0,65)}</option>)}
    </select></label>
    <label>Duplicate to forget<select value={duplicate} disabled={busy||!keeper} onChange={event=>{setDuplicate(event.target.value);invalidate();}}>
      <option value="">Choose duplicate</option>{candidatesFor(keeper).map(node=><option key={node.id} value={node.object_id}>{node.object_id.slice(0,8)} · {node.snippet.slice(0,65)}</option>)}
    </select></label>
    <button type="button" disabled={!keeper||!duplicate||busy} onClick={()=>void review()}>Preview exact duplicate</button>
    {preview&&<><pre dir="auto" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{preview.content}</pre>
      <p>Retain revision {preview.keep_revision} of {preview.keep_record_id.slice(0,8)}. Forget {preview.retire_record_id.slice(0,8)}.</p>
      <label style={{display:'flex',alignItems:'flex-start',gap:8}}><input type="checkbox" checked={confirm} disabled={busy} style={{width:16,height:16,minHeight:16,flex:'none',margin:0}} onChange={event=>setConfirm(event.target.checked)}/>
        I reviewed these identical memories. Forgetting the duplicate will invalidate references to it.</label>
      <ActionButton type="button" disabled={busy||!confirm} onClick={()=>void retire()}>Forget exact duplicate</ActionButton>
    </>}
    {busy&&<p role="status">Checking exact memory revisions…</p>}{error&&<p role="alert">{error}</p>}
  </details>;
}

export function MemoryStudioPanel({workspaceId,onOpen,onSaved}:{workspaceId:string;onOpen:(id:string)=>void;onSaved:(id:string)=>void}){
  const access=useAccess();
  const {reset}=useRequestGuard();
  if(!access)return null;
  return <Studio key={workspaceId+':'+access.role+':'+reset} workspaceId={workspaceId} onOpen={onOpen} onSaved={onSaved}/>;
}
function Studio({workspaceId,onOpen,onSaved}:{workspaceId:string;onOpen:(id:string)=>void;onSaved:(id:string)=>void}){
  const [proposals,setProposals]=useState<MemoryProposal[]|null>(null),[cursor,setCursor]=useState<string|null>(null);
  const [graph,setGraph]=useState<MemoryStudioGraph|null>(null),[query,setQuery]=useState('');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const ticket=useRef(0);
  useEffect(()=>()=>{ticket.current++;},[]);
  async function loadProposals(after?:string){
    const sequence=++ticket.current;setBusy(true);setError('');
    try{const page=await api.memoryProposals(workspaceId,after);
      if(sequence!==ticket.current)return;
      setProposals(previous=>after?[...(previous??[]),...page.items.filter(item=>!previous?.some(row=>row.id===item.id))]:page.items);
      setCursor(page.next_cursor);
    }catch(cause){if(sequence===ticket.current){setProposals(null);setCursor(null);setError(message(cause));}}
    finally{if(sequence===ticket.current)setBusy(false);}
  }
  async function loadGraph(){
    const sequence=++ticket.current;setBusy(true);setGraph(null);setError('');
    try{const value=await api.memoryStudioGraph(workspaceId,query.trim()||undefined);if(sequence===ticket.current)setGraph(value);}
    catch(cause){if(sequence===ticket.current)setError(message(cause));}
    finally{if(sequence===ticket.current)setBusy(false);}
  }
  const nodes=new Map(graph?.nodes.map(node=>[node.id,node]));
  return <details className="memory-studio"><summary>Memory Studio · proposals and relationships</summary>
    <p>Review source-bound proposals before saving. Relationships describe exact content, visible provenance or a shared search query, not semantic contradictions.</p>
    <h4>Private proposals</h4>
    <button type="button" disabled={busy} onClick={()=>void loadProposals()}>Load or refresh proposals</button>
    {proposals&&(proposals.length?<ul>{proposals.map(proposal=><ProposalReview key={proposal.id+':'+proposal.state}
      workspaceId={workspaceId} proposal={proposal} onDecision={value=>{setProposals(rows=>rows?.map(row=>row.id===value.id?value:row)??[]);
        setGraph(null);if(value.memory_record_id)onSaved(value.memory_record_id);}}/>)}</ul>:<p>No proposals.</p>)}
    {cursor&&<button type="button" disabled={busy} onClick={()=>void loadProposals(cursor)}>More proposals</button>}
    <h4>Current visible relationships</h4>
    <label>Optional search query<input dir="auto" maxLength={120} value={query} disabled={busy} onChange={event=>{setQuery(event.target.value);setGraph(null);}}/></label>
    <button type="button" disabled={busy} onClick={()=>void loadGraph()}>Load relationship graph</button>
    {busy&&<p role="status">Loading…</p>}{error&&<p role="alert">{error}</p>}
    {graph&&<><p>{graph.nodes.length} visible nodes · {graph.edges.length} relationships{graph.truncated?' · bounded result':''}</p>
      <ul>{graph.nodes.map(node=><li key={node.id}><strong>{node.kind==='memory'?(node.memory_kind??'Memory'):(node.title??'Knowledge')}</strong> · revision {node.revision}
        <p dir="auto">{node.snippet}</p>{node.kind==='memory'&&<button type="button" onClick={()=>onOpen(node.object_id)}>Open memory</button>}</li>)}</ul>
      <ul>{graph.edges.map((edge,index)=><li key={index}>{nodes.get(edge.source)?.snippet??edge.source} ↔ {nodes.get(edge.target)?.snippet??edge.target}
        <p>{edge.basis==='same_private_source_review_difference'?'Review different wording from the same source; no contradiction is inferred.':edge.basis.replaceAll('_',' ')}</p></li>)}</ul>
      <DuplicateReview workspaceId={workspaceId} graph={graph} onSaved={id=>{setGraph(null);onSaved(id);}}/></>}
  </details>;
}

export function MemoryTimeline({workspaceId,record}:{workspaceId:string;record:MemoryRecord}){
  const access=useAccess();
  const {reset}=useRequestGuard();
  if(!access)return null;
  return <Timeline key={workspaceId+':'+record.id+':'+record.version+':'+reset} workspaceId={workspaceId} record={record}/>;
}
function Timeline({workspaceId,record}:{workspaceId:string;record:MemoryRecord}){
  const [data,setData]=useState<MemoryStudioTimeline|null>(null),[diff,setDiff]=useState<MemoryStudioDiff|null>(null);
  const [from,setFrom]=useState(Math.max(1,record.current_revision-1)),[to,setTo]=useState(record.current_revision);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const ticket=useRef(0);
  useEffect(()=>()=>{ticket.current++;},[]);
  async function load(before?:number){
    const sequence=++ticket.current;setBusy(true);setError('');setDiff(null);
    try{const page=await api.memoryStudioTimeline(workspaceId,record.id,before);
      if(sequence===ticket.current)setData(old=>before&&old?{...page,items:[...old.items,...page.items]}:page);}
    catch(cause){if(sequence===ticket.current){setData(null);setError(message(cause));}}
    finally{if(sequence===ticket.current)setBusy(false);}
  }
  async function compare(){
    const sequence=++ticket.current;setBusy(true);setError('');setDiff(null);
    try{const result=await api.memoryStudioDiff(workspaceId,record.id,from,to);if(sequence===ticket.current)setDiff(result);}
    catch(cause){if(sequence===ticket.current)setError(message(cause));}
    finally{if(sequence===ticket.current)setBusy(false);}
  }
  return <details><summary>Revision timeline and exact diff</summary>
    <button type="button" disabled={busy} onClick={()=>void load()}>Load timeline</button>
    {data&&<ul>{data.items.map(item=><li key={item.revision}>Revision {item.revision} · {item.available?'readable':'unavailable'} · {item.confidence_basis} · {new Date(item.created_at).toLocaleString()}</li>)}</ul>}
    {data?.next_before&&<button type="button" disabled={busy} onClick={()=>void load(data.next_before??undefined)}>Older revisions</button>}
    <label>From revision<input type="number" min={1} max={record.current_revision} value={from} disabled={busy} onChange={event=>{setFrom(Number(event.target.value));setDiff(null);}}/></label>
    <label>To revision<input type="number" min={1} max={record.current_revision} value={to} disabled={busy} onChange={event=>{setTo(Number(event.target.value));setDiff(null);}}/></label>
    <button type="button" disabled={busy||![from,to].every(n=>Number.isInteger(n)&&n>0&&n<=record.current_revision)} onClick={()=>void compare()}>Compare revisions</button>
    {error&&<p role="alert">{error}</p>}{diff&&<pre dir="auto">{diff.diff||'No text changes'}</pre>}
  </details>;
}
