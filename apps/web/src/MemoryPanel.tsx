import {useEffect, useRef, useState} from 'react';
import {ActionButton, ActionForm, useAccess} from './Access';
import {api, ApiError, type MemoryNoteKind, type MemoryRecord} from './api';
import {SummaryRevision} from './ConversationSummary';
import {conversationPath} from './routes';
import {MemoryStudioPanel, MemoryTimeline} from './MemoryStudio';
import './MemoryPanel.css';

function utcExpiry(value:string):string|null {
  if(!value)return null;
  const date=new Date(value);
  if(Number.isNaN(date.getTime()))throw new Error('Choose a valid expiry date and time.');
  return date.toISOString();
}

function localExpiry(value:string|null):string {
  if(!value)return '';
  const date=new Date(value);
  return new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
}

function memoryBasis(basis:MemoryRecord['confidence_basis']) {
  switch (basis) {
    case 'conversation_excerpt': return 'Conversation excerpts';
    case 'model_suggested': return 'Model suggestion';
    case 'self_reported': return 'Self reported';
  }
}

function memoryKind(kind:MemoryRecord['kind']) {
  return kind==='conversation_summary'?'Conversation summary':kind==='fact'?'Recorded fact':kind==='preference'?'Preference':'Procedure';
}

export default function MemoryPanel({workspaceId}:{workspaceId:string}) {
  const access=useAccess();
  const heading=useRef<HTMLHeadingElement>(null);
  const detail=useRef<HTMLHeadingElement>(null);
  const origin=useRef<HTMLElement|null>(null);
  const confirmation=useRef<HTMLDialogElement>(null);
  const [notice,setNotice]=useState('');
  const context=useRef(0);
  const [items,setItems]=useState<MemoryRecord[]>([]);
  const [cursor,setCursor]=useState<string|null>(null);
  const [selected,setSelected]=useState<MemoryRecord|null>(null);
  const [studioEpoch,setStudioEpoch]=useState(0);
  const [creating,setCreating]=useState(false);
  const [kind,setKind]=useState<MemoryNoteKind>('fact');
  const [visibility,setVisibility]=useState<MemoryRecord['visibility']>('private');
  const [confirmed,setConfirmed]=useState(false);
  const [content,setContent]=useState('');
  const [expiry,setExpiry]=useState('');
  const [revisionText,setRevisionText]=useState('');
  const [revisionExpiry,setRevisionExpiry]=useState('');
  const [revisingSummary,setRevisingSummary]=useState(false);
  const [opening,setOpening]=useState(false);
  const [loading,setLoading]=useState(true);
  const [listState,setListState]=useState<'unconfirmed'|'ready'|'failed'>('unconfirmed');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [query,setQuery]=useState('');
  const [hits,setHits]=useState<Awaited<ReturnType<typeof api.searchMemory>>['items']|null>(null);
  const [searchError,setSearchError]=useState('');
  const [preview,setPreview]=useState<Awaited<ReturnType<typeof api.previewReferences>>|null>(null);
  const previewTicket=useRef(0);
  const [previewing,setPreviewing]=useState<string|null>(null);
  const [searching,setSearching]=useState(false);
  const searchTicket=useRef(0);
  const searchField=useRef<HTMLInputElement>(null);
  const [attemptedCreate,setAttemptedCreate]=useState(false);
  const [attemptedRevision,setAttemptedRevision]=useState(false);
  const createKey=useRef(crypto.randomUUID());
  const revisionKey=useRef(crypto.randomUUID());
  const listTicket=useRef(0);
  const detailTicket=useRef(0);

  function closeDetail(){
    detailTicket.current++;
    setSelected(null);setRevisionText('');setRevisingSummary(false);
    if(origin.current?.isConnected)origin.current.focus();
    else heading.current?.focus();
  }

  useEffect(()=>{if(selected)detail.current?.focus();},[selected]);
  function clearRelatedMemory(){
    detailTicket.current++;searchTicket.current++;previewTicket.current++;setOpening(false);
    setSelected(null);setHits(null);setPreview(null);setPreviewing(null);setSearching(false);setSearchError('');
  }

  async function load(after?:string){
    const ticket=++listTicket.current;
    setLoading(true);
    try {const page=await api.memoryRecords(workspaceId,after);
      if(ticket!==listTicket.current)return;
      if(page.items.some(item=>item.workspace_id!==workspaceId))throw new Error('Memory scope changed.');
      if(!after&&!page.items.length&&!page.next_cursor)clearRelatedMemory();
      setItems(rows=>after?[...rows,...page.items.filter(item=>!rows.some(row=>row.id===item.id))]:page.items);
      setCursor(page.next_cursor);setListState('ready');setError('');}
    catch {
      if(ticket!==listTicket.current)return;
      clearRelatedMemory();setItems([]);setCursor(null);setListState('failed');
    }
    finally{if(ticket===listTicket.current)setLoading(false);}
  }
  async function open(id:string,revision?:number,expected?:Awaited<ReturnType<typeof api.searchMemory>>['items'][number]){
    if(!revision && !busy)origin.current=document.activeElement instanceof HTMLElement?document.activeElement:null;
    const ticket=++detailTicket.current;
    const searchAtOpen=searchTicket.current;
    const current=()=>ticket===detailTicket.current&&(!expected||searchAtOpen===searchTicket.current);
    setNotice('');setOpening(true);
    setSelected(null);setRevisionText('');setError('');
    try {const row=await api.memoryRecord(workspaceId,id,revision);
      if(!current())return;
      if(row.workspace_id!==workspaceId||row.id!==id||row.revision!==(revision??row.current_revision))
        throw new Error('This memory revision is unavailable. Refresh the list.');
      if(expected&&(row.revision!==expected.revision||row.content_sha256!==expected.content_sha256||row.expired||row.source_unavailable)){
        setSelected(null);clearResults();setSearchError('This memory is no longer available at that revision. Search again.');return;
      }
      setSelected(row);setRevisingSummary(false);setRevisionText(row.content);setRevisionExpiry(localExpiry(row.expires_at));
      setAttemptedRevision(false);revisionKey.current=crypto.randomUUID();setError('');}
    catch(cause){if(current()){clearRelatedMemory();setError(cause instanceof Error?cause.message:'Could not open memory');}}
    finally{if(ticket===detailTicket.current)setOpening(false);}
  }
  useEffect(()=>{const clear=()=>{context.current++;setNotice('');setBusy(false);setAttemptedCreate(false);setAttemptedRevision(false);
    setVisibility('private');setExpiry('');setRevisionExpiry('');setKind('fact');createKey.current=crypto.randomUUID();revisionKey.current=crypto.randomUUID();
    listTicket.current++;clearRelatedMemory();setItems([]);setCursor(null);setQuery('');setContent('');setRevisionText('');setConfirmed(false);setCreating(false);setLoading(false);setListState('unconfirmed');setError('');};
    clear();void load();
    window.addEventListener('agentic_company:permissions-refresh',clear);window.addEventListener('agentic_company:session-expired',clear);
    return()=>{context.current++;listTicket.current++;detailTicket.current++;searchTicket.current++;previewTicket.current++;window.removeEventListener('agentic_company:permissions-refresh',clear);window.removeEventListener('agentic_company:session-expired',clear);};},[workspaceId]);

  function clearResults(){
    searchTicket.current++;
    previewTicket.current++;
    setPreviewing(null);
    setSearching(false);
    setHits(null);
    setPreview(null);
    setSearchError('');
  }
  async function search(){
    const ticket=++searchTicket.current;previewTicket.current++;setPreviewing(null);setSearching(true);setSearchError('');setHits(null);setPreview(null);
    try {const result=await api.searchMemory(workspaceId,query.trim());if(ticket===searchTicket.current)setHits(result.items);}
    catch {if(ticket===searchTicket.current){setSelected(null);setSearchError('Memory search failed. Refresh and try again.');}}
    finally {if(ticket===searchTicket.current)setSearching(false);}
  }
  async function previewHit(hit:Awaited<ReturnType<typeof api.searchMemory>>['items'][number]){
    const ticket=++previewTicket.current;
    setPreviewing(hit.record_id);
    setPreview(null);setSearchError('');
    try {const result=await api.previewReferences(workspaceId,[],[hit]);
      if(ticket!==previewTicket.current)return;
      const item=result.items[0];
      if(result.items.length!==1||item.kind!=='memory_note'||item.record_id!==hit.record_id||
         item.revision!==hit.revision||item.content_sha256!==hit.content_sha256)throw new Error('Memory changed');
      setPreview(result);}
    catch {if(ticket===previewTicket.current){setHits(null);setSearchError('This memory changed, expired, or is no longer readable. Search again.');}}
    finally {if(ticket===previewTicket.current)setPreviewing(null);}
  }

  async function create(){
    if(!access?.edit||busy||(visibility==='workspace'&&!confirmed))return;
    const epoch=context.current;
    setBusy(true);setAttemptedCreate(true);setError('');
    try {const row=await api.createMemory(workspaceId,{request_id:createKey.current,
      kind,content,visibility,confirm_workspace_visibility:visibility==='workspace'&&confirmed,
      source_turn_id:null,expires_at:utcExpiry(expiry)});
      if(epoch!==context.current||row.workspace_id!==workspaceId)return;
      setVisibility('private');createKey.current=crypto.randomUUID();setAttemptedCreate(false);setContent('');setExpiry('');setConfirmed(false);setCreating(false);
      clearResults();setStudioEpoch(value=>value+1);await load();if(epoch===context.current)await open(row.id);}
    catch(cause){if(epoch===context.current)setError(cause instanceof Error?cause.message:'Could not save memory');}
    finally{if(epoch===context.current)setBusy(false);}
  }
  async function revise(){
    if(!access?.edit||!selected||busy)return;
    const epoch=context.current;
    const ticket=detailTicket.current;
    setBusy(true);setAttemptedRevision(true);setError('');
    try {const row=await api.reviseMemory(workspaceId,selected.id,{request_id:revisionKey.current,
      expected_version:selected.version,content:revisionText,source_turn_id:null,
      expires_at:utcExpiry(revisionExpiry)});
      if(epoch!==context.current||ticket!==detailTicket.current||row.id!==selected.id||row.workspace_id!==workspaceId)return;
      revisionKey.current=crypto.randomUUID();setAttemptedRevision(false);clearResults();setStudioEpoch(value=>value+1);await load();if(epoch===context.current)await open(row.id);}
    catch(cause){if(epoch===context.current)setError(cause instanceof Error?cause.message:'Could not save memory revision');}
    finally{if(epoch===context.current)setBusy(false);}
  }
  async function forget(){
    if(!access?.edit||busy||!selected?.owner_is_current_user||selected.revision!==selected.current_revision)return;
    const epoch=context.current;
    const ticket=++detailTicket.current;
    setBusy(true);setNotice('');setError('');
    try {
      await api.forgetMemory(workspaceId,selected.id,selected.version);
      if(epoch!==context.current||ticket!==detailTicket.current)return;
      confirmation.current?.close();
      clearRelatedMemory();setRevisionText('');setStudioEpoch(value=>value+1);
      setItems(rows=>rows.filter(item=>item.id!==selected.id));
      setNotice('Memory and its stored revisions deleted.');
      heading.current?.focus();
      await load();
    } catch(cause){
      if(epoch!==context.current||ticket!==detailTicket.current)return;
      confirmation.current?.close();
      clearRelatedMemory();setRevisionText('');setItems([]);setListState('unconfirmed');
      heading.current?.focus();
      setError(cause instanceof ApiError&&cause.status===409
        ?'This memory changed. Refresh and review the current revision before deleting.'
        :'Deletion not confirmed. Refresh the list to check this memory before trying again.');
    } finally {if(epoch===context.current)setBusy(false);}
  }

  function summarySaved(row:MemoryRecord, ticket:number){
    if(ticket!==detailTicket.current)return;
    setRevisingSummary(false);clearResults();setStudioEpoch(value=>value+1);void load();void open(row.id);
  }
  const summaryTicket=detailTicket.current;

  return <section className="memory-panel" aria-label="Workspace memory">
    <p>Store a note you reviewed. Private is the default. Model suggestions keep their source label. Only explicitly selected notes enter Agent context.</p>
    <form className="memory-search" onSubmit={event=>{event.preventDefault();void search();}}><label>Search memory<input ref={searchField} dir="auto" required maxLength={120} value={query} placeholder="Find a note or preference" onChange={event=>{clearResults();setQuery(event.target.value);}}/></label><button type="submit" disabled={searching||!query.trim()}>Search</button></form>
    {searching&&<p role="status">Searching memories…</p>}{searchError&&<p role="alert">{searchError}</p>}
    {hits && <div className="knowledge-hit-summary">
      <span role="status">{hits.length ? `${hits.length} ${hits.length===1?'match':'matches'} shown` : 'No matching memory.'}</span>
      <button type="button" className="text-button" onClick={()=>{
        clearResults();setQuery('');searchField.current?.focus();
      }}>Clear memory search</button>
    </div>}
    {hits&&hits.length>0&&(<ul>{hits.map(hit=><li key={hit.record_id}><button type="button" onClick={()=>void open(hit.record_id,undefined,hit)}>{memoryKind(hit.kind)} · revision {hit.revision} · {memoryBasis(hit.confidence_basis)}</button><button type="button" aria-busy={previewing===hit.record_id} onClick={()=>{if(previewing!==hit.record_id)void previewHit(hit);}}>Preview reference</button>
      {previewing===hit.record_id&&<span role="status">Loading reference for revision {hit.revision}…</span>}<p dir="auto">{hit.snippet}</p></li>)}</ul>)}
    {preview&&<div role="status"><p>Reference preview only. This text was not sent to a model.</p><pre dir="auto">{preview.items[0].text}</pre></div>}
    <MemoryStudioPanel key={workspaceId+':'+studioEpoch} workspaceId={workspaceId} onOpen={id=>void open(id)} onSaved={id=>{clearResults();void load();void open(id);}}/>
    <div className="memory-toolbar"><div><h3 tabIndex={-1} ref={heading}>Saved memories</h3><p>Current notes you can read in this workspace.</p></div><div><ActionButton permission="edit" type="button" className="memory-new-button" aria-expanded={creating} disabled={busy} onClick={()=>{
        if(creating&&!attemptedCreate){setVisibility('private');setConfirmed(false);setContent('');setExpiry('');}
        setCreating(value=>!value);
      }}>{creating?'Cancel':'＋ New memory'}</ActionButton><button type="button" disabled={loading||busy} onClick={()=>{setNotice('');clearRelatedMemory();void load();}}>Refresh</button></div></div>
    {opening&&<p role="status">Opening memory…</p>}
    {notice&&<p role="status">{notice}</p>}
    {error&&<p role="alert">{error}</p>}
    {creating&&<div className="memory-create"><h3>New memory</h3>
      <ActionForm permission="edit" onSubmit={event=>{event.preventDefault();void create();}}>
        <label>Type<select value={kind} disabled={attemptedCreate} onChange={event=>setKind(event.target.value as MemoryNoteKind)}>
          <option value="fact">Fact</option><option value="preference">Preference</option><option value="procedure">Procedure</option></select></label>
        <label>Access<select value={visibility} disabled={attemptedCreate} onChange={event=>{setVisibility(event.target.value as MemoryRecord['visibility']);setConfirmed(false);}}>
          <option value="private">Only me</option><option value="workspace">Workspace members</option></select></label>
        {visibility==='workspace'&&<label className="memory-create-share"><input type="checkbox" checked={confirmed} disabled={attemptedCreate} onChange={event=>setConfirmed(event.target.checked)}/> I approve sharing this memory with Workspace members.</label>}
        <label className="memory-create-main">Memory text<textarea dir="auto" required maxLength={2000} value={content} disabled={attemptedCreate} onChange={event=>setContent(event.target.value)}/></label>
        <label>Expires (optional)<input type="datetime-local" value={expiry} disabled={attemptedCreate} onChange={event=>setExpiry(event.target.value)}/></label>
        <ActionButton permission="edit" type="submit" disabled={busy||visibility==='workspace'&&!confirmed}>{attemptedCreate?'Retry same save':'Save memory'}</ActionButton>
      </ActionForm>
      {attemptedCreate&&!busy&&<button type="button" onClick={()=>{createKey.current=crypto.randomUUID();setAttemptedCreate(false);setError('');}}>Start a new memory request</button>}
    </div>}
    <div className={`memory-layout ${selected?'':'memory-layout-empty'}`}><aside>
      {loading?<p role="status">Loading memories…</p>:listState==='failed'?<p role="alert">Memories could not be loaded. Refresh to try again.</p>:listState==='unconfirmed'?<p>Refresh to load current memories.</p>:items.length===0?<div className="memory-empty"><h4>No memories saved yet</h4><p>Save a note you want to keep available and correct later.</p></div>:<ul>{items.map(row=><li key={row.id}>
        <button type="button" disabled={busy} aria-pressed={selected?.id===row.id} onClick={()=>void open(row.id)}>{memoryKind(row.kind)} · v{row.current_revision} · {row.visibility==='private'?'Only you':'Workspace members'}{row.expired?' · expired':''}</button>
      </li>)}</ul>}
      {cursor&&<button type="button" disabled={loading||busy} onClick={()=>void load(cursor)}>Load more</button>}
    </aside>{selected&&<div>
      <button type="button" disabled={busy} onClick={closeDetail}>Back to memories</button>
      <h3 tabIndex={-1} ref={detail}>{memoryKind(selected.kind)} · revision {selected.revision} of {selected.current_revision}</h3>
      <p>{selected.visibility==='private'?'Only you':'Workspace members'} · {selected.expired?'Expired':selected.source_unavailable?'Source unavailable':selected.revision!==selected.current_revision?'Superseded':'Current'} · {memoryBasis(selected.confidence_basis)}</p>
      {selected.source_unavailable?<p>This memory’s source is unavailable.</p>:<pre dir="auto">{selected.content}</pre>}
      {!selected.source_unavailable&&selected.source_conversation_id&&<p><a href={conversationPath(workspaceId,selected.source_conversation_id)}>Open source conversation</a>
        {selected.source_messages?.length?` · Messages ${selected.source_messages.map(item=>item.sequence).join(', ')}`:''}</p>}
      {selected.source_kind==='conversation_response'&&<p>Source is a private Agent reply.</p>}
      {!selected.source_unavailable&&selected.source_turn_id&&<details><summary>Source reply identifiers</summary>
        <p>Turn <code>{selected.source_turn_id}</code></p>
        {selected.source_response_sha256&&<p>Response SHA-256 <code>{selected.source_response_sha256}</code></p>}
      </details>}
      {selected.expired&&<p>Expired memories are excluded from search.</p>}
      {!selected.expires_at&&<p>No expiry date set.</p>}
      {selected.expires_at&&<p>{selected.expired?'Expired':'Expires'} <time dateTime={selected.expires_at}>{new Date(selected.expires_at).toLocaleString()}</time></p>}
      <MemoryTimeline workspaceId={workspaceId} record={selected}/>
      <label>View revision<select disabled={busy} value={selected.revision} onChange={event=>void open(selected.id,Number(event.target.value))}>
        {Array.from({length:selected.current_revision},(_,index)=>index+1).map(number=><option key={number} value={number}>{number}</option>)}
      </select></label>
      {access?.edit&&selected.owner_is_current_user&&selected.revision===selected.current_revision&&<>
        {!selected.source_unavailable&&<>
        {selected.kind==='conversation_summary'?selected.source_conversation_id&&<>
          <ActionButton permission="edit" type="button" disabled={busy} aria-expanded={revisingSummary}
            onClick={()=>setRevisingSummary(value=>!value)}>{revisingSummary?'Close summary editor':'Revise excerpts'}</ActionButton>
          {revisingSummary&&<SummaryRevision key={selected.id+':'+selected.version} workspaceId={workspaceId}
            conversationId={selected.source_conversation_id} revision={selected} onSaved={row=>summarySaved(row,summaryTicket)}/>}
        </>:<>
        <ActionForm permission="edit" onSubmit={event=>{event.preventDefault();void revise();}}>
          <label>Correct memory<textarea dir="auto" required maxLength={2000} value={revisionText} disabled={attemptedRevision} onChange={event=>setRevisionText(event.target.value)}/></label>
          <label>Expires (optional)<input type="datetime-local" value={revisionExpiry} disabled={attemptedRevision} onChange={event=>setRevisionExpiry(event.target.value)}/></label>
          <p>A correction creates a new self-reported revision and supersedes the current one.</p>
          <ActionButton permission="edit" type="submit" disabled={busy}>{attemptedRevision?'Retry same correction':'Save correction'}</ActionButton>
        </ActionForm>
        {attemptedRevision&&!busy&&<button type="button" onClick={()=>{revisionKey.current=crypto.randomUUID();setAttemptedRevision(false);setError('');}}>Start a new correction request</button>}
        </>}
        </>}
        <ActionButton permission="edit" type="button" disabled={busy||revisingSummary}
          onClick={()=>confirmation.current?.showModal()}>Forget and delete revisions</ActionButton>
        <dialog ref={confirmation} className="memory-forget" aria-labelledby="forget-title" aria-describedby="forget-effect"
          onCancel={event=>{if(busy)event.preventDefault();}}>
          <h3 id="forget-title">Forget this {memoryKind(selected.kind).toLowerCase()}?</h3>
          <p id="forget-effect">Permanently delete all stored revisions through v{selected.current_revision} of this {selected.visibility==='private'
            ?'private memory in this workspace.':'shared memory for everyone in this workspace.'} The original conversation, if any, stays intact.</p>
          <button type="button" disabled={busy} onClick={()=>confirmation.current?.close()}>Keep memory</button>
          <button type="button" disabled={busy} onClick={()=>void forget()}>{busy?'Deleting…':'Delete all revisions'}</button>
        </dialog>
      </>}
    </div>}</div>
  </section>;
}
