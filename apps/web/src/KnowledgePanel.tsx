import {lazy,Suspense,useEffect, useRef, useState} from 'react';
import {ActionButton, ActionForm, useAccess} from './Access';
import {api, ApiError, type KnowledgeImportJob, type KnowledgeSource} from './api';
import './KnowledgePanel.css';
import {knowledgeSourcePath, workspacePath} from './routes';
import MemoryPanel from './MemoryPanel';
import KnowledgeImprovements from './KnowledgeImprovements';
import {managedArtifactMedia} from './managedArtifactMedia';
import {readContextVersion} from './pendingReads';

const SafeMarkdown=lazy(()=>import('./ui/SafeMarkdown'));

type Props = {workspaceId: string; sourceId?: string; revision?: number; navigate: (path: string) => void};

export default function KnowledgePanel({workspaceId, sourceId, revision, navigate}: Props) {
  const [view,setView]=useState<'sources'|'memory'>('sources');
  return <div><nav aria-label="Knowledge sections" className="knowledge-sections">
    <button type="button" aria-pressed={view==='sources'||!!sourceId} onClick={()=>setView('sources')}>Sources</button>
    <button type="button" aria-pressed={view==='memory'&&!sourceId} onClick={()=>{
      if (sourceId) navigate(workspacePath(workspaceId,'knowledge'));
      setView('memory');
    }}>Memory</button>
  </nav>{view==='sources'||sourceId?<KnowledgeSources key={workspaceId} workspaceId={workspaceId} sourceId={sourceId} revision={revision} navigate={navigate}/>:<MemoryPanel key={workspaceId} workspaceId={workspaceId}/>}</div>;
}

function importError(code: string | null) {
  switch (code) {
    case 'IMPORT_PARSE_FAILED': return 'The file could not be converted to searchable text.';
    case 'IMPORT_SOURCE_UNAVAILABLE': return 'The uploaded file is unavailable.';
    case 'IMPORT_ACCESS_CHANGED': return 'Workspace access changed before the file could be imported.';
    case 'IMPORT_SOURCE_CONFLICT': return 'This upload conflicts with an existing source.';
    case 'IMPORT_INTERRUPTED': return 'Processing stopped before the source was saved.';
    default: return 'The import failed.';
  }
}

function KnowledgeSources({workspaceId, sourceId, revision, navigate}: Props) {
  const access=useAccess();
  const [items,setItems]=useState<KnowledgeSource[]>([]);
  const [cursor,setCursor]=useState<string|null>(null);
  const [selected,setSelected]=useState<KnowledgeSource|null>(null);
  const [editorMode,setEditorMode]=useState<'none'|'create'|'import'|'replace'>('none');
  const [replacement,setReplacement]=useState<{id:string;title:string;version:number;visibility:'private'|'workspace';format:'text'|'markdown'}|null>(null);
  const [title,setTitle]=useState('');
  const [content,setContent]=useState('');
  const [draft,setDraft]=useState<{id:string; revision:number; text:string}|null>(null);
  const sourceDraft = selected && draft?.id === selected.id ? draft : null;
  const revisionText = sourceDraft && sourceDraft.revision === selected?.content_revision ? sourceDraft.text : selected?.content ?? '';
  const [format,setFormat]=useState<'text'|'markdown'>('text');
  const [visibility,setVisibility]=useState<'private'|'workspace'>('private');
  const [uploadFile,setUploadFile]=useState<File|null>(null);
  const [uploadVisibility,setUploadVisibility]=useState<'private'|'workspace'>('private');
  const [confirmUploadShare,setConfirmUploadShare]=useState(false);
  const uploadKey=useRef(crypto.randomUUID());
  const importKey=useRef(crypto.randomUUID());
  const [importsOpen,setImportsOpen]=useState(false);
  const [importJobs,setImportJobs]=useState<KnowledgeImportJob[]>([]);
  const [importErrorText,setImportErrorText]=useState('');
  const [importLoading,setImportLoading]=useState(false);
  const [cancelingImport,setCancelingImport]=useState<string|null>(null);
  const importTicket=useRef(0);
  const importMutationTicket=useRef(0);
  const completedImports=useRef(new Set<string>());
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [listError,setListError]=useState('');
  const [sourceError,setSourceError]=useState('');
  const [sourceLoading,setSourceLoading]=useState(false);
  const detailScope=useRef('');
  const [accessRevision,setAccessRevision]=useState(0);
  const [sourceNotice,setSourceNotice]=useState('');
  const [query,setQuery]=useState('');
  const [hits,setHits]=useState<Awaited<ReturnType<typeof api.searchKnowledge>>['items'] | null>(null);
  const [searching,setSearching]=useState(false);
  const [searchError,setSearchError]=useState('');
  const [preview,setPreview]=useState<Awaited<ReturnType<typeof api.previewReferences>>|null>(null);
  const previewTicket=useRef(0);
  const searchTicket=useRef(0);
  const createKey=useRef(crypto.randomUUID());
  const reviseKey=useRef(crypto.randomUUID());
  const listTicket=useRef(0);
  const detailTicket=useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const searchField = useRef<HTMLInputElement>(null);
  const origin = useRef<HTMLButtonElement | null>(null);
  const [conflict, setConflict] = useState(false);

  function clearResults() {
    searchTicket.current++; previewTicket.current++;
    setSearching(false); setHits(null); setPreview(null);
  }
  function forgetPrivateData() {
    clearResults(); clearSource();
    listTicket.current++; importTicket.current++;
    setItems([]); setCursor(null); setLoading(false);
    setImportJobs([]); setImportLoading(false);
    resetImportDraft(); setEditorMode('none');
    setListError('Refresh to check which sources are still available.');
  }
  useEffect(() => {
    if (!selected && (sourceId || !origin.current)) return;
    // The workspace heading also focuses on route changes. Restore after it.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => {
      const node = selected ? heading.current : origin.current?.isConnected ? origin.current : searchField.current;
      node?.focus({preventScroll:true});
      node?.scrollIntoView({block:'center'});
      if (!selected) origin.current = null;
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [selected, sourceId]);

  function resetImportDraft() {
    setReplacement(null);setUploadFile(null);setUploadVisibility('private');setConfirmUploadShare(false);
    uploadKey.current=crypto.randomUUID();importKey.current=crypto.randomUUID();
  }
  function clearSource(keepDraft=false) {
    detailTicket.current++;detailScope.current='';
    if (!keepDraft) setDraft(null);
    setSelected(null);setSourceNotice('');setSourceLoading(false);setSourceError('');
  }

  async function load(after?:string) {
    const ticket=++listTicket.current;
    setLoading(true);
    try {
      const page=await api.knowledgeSources(workspaceId,after);
      if(ticket!==listTicket.current)return;
      const readable = page.items.filter(item => item.workspace_id === workspaceId && item.status !== 'revoked');
      setItems(rows=>after?[...rows,...readable.filter(item=>!rows.some(row=>row.id===item.id))]:readable);
      setCursor(page.next_cursor);setListError('');
    } catch(cause) {
      if(ticket===listTicket.current) {
        setItems([]);setCursor(null);setHits(null);setPreview(null);
        if(cause instanceof ApiError && [401,403].includes(cause.status)) forgetPrivateData();
        setListError(cause instanceof ApiError && [401,403].includes(cause.status)
          ? 'Your current access does not allow reading sources.' : 'Sources could not be loaded.');
      }
    } finally {if(ticket===listTicket.current)setLoading(false);}
  }
  async function open(id:string, selectedRevision?:number, updateLink=true) {
    const ticket=++detailTicket.current;
    setSourceNotice('');setSourceError('');setSourceLoading(true);
    setSelected(null);
    setDraft(previous => previous?.id === id ? previous : null);
    try {
      const result=await api.knowledgeSource(workspaceId,id,selectedRevision);
      if(ticket!==detailTicket.current)return false;
      const revisionKey = selectedRevision ?? result.current_revision;
      if (result.workspace_id !== workspaceId || result.id !== id || result.status === 'revoked' ||
          result.content_revision !== revisionKey || !Number.isSafeInteger(revisionKey) || revisionKey < 1 ||
          revisionKey > result.current_revision || typeof result.content !== 'string') {
        forgetPrivateData();
        setSourceError('The response did not match the requested source and revision. Refresh before continuing.');
        return false;
      }
      setConflict(false);
      detailScope.current=id + ':' + (updateLink ? revisionKey : selectedRevision ?? '');
      setSelected(result);setError('');
      if(updateLink) navigate(knowledgeSourcePath(workspaceId, id, revisionKey));
      return true;
    } catch(cause) {
      if(ticket===detailTicket.current){
        const unavailable = cause instanceof ApiError && [401,403,404,410].includes(cause.status);
        if (unavailable) forgetPrivateData(); else clearSource(true);
        setSourceError(unavailable
          ? 'This source or revision is unavailable with your current access.' : 'The source could not be opened.');
      }
    } finally {if(ticket===detailTicket.current)setSourceLoading(false);}
    return false;
  }
  useEffect(()=>{
    resetImportDraft();setEditorMode('none');setHits(null);setPreview(null);setQuery('');void load();
    const reset=()=>{origin.current=null;setQuery('');setSearchError('');setSearching(false);setImportErrorText('');setImportLoading(false);setError('');setItems([]);setCursor(null);importMutationTicket.current++;setBusy(false);clearSource();resetImportDraft();setEditorMode('none');setTitle('');setContent('');setVisibility('private');searchTicket.current++;previewTicket.current++;importTicket.current++;setHits(null);setPreview(null);setImportJobs([]);
      setAccessRevision(value=>value+1);void load();};
    window.addEventListener('agentic_company:permissions-refresh',reset);
    window.addEventListener('agentic_company:session-expired',reset);
    return()=>{
      listTicket.current++;detailTicket.current++;searchTicket.current++;previewTicket.current++;importTicket.current++;importMutationTicket.current++;
      window.removeEventListener('agentic_company:permissions-refresh',reset);
      window.removeEventListener('agentic_company:session-expired',reset);
    };
  },[workspaceId]);
  useEffect(()=>{
    if (!sourceId) {clearSource();return;}
    if (detailScope.current !== sourceId + ':' + (revision ?? '')) void open(sourceId,revision,false);
  },[sourceId,revision,accessRevision]);
  async function loadImports() {
    const ticket=++importTicket.current;
    setImportLoading(true);
    try {
      const response=await api.knowledgeImportJobs(workspaceId);
      if(ticket!==importTicket.current)return;
      setImportJobs(response.items);
      setImportErrorText('');
      const completed=response.items.filter(job=>job.state==='completed'&&!completedImports.current.has(job.id));
      for(const job of completed)completedImports.current.add(job.id);
      if(completed.length)void load();
    } catch(cause) {
      if(ticket===importTicket.current) {
        setImportJobs([]);
        if(cause instanceof ApiError && [401,403,404,410].includes(cause.status)) forgetPrivateData();
        setImportErrorText(cause instanceof Error?cause.message:'Could not load imports');
      }
    } finally {
      if(ticket===importTicket.current)setImportLoading(false);
    }
  }
  const activeImports=importJobs.some(job=>job.state==='queued'||job.state==='processing');
  useEffect(()=>{
    if(!importsOpen||!activeImports||cancelingImport)return;
    const timer=window.setInterval(()=>{if(!document.hidden&&!importLoading)void loadImports();},3000);
    return()=>window.clearInterval(timer);
  },[importsOpen,activeImports,importLoading,cancelingImport,workspaceId]);

  async function search() {
    const ticket=++searchTicket.current;
    previewTicket.current++;setSearching(true);setSearchError('');setHits(null);setPreview(null);
    try {const result=await api.searchKnowledge(workspaceId,query.trim());if(ticket===searchTicket.current)setHits(result.items);}
    catch {if(ticket===searchTicket.current){clearSource();setSearchError('Search failed. Try again.');}}
    finally {if(ticket===searchTicket.current)setSearching(false);}
  }
  async function openHit(hit:Awaited<ReturnType<typeof api.searchKnowledge>>['items'][number]) {
    const ticket=++detailTicket.current, search=searchTicket.current;
    previewTicket.current++; setPreview(null); setSearchError('');
    try {
      const verified=await api.verifyKnowledgeCitation(workspaceId,hit);
      if(ticket!==detailTicket.current || search!==searchTicket.current)return;
      if(!verified.verified || verified.source_id!==hit.source_id || verified.revision!==hit.revision ||
         verified.quote!==hit.quote) throw new Error('Unmatched citation');
      await open(hit.source_id,hit.revision);
    } catch {
      if(ticket===detailTicket.current && search===searchTicket.current) {
        forgetPrivateData(); setSearchError('This source or quote changed. Search again for a current citation.');
      }
    }
  }
  async function previewHit(hit:Awaited<ReturnType<typeof api.searchKnowledge>>['items'][number]) {
    const ticket=++previewTicket.current;
    setPreview(null);setSearchError('');
    try {
      const result=await api.previewReferences(workspaceId,[hit],[]);
      if(ticket!==previewTicket.current)return;
      const item=result.items[0];
      if(result.items.length!==1 || item.kind!=='knowledge_quote' || item.source_id!==hit.source_id ||
         item.revision!==hit.revision || item.content_sha256!==hit.content_sha256 || item.text!==hit.quote)
        throw new Error('Unmatched reference');
      setPreview(result);
    } catch {
      if(ticket===previewTicket.current) {
        forgetPrivateData(); setSearchError('This reference changed or is no longer readable. Search again.');
      }
    }
  }
  async function create() {
    if(busy)return;
    setBusy(true);setError('');
    try {
      const result=await api.createKnowledgeSource(workspaceId,{request_id:createKey.current,title:title.trim(),content,format,visibility});
      createKey.current=crypto.randomUUID();setTitle('');setContent('');
      setEditorMode('none');await load();await open(result.id);
    } catch(cause) {setError(cause instanceof Error?cause.message:'Could not save source');}
    finally {setBusy(false);}
  }
  async function exportSource() {
    if(!selected||busy||selected.content_revision!==selected.current_revision)return;
    const source=selected,ticket=detailTicket.current;
    setBusy(true);setError('');setSourceNotice('');
    try {
      const result=await api.exportKnowledgeSource(workspaceId,source.id,source.version,source.current_revision);
      if(ticket!==detailTicket.current)return;
      if(result.source.id!==source.id||result.source.workspace_id!==workspaceId||
          result.source.version!==source.version||result.revision.number!==source.current_revision)
        throw new Error('The export does not match the open revision. Refresh the source.');
      const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)+'\n'],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download=`knowledge-${source.id}-r${source.current_revision}.json`;
      link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
      setSourceNotice(`Revision ${source.current_revision} exported.`);
    } catch(cause) {if(ticket===detailTicket.current)setError(cause instanceof Error?cause.message:'Could not export source');}
    finally {setBusy(false);}
  }
  async function reindex() {
    if(!selected||busy||selected.content_revision!==selected.current_revision)return;
    const source=selected,ticket=detailTicket.current;
    setBusy(true);setError('');setSourceNotice('');
    try {
      const result=await api.reindexKnowledgeSource(workspaceId,source.id,source.version,source.current_revision);
      if(ticket!==detailTicket.current)return;
      if(result.source_id!==source.id||result.source_version!==source.version||result.indexed_revision!==source.current_revision)
        throw new Error('The rebuilt index does not match the open revision. Refresh the source.');
      searchTicket.current++;previewTicket.current++;setSearching(false);setHits(null);setPreview(null);
      setSourceNotice(`Search index rebuilt for revision ${result.indexed_revision}. Your draft was kept.`);
    } catch(cause) {if(ticket===detailTicket.current)setError(cause instanceof Error?cause.message:'Could not rebuild search');}
    finally {setBusy(false);}
  }
  async function importFile() {
    if(!uploadFile||busy||(uploadVisibility==='workspace'&&!confirmUploadShare))return;
    if(editorMode==='replace'&&(!replacement||selected?.id!==replacement.id||selected.version!==replacement.version)){
      setError('Source selection or version changed. Open the current source and prepare a new replacement.');return;
    }
    const mediaType=managedArtifactMedia(uploadFile.name);
    if(!mediaType)return;
    const ticket=++importMutationTicket.current;
    const context=readContextVersion();
    const uploadId=uploadKey.current, importId=importKey.current;
    const target=editorMode==='replace'?replacement:null;
    const current=()=>ticket===importMutationTicket.current&&context===readContextVersion();
    setBusy(true);setError('');
    try {
      const artifact=await api.uploadArtifact(workspaceId,uploadFile,mediaType,uploadId,uploadVisibility);
      if(!current())return;
      const job=await api.queueKnowledgeImport(workspaceId,artifact.id,importId,target?.title??uploadFile.name,
        target?{target_source_id:target.id,expected_source_version:target.version}:undefined);
      if(!current())return;
      resetImportDraft();
      setEditorMode('none');
      setImportJobs(items=>[job,...items.filter(item=>item.id!==job.id)]);
      setImportsOpen(true);
      await loadImports();
    } catch(cause) {if(current())setError(cause instanceof Error?cause.message:'Could not import file');}
    finally {if(ticket===importMutationTicket.current)setBusy(false);}
  }
  async function cancelImport(id:string) {
    if(cancelingImport)return;
    setCancelingImport(id);
    try {
      await api.cancelKnowledgeImport(workspaceId,id);
      await loadImports();
    } catch(cause) {
      await loadImports();
      setImportErrorText(cause instanceof Error?cause.message:'Could not cancel the import');
    } finally {
      setCancelingImport(null);
    }
  }
  async function revise() {
    if(!selected||busy||conflict||selected.current_revision!==sourceDraft?.revision||selected.content_revision!==sourceDraft.revision)return;
    const ticket=detailTicket.current;
    setBusy(true);setError('');
    try {
      const result=await api.reviseKnowledgeSource(workspaceId,selected.id,{request_id:reviseKey.current,expected_version:selected.version,content:revisionText});
      if(ticket!==detailTicket.current) {void load();return;}
      reviseKey.current=crypto.randomUUID();setDraft(null);searchTicket.current++;previewTicket.current++;setSearching(false);setHits(null);setPreview(null);
      void load();await open(result.id);
    } catch(cause) {
      if(ticket!==detailTicket.current)return;
      if(cause instanceof ApiError && cause.status===409) {
        setConflict(true); clearResults();
      } else {
        if(cause instanceof ApiError && [401,403,404,410].includes(cause.status)) forgetPrivateData();
        setError(cause instanceof Error?cause.message:'Could not save revision');
      }
    }
    finally {setBusy(false);}
  }
  async function revoke() {
    if(!selected||busy||!window.confirm('Revoke this source for all readers? Previous revisions will no longer be visible.'))return;
    setBusy(true);setError('');
    try {await api.revokeKnowledgeSource(workspaceId,selected.id,selected.version);
      searchTicket.current++;previewTicket.current++;setSearching(false);setHits(null);setPreview(null);clearSource();navigate(workspacePath(workspaceId,'knowledge'));await load();
    } catch(cause) {setError(cause instanceof Error?cause.message:'Could not revoke source');}
    finally {setBusy(false);}
  }
  async function revokeFile() {
    if(!selected?.artifact_id||busy||!window.confirm('Revoke this uploaded file and every source imported from it? Those sources will disappear from search and revision views.'))return;
    setBusy(true);setError('');
    try {await api.revokeTextArtifact(workspaceId,selected.artifact_id);
      searchTicket.current++;previewTicket.current++;setSearching(false);setHits(null);setPreview(null);clearSource();navigate(workspacePath(workspaceId,'knowledge'));await load();
    } catch(cause) {setError(cause instanceof Error?cause.message:'Could not revoke uploaded file');}
    finally {setBusy(false);}
  }
  const visibleSourceTicket = detailTicket.current;
  return <section className="knowledge-panel" aria-label="Workspace knowledge">
    <p className="knowledge-intro">Search saved sources in this workspace. Open a result to inspect the exact revision behind the quote.</p>
    <form role="search" aria-label="Workspace knowledge" className="knowledge-search" onSubmit={event=>{event.preventDefault();void search();}}>
      <label>Search knowledge<input dir="auto" ref={searchField} required maxLength={120} value={query} onChange={event=>{clearResults();setSearchError('');setQuery(event.target.value);}} placeholder="Find a phrase in your sources" dir="auto"/></label>
      <button type="submit" disabled={searching||!query.trim()}>Search</button>
    </form>
    {searching&&<p role="status">Searching…</p>}{searchError&&<p role="alert">{searchError}</p>}
    {hits && <div className="knowledge-hit-summary">
      <span role="status">{hits.length} {hits.length===1?'match':'matches'} shown</span>
      <button type="button" className="text-button" onClick={()=>{
        clearResults();setSearchError('');setQuery('');searchField.current?.focus();
      }}>Clear knowledge search</button>
    </div>}
    {hits&&(hits.length===0?<p>No matching sources found.</p>:<ul className="knowledge-search-results">{hits.map(hit=><li key={hit.source_id}><button type="button" onClick={event=>{origin.current=event.currentTarget;void openHit(hit);}} dir="auto">{hit.source_title} · revision {hit.revision}</button><button type="button" onClick={()=>void previewHit(hit)}>Preview reference</button><p>{hit.snippet}</p><p>Quote: {hit.quote}</p></li>)}</ul>)}
    {preview&&<div role="status" className="knowledge-preview"><p>Reference preview only. This text was not sent to a model.</p><pre dir="auto" className="knowledge-source-text">{preview.items[0].text}</pre></div>}
    {error && <p role="alert" className="knowledge-error">{error} Refresh the list before repeating an uncertain request.</p>}
    <div className="knowledge-toolbar"><div><h2>Sources</h2><p>Saved documents and their revision history.</p></div><div className="knowledge-toolbar-actions">
      <ActionButton permission="edit" type="button" disabled={busy} onClick={()=>{resetImportDraft();setEditorMode(editorMode==='create'?'none':'create');}}>＋ New source</ActionButton>
      <ActionButton permission="edit" type="button" disabled={busy} onClick={()=>{resetImportDraft();setEditorMode(editorMode==='import'?'none':'import');}}>Import file</ActionButton>
      <button type="button" onClick={()=>{
        clearResults();void load();
        if(sourceId) void open(sourceId,revision,false);
      }} disabled={loading || busy}>Refresh</button>
    </div></div>
    {editorMode!=='none'&&<div className="knowledge-editor"><div className="knowledge-editor-heading"><h4>{editorMode==='create'?'New source':editorMode==='replace'?'Replace source from file':'Import a file'}</h4><button type="button" onClick={()=>{resetImportDraft();setEditorMode('none');}} disabled={busy}>Cancel</button></div>
      {editorMode==='create'?<ActionForm permission="edit" onSubmit={event=>{event.preventDefault();void create();}}>
        <label>Title<input required maxLength={120} value={title} onChange={event=>setTitle(event.target.value)}/></label>
        <label>Format<select value={format} onChange={event=>setFormat(event.target.value as 'text'|'markdown')}><option value="text">Text</option><option value="markdown">Markdown</option></select></label>
        <label>Access<select value={visibility} onChange={event=>setVisibility(event.target.value as 'private'|'workspace')}><option value="private">Only me</option><option value="workspace">Workspace members</option></select></label>
        <label className="knowledge-editor-text">Source text<textarea dir="auto" required maxLength={60000} value={content} onChange={event=>setContent(event.target.value)}/></label>
        <ActionButton permission="edit" type="submit" disabled={busy}>{busy?'Saving…':'Save source'}</ActionButton>
      </ActionForm>:<ActionForm permission="edit" onSubmit={event=>{event.preventDefault();void importFile();}}>
        <label className="knowledge-editor-file">File<input type="file" key={editorMode+':'+(replacement?.id??'new')} disabled={busy} accept=".txt,.md,.csv,.html,.htm,.pdf,text/plain,text/markdown,text/csv,text/html,application/pdf" onChange={event=>{
          const file=event.target.files?.[0]??null;
          setUploadFile(file&&/\.(txt|md|csv|html|htm|pdf)$/i.test(file.name)?file:null);
          setError(file&&!/\.(txt|md|csv|html|htm|pdf)$/i.test(file.name)?'Choose a supported text or PDF file.':'');
          uploadKey.current=crypto.randomUUID();importKey.current=crypto.randomUUID();
        }}/><small>TXT/Markdown up to 60 KB; CSV/HTML/text PDF up to 256 KB. Scanned PDFs need OCR.</small></label>
        {editorMode==='replace'&&replacement&&<p>Replace <strong dir="auto">{replacement.title}</strong> at source version {replacement.version}. The existing revision stays active until the new file is successfully parsed and committed.</p>}
        <label>Access<select value={uploadVisibility} disabled={busy||editorMode==='replace'} onChange={event=>{setUploadVisibility(event.target.value as 'private'|'workspace');setConfirmUploadShare(false);uploadKey.current=crypto.randomUUID();importKey.current=crypto.randomUUID();}}><option value="private">Only me</option><option value="workspace">Workspace members</option></select></label>
        {uploadVisibility==='workspace'&&<label className="knowledge-editor-confirm"><input type="checkbox" disabled={busy} checked={confirmUploadShare} onChange={event=>setConfirmUploadShare(event.target.checked)}/>I confirm the file and imported source will be visible to Workspace members.</label>}
        <ActionButton permission="edit" type="submit" disabled={busy||!uploadFile||uploadFile.size>(/\.(pdf|csv|html|htm)$/i.test(uploadFile.name)?256*1024:60000)||(uploadVisibility==='workspace'&&!confirmUploadShare)}>{busy?'Uploading…':'Upload and queue import'}</ActionButton>
      </ActionForm>}
    </div>}
    <details open={importsOpen} onToggle={event=>{
      if(event.currentTarget.open===importsOpen)return;
      setImportsOpen(event.currentTarget.open);
      if(event.currentTarget.open)void loadImports();
    }}>
      <summary>Import activity{activeImports?' · Processing':''}</summary>
      {importsOpen&&<>
        {importErrorText&&<p role="alert">{importErrorText}</p>}
        {importLoading&&!importJobs.length&&<p role="status">Loading imports…</p>}
        {!importLoading&&!importJobs.length&&!importErrorText&&<p>No recent imports.</p>}
        <button type="button" disabled={importLoading||!!cancelingImport} onClick={()=>void loadImports()}>Refresh imports</button>
        <ul>{importJobs.map(job=><li key={job.id}>
          <strong dir="auto">{job.title}</strong> · {job.state==='processing'?'Running':job.state==='completed'?'Ready':job.state}
          {job.target_source_id&&<span> · Replacement of source version {job.expected_source_version}</span>}
          {job.result_revision&&<span> · Saved revision {job.result_revision}</span>}
          {job.state==='failed'&&<span> · {importError(job.error_code)}</span>}
          {job.state==='completed'&&job.source_id&&<button type="button" onClick={()=>void open(job.source_id!,job.result_revision??undefined)}>Open source</button>}
          {(job.state==='queued'||job.state==='processing')&&<ActionButton type="button" permission="edit"
            disabled={!!cancelingImport} onClick={()=>void cancelImport(job.id)}>Cancel import</ActionButton>}
        </li>)}</ul>
      </>}
    </details>
    <div className={`knowledge-layout ${!selected&&!items.length?'knowledge-layout-empty':''}`}><aside><h3>Saved sources</h3>
      {loading?<p role="status">Loading sources…</p>:listError?<p role="alert">{listError}</p>:items.length===0?<p>No sources yet.{access?.edit?' Add text or import a file to get started.':''}</p>:<ul>{items.map(item=><li key={item.id}><button type="button" aria-pressed={selected?.id===item.id} onClick={event=>{origin.current=event.currentTarget;void open(item.id);}} dir="auto">{item.title} · v{item.current_revision} · {item.visibility}</button></li>)}</ul>}
      {cursor&&<button type="button" onClick={()=>void load(cursor)}>Load more</button>}
    </aside>{(selected||items.length>0||sourceLoading||sourceError)&&<div>{selected?<>
      <button type="button" className="knowledge-return" onClick={()=>{
        origin.current ??= document.querySelector<HTMLButtonElement>('.knowledge-layout aside button[aria-pressed=true]');
        navigate(workspacePath(workspaceId,'knowledge'));
      }}>Back to sources</button>
      <h3 ref={heading} tabIndex={-1} dir="auto">{selected.title}</h3><p>{selected.visibility==='private'?'Only you':'Workspace members'} · Revision {selected.content_revision} of {selected.current_revision}</p>
      {sourceDraft && sourceDraft.revision !== selected.current_revision && <details><summary>Unsaved draft from revision {sourceDraft.revision}</summary>
        <p>Compare this draft with the current revision before saving a new revision.</p><pre dir="auto">{sourceDraft.text}</pre>
      </details>}
      {selected.content_revision!==selected.current_revision && <p role="status">Historical revision. You are reading the saved text for this version.</p>}
      <details className="knowledge-origin"><summary>Source identity and origin</summary>
        <p>Source <code dir="ltr">{selected.id}</code></p>
        <p>{selected.artifact_id?'Managed file':'Saved text'} · {selected.format}</p>
        {selected.content_sha256&&<p>Content SHA-256 <code dir="ltr">{selected.content_sha256}</code></p>}
      </details>
      {selected.parser_version&&<p>Imported with {selected.parser_version}</p>}
      <div className="knowledge-revisions"><label>View revision<select value={selected.content_revision} onChange={event=>void open(selected.id,Number(event.target.value))}>
        {Array.from({length:selected.current_revision},(_,i)=>i+1).map(value=><option key={value} value={value}>{value}</option>)}
      </select></label></div>
      <div className="knowledge-source-actions"><button type="button" disabled={busy||selected.content_revision!==selected.current_revision} onClick={()=>void exportSource()}>Export JSON</button>
        {selected.owner_is_current_user&&access?.edit&&<details><summary>Source maintenance</summary><p>Rebuild search from the current saved text. Your document and unsaved draft stay intact.</p>
          <ActionButton permission="edit" type="button" disabled={busy||selected.content_revision!==selected.current_revision} onClick={()=>void reindex()}>Rebuild search index</ActionButton>
          <ActionButton permission="edit" type="button" disabled={busy||selected.content_revision!==selected.current_revision} onClick={()=>{
            setReplacement({id:selected.id,title:selected.title,version:selected.version,visibility:selected.visibility,format:selected.format});
            setUploadVisibility(selected.visibility);setUploadFile(null);setConfirmUploadShare(false);
            uploadKey.current=crypto.randomUUID();importKey.current=crypto.randomUUID();setEditorMode('replace');
          }}>Replace from file</ActionButton></details>}
      </div>
      {selected.content_revision!==selected.current_revision&&<p>Open the current revision to export or rebuild search.</p>}
      {sourceNotice&&<p role="status">{sourceNotice}</p>}
      {selected.format==='markdown'?<div className="knowledge-source-text safe-markdown" dir="auto"><Suspense fallback={<pre>{selected.content}</pre>}><SafeMarkdown text={selected.content??''}/></Suspense></div>:<pre className="knowledge-source-text" dir="auto">{selected.content}</pre>}
      {selected.artifact_id&&<><p>Imported from managed artifact {selected.artifact_id}.</p>
        {selected.visibility==='workspace'&&selected.content_revision===selected.current_revision&&
          <p>Agent read source ID <code>{selected.id}</code></p>}
        {selected.owner_is_current_user&&selected.content_revision===selected.current_revision&&<ActionButton permission="edit" type="button" disabled={busy} onClick={()=>void revokeFile()}>Revoke uploaded file and its imports</ActionButton>}</>}
      {selected.owner_is_current_user&&access?.edit&&selected.content_revision===selected.current_revision&&
        <KnowledgeImprovements key={`${workspaceId}-${selected.id}-${selected.version}`} workspaceId={workspaceId} source={selected}
          onPublished={async revision=>{
            if(visibleSourceTicket===detailTicket.current){
              searchTicket.current++;previewTicket.current++;setSearching(false);setHits(null);setPreview(null);
              if(await open(selected.id))setSourceNotice(`Revision ${revision} saved.`);
            }
            await load();
          }}/>}
      {conflict && <div role="alert">This source changed. Your draft is still here.
        <button type="button" disabled={busy} onClick={()=>void open(selected.id)}>Compare with current revision</button>
      </div>}
      {selected.owner_is_current_user&&access?.edit&&selected.content_revision===selected.current_revision&&<><ActionForm permission="edit" onSubmit={event=>{event.preventDefault();void revise();}}><label>New revision<textarea dir="auto" required maxLength={60000} value={revisionText} onChange={event=>{reviseKey.current=crypto.randomUUID();setDraft({id:selected.id, revision:selected.current_revision, text:event.target.value});}}/></label>
        <ActionButton permission="edit" type="submit" disabled={busy || conflict || !sourceDraft || sourceDraft.revision !== selected.current_revision || revisionText === selected.content}>Save new revision</ActionButton>
      </ActionForm>
      <ActionButton permission="edit" type="button" disabled={busy} onClick={()=>void revoke()}>Revoke source</ActionButton></>}
    </>:sourceLoading?<p role="status">Loading source…</p>:sourceError?<p role="alert">{sourceError}</p>:<p>Choose a source to inspect its original text and revisions.</p>}</div>}</div>
  </section>;
}
