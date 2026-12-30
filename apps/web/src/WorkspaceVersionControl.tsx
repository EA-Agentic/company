import { GuidedTextarea } from './ui/GuidedTextarea';
import { useEffect, useRef, useState } from 'react';
import { api, ApiError, type ConfigBranch, type PublishedContract, type ContractCandidate, type ContractKind, type ConfigChange, type ConfigChangeDetail, type ConfigCommit, type ConfigDelta, type ConfigEvent, type ConfigPreview, type ResourceRevisionRef, type ConfigPortableManifest, type ConfigGitPreview, type ConfigImportPreview, type ConfigReleaseSummary, type ConfigRelease, type ConfigReleaseArtifactRef, type ConfigChannel, type RuntimeActivationPreview } from './api';
import { useAccess } from './Access';
import { readContextVersion } from './pendingReads';
import { UiButton, UiPanel } from './ui/Primitives';
import './ResourceHistory.css';
import ConfigurationDiscussion from './ConfigurationDiscussion';
import NativeEvaluationPanel from './NativeEvaluationPanel';
import { activationSummary, matchesActivation, matchesRelease, adoptTargetRevision, changedConfigurationCount, exactConfigurationReference as exactRef, previewMatchesBranch } from './configurationDraft';

function requestId() {
  const b=crypto.getRandomValues(new Uint8Array(16)); b[6]=(b[6]&15)|64; b[8]=(b[8]&63)|128;
  const s=Array.from(b,n=>n.toString(16).padStart(2,'0')).join('');
  return [s.slice(0,8),s.slice(8,12),s.slice(12,16),s.slice(16,20),s.slice(20)].join('-');
}
function resourceName(kind: ResourceRevisionRef['resource_kind']) {
  return ({agent:'Agent', skill:'Skill', routine:'Routine', blueprint:'Blueprint',
    evaluation_suite:'Evaluation suite', knowledge_source:'Knowledge source', memory_note:'Memory note', tool_contract:'Tool contract',model_contract:'Model contract',mcp_catalog:'MCP catalog'})[kind] ?? kind;
}
function label(r:ResourceRevisionRef|null) { return r ? resourceName(r.resource_kind)+' '+r.resource_id+' v'+r.revision_number+' · '+r.content_sha256.slice(0,12) : 'Absent'; }
function RevisionIdentity({refValue}:{refValue:ResourceRevisionRef|null}) {
  return refValue ? <><span>{resourceName(refValue.resource_kind)} v{refValue.revision_number}</span><code>{refValue.content_sha256}</code></> : <span>Absent</span>;
}
function validateSources(page:Awaited<ReturnType<typeof api.contractCandidates>>, workspaceId:string,
                         previous:ContractCandidate[], requested?:ContractKind){
  const kinds:ContractKind[]=requested?[requested]:['model_contract','mcp_catalog'];
  const cursors=Object.keys(page.continuations??{});
  if(page.truncated!==(cursors.length>0)||cursors.some(key=>!kinds.includes(key as ContractKind))||
     page.items.some(item=>!kinds.includes(item.review.revision.resource_kind as ContractKind)))
    throw Error('Source scope changed. Reload private sources.');
  for(const kind of kinds){
    const rows=page.items.filter(item=>item.review.revision.resource_kind===kind);
    const seen=new Set(previous.filter(item=>item.review.revision.resource_kind===kind).map(item=>item.source_id));
    for(const item of rows){
      if(!item.source_id||seen.has(item.source_id)||item.review.execution_authority!==false||
         item.review.revision.workspace_id!==workspaceId)
        throw Error('Source scope changed. Reload private sources.');
      seen.add(item.source_id);
    }
    const next=page.continuations?.[kind];
    if(rows.length>32||(cursors.includes(kind)&&(!next||next!==rows[rows.length-1]?.source_id)))
      throw Error('Source continuation changed. Reload private sources.');
  }
}

function Delta({items}:{items:ConfigDelta[]}) { if (!items.length) return <p>No changes in this candidate.</p>; return <ul className="resource-history-list">{items.map(x=><li key={x.path}><strong>{x.path}</strong><span>{x.unavailable?'Previously referenced content is unavailable; metadata withheld.':<>{label(x.before)} → {label(x.after)}</>}</span></li>)}</ul>; }
function ReleaseContents({release}: {release: ConfigRelease}) {
  const tree = release.manifest.tree;
  const dependencies = [
    ...tree.dependency_lock.map(edge => ({
      path: `agents/${edge.agent_id}.json`,
      revision: edge.skill_revision,
    })),
    ...(tree.resource_dependencies ?? []),
  ];
  return <details key={release.id}>
    <summary>Inspect release contents ({tree.entries.length} resources)</summary>
    <p>Source commit <code>{release.manifest.commit_sha256}</code></p>
    <ul className="resource-history-list">{tree.entries.map(({path, revision}) =>
      <li key={path}><strong>{path}</strong><span>Version {revision.revision_number}</span>
        <code>{revision.content_sha256}</code></li>)}</ul>
    <h5>Pinned dependencies</h5>
    {dependencies.length === 0 ? <p>This release records no dependency links.</p> :
      <ul className="resource-history-list">{dependencies.map(({path, revision}) =>
        <li key={path + ':' + revision.revision_id}><strong>{path}</strong>
          <span>Requires {revision.resource_kind} {revision.resource_id} v{revision.revision_number}</span>
          <code>{revision.content_sha256}</code></li>)}</ul>}
  </details>;
}
export default function WorkspaceVersionControl({workspaceId,archived}:{workspaceId:string;archived:boolean}) {
  const access=useAccess();
  if(!access) return <p role="status">Confirm workspace access to inspect configuration history.</p>;
  return <Repository key={workspaceId+':'+access.role+':'+access.mode+':'+access.edit+':'+access.manage+':'+access.review+':'+archived} workspaceId={workspaceId} archived={archived} edit={access.edit} manage={access.manage} review={access.review} local={access.mode==='local'}/>;
}
function Repository({workspaceId,archived,edit,manage,review,local}:{workspaceId:string;archived:boolean;edit:boolean;manage:boolean;review:boolean;local:boolean}) {
  const [branches,setBranches]=useState<ConfigBranch[]>([]), [initialized,setInitialized]=useState(false), [loaded,setLoaded]=useState(false);
  const [name,setName]=useState('main'), [newName,setNewName]=useState(''), [branch,setBranch]=useState<ConfigBranch|null>(null);
  const [events,setEvents]=useState<ConfigEvent[]>([]),[eventBefore,setEventBefore]=useState<number|null>(null),[commit,setCommit]=useState<ConfigCommit|null>(null);
  const [draft,setDraft]=useState<ResourceRevisionRef[]>([]), [message,setMessage]=useState('');
  const [unavailableHead,setUnavailableHead]=useState(false),[replacementConfirmed,setReplacementConfirmed]=useState(false);
  const [resources,setResources]=useState<{kind:'agent'|'skill';id:string;label:string}[]>([]),[resource,setResource]=useState(''),[versions,setVersions]=useState<ResourceRevisionRef[]>([]),[revision,setRevision]=useState('');
  const [target,setTarget]=useState('main'),[preview,setPreview]=useState<ConfigPreview|null>(null),[reason,setReason]=useState('');
  const [changes,setChanges]=useState<ConfigChange[]>([]),[changeBefore,setChangeBefore]=useState<string|null>(null),[detail,setDetail]=useState<ConfigChangeDetail|null>(null),[note,setNote]=useState('');
  const [moreHistory,setMoreHistory]=useState(false),[compareId,setCompareId]=useState('');
  const [published,setPublished]=useState<PublishedContract[]>([]);
  const [candidates,setCandidates]=useState<ContractCandidate[]>([]);
  const [continuations,setContinuations]=useState<Partial<Record<ContractKind,string>>>({});
  const [candidateId,setCandidateId]=useState('');
  const candidate=candidates.find(item=>item.review.revision.revision_id===candidateId);
  const [contracts,setContracts]=useState<NonNullable<Awaited<ReturnType<typeof api.configExtendedResources>>['tool_contract_reviews']>>([]);
  const [extra,setExtra]=useState<ResourceRevisionRef[]>([]),[extraId,setExtraId]=useState('');
  const [olderReleases,setOlderReleases]=useState(false);
  const [proof,setProof]=useState(''), [git,setGit]=useState<ConfigGitPreview|null>(null);
  const [portable,setPortable]=useState(''),[importPreview,setImportPreview]=useState<ConfigImportPreview|null>(null);
  const [releases,setReleases]=useState<ConfigReleaseSummary[]>([]),[release,setRelease]=useState<ConfigRelease|null>(null),[tag,setTag]=useState(''),[releaseNotes,setReleaseNotes]=useState('');
  const [artifactRefs,setArtifactRefs]=useState<ConfigReleaseArtifactRef[]>([]),[artifactId,setArtifactId]=useState(''),[artifactDigest,setArtifactDigest]=useState('');
  const artifactReady=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(artifactId.trim())&&/^[a-f0-9]{64}$/.test(artifactDigest.trim())&&!artifactRefs.some(ref=>ref.artifact_id===artifactId.trim())&&artifactRefs.length<16;
  const [releasesLoaded,setReleasesLoaded]=useState(false);
  const [runtime,setRuntime]=useState<RuntimeActivationPreview|null>(null);
  const [channel,setChannel]=useState<'sandbox'|'staging'>('sandbox'),[selection,setSelection]=useState<ConfigChannel|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[needsRefresh,setNeedsRefresh]=useState(false);
  const sequence=useRef(0), locked=useRef(false);
  const editable=edit&&!archived, reviewable=review&&!archived;
  const draftChanges=changedConfigurationCount(draft,commit?.tree.entries.map(x=>x.revision)??[]);
  const validPreview=preview&&branch&&previewMatchesBranch(preview,branch,target);
  const writeDisabled=busy||needsRefresh;
  const transition=runtime?activationSummary(runtime):null;
  const alive=(ticket:number,ctx:number)=>ticket===sequence.current&&ctx===readContextVersion();
  function clear(){setGit(null);setProof('');sequence.current++;locked.current=false;setBusy(false);setNeedsRefresh(false);setBranches([]);setLoaded(false);setInitialized(false);setBranch(null);setEvents([]);setEventBefore(null);setCommit(null);setDraft([]);setUnavailableHead(false);setReplacementConfirmed(false);setResources([]);setResource('');setVersions([]);setRevision('');setPreview(null);setChanges([]);setChangeBefore(null);setDetail(null);setMessage('');setReason('');setNote('');setNewName('');setNotice('');setError('');setCandidates([]);setCandidateId('');setContinuations({});setPublished([]);setCompareId('');setMoreHistory(false);setContracts([]);setExtra([]);setExtraId('');setPortable('');setImportPreview(null);setReleases([]);setReleasesLoaded(false);setRelease(null);setRuntime(null);setSelection(null);setTag('');setReleaseNotes('');setArtifactRefs([]);setArtifactId('');setArtifactDigest('');}
  async function action(fn:(current:()=>boolean)=>Promise<void>, mutation=false) {
    if(locked.current)return;
    if(mutation&&needsRefresh){setError('Refresh and inspect the current recorded state before another change.');return;}
    locked.current=true;const ticket=++sequence.current,ctx=readContextVersion(),current=()=>alive(ticket,ctx);
    setBusy(true);setError('');setNotice('');
    try{await fn(current);}
    catch(e){
      if(current()){
        if(e instanceof ApiError&&(e.status===403||e.status===404)){clear();setError('Configuration access or resource is unavailable. Refresh to check access.');}
        else {
          if(mutation){setGit(null);setNeedsRefresh(true);setPreview(null);setImportPreview(null);setRuntime(null);setSelection(null);setDetail(null);}
          setError((e instanceof Error?e.message:'Request failed')+(mutation?' — Refresh before submitting another change.':''));
        }
      }
    } finally {if(ticket===sequence.current){locked.current=false;setBusy(false);if(ctx!==readContextVersion())clear();}}
  }
  async function refresh(current:()=>boolean, selectName=name){
    const [page,requests]=await Promise.all([api.configBranches(workspaceId),api.configChanges(workspaceId)]);
    if(!current())return;setReleases([]);setReleasesLoaded(false);setRelease(null);setRuntime(null);setSelection(null);setArtifactRefs([]);setArtifactId('');setArtifactDigest('');setReleaseNotes('');setTag('');setBranches(page.items);setInitialized(page.initialized);setLoaded(true);setChanges(requests.items);setChangeBefore(requests.next_before);setDetail(null);setPreview(null);
    const chosen=page.items.find(x=>x.name===selectName)??page.items.find(x=>x.name==='main');
    if(!chosen){setBranch(null);setCommit(null);setDraft([]);setUnavailableHead(false);setReplacementConfirmed(false);setEvents([]);setNeedsRefresh(false);return;}
    await readBranch(chosen.name,current);if(current())setNeedsRefresh(false);
  }
  async function readBranch(selected:string,current:()=>boolean){
    const page=await api.configHistory(workspaceId,selected);
    let head:ConfigCommit|null=null;
    let unavailable=false;
    if(page.branch.head_commit_id){
      try {head=await api.configCommitDetail(workspaceId,page.branch.head_commit_id);}
      catch(e){if(e instanceof ApiError&&e.status===404){unavailable=true;}else throw e;}
    }
    if(!current())return;
    if(page.branch.name!==selected||(head&&(head.id!==page.branch.head_commit_id||head.tree.workspace_id!==workspaceId)))throw Error('Branch scope changed');
    setGit(null);setProof('');setPortable('');
    setName(selected);setBranch(page.branch);setEvents(page.items);setEventBefore(page.next_before);setCommit(head);setUnavailableHead(unavailable);setReplacementConfirmed(false);setDraft(head?.tree.entries.map(x=>exactRef(x.revision))??[]);setMessage('');setPreview(null);setVersions([]);setRevision('');setTarget(selected==='main'?'': 'main');setImportPreview(null);setDetail(null);setReason('');setNote('');setCandidates([]);setCandidateId('');setContinuations({});setPublished([]);setCompareId('');setMoreHistory(false);setContracts([]);setExtra([]);setExtraId('');
  }
  useEffect(()=>{clear();void action(c=>refresh(c,'main'));const invalidate=()=>clear();window.addEventListener('agentic_company:permissions-refresh',invalidate);window.addEventListener('agentic_company:session-expired',invalidate);return()=>{sequence.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);window.removeEventListener('agentic_company:session-expired',invalidate);};},[workspaceId]);
  function mutate(fn:()=>Promise<unknown>,selected=name){void action(async c=>{await fn();if(c()){await refresh(c,selected);if(c())setNotice('Recorded. No live configuration was activated.');}},true);}
  const chosen=resources.find(x=>x.kind+':'+x.id===resource);
  const ref=versions.find(x=>x.revision_id===revision);
  const selectedExtra=extra.find(x=>x.revision_id===extraId);
  const sharedKind=selectedExtra?.resource_kind==='model_contract'||selectedExtra?.resource_kind==='mcp_catalog';
  const shared=published.find(item=>item.revision.revision_id===extraId&&item.execution_authority===false&&
    item.revision.resource_kind===selectedExtra?.resource_kind&&item.revision.revision_number===selectedExtra?.revision_number&&
    item.revision.content_sha256===selectedExtra?.content_sha256&&item.revision.resource_id===selectedExtra?.resource_id);
  const earlier=shared?published.filter(p=>p.revision.resource_id===shared.revision.resource_id&&
    p.revision.resource_kind===shared.revision.resource_kind&&p.revision.revision_number<shared.revision.revision_number)
    .sort((a,b)=>b.revision.revision_number-a.revision.revision_number):[];
  const previous=earlier.find(p=>p.revision.revision_id===compareId)??earlier[0];
  const diffKeys=shared&&previous?Array.from(new Set([...Object.keys(shared.definition),...Object.keys(previous.definition)]))
    .filter(key=>JSON.stringify(shared.definition[key])!==JSON.stringify(previous.definition[key])):[];
  const contract=selectedExtra?.resource_kind==='tool_contract'?contracts.find(item=>
    item.revision.revision_id===extraId && item.revision.resource_id===selectedExtra.resource_id &&
    item.revision.content_sha256===selectedExtra.content_sha256 && item.definition.spec.key===selectedExtra.resource_id &&
    item.execution_authority===false && item.definition.spec.effect==='read'):undefined;
  function stage(ref:ResourceRevisionRef) {
    if(ref.workspace_id!==workspaceId)return;
    setDraft(old=>[...old.filter(r=>r.resource_kind!==ref.resource_kind||r.resource_id!==ref.resource_id),exactRef(ref)]);
    setPreview(null);setImportPreview(null);
  }
  function stageConflict(path?:string) {
    if(!commit||!branch||!preview)return;
    try {
      const paths=path?[path]:preview.conflicts.map(item=>item.path);
      if(!paths.length||new Set(paths).size!==paths.length)throw Error('Reload the conflict list.');
      let resolved=draft;
      for(const entry of paths)resolved=adoptTargetRevision(resolved,commit,branch,preview,target,entry,workspaceId);
      setDraft(resolved);
      setGit(null);
      setPreview(null);setImportPreview(null);
      setNotice('Target revision staged in the source draft. Review and commit the draft, then preview the merge again.');
    } catch (e) {setPreview(null);setError(e instanceof Error?e.message:'Conflict unavailable.');}
  }
  function binding(d:ConfigChangeDetail){return {request_id:requestId(),expected_version:d.version,expected_preview_sha256:d.preview_sha256,expected_candidate_tree_sha256:d.candidate_tree_sha256};}
  return <UiPanel className="resource-history config-repository">
    <h3>Configuration repository</h3><p>Track exact workspace configuration revisions independently of live grants, bindings and deployments. A merge records history; it does not activate a release.</p>
    {draftChanges>0 && <p className="config-draft-warning" role="status">
      {draftChanges} unsaved {draftChanges===1?'change':'changes'}. Refreshing discards this draft.
    </p>}
    <UiButton disabled={busy} onClick={()=>void action(c=>refresh(c))}>Refresh (discard draft)</UiButton>
    {busy&&<p role="status">Working…</p>}{error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {loaded&&!initialized&&<>{manage&&!archived?<UiButton variant="primary" disabled={writeDisabled} onClick={()=>mutate(()=>api.configInitialize(workspaceId,requestId()),'main')}>Initialize protected main</UiButton>:<p>Repository initialization requires a workspace administrator.</p>}</>}
    {initialized&&manage&&!archived&&<details>
      <summary>Publish a model or MCP contract</summary>
      <p>Share a permanent snapshot with workspace readers. The source name stays private. Publishing grants no execution access and leaves branches unchanged.</p>
      <UiButton disabled={busy} onClick={()=>void action(async current=>{
        setCandidates([]);setCandidateId('');setContinuations({});
        const page=await api.contractCandidates(workspaceId);
        if(!current())return;
        validateSources(page,workspaceId,[]);
        setCandidates(page.items);
        setContinuations(page.continuations??{});
        if(page.truncated)setNotice('More private sources are available.');
        else if(!page.items.length)setNotice('No model profiles or discovered catalogs available.');
      })}>Load private sources</UiButton>
      {(['model_contract','mcp_catalog'] as const).map(kind=>{
        const after=continuations[kind];
        return after&&<UiButton key={kind} disabled={busy} onClick={()=>void action(async current=>{
          const page=await api.contractCandidates(workspaceId,{source_kind:kind,after});
          if(!current())return;
          const next=page.continuations?.[kind];
          validateSources(page,workspaceId,candidates,kind);
          setCandidates(old=>[...old,...page.items]);
          setContinuations(old=>({...old,[kind]:next}));
          setNotice(next?'More sources loaded.':'End of this source list.');
        })}>{kind==='model_contract'?'Load more model profiles':'Load more MCP catalogs'}</UiButton>;
      })}
      <label>Source version<select value={candidateId} disabled={busy} onChange={e=>setCandidateId(e.target.value)}>
        <option value="">Select a source</option>
        {candidates.map(i=><option key={i.review.revision.revision_id} value={i.review.revision.revision_id}>
          {i.name} · {label(i.review.revision)}</option>)}
      </select></label>
      {candidate&&<><p>Shared definition and exact digest</p>
        <pre>{JSON.stringify(candidate.review.definition,null,2)}</pre><code>{candidate.review.revision.content_sha256}</code>
        <UiButton disabled={writeDisabled} onClick={()=>void action(async current=>{
          const result=await api.publishContract(workspaceId,candidate);
          if(!current())return;
          if(result.execution_authority!==false||result.revision.workspace_id!==workspaceId||
             result.revision.resource_kind!==candidate.review.revision.resource_kind||
             result.revision.resource_id!==candidate.review.revision.resource_id||
             result.revision.revision_id!==candidate.review.revision.revision_id||
             result.revision.revision_number!==candidate.review.revision.revision_number||
             result.revision.content_sha256!==candidate.review.revision.content_sha256)
            throw Error('Publication receipt differs from the reviewed version.');
          setCandidates([]);setCandidateId('');setContinuations({});
          setNotice('Published. Load additional versioned resources on an unprotected branch to stage the snapshot.');
        },true)}>Publish this version to workspace readers</UiButton></>}
    </details>}
    {initialized&&<>
      <div className="resource-history-controls"><label>Branch<select value={name} disabled={busy||draftChanges>0} onChange={e=>{const n=e.target.value;void action(c=>readBranch(n,c));}}>{branches.map(b=><option key={b.name} value={b.name}>{b.name}{b.protected?' (protected)':''}</option>)}</select></label>
      {editable&&branch&&<><label>New branch name<input value={newName} disabled={busy} maxLength={63} onChange={e=>setNewName(e.target.value)}/></label><UiButton disabled={writeDisabled||!newName.trim()||draftChanges>0} onClick={()=>mutate(()=>api.configBranchCreate(workspaceId,{request_id:requestId(),name:newName.trim(),source:branch.name,expected_source_generation:branch.generation,expected_source_head:branch.head_commit_id}),newName.trim())}>Create from selected branch</UiButton></>}</div>
      {branch&&<><p>Generation {branch.generation} · {branch.head_commit_id??'Empty branch'}</p>{commit&&<><p>{commit.message}</p><code>{commit.tree_sha256}</code><p>{commit.tree.dependency_lock.length} exact Skill dependency reference(s)</p></>}
      <h4>Recorded tree / draft</h4>{unavailableHead&&<p role="status">Previous configuration content is unavailable. The server may have withheld a retired reference. {branch.protected?'Create an unprotected branch to prepare a reviewed replacement.':'Build a complete replacement from current accessible references and confirm it explicitly.'}</p>}{draftChanges>0&&<div className="resource-history-controls">
        <p role="status">{draftChanges} unsaved resource change(s). Commit or discard the draft before switching branches or opening a change request.</p>
        <UiButton disabled={busy} onClick={()=>{setDraft(commit?.tree.entries.map(x=>exactRef(x.revision))??[]);setReplacementConfirmed(false);setPreview(null);setImportPreview(null);}}>Discard draft changes</UiButton>
      </div>}{!draft.length&&!unavailableHead&&<p>No versioned resources yet. Add reviewed resource revisions on an unprotected branch to record the first snapshot.</p>}<ul className="resource-history-list">{draft.map(r=><li key={r.resource_kind+':'+r.resource_id}>{label(r)}<code>{r.content_sha256}</code>{editable&&!branch.protected&&<UiButton disabled={busy} onClick={()=>{setDraft(old=>old.filter(x=>x.resource_kind!==r.resource_kind||x.resource_id!==r.resource_id));setPreview(null);setImportPreview(null);}}>Remove from draft</UiButton>}</li>)}</ul>
      {editable&&!branch.protected&&<>
        <UiButton disabled={busy} onClick={()=>void action(async c=>{const [agents,skills]=await Promise.all([api.orgAgents(workspaceId),api.skills(workspaceId)]);if(c()){setResources([...agents.map(a=>({kind:'agent' as const,id:a.id,label:a.name})),...skills.map(s=>({kind:'skill' as const,id:s.slug,label:s.slug}))]);setResource('');setVersions([]);setRevision('');}})}>Load available resources</UiButton>
        <div className="resource-history-controls"><label>Resource<select value={resource} disabled={busy} onChange={e=>{setResource(e.target.value);setVersions([]);setRevision('');}}><option value="">Select</option>{resources.map(r=><option key={r.kind+':'+r.id} value={r.kind+':'+r.id}>{r.kind}: {r.label}</option>)}</select></label>
        <UiButton disabled={busy||!chosen} onClick={()=>{if(!chosen)return;void action(async c=>{const p=chosen.kind==='agent'?await api.agentProfileHistory(workspaceId,chosen.id):await api.skillResourceHistory(workspaceId,chosen.id);if(c()){setVersions(p.items.flatMap(r=>'revision_id' in r&&r.workspace_id===workspaceId&&r.resource_id===chosen.id&&r.resource_kind===chosen.kind?[exactRef(r)]:[]));setRevision('');}});}}>Load recent exact revisions</UiButton>
        <label>Revision<select value={revision} disabled={busy} onChange={e=>setRevision(e.target.value)}><option value="">Select</option>{versions.map(r=><option key={r.revision_id} value={r.revision_id}>{label(r)}</option>)}</select></label><UiButton disabled={busy||!ref} onClick={()=>{if(ref)stage(ref);}}>Add / replace reference</UiButton></div>
        <UiButton disabled={busy} onClick={()=>void action(async c=>{setCandidates([]);setCandidateId('');setContinuations({});setPublished([]);setCompareId('');setMoreHistory(false);setContracts([]);setExtra([]);setExtraId('');
          const p=await api.configExtendedResources(workspaceId);if(c()){
          setMoreHistory((p.published_contracts?.length??0)===64&&p.truncated);
          setPublished((p.published_contracts??[]).filter(i=>i.revision.workspace_id===workspaceId&&i.execution_authority===false));
          setContracts((p.tool_contract_reviews??[]).filter(item=>item.revision.workspace_id===workspaceId));setExtra(p.items.filter(r=>r.workspace_id===workspaceId));setExtraId('');if(p.truncated)setNotice('Extended revision list is bounded.');}})}>Load additional versioned resources</UiButton>
        {moreHistory&&published.length>0&&<UiButton disabled={busy} onClick={()=>void action(async current=>{
          const page=await api.olderPublications(workspaceId,published[published.length-1].revision.revision_id);
          if(!current())return;
          if(page.items.some(item=>item.execution_authority!==false||item.revision.workspace_id!==workspaceId))
            throw Error('Publication scope changed. Reload the history.');
          const known=new Set(extra.map(item=>item.revision_id));
          if(page.more&&!page.items.length)throw Error('Missing publication continuation. Reload the history.');
          for(const {revision} of page.items){
            if(known.has(revision.revision_id)||!['model_contract','mcp_catalog'].includes(revision.resource_kind))
              throw Error('Publication history changed. Reload the history.');
            known.add(revision.revision_id);
          }
          setPublished([...published,...page.items]);
          setExtra([...extra,...page.items.map(item=>item.revision)]);
          setMoreHistory(page.more);
          setNotice(page.more?'Older publications loaded. More are available.':'All older publications loaded.');
        })}>Load older model and MCP publications</UiButton>}
        <label>Extended revision<select value={extraId} disabled={busy} onChange={e=>{setExtraId(e.target.value);setCompareId('');}}><option value="">Select</option>{extra.map(r=><option key={r.revision_id} value={r.revision_id}>{label(r)}</option>)}</select></label>
        {sharedKind&&(shared?<section aria-label="Published definition">
          <p>Historical snapshot only. No runtime permissions or active settings change.</p>
          <code>{shared.revision.content_sha256}</code>
          <pre>{JSON.stringify(shared.definition,null,2)}</pre>
          {earlier.length>1&&<label>Compare with published version<select disabled={busy} value={previous?.revision.revision_id}
            onChange={e=>setCompareId(e.target.value)}>
            {earlier.map(item=><option key={item.revision.revision_id} value={item.revision.revision_id}>
              v{item.revision.revision_number} · {item.revision.content_sha256.slice(0,12)}</option>)}
          </select></label>}
          {previous&&<details><summary>Changes since published v{previous.revision.revision_number}</summary>
            {diffKeys
              .map(key=><div key={key}><strong>{key}</strong><pre>{JSON.stringify({before:previous.definition[key],after:shared.definition[key]},null,2)}</pre></div>)}
            {!diffKeys.length&&<p>No shared definition changes.</p>}
          </details>}
        </section>:<p role="alert">Reload the published definition before staging.</p>)}
        {selectedExtra?.resource_kind==='tool_contract' &&(contract?
          <section key={extraId} aria-label="Tool contract">
            <p>{contract.definition.function_schema.function.description}</p>
            <p>Read only · {contract.definition.spec.scope} scope · {contract.definition.spec.timeout_seconds}s timeout
              {contract.definition.spec.credential_required?' · Credential required':''}</p>
            <details><summary>Inspect input schema and revision</summary>
              <code>{selectedExtra.content_sha256}</code>
              <pre>{JSON.stringify(contract.definition.function_schema.function.parameters,null,2)}</pre>
            </details>
            <p>Adding this reference grants no permission to run the tool.</p>
          </section>:<p role="alert">Tool definition unavailable. Reload the resource list.</p>)}
        <UiButton disabled={busy||!selectedExtra||(sharedKind&&!shared)||(selectedExtra.resource_kind==='tool_contract'&&!contract)}
          onClick={()=>{if(selectedExtra)stage(selectedExtra);}}>Add / replace extended reference</UiButton>
        <label>Commit message<input dir="auto" maxLength={500} value={message} disabled={busy} onChange={e=>setMessage(e.target.value)}/></label>
        {unavailableHead&&<label><input type="checkbox" checked={replacementConfirmed} disabled={busy} onChange={e=>setReplacementConfirmed(e.target.checked)}/> I reviewed the full replacement tree and understand omitted references will be removed.</label>}
        <UiButton variant="primary" disabled={writeDisabled||message.trim().length<3||draft.length>64||(unavailableHead?!replacementConfirmed:draftChanges===0)} onClick={()=>mutate(()=>api.configCommit(workspaceId,branch.name,{request_id:requestId(),expected_generation:branch.generation,expected_head:branch.head_commit_id,message,entries:draft}))}>Commit exact tree</UiButton>
      </>}
      <h4>Portable reference manifest</h4><p>Same-workspace exact revision references only; no credentials, artifact bytes or automatic external Git access.</p>
      {commit&&<UiButton disabled={busy} onClick={()=>void action(async c=>{const p=await api.configPortable(workspaceId,commit.id);if(c()){setPortable(JSON.stringify(p.manifest,null,2));setImportPreview(null);}})}>Export reference manifest</UiButton>}
      <label>Manifest JSON<textarea dir="ltr" spellCheck={false} maxLength={262144} rows={6} value={portable} disabled={busy} onChange={e=>{setPortable(e.target.value);setImportPreview(null);}}/></label>
      {editable&&!branch.protected&&<><UiButton disabled={busy||unavailableHead||!portable.trim()} onClick={()=>void action(async c=>{const p=await api.configImportPreview(workspaceId,branch.name,JSON.parse(portable) as ConfigPortableManifest);if(c())setImportPreview(p);})}>Preview import</UiButton>{importPreview&&<><Delta items={importPreview.changes}/><UiButton disabled={writeDisabled||draftChanges>0||message.trim().length<3||!importPreview.changes.length||importPreview.protected||importPreview.generation!==branch.generation||importPreview.head_commit_id!==branch.head_commit_id} onClick={()=>mutate(()=>api.configImport(workspaceId,branch.name,{request_id:requestId(),manifest:JSON.parse(portable) as ConfigPortableManifest,expected_manifest_sha256:importPreview.manifest_sha256,expected_generation:importPreview.generation,expected_head:importPreview.head_commit_id,message}))}>Commit previewed import</UiButton></>}</>}
      {editable&&!branch.protected&&<details>
        <summary>Import a Git configuration proof</summary>
        <p>Use a dedicated configuration branch. This verifies Git object identity only. It cannot verify the signer, push changes or activate a release.</p>
        <label>Git proof JSON<textarea dir="ltr" spellCheck={false} rows={5} maxLength={1048576}
          value={proof} disabled={busy} onChange={event=>{setProof(event.target.value);setGit(null);}}/></label>
        <UiButton disabled={busy||!proof.trim()||unavailableHead||draftChanges>0} onClick={()=>void action(async current=>{
          setGit(null);
          const input=JSON.parse(proof);
          const result=await api.configGitPreview(workspaceId,branch.name,input);
          if(!current())return;
          const source=result.git_source;
          if(result.runtime_activated!==false||result.protected||result.generation!==branch.generation||
            result.head_commit_id!==branch.head_commit_id||!result.proof_sha256||
            source.verification!=='git_object_identity_only'||source.object_format!==input.object_format||
            source.commit_sha!==input.commit_sha||source.tree_sha!==input.tree_sha||source.blob_sha!==input.blob_sha||
            source.manifest_sha256!==result.manifest_sha256)throw Error('Git proof or branch changed. Refresh and review again.');
          setGit(result);
        })}>Preview Git import</UiButton>
        {git&&<>
          <p>Import into <bdi>{branch.name}</bdi> · generation {git.generation}</p>
          <p>Commit <code>{git.git_source.commit_sha}</code></p><p>Path <code>{git.git_source.path}</code></p>
          <p>Manifest <code>{git.manifest_sha256}</code></p><Delta items={git.changes}/>
          <p>Use a commit message of 3 to 150 characters in the branch editor.</p>
          <UiButton disabled={writeDisabled||draftChanges>0||message.trim().length<3||message.length>150||!git.changes.length}
            onClick={()=>mutate(()=>api.configGitImport(workspaceId,branch.name,{request_id:requestId(),
              proof:JSON.parse(proof),expected_proof_sha256:git.proof_sha256,expected_generation:git.generation,
              expected_head:git.head_commit_id,message}))}>Commit reviewed Git import</UiButton>
        </>}
      </details>}
      <h4>Branch history</h4><ul className="resource-history-list">{events.map(e=><li key={e.id}>#{e.generation} {e.kind} · {e.head_commit_id??'Empty'}</li>)}</ul>
      {eventBefore!==null&&<UiButton disabled={busy} onClick={()=>void action(async c=>{const p=await api.configHistory(workspaceId,name,eventBefore);if(c()){if(p.branch.generation!==branch.generation)throw Error('Branch changed; refresh');setEvents(old=>[...old,...p.items]);setEventBefore(p.next_before);}})}>Older events</UiButton>}
      <div className="resource-history-controls"><label>Merge target<select value={target} disabled={busy} onChange={e=>{setTarget(e.target.value);setPreview(null);}}><option value="">Select</option>{branches.filter(b=>b.name!==name).map(b=><option key={b.name} value={b.name}>{b.name}</option>)}</select></label><UiButton disabled={busy||unavailableHead||draftChanges>0||!target||!branch.head_commit_id} onClick={()=>void action(async c=>{const p=await api.configPreview(workspaceId,name,target);if(c())setPreview(p);})}>Preview merge</UiButton></div>
      {validPreview&&preview&&<><p>Preview {preview.preview_sha256}</p>{preview.blocker&&<p role="alert">{preview.blocker}</p>}{preview.conflicts.length>0&&<section aria-label="Merge conflicts" className="resource-history-conflicts">
        <p role="alert">Both branches changed these resources. Stage the target revision (or make another reviewed source commit), then preview the new source head.</p>
        {editable&&!branch.protected&&commit&&preview.conflicts.length>1&&!preview.conflicts.some(x=>x.unavailable)&&
          <UiButton disabled={busy||draftChanges>0} onClick={()=>stageConflict()}>Stage all target revisions in draft</UiButton>}
        {preview.conflicts.map(x=><div key={x.path} className="resource-history-change">
          <h4>Conflict {x.path}</h4>
          {x.unavailable?<p>Conflicting historical content is unavailable. Build a full replacement using currently accessible references.</p>:<>
          <div><strong>Common base</strong><RevisionIdentity refValue={x.base}/></div>
          <div><strong>Source</strong><RevisionIdentity refValue={x.source}/></div>
          <div><strong>Target</strong><RevisionIdentity refValue={x.target}/></div>
          {editable&&!branch.protected&&commit&&<UiButton aria-label={`Stage target revision for ${x.path}`} disabled={busy} onClick={()=>stageConflict(x.path)}>Stage target revision</UiButton>}</>}
        </div>)}
      </section>}<Delta items={preview.changes}/>{editable&&draftChanges===0&&preview.candidate_tree&&!preview.conflicts.length&&!preview.blocker&&<><label>Review request reason<GuidedTextarea minimum={10} dir="auto" value={reason} maxLength={1000} disabled={busy} onChange={e=>setReason(e.target.value)}/></label><UiButton disabled={writeDisabled||reason.trim().length<10} onClick={()=>mutate(()=>api.configOpenChange(workspaceId,{request_id:requestId(),source:preview.source.name,target:preview.target.name,expected_preview_sha256:preview.preview_sha256,reason}))}>Open exact change request</UiButton></>}</>}
      </>}
      <h4>Change requests</h4>{!changes.length&&<p>No change requests recorded.</p>}<ul className="resource-history-list">{changes.map(ch=><li key={ch.id} data-stale={ch.stale}><strong><bdi>{ch.source}</bdi> → <bdi>{ch.target}</bdi></strong> · {ch.state}{ch.stale?' · stale':''}<UiButton disabled={busy} onClick={()=>void action(async c=>{setDetail(null);const d=await api.configChangeDetail(workspaceId,ch.id);if(c()){if(d.id!==ch.id||d.preview_sha256!==ch.preview_sha256||d.candidate_tree_sha256!==ch.candidate_tree_sha256||d.candidate_tree.workspace_id!==workspaceId||d.activated!==false)throw Error('Candidate changed. Refresh changes.');setDetail(d);setNote('');setArtifactRefs([]);setArtifactId('');setArtifactDigest('');setTag('');setReleaseNotes('');}})}>Inspect exact candidate</UiButton></li>)}</ul>
      {changeBefore&&<UiButton disabled={busy} onClick={()=>void action(async c=>{const p=await api.configChanges(workspaceId,changeBefore);if(c()){setChanges(old=>[...old,...p.items]);setChangeBefore(p.next_before);}})}>Older changes</UiButton>}
      {detail&&<><h4>{detail.source} → {detail.target}</h4><p>{detail.reason} · {detail.state}{detail.stale?' · stale':''}</p>{detail.stale&&<p role="status">The source or target moved. Preview a new change request for the current revisions.</p>}<code>{detail.candidate_tree_sha256}</code><Delta items={detail.changes}/>{detail.review&&<p>{detail.review.decision} ({detail.review.authority}): {detail.review.note}</p>}
      <ConfigurationDiscussion key={[workspaceId,detail.id,detail.preview_sha256,detail.version].join(':')}
        workspaceId={workspaceId} change={detail} editable={editable} disabled={writeDisabled} makeId={requestId}/>
      <NativeEvaluationPanel key={workspaceId+':'+detail.id+':'+detail.version} workspaceId={workspaceId} change={detail} archived={archived} />
      {reviewable&&!detail.stale&&detail.state==='open'&&<><p>{local?'Local confirmation is not independent human review.':'The server requires an independent reviewer.'}</p><label>Review note<GuidedTextarea minimum={10} dir="auto" maxLength={1000} value={note} disabled={busy} onChange={e=>setNote(e.target.value)}/></label>{(['accepted','changes_required'] as const).map(decision=><UiButton key={decision} disabled={writeDisabled||note.trim().length<10} onClick={()=>mutate(()=>api.configReview(workspaceId,detail.id,{...binding(detail),decision,note}))}>{decision==='accepted'?'Approve exact candidate':'Request changes'}</UiButton>)}</>}
      {reviewable&&!detail.stale&&detail.state==='approved'&&<UiButton disabled={writeDisabled} onClick={()=>mutate(()=>api.configMerge(workspaceId,detail.id,{...binding(detail),confirm:true}))}>Merge reviewed configuration (no activation)</UiButton>}</>}
      <h4>Reviewed releases</h4><p>Release artifacts and channel selections are validation candidates, not deployments or runtime activation.</p>
      {reviewable&&detail?.state==='merged'&&detail.target==='main'&&commit&&branch?.name==='main'&&detail.merge_commit_id===commit.id&&<><label>Release tag<input value={tag} maxLength={80} disabled={busy} onChange={e=>setTag(e.target.value)}/></label><label>Release notes (optional)<textarea dir="auto" value={releaseNotes} maxLength={4000} disabled={busy} onChange={e=>setReleaseNotes(e.target.value)}/></label><details><summary>Release artifact references (optional)</summary><p>Use an exact ID and SHA-256 from an active workspace-visible uploaded artifact. Private or unavailable content cannot be published.</p>
        <div className="resource-history-controls"><label>Artifact ID<input dir="ltr" spellCheck={false} value={artifactId} maxLength={36} disabled={busy} onChange={e=>setArtifactId(e.target.value)}/></label>
        <label>Artifact SHA-256<input dir="ltr" spellCheck={false} value={artifactDigest} maxLength={64} disabled={busy} onChange={e=>setArtifactDigest(e.target.value)}/></label>
        <UiButton disabled={busy||!artifactReady} onClick={()=>{setArtifactRefs(old=>[...old,{artifact_id:artifactId.trim(),content_sha256:artifactDigest.trim()}]);setArtifactId('');setArtifactDigest('');}}>Add artifact reference</UiButton></div>
        <ul className="resource-history-list">{artifactRefs.map(ref=><li key={ref.artifact_id}>Artifact {ref.artifact_id}<code>{ref.content_sha256}</code><UiButton disabled={busy} onClick={()=>setArtifactRefs(old=>old.filter(item=>item.artifact_id!==ref.artifact_id))}>Remove artifact</UiButton></li>)}</ul>
      </details><UiButton disabled={writeDisabled||!tag.trim()} onClick={()=>void action(async c=>{const p=await api.configPublish(workspaceId,{request_id:requestId(),tag:tag.trim(),change_id:detail.id,commit_id:commit.id,expected_commit_sha256:commit.commit_sha256,...(releaseNotes.trim()?{notes:releaseNotes}:{}),...(artifactRefs.length?{artifact_refs:artifactRefs}:{})});if(c()){setRelease(p);setRuntime(null);setSelection(null);setNotice('Release candidate recorded. No deployment.');}},true)}>Publish exact reviewed release</UiButton></>}
      <UiButton disabled={busy} onClick={()=>void action(async c=>{const p=await api.configReleases(workspaceId);if(c()){setReleases(p.items);setReleasesLoaded(true);setOlderReleases(p.truncated);}})}>Load releases</UiButton>
      {releasesLoaded&&olderReleases&&releases.length>0&&<UiButton disabled={busy} onClick={()=>void action(async current=>{
        const page=await api.configReleases(workspaceId,releases[releases.length-1].id);
        if(!current())return;
        const combined=[...releases,...page.items];
        if(!page.items.length||new Set(combined.map(row=>row.id)).size!==combined.length)throw Error('Release list changed. Reload releases.');
        setReleases(combined);setOlderReleases(page.truncated);
      })}>Older releases</UiButton>}
      {releasesLoaded&&!releases.length&&<p>No reviewed releases yet.</p>}
      <ul className="resource-history-list">{releases.map(r=><li key={r.id}><strong dir="auto">{r.tag}</strong> · <code dir="ltr">{r.manifest_sha256.slice(0,12)}</code><UiButton disabled={busy} onClick={()=>void action(async c=>{setRelease(null);setRuntime(null);setSelection(null);const p=await api.configRelease(workspaceId,r.id);if(c()){if(!matchesRelease(p,r,workspaceId))throw Error('Release identity changed. Reload releases.');setRelease(p);}})}>Inspect release</UiButton></li>)}</ul>
      {release&&<><p>{release.tag} · {release.manifest.review_authority} · {release.manifest.purpose}</p><code>{release.manifest_sha256}</code>{release.manifest.notes&&<section aria-label="Release notes"><h5>Release notes</h5><p className="configuration-release-notes">{release.manifest.notes}</p></section>}{release.manifest.artifact_refs?.length ? <section aria-label="Pinned release artifacts"><h5>Pinned release artifacts</h5><ul className="resource-history-list">{release.manifest.artifact_refs.map(ref=><li key={ref.artifact_id}>Artifact {ref.artifact_id}<code>{ref.content_sha256}</code></li>)}</ul></section>:null}<ReleaseContents release={release}/><label>Validation channel<select value={channel} disabled={busy} onChange={e=>{setChannel(e.target.value as 'sandbox'|'staging');setSelection(null);}}><option value="sandbox">Sandbox</option><option value="staging">Staging</option></select></label><UiButton disabled={busy} onClick={()=>void action(async c=>{const p=await api.configChannel(workspaceId,channel);if(c()){if(p.channel!==channel||p.runtime_activated!==false||!Number.isSafeInteger(p.generation)||p.generation<0)throw Error('Channel selection changed.');setSelection(p);}})}>Read current selection</UiButton>{selection&&<><p>Generation {selection.generation} · {selection.release_id??'No selection'}</p>{manage&&!archived&&<UiButton disabled={writeDisabled||selection.release_id===release.id||selection.channel!==channel} onClick={()=>void action(async c=>{const p=await api.configSelectChannel(workspaceId,channel,{request_id:requestId(),release_id:release.id,manifest_sha256:release.manifest_sha256,expected_generation:selection.generation});if(c()){if(p.channel!==channel||p.runtime_activated!==false||p.generation!==selection.generation+1||p.release_id!==release.id)throw Error('Reload the selection to verify the recorded result.');setSelection(p);setNotice('Validation selection recorded. No runtime change.');}},true)}>Select / restore candidate (no runtime activation)</UiButton>}</>}</>}
      {release && manage && !archived && <section aria-label="Workspace runtime">
        <h4>Workspace runtime</h4>
        <p>Review the advisory Skill revisions used by agents in this workspace. To restore an earlier release, inspect its tag and review the changes.</p>
        <UiButton disabled={busy} onClick={() => void action(async current => {
          setRuntime(null);
          const result = await api.configRuntimePreview(workspaceId, release.id);
          if (current()) {
            if(!matchesActivation(result,release,workspaceId))throw Error('Runtime preview scope changed.');
            setRuntime(result);
          }
        })}>Preview workspace activation</UiButton>
        {runtime?.preview.release_id === release.id && transition && <>
          <p role="status"><strong>{transition.intent} · <bdi>{release.tag}</bdi></strong> · {transition.changed} changed · {transition.unchanged} unchanged</p>
          {runtime.last_applied_generation!=null&&<p>Last applied at generation {runtime.last_applied_generation}.</p>}
          <p>Generation {runtime.preview.generation} · Previous release <code>{runtime.preview.previous_release_id??'None'}</code></p>
          <p>Reviewed preview <code>{runtime.preview_sha256}</code></p>
          <ul>{runtime.preview.skills.map(step => <li key={step.slug}>
            <bdi>{step.slug}</bdi> · v{step.before.revision_number} → v{step.after.revision_number}
            <details><summary>Inspect Skill revision digests</summary>
              <p>Current <code>{step.before.content_sha256}</code></p>
              <p>Target <code>{step.after.content_sha256}</code></p>
            </details>
          </li>)}</ul>
          <UiButton disabled={writeDisabled||transition.noop} onClick={() => void action(async current => {
            const preview = runtime.preview_sha256, id=requestId();
            setRuntime(null);
            const receipt = await api.configActivateRuntime(workspaceId, release.id, {
              request_id: id, expected_preview_sha256: preview, confirm_workspace_activation: true,
            });
            if(!current())return;
            if(receipt.request_id!==id||receipt.release_id!==release.id||receipt.preview_sha256!==preview||
                receipt.generation!==runtime.preview.generation+1||!matchesActivation(receipt,release,workspaceId))
              throw Error('Activation response could not be verified. Reload the current state before retrying.');
            setNotice(`Workspace runtime generation ${receipt.generation} recorded for ${release.tag}.`);
          }, true)}>Apply reviewed Skill revisions to workspace</UiButton>
        </>}
      </section>}
    </>}
  </UiPanel>;
}
