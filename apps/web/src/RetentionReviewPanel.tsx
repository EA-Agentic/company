import {useEffect, useRef, useState} from 'react';
import {ActionButton, useAccess} from './Access';
import {api, type RetentionReview} from './api';
import {readContextVersion} from './pendingReads';

const uuid=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;

export default function RetentionReviewPanel({workspaceId}:{workspaceId:string}) {
  const access=useAccess();
  if(!access?.manage)return null;
  return <Editor key={workspaceId+':'+access.role} workspaceId={workspaceId}/>;
}

function Editor({workspaceId}:{workspaceId:string}) {
  const [id,setId]=useState('');
  const [days,setDays]=useState('90');
  const [preview,setPreview]=useState<RetentionReview|null>(null);
  const [notice,setNotice]=useState('');
  const [busy,setBusy]=useState(false);
  const token=useRef(0),locked=useRef(false);
  const valid=uuid.test(id)&&/^[1-9][0-9]{0,3}$/.test(days)&&Number(days)<=3650;
  function clear(){setPreview(null);setNotice('');}
  useEffect(()=>{
    const reset=()=>{token.current++;locked.current=false;setBusy(false);setId('');clear();};
    window.addEventListener('agentic_company:permissions-refresh',reset);
    window.addEventListener('agentic_company:session-expired',reset);
    return ()=>{
      token.current++;
      window.removeEventListener('agentic_company:permissions-refresh',reset);
      window.removeEventListener('agentic_company:session-expired',reset);
    };
  },[]);
  async function submit(confirmed:RetentionReview|null) {
    if(locked.current||!valid)return;
    locked.current=true;
    const ticket=++token.current,context=readContextVersion();
    const current=()=>ticket===token.current&&context===readContextVersion();
    setBusy(true);
    clear();
    try {
      if(!confirmed){
        const result=await api.retentionReview(workspaceId,id,Number(days));
        const r=result.review;
        if(r.workspace_id!==workspaceId||r.artifact_id!==id||r.older_than_days!==Number(days)||
          r.visibility!=='private'||r.bytes_deleted!==0||r.backups_changed!==false||
          !['archive','restore'].includes(r.action))throw Error();
        if(current())setPreview(result);
      } else {
        const key=crypto.randomUUID();
        const result=await api.confirmRetention(workspaceId,confirmed,key);
        if(result.request_id!==key||result.workspace_id!==workspaceId||result.artifact_id!==id||
          result.generation!==confirmed.review.generation+1||result.content_sha256!==confirmed.review.content_sha256||
          result.review_sha256!==confirmed.review_sha256||result.recorded_action!==confirmed.review.action)throw Error();
        if(current())setNotice('Recorded generation '+result.generation+'. Current status: '+result.current_status+'.');
      }
    } catch {
      if(current())setNotice(confirmed?'Outcome unconfirmed. Review the current state before another action.':
        'Review unavailable. Check ownership, age, references and current access.');
    } finally {
      if(ticket===token.current){locked.current=false;setBusy(false);if(!current())clear();}
    }
  }
  return <details>
    <summary>Archive or restore a private text upload</summary>
    <p>Only an administrator who owns the unreferenced file can change it. Archiving hides downloads and keeps the bytes.
      Save the artifact ID for restoration. Backups and external copies are unchanged.</p>
    <label>Artifact ID<input value={id} disabled={busy} maxLength={36}
      onChange={e=>{clear();setId(e.target.value.trim().toLowerCase());}}/></label>
    <label>Minimum age in days for archiving<input inputMode="numeric" maxLength={4} value={days} disabled={busy}
      onChange={e=>{clear();setDays(e.target.value);}}/></label>
    <ActionButton type="button" permission="manage" disabled={!valid||busy} onClick={()=>void submit(null)}>Review current state</ActionButton>
    {preview&&<div style={{overflowWrap:'anywhere'}}>
      <p><bdi>{preview.review.filename}</bdi> · {preview.review.size_bytes} bytes · Generation {preview.review.generation}</p>
      <p>File SHA-256 <code>{preview.review.content_sha256}</code></p>
      <p>{preview.review.action==='restore'?'Restore private download access for this file.':'Hide this upload from active use.'}</p>
      <ActionButton type="button" permission="manage" disabled={busy} onClick={()=>void submit(preview)}>
        {preview.review.action==='restore'?'Restore this file':'Archive this file'}
      </ActionButton>
    </div>}
    <p role="status">{busy?'Checking retention…':notice}</p>
  </details>;
}
