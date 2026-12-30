import './WorkbenchJobsPanel.css';
import { useEffect, useRef, useState } from 'react';
import {api,type WorkbenchJobList,type WorkbenchJob} from './api';
import {ActionButton,useAccess} from './Access';
import {readContextVersion} from './pendingReads';

export default function WorkbenchJobsPanel({workspaceId,conversationId,turnId,runId}:{workspaceId:string;conversationId:string;turnId:string;runId:string}){
  const access=useAccess();
  if(!access)return null;
  return <Jobs key={workspaceId+':'+runId+':'+access.role+':'+access.mode} workspaceId={workspaceId} conversationId={conversationId} turnId={turnId} runId={runId} editable={access.edit}/>;
}
function Jobs({workspaceId,conversationId,turnId,runId,editable}:{workspaceId:string;conversationId:string;turnId:string;runId:string;editable:boolean}){
  const [data,setData]=useState<WorkbenchJobList|null>(null),[grantId,setGrantId]=useState(''),[confirmed,setConfirmed]=useState(false);
  const [jobId,setJobId]=useState(''),[file,setFile]=useState<File|null>(null),[fileEpoch,setFileEpoch]=useState(0);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const generation=useRef(0), locked=useRef(false);
  const pending=useRef<{identity:string;id:string}|null>(null);
  function invalidate(){generation.current++;locked.current=false;setData(null);setGrantId('');setConfirmed(false);setJobId('');setFile(null);setFileEpoch(x=>x+1);setBusy(false);setError('');setNotice('');pending.current=null;}
  useEffect(()=>{
    invalidate();
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return()=>{generation.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[workspaceId,conversationId,turnId,runId,editable]);
  async function act(fn:(live:()=>boolean)=>Promise<void>){
    if(locked.current)return;locked.current=true;
    const ticket=++generation.current, context=readContextVersion(), live=()=>ticket===generation.current&&context===readContextVersion();
    setBusy(true);setError('');setNotice('');
    try{await fn(live);}catch(e){if(live())setError(e instanceof Error?e.message:'Workbench request failed');}
    finally{if(live()){locked.current=false;setBusy(false);}}
  }
  async function load(live:()=>boolean){
    // A replacement list must never submit a file selected against a previous job.
    setJobId('');setFile(null);setFileEpoch(x=>x+1);setData(null);
    const value=await api.workbenchJobs(workspaceId,conversationId,turnId);
    if(!live())return;
    if(value.run_id!==runId){setData(null);throw Error('The current Run changed. Refresh Run details.');}
    if(value.items.some(job=>!job.id||job.model_tool_invocation!==false||
        (job.state!=='unavailable'&&job.run_id!==runId))||
       new Set(value.items.map(job=>job.id)).size!==value.items.length||
       value.eligible_grants.some(item=>!item.id)||
       new Set(value.eligible_grants.map(item=>item.id)).size!==value.eligible_grants.length)
      throw Error('Job or grant identity changed. Reload the current Run.');
    setConfirmed(false);setGrantId('');setData(value);
  }
  const grant=data?.eligible_grants.find(g=>g.id===grantId);
  const selected=data?.items.find(j=>j.id===jobId&&j.state==='awaiting_operator_runner');
  function queue(){
    if(!editable||!grant||!confirmed)return;
    const identity=[runId,grant.id,grant.version,grant.browser_read?.id].join(':');
    if(!pending.current||pending.current.identity!==identity)pending.current={identity,id:crypto.randomUUID()};
    const requestId=pending.current.id;
    void act(async live=>{
      await api.workbenchQueue(workspaceId,conversationId,turnId,{request_id:requestId,grant_id:grant.id,expected_grant_version:grant.version,expected_run_id:runId,expected_browser_invocation_id:grant.browser_read?.id,confirm_offline_runner_transfer:true});
      if(!live())return;pending.current=null;setConfirmed(false);await load(live);if(live())setNotice('Job recorded. Awaiting a separately operated runner; nothing has executed here.');
    });
  }
  function submit(){
    if(!editable||!selected||!file)return;
    if(file.size>12*1024*1024){setError('Result file exceeds 12 MiB.');return;}
    void act(async live=>{
      const payload:unknown=JSON.parse(await file.text());
      if(!live())return;
      await api.workbenchResult(workspaceId,selected.id,payload);
      if(!live())return;await load(live);if(live())setNotice('Signed runner receipt recorded and checked. This is not a model tool call or functional QA.');
    });
  }
  const jobPath=(id:string)=>'/api/workspaces/'+encodeURIComponent(workspaceId)+'/workbench-jobs/'+encodeURIComponent(id);
  return <details className="workbench-jobs">
    <summary>Offline Workbench jobs</summary>
    <p>Choose an approved text inspection, outline, document export or static screenshot. An operator transfers the exact bundle to an offline runner. A screenshot records a view and cannot establish functional correctness.</p>
    <button type="button" disabled={busy} onClick={()=>void act(load)}>Load current jobs and eligible grants</button>
    {busy&&<p role="status">Working…</p>}{error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {data&&<>{data.blocker&&<p role="status">{data.blocker}</p>}
      {editable&&!data.blocker&&<>{data.eligible_grants.length?<><label>Exact approved Workbench grant<select value={grantId} disabled={busy} onChange={e=>{setGrantId(e.target.value);setConfirmed(false);pending.current=null;}}><option value="">Select</option>{data.eligible_grants.map(g=><option key={g.id} value={g.id}>{g.target.capability} · {g.target.artifact_id} · {g.remaining_calls} remaining</option>)}</select></label>
        {grant&&<>
          {grant.delivery&&<p>Document <code>{grant.delivery.document_id}</code> · revision {grant.delivery.revision}</p>}
          {grant.target.capability==='browser.screenshot'&&<p>{grant.browser_read
            ? 'Link this screenshot to the approved read recorded at '+grant.browser_read.observed_at+'.'
            : 'Standalone HTML screenshot. No live observation is attached.'}</p>}
          <p>Source <code>{grant.target.source_sha256}</code></p><p>Image <code>{grant.target.image_id}</code></p><label><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> Confirm transfer of the exact approved workspace-visible source to the trusted offline runner.</label><ActionButton disabled={busy||!confirmed} type="button" onClick={queue}>Record job</ActionButton></>}</>:<p>No current Workbench grant is available. A workspace administrator must approve an exact artifact, profile and image using the Workbench grant API.</p>}</>}
      <ul>{data.items.map(j=><li key={j.id} data-job-state={j.state}><strong>{j.capability??'Workbench job'} · {j.state}</strong>
        {j.delivery&&<p>Document <code>{j.delivery.document_id}</code> · revision {j.delivery.revision}</p>}
        {j.state==='completed'&&j.capability==='browser.screenshot'&&j.browser_snapshot_href===jobPath(j.id)+'/browser-snapshot'&&
          <SnapshotEvidence workspaceId={workspaceId} runId={runId} job={j} path={j.browser_snapshot_href}/>}
        {j.manifest_sha256&&<p>Manifest <code>{j.manifest_sha256}</code></p>}
        {j.receipt_sha256&&<p>Receipt <code>{j.receipt_sha256}</code></p>}
        {j.receipt?.error_code&&<p>{j.receipt.error_code}</p>}
        {j.state==='completed'&&j.receipt?.artifact&&<a href={jobPath(j.id)+'/artifact'} download>Download {j.receipt.artifact.name}</a>}
        {editable&&j.state==='awaiting_operator_runner'&&<><a href={jobPath(j.id)+'/bundle'} download>Download exact input bundle</a>{' · '}<button type="button" disabled={busy} onClick={()=>{setJobId(j.id);setFile(null);setFileEpoch(x=>x+1);}}>Import signed result</button></>}
      </li>)}</ul>{data.truncated&&<p>Only the ten most recent jobs are shown.</p>}
      {editable&&selected&&<><label>Signed result JSON for {selected.id}<input key={fileEpoch} type="file" accept=".json,application/json" disabled={busy} onChange={e=>setFile(e.target.files?.[0]??null)}/></label><ActionButton type="button" disabled={busy||!file} onClick={submit}>Verify and record receipt</ActionButton></>}
    </>}
  </details>;
}

function SnapshotEvidence({workspaceId,runId,job,path}:{workspaceId:string;runId:string;job:WorkbenchJob;path:string}){
  const [record,setRecord]=useState<Awaited<ReturnType<typeof api.browserObservation>>|null>(null);
  const [error,setError]=useState(false),[busy,setBusy]=useState(false);
  const ticket=useRef(0);
  useEffect(()=>()=>{ticket.current++;},[]);
  async function inspect(){
    const seq=++ticket.current, version=readContextVersion();
    const current=()=>ticket.current===seq&&version===readContextVersion();
    setRecord(null);setBusy(true);setError(false);
    try{
      const data=await api.browserObservation(workspaceId,job.id);
      if(!current())return;
      if(data.workspace_id!==workspaceId||data.native_run_id!==runId||data.job_id!==job.id||
        data.manifest_sha256!==job.manifest_sha256||data.source_sha256!==job.source_sha256||
        data.receipt_sha256!==job.receipt_sha256||data.screenshot_sha256!==job.receipt?.artifact?.sha256||
        data.functional_qa!==false||data.untrusted_page!==true||!Array.isArray(data.source_landmarks)||
        !Array.isArray(data.redirect_chain)||!Number.isFinite(Date.parse(data.observed_at))||
        ![data.generation,data.receipt_sha256,data.manifest_sha256,data.source_sha256,data.screenshot_sha256]
          .every(hash=>/^[0-9a-f]{64}$/.test(hash))||
        data.handoff!==path+'?expected_generation='+data.generation)throw Error();
      setRecord(data);
    }catch{if(current())setError(true);}
    finally{if(seq===ticket.current)setBusy(false);}
  }
  return <section aria-label="Browser observation" style={{overflowWrap:'anywhere'}}>
    <a href={path} target="_blank" rel="noopener noreferrer">Inspect snapshot evidence (JSON)</a>
    <p><button type="button" disabled={busy} onClick={()=>void inspect()}>Check snapshot identity</button></p>
    {busy&&<p role="status">Checking recorded observation…</p>}
    {error&&<p role="alert">Snapshot unavailable or changed. Reload jobs to check current access.</p>}
    {record&&<>
      <p role="status">Recorded screenshot only. Functional checks remain separate.</p>
      <p>Observed <time dateTime={record.observed_at}>{new Date(record.observed_at).toLocaleString()}</time> · {record.profile}</p>
      <p>Target <bdi>{record.target}</bdi> · {record.redirect_chain.length} redirects</p>
      <p>Image <code>{record.image_id}</code></p>
      <p>Source <code>{record.source_sha256}</code></p>
      <p>Screenshot <code>{record.screenshot_sha256}</code></p>
      <p>Generation <code>{record.generation}</code> · {record.source_landmarks.length} source landmarks</p>
      <a href={record.handoff+'&download=true'} download>Download verified screenshot</a>
    </>}
  </section>;
}
