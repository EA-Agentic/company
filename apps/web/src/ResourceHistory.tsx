import { useEffect, useRef, useState } from 'react';
import { api, type AgentProfileRevision, type AgentRevisionDependencies, type ResourceDiff, type ResourceRevisionRef, type SkillHistoryRevision } from './api';
import { readContextVersion } from './pendingReads';
import { UiButton, UiPanel } from './ui/Primitives';
import './ResourceHistory.css';

type Row = AgentProfileRevision | SkillHistoryRevision;
type Props = {workspaceId: string; resourceId: string; kind: 'agent' | 'skill'; refreshVersion?: number};
function reference(row: Row): ResourceRevisionRef | null {
  return 'revision_id' in row ? row : null;
}
function display(value: unknown): string {
  if (value === null) return 'None';
  return typeof value === 'string' ? value : JSON.stringify(value, null, 2) ?? 'Unavailable';
}
function belongs(ref: ResourceRevisionRef, props: Props) {
  return ref.schema_version === 1 && Number.isSafeInteger(ref.revision_number) && ref.revision_number > 0 &&
    !!ref.revision_id?.trim() && !!ref.content_sha256?.trim() && ref.workspace_id === props.workspaceId && ref.resource_id === props.resourceId && ref.resource_kind === props.kind;
}

export default function ResourceHistory({workspaceId, resourceId, kind, refreshVersion}: Props) {
  const scope = {workspaceId, resourceId, kind};
  const [rows, setRows] = useState<Row[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [current, setCurrent] = useState<{version:number;recorded:boolean}|null>(null);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [diff, setDiff] = useState<ResourceDiff|null>(null);
  const [definition, setDefinition] = useState<Record<string,unknown>|null>(null);
  const [deps, setDeps] = useState<AgentRevisionDependencies|null>(null);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [loaded,setLoaded] = useState(false);
  const sequence = useRef(0);

  function clear() {
    sequence.current++; setRows([]); setNext(null); setCurrent(null); setFrom(''); setTo('');
    setDiff(null); setDefinition(null); setDeps(null); setError(''); setBusy(false); setLoaded(false);
  }
  function withdraw(message:string) {
    clear();
    setError(message);
  }
  async function load(before?:number) {
    const ticket=++sequence.current, context=readContextVersion();
    setBusy(true);setError('');setDiff(null);setDefinition(null);setDeps(null);
    try {
      const page = kind==='agent' ? await api.agentProfileHistory(workspaceId,resourceId,before)
        : await api.skillResourceHistory(workspaceId,resourceId,before);
      if (ticket!==sequence.current || context!==readContextVersion()) return;
      const incoming=page.items.filter(row=>{
        const ref=reference(row);
        if(!ref)return kind==='skill' && 'available' in row && row.available===false && row.active===false;
        return belongs(ref,scope) &&
          (kind==='agent' ? 'current' in row && typeof row.current==='boolean' : 'available' in row && row.available===true);
      });
      const existing=before===undefined?[]:rows;
      const seen=new Set(existing.map(reference).map(ref=>ref?.revision_id));
      let upper=before??Infinity;
      if(incoming.length!==page.items.length)throw Error('Unexpected resource scope');
      for(const row of incoming){
        const ref=reference(row);
        if(!Number.isSafeInteger(row.revision_number)||row.revision_number<1||row.revision_number>=upper||
           (ref&&seen.has(ref.revision_id)))throw Error('Inconsistent revision history');
        if(ref)seen.add(ref.revision_id);
        upper=row.revision_number;
      }
      if(page.next_before_version!==null&&(!incoming.length||page.next_before_version!==upper))
        throw Error('Invalid history cursor');
      if(kind==='agent' && (!('current_profile_version' in page) ||
         !Number.isSafeInteger(page.current_profile_version) || typeof page.current_recorded!=='boolean' ||
         incoming.some(row=>'current' in row && row.current!==(
           page.current_recorded && row.revision_number===page.current_profile_version))))
        throw Error('Profile pointer and recorded revisions disagree');
      if('current_profile_version' in page && before!==undefined &&
         (!current || page.current_profile_version!==current.version || page.current_recorded!==current.recorded))
        throw Error('Profile changed between pages');
      const combined=[...existing,...incoming];
      if(combined.filter(row=>'current' in row ? row.current : row.active).length>1)
        throw Error('Multiple current revisions');
      setRows(combined);
      setNext(page.next_before_version);
      if ('current_profile_version' in page) setCurrent({version:page.current_profile_version,recorded:page.current_recorded});
      setLoaded(true);
      if (before===undefined) {setFrom('');setTo('');}
    } catch { if(ticket===sequence.current&&context===readContextVersion()) withdraw('History unavailable. Refresh to recheck access and integrity.'); }
    finally {if(ticket===sequence.current)setBusy(false);}
  }
  useEffect(()=>{
    clear(); void load();
    const invalidate=()=>clear();
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    return ()=>{sequence.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);
      window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[workspaceId,resourceId,kind,refreshVersion]);

  const options=rows.flatMap(row=>{const ref=reference(row);return ref?[ref]:[];});
  const first=options.find(ref=>ref.revision_id===from);
  const second=options.find(ref=>ref.revision_id===to);
  async function inspect() {
    if(!second||kind!=='agent')return;
    const target=second, ticket=++sequence.current, context=readContextVersion();
    setBusy(true);setError('');setDiff(null);setDefinition(null);setDeps(null);
    try {
      const [profile,dependencies]=await Promise.all([
        api.agentProfileRevision(workspaceId,resourceId,target.revision_number),
        api.agentRevisionDependencies(workspaceId,resourceId,target.revision_number)]);
      if(ticket!==sequence.current||context!==readContextVersion())return;
      if(!belongs(profile,scope)||profile.revision_id!==target.revision_id||profile.content_sha256!==target.content_sha256||
         dependencies.agent_revision.revision_id!==target.revision_id||dependencies.agent_revision.content_sha256!==target.content_sha256||
         !belongs(dependencies.agent_revision,scope)||profile.revision_number!==target.revision_number||
         dependencies.agent_revision.revision_number!==target.revision_number||
         dependencies.resolution!=='current_not_historical_lock'||
         dependencies.items.some(item=>item.state==='unavailable'?item.revision!==null:
           item.state!=='active'||!item.revision||!belongs(item.revision,{workspaceId,kind:'skill',resourceId:item.slug})))
        throw Error('Revision changed');
      setDefinition(profile.definition);setDeps(dependencies);
    } catch {if(ticket===sequence.current&&context===readContextVersion())withdraw('Exact revision or dependencies unavailable. Refresh history.');}
    finally {if(ticket===sequence.current)setBusy(false);}
  }
  async function compare() {
    if(!first||!second||first.revision_id===second.revision_id)return;
    const left=first,right=second,ticket=++sequence.current,context=readContextVersion();
    setBusy(true);setError('');setDiff(null);setDefinition(null);setDeps(null);
    try {
      const result=kind==='agent'?await api.agentProfileDiff(workspaceId,resourceId,left.revision_number,right.revision_number):
        await api.skillResourceDiff(workspaceId,resourceId,left.revision_id,right.revision_id);
      if(ticket!==sequence.current||context!==readContextVersion())return;
      if(!belongs(result.from,scope)||!belongs(result.to,scope)||result.from.revision_id!==left.revision_id||
         result.to.revision_id!==right.revision_id||result.from.content_sha256!==left.content_sha256||
         result.to.content_sha256!==right.content_sha256||result.from.revision_number!==left.revision_number||
         result.to.revision_number!==right.revision_number)throw Error('Revision changed');
      setDiff(result);
    }catch{if(ticket===sequence.current&&context===readContextVersion())withdraw('Exact comparison unavailable. Refresh history.');}
    finally{if(ticket===sequence.current)setBusy(false);}
  }
  function change(setter:(value:string)=>void,value:string) {
    setter(value);setDiff(null);setDefinition(null);setDeps(null);setError('');
  }
  return <UiPanel className="resource-history" aria-label="Resource revision history">
    <h3>Version history</h3>
    <p>{kind==='agent'?'Recorded profile snapshots only. Model bindings, grants and live Knowledge policy remain separate.':'Existing immutable Skill revisions. Reading or comparing a revision does not activate it.'}</p>
    {current&&<p>Current profile v{current.version} · {current.recorded?'Recorded':'Not recorded; historical content is not inferred'}.</p>}
    <UiButton disabled={busy} onClick={()=>{clear();void load();}}>Refresh history</UiButton>
    {busy&&<p role="status">Reading recorded history…</p>}{error&&<p role="alert">{error}</p>}
    {loaded&&!rows.length&&<p>No recorded revisions in this scope.</p>}
    {!!rows.length&&<ul className="resource-history-list">{rows.map(row=>{
      const ref=reference(row);
      return <li key={row.revision_number}><strong>v{row.revision_number}</strong>{'current' in row&&row.current?' · current':''}
        {'active' in row&&row.active?' · active':''}{'reason' in row?' · '+row.reason.replaceAll('_',' '):''}
        {ref?<code dir="ltr">{ref.content_sha256}</code>:<span>Unavailable: integrity or evaluation rejected</span>}</li>;
    })}</ul>}
    {next!==null&&<UiButton disabled={busy} onClick={()=>void load(next)}>Load older revisions</UiButton>}
    {!!options.length&&<div className="resource-history-controls">
      <label>From revision<select disabled={busy} value={from} onChange={event=>change(setFrom,event.target.value)}>
        <option value="">Choose version</option>{options.map(ref=><option key={ref.revision_id} value={ref.revision_id}>v{ref.revision_number}</option>)}
      </select></label>
      <label>To revision<select disabled={busy} value={to} onChange={event=>change(setTo,event.target.value)}>
        <option value="">Choose version</option>{options.map(ref=><option key={ref.revision_id} value={ref.revision_id}>v{ref.revision_number}</option>)}
      </select></label>
      <UiButton disabled={busy||!first||!second||from===to} onClick={()=>void compare()}>Compare exact versions</UiButton>
      {kind==='agent'&&<UiButton disabled={busy||!second} onClick={()=>void inspect()}>Inspect selected version</UiButton>}
    </div>}
    {diff&&<section aria-label="Exact revision comparison"><h4>v{diff.from.revision_number} to v{diff.to.revision_number}</h4>
      {!diff.changes.length?<p>No profile content changes.</p>:diff.changes.map(change=><div key={change.field} className="resource-history-change">
        <h4>{change.field}</h4><div><span>Before</span><pre dir="auto">{display(change.before)}</pre></div>
        <div><span>After</span><pre dir="auto">{display(change.after)}</pre></div></div>)}</section>}
    {definition&&<section aria-label="Recorded profile definition"><h4>Exact profile definition</h4>
      {Object.entries(definition).map(([field,value])=><div key={field}><strong>{field}</strong><pre dir="auto">{display(value)}</pre></div>)}
      {deps&&<><h4>Current Skill resolution</h4><p>These are live pointers, not the historical dependency lock.</p>
        <ul className="resource-history-list">{deps.items.map(item=><li key={item.slug}><span dir="auto">{item.slug}</span> · {item.state}
          {item.revision&&<><span>v{item.revision.revision_number}</span><code>{item.revision.content_sha256}</code></>}</li>)}</ul></>}</section>}
  </UiPanel>;
}
