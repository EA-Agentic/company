import {useEffect,useRef,useState} from 'react';
import {api,ApiError,type McpServer} from './api';
import {useAccess} from './Access';
import './WorkspaceAdministration.css';
import ProtocolStudio from './ProtocolStudio';

export default function McpServers({workspaceId}:{workspaceId:string}) {
  const access=useAccess();
  const [open,setOpen]=useState(false);
  if(!access?.manage)return null;
  return <details className="settings-disclosure" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>MCP servers</summary>
    {open&&<Registry workspaceId={workspaceId}/>}
  </details>;
}

function Registry({workspaceId}:{workspaceId:string}) {
  const [servers,setServers]=useState<McpServer[]|null>(null);
  const [name,setName]=useState('');
  const [endpoint,setEndpoint]=useState('');
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const ticket=useRef(0);
  const submitting=useRef(false);
  async function load(){
    const id=++ticket.current;
    setNotice('');
    setError('');
    setLoading(true);
    try{const rows=await api.mcpServers(workspaceId);if(id===ticket.current)setServers(rows);}
    catch(cause){if(id===ticket.current)setError(cause instanceof Error?cause.message:'MCP servers could not be loaded.');}
    finally{if(id===ticket.current)setLoading(false);}
  }
  useEffect(()=>{void load();return()=>{ticket.current+=1;};},[workspaceId]);
  async function change(action:'register'|'discover'|'toggle',submit:()=>Promise<McpServer>){
    if(submitting.current||loading)return;
    submitting.current=true;
    setBusy(true);
    setError('');
    setNotice('');
    const id=ticket.current;
    try{
      const server=await submit();
      if(ticket.current!==id)return;
      if(action==='register'){setName('');setEndpoint('');}
      setServers(current=>[...(current??[]).filter(row=>row.id!==server.id),server].sort((a,b)=>a.name.localeCompare(b.name)));
      const before=servers?.find(row=>row.id===server.id);
      const oldTools=new Map(before?.tools.map(tool=>[tool.name,JSON.stringify(tool)] as const)??[]);
      const newTools=new Map(server.tools.map(tool=>[tool.name,JSON.stringify(tool)] as const));
      const added=[...newTools.keys()].filter(name=>!oldTools.has(name)).length;
      const removed=[...oldTools.keys()].filter(name=>!newTools.has(name)).length;
      const changed=[...newTools.keys()].filter(name=>oldTools.has(name)&&oldTools.get(name)!==newTools.get(name)).length;
      setNotice(action==='discover'?`Catalog saved for ${server.name}: ${added} added, ${removed} removed, ${changed} changed.`
        : action==='register'?`Registered ${server.name}. Use Discover tools to load its catalog.`
        : `${server.name} ${server.enabled?'enabled':'disabled'}.`);
    }catch(cause){
      if(ticket.current!==id)return;
      if(cause instanceof ApiError&&cause.status===409&&action!=='register'){
        setError('The registration changed. Refresh the list and check the current state before retrying.');
      }else if(cause instanceof ApiError&&cause.status===502&&action==='discover'){
        setError('Discovery failed. Check the explicitly approved JSON transport profile for MCP 2025-11-25. Any saved catalog remains available.');
      }else setError(cause instanceof Error?cause.message:'MCP request failed.');
    }finally{
      submitting.current=false;
      if(ticket.current===id)setBusy(false);
    }
  }
  const unavailable=busy||loading;
  return <div className="workspace-administration">
    <div className="workspace-admin-toolbar"><button type="button" disabled={unavailable} onClick={()=>void load()}>Refresh</button></div>
    <p className="quiet">Register an operator-approved HTTPS endpoint to inspect its tool catalog. Only explicitly classified argument-free reads with a current native grant and Run admission can execute.</p>
    <p className="quiet">The host operator adds the exact endpoint to <code>AGENTIC_COMPANY_APPROVED_MCP_URLS</code> before registration.</p>
    {error&&<p role="alert">{error}</p>}
    {notice&&<p role="status" dir="auto">{notice}</p>}
    <form className="workspace-member-form" onSubmit={event=>{
      event.preventDefault();if(name.trim()&&endpoint.trim())void change('register',()=>api.addMcpServer(workspaceId,name.trim(),endpoint.trim()));
    }}>
      <label>MCP endpoint <input type="url" value={endpoint} required maxLength={500} onChange={event=>setEndpoint(event.target.value)}/></label>
      <label>Server name <input dir="auto" value={name} required minLength={2} maxLength={120} onChange={event=>setName(event.target.value)}/></label>
      <button type="submit" disabled={unavailable||servers===null}>Register server</button>
    </form>
    <ProtocolStudio workspaceId={workspaceId} servers={servers}/>
    {servers===null&&!error&&<p role="status">Loading MCP servers…</p>}
    {servers?.length===0&&<p>No registered MCP servers.</p>}
    {!!servers?.length&&<ul className="workspace-audit-list">{servers.map(server=><li key={server.id}>
      <strong dir="auto">{server.name}</strong><small>{server.endpoint}</small>
      <p>{server.approved?(server.enabled?'Discovery enabled':'Discovery disabled'):'Endpoint approval required'} · Revision {server.version}</p>
      <div className="workspace-member-actions">
        <button type="button" disabled={unavailable||!server.enabled||!server.approved} onClick={()=>void change('discover',()=>api.discoverMcpTools(workspaceId,server))}>{server.catalog_sha256?'Refresh catalog':'Discover tools'}</button>
        <button type="button" disabled={unavailable||(!server.enabled&&!server.approved)} onClick={()=>void change('toggle',()=>api.setMcpState(workspaceId,server))}>{server.enabled?'Disable server':'Enable server'}</button>
      </div>
      {server.catalog_sha256&&<details><summary>Saved catalog ({server.tools.length} {server.tools.length===1?'tool':'tools'})</summary>
        {(!server.enabled||!server.approved)&&<p className="quiet">Last saved catalog. Discovery is unavailable for this registration.</p>}
        <small>SHA-256 <code>{server.catalog_sha256}</code></small>
        <ul>{server.tools.map(tool=><li key={tool.name}><strong>{tool.name}</strong><p dir="auto">{tool.description}</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(tool.input_schema,null,2)}</pre></li>)}</ul>
      </details>}
    </li>)}</ul>}
  </div>;
}
