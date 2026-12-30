import { useEffect, useRef, useState, type MouseEvent } from 'react';
import {decisionIdentity} from './reviewEvidence';
import {useAccess} from './Access';
import {readContextVersion} from './pendingReads';
import { api, ApiError, type ReviewInbox as Inbox } from './api';
import { workspacePath } from './routes';
import { reviewLabel, reviewPath } from './reviewLinks';
import {Icon} from './ui/Icon';
import {UiSectionState} from './ui/Primitives';
import './ReviewInbox.css';
// Keep only the navigation anchor, never review data. A new workspace,
// identity or capability object must start with a fresh queue.
type ReturnAnchor = { workspaceId: string; context: number; offset: number; path: string; identity:string };
const returnAnchors = new WeakMap<object, ReturnAnchor>();
const pageSize = 100;

const effects: Record<string, string> = {
  functional_qa: 'Inspect the signed test results and record an independent QA decision for this revision.',
  plan: 'Approve the plan for internal work.',
  patch: 'Decide whether to accept the proposed code change.',
  execution: 'Review the recorded execution and its evidence.',
  task: 'Accept the task advice or request changes.',
};
export default function ReviewInbox({workspaceId,navigate}: {workspaceId:string;navigate:(path:string)=>void}) {
  const access=useAccess();
  const generation=useRef(0);
  const saved = access && returnAnchors.get(access);
  const returning = useRef(saved && saved.workspaceId === workspaceId && saved.context === readContextVersion()
    ? saved : null);
  const [offset,setOffset]=useState(returning.current?.offset ?? 0);
  const list = useRef<HTMLUListElement>(null);
  const summary = useRef<HTMLParagraphElement>(null);
  const [moved, setMoved] = useState(false);
  const pageFocus = useRef(false);
  function changePage(next: number) {
    pageFocus.current = true;
    returning.current = null;
    setMoved(false);
    setOffset(next);
  }
  const [data,setData]=useState<Inbox|null>(null),[error,setError]=useState(''),[forbidden,setForbidden]=useState(false),[revision,setRevision]=useState(0),[loading,setLoading]=useState(true);
  useEffect(()=>{
    const ticket=++generation.current, context=readContextVersion();
    const live=()=>ticket===generation.current&&context===readContextVersion();
    setError('');setForbidden(false);setData(null);setLoading(!!access);
    const invalidate=()=>{generation.current++;returning.current=null;pageFocus.current=false;setMoved(false);setData(null);setError('');setLoading(false);setOffset(0);};
    window.addEventListener('agentic_company:permissions-refresh',invalidate);
    window.addEventListener('agentic_company:session-expired',invalidate);
    if(access)void api.reviews(workspaceId,offset).then(value=>{
      if (!live()) return;
      if (value.offset !== offset || !Number.isSafeInteger(value.total) || value.total<0 ||
          value.items.length>pageSize || (value.items.length>0 && offset+value.items.length>value.total) ||
          value.truncated!==(offset+value.items.length<value.total) ||
          new Set(value.items.map(decisionIdentity)).size!==value.items.length) throw new Error('Review page changed.');
      if (offset > 0 && !value.items.length && value.total <= offset) {
        // The last item may have been decided while the queue was closed.
        // Re-read the last valid page without opening any other decision.
        pageFocus.current = true;
        setOffset(Math.max(0, Math.floor((value.total - 1) / pageSize) * pageSize));
        return;
      }
      setData(value);
    })
      .catch(e=>{if(live()){setData(null);setError(e instanceof Error?e.message:'Reviews unavailable');setForbidden(e instanceof ApiError&&[401,403].includes(e.status));}})
      .finally(()=>{if(live())setLoading(false);});
    return()=>{generation.current++;window.removeEventListener('agentic_company:permissions-refresh',invalidate);window.removeEventListener('agentic_company:session-expired',invalidate);};
  },[workspaceId,revision,offset,access]);
  useEffect(() => {
    if (!access || !data || data.offset !== offset || loading || error) return;
    const anchor = returning.current;
    if (!anchor && !pageFocus.current) return;
    const frame = window.requestAnimationFrame(() => {
      if (anchor && anchor.context !== readContextVersion()) return;
      const row = anchor && Array.from(list.current?.querySelectorAll('a.review-item') ?? [])
        .find(link => link.getAttribute('href') === anchor.path && link.getAttribute('data-decision')===anchor.identity);
      setMoved(!!anchor && !row);
      if (anchor) returnAnchors.delete(access);
      returning.current = null;
      pageFocus.current = false;
      const target = row instanceof HTMLElement ? row : summary.current;
      // A slow page load must not pull focus back from another control.
      const active=document.activeElement;
      if(active && active!==document.body && !active.closest('.review-pages'))return;
      target?.focus({preventScroll: true});
      target?.scrollIntoView({block: 'nearest'});
    });
    return () => window.cancelAnimationFrame(frame);
  }, [access, data, offset, loading, error]);
  const open=(path:string, identity?:string)=>(event:MouseEvent<HTMLAnchorElement>)=>{if(event.button===0&&!event.metaKey&&!event.ctrlKey&&!event.shiftKey&&!event.altKey){event.preventDefault();
      if (identity && access) returnAnchors.set(access, {workspaceId, context: readContextVersion(), offset, path, identity});
      navigate(path);}};
  if(!access)return <p role="status">Confirm workspace access to load decisions.</p>;
  return <section className="review-inbox" aria-label="Review inbox"><div className="section-heading"><div><h2>Awaiting decision</h2></div><button type="button" disabled={loading} onClick={()=>{setMoved(false);setRevision(v=>v+1);}}>Refresh reviews</button></div>
    {error&&<UiSectionState state={forbidden?'forbidden':'error'} onRetry={forbidden?undefined:()=>setRevision(v=>v+1)}/>}
    {loading&&<p role="status">Loading review requests…</p>}
    {data&&!loading&&!error&&<><p ref={summary} tabIndex={-1} role="status" className="review-inbox-count">{data.items.length ? `Showing ${data.offset + 1}–${data.offset + data.items.length} of ${data.total}` : `${data.total} awaiting decision`}</p>
      {moved && <p role="status">The previous revision is no longer on this page. Choose a request to inspect its current evidence.</p>}
      {!data.items.length&&!error&&offset===0&&<div className="review-inbox-empty"><span aria-hidden="true"><Icon name="review"/></span><h3>No decisions waiting</h3><p>When a plan or change needs your decision, it appears here with its evidence. This queue does not confirm QA or release readiness.</p><div><a href={workspacePath(workspaceId,'missions')} onClick={open(workspacePath(workspaceId,'missions'))}>View missions →</a><a href={workspacePath(workspaceId,'tasks')} onClick={open(workspacePath(workspaceId,'tasks'))}>View tasks</a></div></div>}
      {!!data.items.length && <ul ref={list} className="review-items">{data.items.map((item,i)=>{
        const path = reviewPath(workspaceId,item);
        const when = item.recorded_at && new Date(item.recorded_at);
        return <li key={item.kind + (item.review_id ?? item.task_id ?? item.mission_id + i)}>
          {data.items.some(row=>row.kind!==data.items[0].kind) && data.items[i-1]?.kind!==item.kind &&
            <h3 className="review-group-title">{reviewLabel(item.kind)}</h3>}
          <a className="review-item" href={path} data-decision={decisionIdentity(item)} onClick={open(path,decisionIdentity(item))}>
            <div className="review-item-meta"><span>{reviewLabel(item.kind)}</span>
              {when && !Number.isNaN(when.getTime()) && <time dateTime={item.recorded_at}>{item.kind === 'functional_qa' || item.kind === 'patch' ? 'Created' : 'Updated'} {when.toLocaleString([], {dateStyle:'medium', timeStyle:'short'})}</time>}
            </div>
            <strong dir="auto">{item.title}</strong>
            {item.kind === 'functional_qa' && <small>{item.state === 'functional_qa_failed' ? 'Tests failed' : item.state === 'functional_qa_ready_for_independent_review' ? 'Tests passed' : 'Check the signed result'}</small>}
            {effects[item.kind] && <p className="quiet">{effects[item.kind]} {item.kind!=='functional_qa'?'This decision does not certify functional QA or authorize release.':''}</p>}
            <small>Recorded state: {item.state.replaceAll('_',' ')}</small>
            <div className="review-item-meta">
              <span>{item.projects?.length ? item.projects.map(project => <bdi key={project.id}>{project.name}</bdi>)
                : item.projects ? 'No linked project' : 'Project details at destination'}</span>
              {item.task_version != null && <span>Task v{item.task_version}</span>}
              {item.qa_version != null && <span>QA v{item.qa_version}</span>}
              {item.evidence_sha256 && <code dir="ltr" title={item.evidence_sha256}>SHA-256 {item.evidence_sha256.slice(0,12)}…</code>}
            </div>
          </a>
        </li>;
      })}</ul>}
      {(data.offset > 0 || data.truncated) && <div className="review-pages">
        <button disabled={offset===0||data.offset!==offset} onClick={()=>changePage(Math.max(0,offset-pageSize))}>Previous reviews</button><button disabled={!data.truncated||data.offset!==offset} onClick={()=>changePage(offset+pageSize)}>Next reviews</button>
      </div>}</>}
  </section>;
}
