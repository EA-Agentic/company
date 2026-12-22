import {useEffect,useRef,useState} from 'react';
import {api,type ProtocolStudioSnapshot,type McpReadPreview,type McpServer} from './api';

function label(value:string){return value.replace(/_/g,' ');}

export default function ProtocolStudio({workspaceId,servers}:{workspaceId:string;servers:McpServer[]|null}){
  const [snapshot,setSnapshot]=useState<ProtocolStudioSnapshot|null>(null);
  const [selected,setSelected]=useState('');
  const [tool,setTool]=useState('');
  const [probe,setProbe]=useState<McpReadPreview|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const sequence=useRef(0);
  const inventorySequence=useRef(0);
  const [inventoryError,setInventoryError]=useState('');
  const active=useRef(false);
  const server=servers?.find(item=>item.id===selected);
  const pin=server?.catalog_sha256??'';
  const version=server?.version??0;
  useEffect(()=>{
    const id=++inventorySequence.current;
    sequence.current+=1;active.current=false;setBusy(false);setSelected('');setTool('');setProbe(null);setSnapshot(null);setError('');setInventoryError('');
    void api.protocolStudio(workspaceId).then(value=>{if(inventorySequence.current===id)setSnapshot(value);})
      .catch(cause=>{if(inventorySequence.current===id)setInventoryError(cause instanceof Error?cause.message:'Protocol inventory unavailable.');});
    return()=>{inventorySequence.current+=1;sequence.current+=1;active.current=false;};
  },[workspaceId]);
  useEffect(()=>{setProbe(null);setError('');sequence.current+=1;active.current=false;setBusy(false);},[selected,tool,pin,version]);
  async function preview(){
    if(!server||!server.catalog_sha256||!tool||active.current)return;
    const id=++sequence.current;
    active.current=true;setBusy(true);setError('');setProbe(null);
    try{
      const result=await api.previewMcpRead(workspaceId,server,tool);
      if(sequence.current===id)setProbe(result);
    }catch(cause){if(sequence.current===id)setError(cause instanceof Error?cause.message:'Read preview unavailable.');}
    finally{if(sequence.current===id){active.current=false;setBusy(false);}}
  }
  return <section aria-label="Protocol Studio" className="workspace-administration">
    <h3>Protocol Studio</h3>
    <p className="quiet">Source capability inventory, not live conformance. The preview does not call an endpoint or authorize execution.</p>
    {inventoryError&&<p role="alert">{inventoryError}</p>}
    {!snapshot&&!inventoryError&&<p role="status">Protocol inventory not loaded.</p>}
    {snapshot&&<>
      <p>Separate service audience: {snapshot.service_audience_configured?'configured':'not configured'}</p>
      <ul className="workspace-audit-list protocol-profiles">{snapshot.profiles.map(item=><li key={item.protocol}>
        <strong>{item.protocol}{item.version?' · '+item.version:''}</strong>
        <p>Source: {label(item.source_profile)}</p><p>Conformance: {label(item.conformance)}</p>
        <small>{label(item.configuration_requirement)}</small>
        {item.configuration_state&&<p>
          Configuration: {item.configuration_state==='invalid'?'invalid configuration':item.configuration_state}
          {item.configured_count!=null&&` · ${item.configured_count} workspace binding(s)`}
        </p>}
      </li>)}</ul>
      {snapshot.observations&&<p>
        Quarantined A2A peer observations: {snapshot.observations.a2a_peer.quarantined_count}.
        {snapshot.observations.a2a_peer.last_observed_at&&<> Latest observation: <time dateTime={snapshot.observations.a2a_peer.last_observed_at}>{snapshot.observations.a2a_peer.last_observed_at}</time>.</>}
        {' '}Native completion remains unverified.
      </p>}
    </>}
    <h4>Exact MCP read preview</h4>
    <label>Saved server <select value={selected} onChange={event=>{setSelected(event.target.value);setTool('');}}>
      <option value="">Select a saved catalog</option>
      {(servers??[]).filter(item=>item.catalog_sha256).map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    <label>Tool <select value={tool} disabled={!server} onChange={event=>setTool(event.target.value)}>
      <option value="">Select a tool</option>
      {server?.tools.map(item=><option key={item.name} value={item.name}>{item.name}</option>)}
    </select></label>
    <button type="button" disabled={busy||!server?.enabled||!server?.approved||!pin||!tool} onClick={()=>void preview()}>Preview eligibility</button>
    {error&&<p role="alert">{error}</p>}
    {probe&&<div role="status"><p>Exact operator-classified read. A native Agent grant and Run admission are still required.</p>
      <small>Catalog SHA-256: <code>{probe.target.catalog_sha256}</code></small>
      <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(probe,null,2)}</pre>
    </div>}
  </section>;
}
