import {useEffect, useRef, useState} from 'react';
import {api, type ConfigChangeDetail, type ConfigDiscussion} from './api';
import {manualTaskPath, taskPath} from './routes';
import {readContextVersion} from './pendingReads';
import {UiButton} from './ui/Primitives';
import {GuidedTextarea} from './ui/GuidedTextarea';

export default function ConfigurationDiscussion({workspaceId,change,editable,disabled,makeId}:{
  workspaceId:string;change:ConfigChangeDetail;editable:boolean;disabled:boolean;makeId:()=>string;
}) {
  const [thread,setThread]=useState<ConfigDiscussion|null>(null);
  const [body,setBody]=useState(''), [task,setTask]=useState('');
  const [busy,setBusy]=useState(false), [error,setError]=useState('');
  const pending=useRef<{key:string;id:string}|null>(null);
  const generation=useRef(0);
  const active=useRef(false);
  useEffect(()=>()=>{generation.current++;},[]);
  const writable=editable&&!change.stale&&['open','approved'].includes(change.state);
  async function refresh(post=false) {
    if(active.current||disabled||(post&&!writable))return;
    const context=readContextVersion(), ticket=++generation.current;
    const live=()=>ticket===generation.current&&context===readContextVersion();
    active.current=true;
    setBusy(true);setError('');setThread(null);
    let recorded=false;
    try {
      if(post){
        const payload={expected_version:change.version,expected_preview_sha256:change.preview_sha256,
          expected_candidate_tree_sha256:change.candidate_tree_sha256,body:body.trim(),task_id:task.trim()||null};
        const key=JSON.stringify(payload);
        if(pending.current?.key!==key)pending.current={key,id:makeId()};
        const result=await api.configComment(workspaceId,change.id,{...payload,request_id:pending.current.id});
        if(!live())return;
        if(!result.id||result.change_id!==change.id||result.preview_sha256!==change.preview_sha256)throw Error();
        recorded=true;
        pending.current=null;setBody('');setTask('');
      }
      const page=await api.configComments(workspaceId,change.id);
      if(!live())return;
      if(page.change_id!==change.id||page.preview_sha256!==change.preview_sha256||
         page.candidate_tree_sha256!==change.candidate_tree_sha256||
         new Set(page.items.map(row=>row.id)).size!==page.items.length)throw Error();
      setThread(page);
    } catch {
      if(live())setError(recorded?'Comment recorded. Reload discussion to read it.':post?
        'Comment not confirmed. Reload discussion and check task access before retrying.':'Discussion unavailable. Refresh the change and check access.');
    } finally {active.current=false;if(live())setBusy(false);}
  }
  return <section aria-label="Change discussion">
    <h5>Change discussion</h5>
    <p>Comments do not approve changes. Linked comments require access to the task. Unlinked comments are visible across this workspace.</p>
    <UiButton disabled={busy||disabled} onClick={()=>void refresh()}>Load discussion</UiButton>
    {busy&&<p role="status">Checking discussion…</p>}
    {error&&<p role="alert">{error}</p>}
    {thread&&(!thread.items.length?<p role="status">No visible comments.</p>:
      <ol className="resource-history-list">{thread.items.map(row=><li key={row.id}>
        <bdi>{row.author}</bdi> · <time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time>
        <p dir="auto" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{row.body}</p>
        {row.task&&<a href={row.task.mission_id?taskPath(workspaceId,row.task.mission_id,row.task.id):manualTaskPath(workspaceId,row.task.id)}>Open linked task</a>}
      </li>)}</ol>)}
    {writable&&<>
      <label>Comment<GuidedTextarea dir="auto" value={body} minimum={10} maxLength={1000} disabled={busy||disabled} onChange={event=>setBody(event.target.value)}/></label>
      <label>Linked task ID (optional)<input dir="ltr" maxLength={36} disabled={busy||disabled} value={task} onChange={event=>setTask(event.target.value)}/></label>
      <UiButton disabled={busy||disabled||body.trim().length<10} onClick={()=>void refresh(true)}>Post comment</UiButton>
    </>}
  </section>;
}
