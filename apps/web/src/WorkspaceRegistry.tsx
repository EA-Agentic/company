import { useEffect, useRef, useState } from 'react';
import { api, ApiError, type ConfigBranch, type RegistryRelease, type RegistryCatalog, type RegistryInstallPreview,
  type RegistrySkillPackage, type RegistrySkillPackageDetail, type RegistrySkillPreview, type RegistrySkillMapping,
  type RegistryPackageFormat, type SkillSummary, type SkillRevision } from './api';
import { useAccess } from './Access';
import { readContextVersion } from './pendingReads';
import { UiButton, UiPanel } from './ui/Primitives';
import './ResourceHistory.css';
import './WorkspaceRegistry.css';

function requestId() {
  const b=crypto.getRandomValues(new Uint8Array(16)); b[6]=(b[6]&15)|64; b[8]=(b[8]&63)|128;
  const s=Array.from(b,n=>n.toString(16).padStart(2,'0')).join('');
  return [s.slice(0,8),s.slice(8,12),s.slice(12,16),s.slice(16,20),s.slice(20)].join('-');
}
async function archiveDigest(file: File) {
  if(file.size<1||file.size>4*1024*1024)throw Error('Choose a ZIP archive no larger than 4 MiB.');
  if(!crypto.subtle)throw Error('A secure browser context is required to hash the archive.');
  const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
  return Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('');
}
function label(ref: {revision_number:number;content_sha256:string}|null) {
  return ref ? 'v'+ref.revision_number+' · '+ref.content_sha256 : 'Absent';
}

export default function WorkspaceRegistry({workspaceId,archived}:{workspaceId:string;archived:boolean}) {
  const access=useAccess();
  if(!access)return null;
  return <Registry key={workspaceId+':'+access.role+':'+access.mode+':'+archived} wid={workspaceId}
    edit={access.edit&&!archived} review={access.review} approve={access.review&&!archived}
    manage={access.manage&&!archived}/>;
}
function Registry({wid,edit,review,approve,manage}:{wid:string;edit:boolean;review:boolean;approve:boolean;manage:boolean}) {
  const seq=useRef(0), locked=useRef(false), fileInput=useRef<HTMLInputElement>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [available,setAvailable]=useState(false),[releases,setReleases]=useState<RegistryRelease[]>([]),
    [releaseCursor,setReleaseCursor]=useState<string|null>(null),[branches,setBranches]=useState<ConfigBranch[]>([]);
  const [catalog,setCatalog]=useState<RegistryCatalog|null>(null),[branch,setBranch]=useState(''),
    [selected,setSelected]=useState<string[]>([]),[preview,setPreview]=useState<RegistryInstallPreview|null>(null);
  const [packages,setPackages]=useState<RegistrySkillPackage[]>([]),[packageCursor,setPackageCursor]=useState<string|null>(null),
    [detail,setDetail]=useState<RegistrySkillPackageDetail|null>(null),[mapping,setMapping]=useState<RegistrySkillMapping|null>(null),
    [skillPreview,setSkillPreview]=useState<RegistrySkillPreview|null>(null),[latest,setLatest]=useState(0);
  const [uploadFormat,setUploadFormat]=useState<RegistryPackageFormat>('native'),[exportFormat,setExportFormat]=useState<RegistryPackageFormat>('native'),[file,setFile]=useState<File|null>(null),
    [signatureKey,setSignatureKey]=useState(''),[signatureValue,setSignatureValue]=useState('');
  const [skills,setSkills]=useState<SkillSummary[]>([]),[revisions,setRevisions]=useState<SkillRevision[]>([]),
    [exportSlug,setExportSlug]=useState(''),[exportId,setExportId]=useState(''),
    [exportLicense,setExportLicense]=useState(''),[exportProvenance,setExportProvenance]=useState('');
  function reset(){
    seq.current++;locked.current=false;setBusy(false);setAvailable(false);setError('');setNotice('');
    setReleases([]);setReleaseCursor(null);setBranches([]);setCatalog(null);setBranch('');setSelected([]);setPreview(null);
    setPackages([]);setPackageCursor(null);setDetail(null);setMapping(null);setSkillPreview(null);setLatest(0);
    setFile(null);if(fileInput.current)fileInput.current.value='';setSignatureKey('');setSignatureValue('');setSkills([]);setRevisions([]);setExportId('');setExportSlug('');
    setExportLicense('');setExportProvenance('');
  }
  useEffect(()=>{
    const invalidate=()=>reset();
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return()=>{seq.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);
      window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[wid]);
  async function action(run:(current:()=>boolean)=>Promise<void>, mutation=false) {
    if(locked.current)return;locked.current=true;
    const ticket=++seq.current, context=readContextVersion();
    const current=()=>ticket===seq.current&&context===readContextVersion();
    setBusy(true);setError('');setNotice('');
    try{await run(current);}catch(e){if(current()){
      if(e instanceof ApiError&&[401,403,404].includes(e.status))reset();
      setError((e instanceof Error?e.message:'Request failed')+(mutation?' Refresh the saved registry before another change.':''));
      if(mutation){setAvailable(false);setPreview(null);setSkillPreview(null);}
    }}finally{if(current()){locked.current=false;setBusy(false);}}
  }
  async function refresh(current:()=>boolean){
    const [page,refs,skillPage,skillList]=await Promise.all([
      api.registryReleases(wid), api.configBranches(wid), review?api.registryPackages(wid):Promise.resolve(null),
      manage?api.skills(wid):Promise.resolve([])]);
    if(!current())return;
    setAvailable(true);setReleases(page.items);setReleaseCursor(page.next_cursor);setBranches(refs.items);
    setCatalog(null);setSelected([]);setPreview(null);setBranch('');
    setPackages(skillPage?.items??[]);setPackageCursor(skillPage?.next_cursor??null);setDetail(null);setMapping(null);setSkillPreview(null);
    setSkills(skillList);setRevisions([]);setExportSlug('');setExportId('');
  }
  const pickedRelease=releases.find(r=>r.id===catalog?.release_id);
  const selectedRevision=revisions.find(r=>r.id===exportId);
  function updateMapping(value: Partial<RegistrySkillMapping>){
    setMapping(old=>old?{...old,...value}:null);setSkillPreview(null);
  }
  return <UiPanel className="resource-history workspace-registry">
    <h3>Private registry</h3>
    <p>Inspect reviewed releases, select exact resources and their dependencies, and stage a branch change. Registry imports never activate live resources.</p>
    <UiButton disabled={busy} onClick={()=>void action(refresh)}>Load or refresh registry</UiButton>
    {busy&&<p role="status">Working…</p>}{error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {available&&<>
      <h4>Reviewed releases</h4>
      {!releases.length?<p>No currently reviewed releases are available.</p>:<ul className="resource-history-list">
        {releases.map(r=><li key={r.id}><strong>{r.tag}</strong><code>{r.manifest_sha256}</code>
          <UiButton disabled={busy} onClick={()=>void action(async c=>{
            setCatalog(null);setSelected([]);setPreview(null);
            const value=await api.registryCatalog(wid,r.id);
            if(!c())return;
            if(value.release_id!==r.id||value.manifest_sha256!==r.manifest_sha256||value.items.some(i=>i.revision.workspace_id!==wid))
              throw Error('Registry release scope changed. Refresh.');
            setCatalog(value);
          })}>Inspect {r.tag}</UiButton></li>)}
      </ul>}
      {releaseCursor&&<UiButton disabled={busy} onClick={()=>void action(async c=>{const page=await api.registryReleases(wid,releaseCursor);if(c()){
        setReleases(old=>[...old,...page.items.filter(i=>!old.some(x=>x.id===i.id))]);setReleaseCursor(page.next_cursor);}})}>More releases</UiButton>}
      {catalog&&pickedRelease&&<section className="resource-history">
        <h4>{pickedRelease.tag} resources</h4><p>Choose resources to install. Their pinned dependencies will be resolved by the server.</p>
        <ul className="resource-history-list">{catalog.items.map(i=><li key={i.path}>
          <label className="registry-checkbox"><input type="checkbox" disabled={busy||!edit} checked={selected.includes(i.path)}
            onChange={e=>{const checked=e.target.checked;setSelected(old=>checked?[...old,i.path]:old.filter(x=>x!==i.path));setPreview(null);}}/>
            <span>{i.title} · {i.ref.kind} · v{i.ref.version}</span></label>
          <span>{i.description}</span><code>{i.path}</code><code>{i.ref.sha256}</code>
          {i.dependency_paths.length>0&&<span>Dependencies — {i.dependency_paths.join(', ')}</span>}</li>)}</ul>
        {edit&&<div className="resource-history-controls">
          <label>Target branch<select value={branch} disabled={busy} onChange={e=>{setBranch(e.target.value);setPreview(null);}}>
            <option value="">Select an unprotected branch</option>{branches.filter(b=>!b.protected).map(b=><option key={b.name}>{b.name}</option>)}
          </select></label>
          <UiButton disabled={busy||!branch||!selected.length} onClick={()=>void action(async c=>{
            const value=await api.registryInstallPreview(wid,branch,catalog.release_id,selected);
            if(!c())return;
            if(value.workspace_id!==wid||value.release_id!==catalog.release_id||value.release_manifest_sha256!==catalog.manifest_sha256||
                value.branch.name!==branch||JSON.stringify(value.resource_paths)!==JSON.stringify([...selected].sort()))throw Error('Registry preview changed. Refresh.');
            setPreview(value);
          })}>Preview installation</UiButton>
        </div>}
        {preview&&<section className="resource-history">
          <h4>Exact branch change</h4><p>Includes {preview.dependency_paths?.length??0} additional dependencies. Review all affected resources.</p>
          <code>{preview.preview_sha256}</code><ul className="resource-history-list">{preview.changes.map(x=><li key={x.path}>
            <strong>{x.path}</strong><span>Before — {label(x.before)}</span><span>After — {label(x.after)}</span>
          </li>)}</ul>
          <p>Affected paths — {preview.affected_paths.join(', ')||'None'}</p>
          {preview.dependency_changes.length>0&&<ul className="resource-history-list">{preview.dependency_changes.map(x=><li key={x.path}>
            <strong>{x.path}</strong><span>Before — {x.before.join(', ')||'None'}</span><span>After — {x.after.join(', ')||'None'}</span></li>)}</ul>}
          <UiButton variant="primary" disabled={busy||!edit||!preview.installable} onClick={()=>void action(async c=>{
            await api.registryInstall(wid,preview,requestId());
            if(c()){await refresh(c);if(c())setNotice('Branch change recorded. Merge review and runtime activation remain separate.');}
          },true)}>Confirm exact branch change</UiButton>
        </section>}
      </section>}
      {review&&<section className="resource-history">
        <h4>Skill package quarantine</h4><p>Review package integrity, license, provenance and the mapped advisory text. Scripts and other archive members stay inert.</p>
        {manage&&<section className="resource-history">
          <label>Archive format<select value={uploadFormat} disabled={busy} onChange={e=>setUploadFormat(e.target.value as RegistryPackageFormat)}>
            <option value="native">Native package</option><option value="agent_skills">Agent Skills ZIP</option></select></label>
          <label>Skill archive<input ref={fileInput} type="file" accept=".zip,application/zip" disabled={busy} onChange={e=>setFile(e.target.files?.[0]??null)}/></label>
          <details><summary>Detached signature (if required by policy)</summary>
            <label>Signer key ID<input dir="ltr" spellCheck={false} maxLength={64} value={signatureKey} disabled={busy} onChange={e=>setSignatureKey(e.target.value)}/></label>
            <label>Signature<input dir="ltr" spellCheck={false} maxLength={88} value={signatureValue} disabled={busy} onChange={e=>setSignatureValue(e.target.value)}/></label>
          </details>
          <UiButton disabled={busy||!file||Boolean(signatureKey)!==Boolean(signatureValue)} onClick={()=>file&&void action(async c=>{
            const sha=await archiveDigest(file);if(!c())return;
            await api.registryUpload(wid,file,uploadFormat,sha,requestId(),signatureKey?{key:signatureKey,value:signatureValue}:undefined);
            if(c()){await refresh(c);if(c()){setFile(null);if(fileInput.current)fileInput.current.value='';setSignatureKey('');setSignatureValue('');setNotice('Package quarantined. No Skill was activated.');}}
          },true)}>Quarantine selected archive</UiButton>
        </section>}
        {!packages.length?<p>No quarantined Skill packages.</p>:<ul className="resource-history-list">{packages.map(p=><li key={p.id}>
          <span>{p.package_format} · {p.size_bytes} bytes{p.import?' · Imported revision '+p.import.revision_version:''}</span>
          <code>{p.archive_sha256}</code><UiButton disabled={busy} onClick={()=>void action(async c=>{
            setDetail(null);setMapping(null);setSkillPreview(null);
            const value=await api.registryPackage(wid,p.id);
            if(!c())return;
            if(value.workspace_id!==wid||value.archive_sha256!==p.archive_sha256||value.manifest_sha256!==p.manifest_sha256)throw Error('Package scope changed.');
            setDetail(value);setMapping({archive_sha256:value.archive_sha256,manifest_sha256:value.manifest_sha256,title:'',description:'',scope:'consultation'});
          })}>Inspect package {p.archive_sha256.slice(0,10)}</UiButton></li>)}</ul>}
        {packageCursor&&<UiButton disabled={busy} onClick={()=>void action(async c=>{const page=await api.registryPackages(wid,packageCursor);if(c()){
          setPackages(old=>[...old,...page.items.filter(i=>!old.some(x=>x.id===i.id))]);setPackageCursor(page.next_cursor);}})}>More packages</UiButton>}
        {detail&&mapping&&<section className="resource-history">
          <h4>{detail.name} · {detail.version}</h4>
          <p>License — {detail.license}. Provenance — {detail.provenance}.</p>
          <p>{detail.signature_policy_satisfied?'Current signature policy satisfied.':'Current signature policy blocks import.'}
            {detail.trusted_signature?' Trusted detached signature verified.':''}</p>
          <code>{detail.manifest_sha256}</code><details><summary>Archive members ({detail.files.length})</summary>
            <ul className="resource-history-list">{detail.files.map(f=><li key={f.path}><strong>{f.path}</strong><span>{f.size_bytes} bytes</span><code>{f.sha256}</code></li>)}</ul>
          </details>
          {detail.import?<p>Imported as pending Skill revision v{detail.import.revision_version}. Activation is separate.</p>:approve&&<>
            <label>Native Skill title<input dir="auto" value={mapping.title} maxLength={100} disabled={busy} onChange={e=>updateMapping({title:e.target.value})}/></label>
            <label>Native Skill description<textarea dir="auto" value={mapping.description} maxLength={600} disabled={busy} onChange={e=>updateMapping({description:e.target.value})}/></label>
            <label>Advisory scope<select value={mapping.scope} disabled={busy} onChange={e=>updateMapping({scope:e.target.value as RegistrySkillMapping['scope']})}>
              <option value="consultation">Consultation</option><option value="conversation">Conversation</option><option value="planning">Planning</option></select></label>
            <UiButton disabled={busy||!detail.signature_policy_satisfied||mapping.title.trim().length<3||mapping.description.trim().length<10}
              onClick={()=>void action(async c=>{
                const value=await api.registrySkillPreview(wid,detail.id,mapping);
                const items=await api.skills(wid);
                if(c()){if(value.package_id!==detail.id||value.archive_sha256!==mapping.archive_sha256||value.manifest_sha256!==mapping.manifest_sha256)
                  throw Error('Mapped package identity changed.');
                  setLatest(items.find(i=>i.slug===value.native_manifest.slug)?.latest_version??0);setSkillPreview(value);}
              })}>Preview exact native Skill</UiButton>
            {skillPreview&&<><h4>Mapped advisory instructions</h4><pre>{skillPreview.native_manifest.instructions}</pre>
              <code>{skillPreview.native_sha256}</code><p>Ignored members — {skillPreview.ignored_members.join(', ')||'None'}. Import requires current independent review in OIDC mode.</p>
              <UiButton variant="primary" disabled={busy} onClick={()=>void action(async c=>{
                await api.registrySkillImport(wid,detail.id,mapping,skillPreview.native_sha256,latest,requestId());
                if(c()){await refresh(c);if(c())setNotice('Pending Skill revision recorded. Evaluate and review the Skill before activation.');}
              },true)}>Confirm advisory-only import</UiButton></>}
          </>}
        </section>}
      </section>}
      {manage&&<section className="resource-history">
        <h4>Export a selected Skill revision</h4>
        <label>Skill<select value={exportSlug} disabled={busy} onChange={e=>{const slug=e.target.value;setExportSlug(slug);setExportId('');setRevisions([]);
          if(slug)void action(async c=>{const rows=await api.skillRevisions(wid,slug);if(c())setRevisions(rows.filter(r=>r.slug===slug));});}}>
          <option value="">Select Skill</option>{skills.map(s=><option key={s.slug} value={s.slug}>{s.slug}</option>)}</select></label>
        <label>Exact revision<select value={exportId} disabled={busy} onChange={e=>setExportId(e.target.value)}>
          <option value="">Select revision</option>{revisions.map(r=><option key={r.id} value={r.id}>v{r.version} · {r.content_sha256.slice(0,12)}</option>)}</select></label>
        {selectedRevision&&<><pre>{selectedRevision.manifest.instructions}</pre><code>{selectedRevision.content_sha256}</code></>}
        <label>Export format<select value={exportFormat} disabled={busy} onChange={e=>setExportFormat(e.target.value as RegistryPackageFormat)}>
          <option value="native">Native package</option><option value="agent_skills">Agent Skills ZIP</option></select></label>
        <label>License<input value={exportLicense} maxLength={120} disabled={busy} onChange={e=>setExportLicense(e.target.value)}/></label>
        <label>Provenance<input dir="auto" value={exportProvenance} maxLength={500} disabled={busy} onChange={e=>setExportProvenance(e.target.value)}/></label>
        <UiButton disabled={busy||!selectedRevision||!exportLicense.trim()||!exportProvenance.trim()} onClick={()=>selectedRevision&&void action(async c=>{
          const blob=await api.registrySkillExport(wid,selectedRevision,exportFormat,exportLicense,exportProvenance);
          if(!c())return;
          const url=URL.createObjectURL(blob),link=document.createElement('a');
          link.href=url;link.download=exportFormat==='native'?'native-skill.zip':'agent-skill.zip';link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
          setNotice('Selected advisory content exported. No grants or live configuration were exported.');
        })}>Export reviewed content</UiButton>
      </section>}
    </>}
  </UiPanel>;
}
