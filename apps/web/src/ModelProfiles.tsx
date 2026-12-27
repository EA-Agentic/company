import { useEffect, useRef, useState } from 'react';
import { ActionButton, ActionForm } from './Access';
import { api, type DiscoveredModel, type ModelConnection, type ModelProfile } from './api';
import AgentModelBinding from './AgentModelBinding';
import ModelPricePolicy from './ModelPricePolicy';
import ModelCapacityPolicy from './ModelCapacityPolicy';
import './ModelProfiles.css';

export default function ModelProfiles({workspaceId, connection}: {workspaceId: string; connection: ModelConnection}) {
  const [items, setItems] = useState<ModelProfile[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [modelId, setModelId] = useState('');
  const [reasoning, setReasoning] = useState('medium');
  const [timeout, setTimeoutValue] = useState(60);
  const [toolCalling, setToolCalling] = useState(true);
  const [structuredOutput, setStructuredOutput] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [editing, setEditing] = useState<ModelProfile | null>(null);
  const [creating,setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [discovered, setDiscovered] = useState<DiscoveredModel[] | null>(null);
  const requestId = useRef(crypto.randomUUID());
  const generation = useRef(0);
  const requestVersion = useRef<number | null>(null);

  async function refresh(after?: string) {
    const ticket = ++generation.current;
    try {
      const page = await api.modelProfiles(workspaceId, connection.id, after);
      if (ticket !== generation.current) return;
      setItems(existing => after ? [...existing, ...page.items.filter(item => !existing.some(row => row.id === item.id))] : page.items);
      setCursor(page.next_cursor); setError(null);
    } catch (cause) {if (ticket === generation.current) {setItems([]);setCursor(null);setError(cause instanceof Error ? cause.message : 'Unable to load models.');}}
    finally {if (ticket === generation.current) setLoading(false);}
  }
  useEffect(() => {void refresh(); return () => {generation.current++;};}, [workspaceId, connection.id]);
  useEffect(() => {setDiscovered(null);}, [connection.id, connection.version]);
  async function discover() {
    if (busy || !connection.enabled) return;
    setBusy(true); setError(null);
    try {const result=await api.discoverModels(workspaceId,connection.id,connection.version);setDiscovered(result.items);}
    catch (cause) {setError(cause instanceof Error?cause.message:'Unable to discover models.');}
    finally {setBusy(false);}
  }
  const invalidRegistration = name.trim().length < 2 || !modelId.trim();
  async function create() {
    if (busy || !connection.enabled || invalidRegistration) return;
    setBusy(true); setAttempted(true); setError(null);
    if (requestVersion.current === null) requestVersion.current = connection.version;
    try {
      const saved = await api.createModelProfile(workspaceId, connection.id, {request_id:requestId.current,
        expected_connection_version:requestVersion.current, name:name.trim(), model_id:modelId.trim(),
        reasoning_effort:reasoning, timeout_seconds:timeout, tool_calling_enabled:toolCalling, structured_output_enabled:structuredOutput});
      setItems(existing => [saved, ...existing.filter(item => item.id !== saved.id)]);
      setDiscovered(existing => existing?.map(item => item.model_id === saved.model_id ? {...item,registered:true} : item) ?? null);
      setName(''); setModelId(''); setReasoning('medium'); setTimeoutValue(60); setToolCalling(true); setStructuredOutput(false);
      requestId.current=crypto.randomUUID(); requestVersion.current=null; setAttempted(false);setCreating(false);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to register model.');}
    finally {setBusy(false);}
  }
  async function toggle(item: ModelProfile) {
    if (busy) return;
    setBusy(true); setError(null);
    try {
      const updated = await api.setModelProfileEnabled(workspaceId, connection.id, item.id, item.version, connection.version, !item.enabled);
      setItems(existing => existing.map(row => row.id === updated.id ? updated : row));
      setEditing(null);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to update model.');}
    finally {setBusy(false);}
  }
  async function saveEdit() {
    if (!editing || busy || !connection.enabled || editing.name.trim().length < 2) return;
    setBusy(true); setError(null);
    try {
      const updated = await api.updateModelProfile(workspaceId, connection.id, editing.id, {expected_version:editing.version,
        expected_connection_version:connection.version, name:editing.name.trim(), reasoning_effort:editing.reasoning_effort,
        timeout_seconds:editing.timeout_seconds,
        ...(editing.connection_version_at_registration === connection.version ? {
          image_input_enabled:editing.image_input_enabled,
          tool_calling_enabled:editing.tool_calling_enabled,
          structured_output_enabled:editing.structured_output_enabled,
          response_model_id:editing.response_model_id?.trim() || null
        } : {})});
      setItems(existing => existing.map(row => row.id === updated.id ? updated : row)); setEditing(null);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to update model.');}
    finally {setBusy(false);}
  }
  async function reconfirm(item: ModelProfile) {
    if (busy || !connection.enabled || !item.enabled || !window.confirm(
      'Use this profile with the current connection? Confirm rates, capacity, and any model compatibility settings again.')) return;
    setBusy(true); setError(null);
    try {
      const saved = await api.reconfirmModelProfile(workspaceId, connection.id, item.id, item.version, connection.version);
      setItems(rows => rows.map(row => row.id === saved.id ? saved : row));
      setEditing(null);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to confirm the connection.');}
    finally {setBusy(false);}
  }
  return <section className="model-profiles" aria-label={'Models for ' + connection.name}>
    <p>Enter model IDs or request a list from this provider. Availability, reasoning support and execution have not been checked.</p>
    <div className="model-profile-toolbar"><ActionButton permission="manage" type="button" disabled={busy || attempted || !connection.enabled} onClick={()=>void discover()}>{busy?'Working…':'Find provider models'}</ActionButton>
      <ActionButton permission="manage" type="button" disabled={busy||attempted||!connection.enabled} onClick={()=>setCreating(value=>!value)}>{creating?'Cancel':'＋ Add model'}</ActionButton></div>
    {discovered && <div className="model-discovery"><p>Provider-reported list; a listed model has not been tested. Select one to fill the form below.</p>
      {!discovered.length ? <p>No usable model IDs were returned.</p> : <ul>{discovered.map(item=><li key={item.model_id}>
        <div className="model-discovery-details"><code>{item.model_id}</code>
          {(item.reported_context_tokens !== null || item.reported_max_output_tokens !== null) &&
            <small>Provider reports: {item.reported_context_tokens?.toLocaleString() ?? 'unknown'} context tokens · {item.reported_max_output_tokens?.toLocaleString() ?? 'unknown'} maximum output tokens</small>}
          {(item.reported_vision !== null || item.reported_tools !== null || item.reported_reasoning !== null) &&
            <small>Provider reports: vision {item.reported_vision === null ? 'unknown' : item.reported_vision ? 'yes' : 'no'} · tools {item.reported_tools === null ? 'unknown' : item.reported_tools ? 'yes' : 'no'} · reasoning {item.reported_reasoning === null ? 'unknown' : item.reported_reasoning ? 'yes' : 'no'}</small>}
        </div>{item.registered ? ' · already registered' :
        <ActionButton permission="manage" type="button" disabled={busy || attempted || !connection.enabled} onClick={()=>{setModelId(item.model_id);setName(('Model '+item.model_id).slice(0,120));setCreating(true);}}>Use model ID</ActionButton>}</li>)}</ul>}
    </div>}
    {creating&&<ActionForm permission="manage" className="model-profile-form" onSubmit={event => {event.preventDefault(); void create();}}>
      <label>Model name <input dir="auto" required minLength={2} maxLength={120} value={name} disabled={attempted || !connection.enabled} onChange={event => setName(event.target.value)}/></label>
      <label>Model ID <input dir="ltr" spellCheck={false} required maxLength={200} value={modelId} disabled={attempted || !connection.enabled} placeholder="provider/model-id" onChange={event => setModelId(event.target.value)}/></label>
      <label>Reasoning effort <select value={reasoning} disabled={attempted || !connection.enabled} onChange={event => setReasoning(event.target.value)}>
        <option value="none">None</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="xhigh">Extra high</option>
      </select></label>
      <label>Timeout in seconds <input type="number" required min={5} max={300} value={timeout} disabled={attempted || !connection.enabled} onChange={event => setTimeoutValue(Number(event.target.value))}/></label>
      {invalidRegistration && <small role="status">Enter a model name of at least two characters and a model ID. Leading and trailing spaces are ignored.</small>}
      <ActionButton permission="manage" type="submit" disabled={busy || !connection.enabled || invalidRegistration}>{busy ? 'Saving…' : attempted ? 'Retry same request' : 'Register model'}</ActionButton>
    </ActionForm>}
    {attempted && !busy && <p>Refresh the list before retrying. <button type="button" onClick={() => {requestId.current=crypto.randomUUID(); requestVersion.current=null; setAttempted(false);}}>Start a new request</button></p>}
    {error && <p role="alert">{error} <button type="button" onClick={() => void refresh()}>Refresh models</button></p>}
    {loading ? <p role="status">Loading models…</p> : !items.length && !error ? <p>No models registered.</p> :
      <ul className="model-profile-list">{items.map(item => <li key={item.id}><strong>{item.name}</strong><p>{item.model_id}</p>
        <small>{item.enabled ? 'Enabled' : 'Disabled'} · {item.reasoning_effort} · {item.availability.replaceAll('_',' ')} · {item.execution_available?'execution available':'execution unavailable'}</small>
        {item.connection_version_at_registration !== connection.version && <p>
          Confirm this profile after the connection change.{' '}
          <ActionButton permission="manage" type="button" disabled={busy || !connection.enabled || !item.enabled}
            onClick={() => void reconfirm(item)}>Confirm current connection</ActionButton>
        </p>}
        <BindingDetails workspaceId={workspaceId} model={item} connection={connection}/>
        <PriceDetails key={`price-${item.connection_version_at_registration}`} workspaceId={workspaceId} model={item} connection={connection}/>
        <CapacityDetails key={`capacity-${item.connection_version_at_registration}`} workspaceId={workspaceId} model={item} connection={connection}/>
        <ActionButton permission="manage" type="button" disabled={busy || (!item.enabled && !connection.enabled)} onClick={() => void toggle(item)}>{item.enabled ? 'Disable model' : 'Enable model'}</ActionButton>
        {item.enabled && connection.enabled && editing?.id !== item.id && <ActionButton permission="manage" type="button" disabled={busy} onClick={() => setEditing(item)}>Edit model</ActionButton>}
        {editing?.id === item.id && <ActionForm permission="manage" onSubmit={event => {event.preventDefault(); void saveEdit();}}>
          <label>Edit model name <input dir="auto" required minLength={2} maxLength={120} value={editing.name} onChange={event => setEditing({...editing,name:event.target.value})}/></label>
          <label>Edit reasoning effort <select value={editing.reasoning_effort} onChange={event => setEditing({...editing,reasoning_effort:event.target.value})}>
            <option value="none">None</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="xhigh">Extra high</option>
          </select></label>
          <label>Edit timeout in seconds <input type="number" required min={5} max={300} value={editing.timeout_seconds} onChange={event => setEditing({...editing,timeout_seconds:Number(event.target.value)})}/></label>
          {item.connection_version_at_registration === connection.version && <details>
            <summary>Model compatibility</summary>
            <p>Verify compatibility with this provider before enabling these options.</p>
            <label className="model-compatibility-checkbox"><input type="checkbox" checked={editing.image_input_enabled ?? false}
              onChange={event => setEditing({...editing,image_input_enabled:event.target.checked})}/>
              Allow approved Assistant image inputs</label>
            <label className="model-compatibility-checkbox"><input type="checkbox" checked={editing.tool_calling_enabled ?? false} onChange={event=>setEditing({...editing,tool_calling_enabled:event.target.checked})}/>This profile supports tool calling</label>
            <label className="model-compatibility-checkbox"><input type="checkbox" checked={editing.structured_output_enabled ?? false} onChange={event=>setEditing({...editing,structured_output_enabled:event.target.checked})}/>This profile supports structured output</label>
            <label>Alternate model ID reported in responses <input dir="ltr" spellCheck={false} maxLength={200}
              value={editing.response_model_id ?? ''} placeholder="Optional"
              onChange={event => setEditing({...editing,response_model_id:event.target.value})}/></label>
          </details>}
          <label className="model-compatibility-checkbox"><input type="checkbox" checked={toolCalling} disabled={attempted || !connection.enabled} onChange={event=>setToolCalling(event.target.checked)}/>This profile supports tool calling</label>
       <label className="model-compatibility-checkbox"><input type="checkbox" checked={structuredOutput} disabled={attempted || !connection.enabled} onChange={event=>setStructuredOutput(event.target.checked)}/>This profile supports structured output</label>
       {editing.name.trim().length < 2 && <small role="status">Enter at least two characters after trimming spaces.</small>}
       <ActionButton permission="manage" type="submit" disabled={busy || !connection.enabled || editing.name.trim().length < 2}>Save model</ActionButton><button type="button" disabled={busy} onClick={() => setEditing(null)}>Cancel</button>
        </ActionForm>}
      </li>)}</ul>}
    {cursor && <button type="button" onClick={() => void refresh(cursor)}>Load more models</button>}
  </section>;
}

function BindingDetails({workspaceId, model, connection}: {workspaceId: string; model: ModelProfile; connection: ModelConnection}) {
  const [open, setOpen] = useState(false);
  return <details onToggle={event => setOpen(event.currentTarget.open)}><summary>Assign to an Agent</summary>
    {open && <AgentModelBinding workspaceId={workspaceId} model={model} connection={connection}/>}</details>;
}

function PriceDetails({workspaceId, model, connection}: {workspaceId: string; model: ModelProfile; connection: ModelConnection}) {
  const [open, setOpen] = useState(false);
  return <details onToggle={event => setOpen(event.currentTarget.open)}><summary>Configure token pricing</summary>
    {open && <ModelPricePolicy workspaceId={workspaceId} model={model} connection={connection}/>}</details>;
}

function CapacityDetails({workspaceId, model, connection}: {workspaceId: string; model: ModelProfile; connection: ModelConnection}) {
  const [open, setOpen] = useState(false);
  return <details onToggle={event => setOpen(event.currentTarget.open)}><summary>Confirm model limits</summary>
    {open && <ModelCapacityPolicy workspaceId={workspaceId} model={model} connection={connection}/>}</details>;
}
