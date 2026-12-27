import {useEffect, useRef, useState} from 'react';
import {api, type ContextPreview, type KnowledgeHit, type MemoryHit, type SelectedReferences} from './api';

export default function RunReferencePicker({workspaceId,conversationId,projectScoped,onChange,onPendingChange}:{
  workspaceId:string;conversationId:string;projectScoped:boolean;
  onChange:(value:SelectedReferences|null)=>void;onPendingChange:(value:boolean)=>void;
}){
  const [query,setQuery]=useState('');
  const [kind,setKind]=useState<'knowledge'|'memory'>('knowledge');
  const [results,setResults]=useState<{knowledge:KnowledgeHit[];memory:MemoryHit[]}>({knowledge:[],memory:[]});
  const [selected,setSelected]=useState<SelectedReferences>({knowledge:[],memory:[]});
  const [preview,setPreview]=useState<ContextPreview|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  const [searched,setSearched]=useState(false);
  const [error,setError]=useState('');
  const ticket=useRef(0);
  useEffect(()=>()=>{ticket.current++;},[]);

  function change(next:SelectedReferences){
    ticket.current++;setSelected(next);setPreview(null);setConfirmed(false);onChange(null);
    onPendingChange(next.knowledge.length+next.memory.length>0);
  }
  function toggleKnowledge(hit:KnowledgeHit){
    const exists=selected.knowledge.some(item=>item.source_id===hit.source_id);
    if(!exists&&selected.knowledge.length>=5)return;
    change({...selected,knowledge:exists?selected.knowledge.filter(item=>item.source_id!==hit.source_id):[...selected.knowledge,hit]});
  }
  function toggleMemory(hit:MemoryHit){
    const exists=selected.memory.some(item=>item.record_id===hit.record_id);
    if(!exists&&selected.memory.length>=5)return;
    change({...selected,memory:exists?selected.memory.filter(item=>item.record_id!==hit.record_id):[...selected.memory,hit]});
  }
  async function search(){
    if(!query.trim())return;
    const current=++ticket.current;setBusy(true);setError('');setSearched(false);setResults({knowledge:[],memory:[]});
    try {
      if(kind==='knowledge'){
        const result=await api.searchConversationKnowledge(workspaceId,conversationId,query.trim());
        if(current===ticket.current)setResults({knowledge:result.items,memory:[]});
      }else{
        const result=await api.searchMemory(workspaceId,query.trim());
        if(current===ticket.current)setResults({knowledge:[],memory:result.items});
      }
    }catch{if(current===ticket.current)setError('Reference search failed. Refresh and try again.');}
    finally{if(current===ticket.current){setBusy(false);setSearched(true);}}
  }
  async function inspect(){
    if(!selected.knowledge.length&&!selected.memory.length)return;
    const current=++ticket.current;setBusy(true);setError('');setPreview(null);setConfirmed(false);onChange(null);
    try {const result=await api.previewConversationReferences(workspaceId,conversationId,selected);
      if(current===ticket.current)setPreview(result);}
    catch{if(current===ticket.current)setError('A selected reference changed or is unavailable. Search and select again.');}
    finally{if(current===ticket.current)setBusy(false);}
  }
  return <details className="conversation-task-draft"><summary>{projectScoped?'Add selected knowledge':'Add selected knowledge or memory'}</summary>
    <p>Optional. Search, review the exact text, then explicitly approve sending it to the configured model. References may contain private Workspace data.</p>
    <form onSubmit={event=>{event.preventDefault();void search();}}>
      {!projectScoped&&<label>Reference type<select value={kind} disabled={busy} onChange={event=>{ticket.current++;setKind(event.target.value as 'knowledge'|'memory');setSearched(false);setResults({knowledge:[],memory:[]});}}><option value="knowledge">Knowledge</option><option value="memory">Memory</option></select></label>}
      <label>Search phrase<input dir="auto" required maxLength={120} value={query} onChange={event=>setQuery(event.target.value)}/></label>
      <button type="submit" disabled={busy||!query.trim()}>Find references</button>
    </form>
    {error&&<p role="alert">{error}</p>}
    {searched&&!busy&&!error&&results.knowledge.length===0&&results.memory.length===0&&<p role="status">No available references match.</p>}
    {results.knowledge.length>0&&<ul>{results.knowledge.map(hit=><li key={hit.source_id}><button type="button" aria-pressed={selected.knowledge.some(item=>item.source_id===hit.source_id)} onClick={()=>toggleKnowledge(hit)}>{selected.knowledge.some(item=>item.source_id===hit.source_id)?'Remove':'Select'} {hit.source_title} · v{hit.revision}</button> {hit.quote}</li>)}</ul>}
    {results.memory.length>0&&<ul>{results.memory.map(hit=><li key={hit.record_id}><button type="button" aria-pressed={selected.memory.some(item=>item.record_id===hit.record_id)} onClick={()=>toggleMemory(hit)}>{selected.memory.some(item=>item.record_id===hit.record_id)?'Remove':'Select'} {hit.kind} · v{hit.revision} · {hit.confidence_basis==='model_suggested'?'model suggestion':'self reported'}</button> {hit.snippet}</li>)}</ul>}
    {(selected.knowledge.length>0||selected.memory.length>0)&&<><p>Selected: {selected.knowledge.length} knowledge, {selected.memory.length} memory.</p>
      <button type="button" disabled={busy} onClick={()=>void inspect()}>Review selected text</button></>}
    {preview&&<><p>Exact text to send, if you approve:</p>
      <ul>{preview.items.map((item,index)=><li key={index}><strong>{item.kind} · revision {item.revision}</strong><pre>{item.text}</pre></li>)}</ul>
      <label><input type="checkbox" checked={confirmed} onChange={event=>{setConfirmed(event.target.checked);onChange(event.target.checked?selected:null);}}/> I approve sending these selected references with this response request.</label></>}
  </details>;
}
