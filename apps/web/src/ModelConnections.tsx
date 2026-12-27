import { useEffect, useRef, useState } from 'react';
import { ActionButton, ActionForm, useAccess } from './Access';
import { api, type ModelConnection } from './api';
import ModelProfiles from './ModelProfiles';
import ModelBudgetPolicy from './ModelBudgetPolicy';
import { useLinkedSection } from './useLinkedSection';
import { workspacePath } from './routes';
import './ModelConnections.css';

export default function ModelConnections({workspaceId}: {workspaceId: string}) {
  useLinkedSection('model-', true, workspaceId);
  const [budgetOpen, setBudgetOpen] = useState(window.location.hash === '#model-budget');
  const access = useAccess();
  const [items, setItems] = useState<ModelConnection[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [kind, setKind] = useState('nine_router');
  const [url, setUrl] = useState('');
  const [key, setKey] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<ModelConnection | null>(null);
  const [creating, setCreating] = useState(false);
  const [replacementKey, setReplacementKey] = useState('');
  const [openModels, setOpenModels] = useState<Set<string>>(() => new Set());
  const requestId = useRef(crypto.randomUUID());
  const generation = useRef(0);

  async function refresh() {
    const ticket = ++generation.current; setLoading(true);
    try { const result = await api.modelConnections(workspaceId); if (ticket === generation.current) {setItems(result); setError(null);} }
    catch (cause) { if (ticket === generation.current) {setItems([]);setOpenModels(new Set());setError(cause instanceof Error ? cause.message : 'Unable to load connections.');} }
    finally { if (ticket === generation.current) setLoading(false); }
  }
  useEffect(() => {
    if (access?.manage) void refresh();
    return () => {generation.current++;};
  }, [workspaceId, access?.manage]);
  if (!access?.manage) return null;
  async function create() {
    if (busy) return;
    setBusy(true); setAttempted(true); setError(null);
    try {
      const saved = await api.createModelConnection(workspaceId, {request_id: requestId.current, name: name.trim(),
        provider_kind: kind, transport: 'openai_chat', base_url: url.trim(), api_key: key});
      setItems(existing => [saved, ...existing.filter(item => item.id !== saved.id)]);
      setName(''); setUrl(''); setKey(''); requestId.current = crypto.randomUUID(); setAttempted(false); setCreating(false);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to save connection.');}
    finally {setBusy(false);}
  }
  async function setEnabled(item: ModelConnection) {
    if (busy) return;
    setBusy(true); setError(null);
    try {
      const saved = await api.setModelConnectionEnabled(workspaceId, item.id, item.version, !item.enabled);
      setItems(existing => existing.map(row => row.id === saved.id ? saved : row));
      setEditing(null); setReplacementKey('');
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to update connection.');}
    finally {setBusy(false);}
  }
  async function saveReplacement() {
    if (!editing || busy) return;
    setBusy(true); setError(null);
    try {
      const saved = await api.replaceModelConnection(workspaceId, editing.id, {expected_version: editing.version,
        name: editing.name.trim(), provider_kind: editing.provider_kind, transport: editing.transport,
        base_url: editing.base_url.trim(), api_key: replacementKey});
      setItems(existing => existing.map(item => item.id === saved.id ? saved : item));
      setReplacementKey(''); setEditing(null);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Unable to replace connection.');}
    finally {setBusy(false);}
  }
  return <section className="model-connections" id="model-settings" tabIndex={-1} aria-labelledby="model-connections-heading">
    <div className="model-connections-heading"><div><h3 id="model-connections-heading">Model connections</h3>
      <p>Manage providers for this workspace. Saved keys are write-only; availability must be checked separately.</p></div>
      <ActionButton permission="manage" type="button" disabled={busy||attempted} onClick={()=>setCreating(value=>!value)}>{creating?'Cancel':'＋ Add connection'}</ActionButton>
    </div>
    {!loading&&!error&&items.length>0&&<p role="status" className="model-connection-summary">
      {items.length} saved {items.length===1?'connection':'connections'}. Open its models to check the profile and Agent assignment.
      {' '}<a href={workspacePath(workspaceId,'team')}>Agent profiles</a>
      {' · '}<a href="#model-budget" onClick={() => setBudgetOpen(true)}>Workspace model budget</a>
    </p>}
    {creating&&<ActionForm permission="manage" className="model-connection-form" onSubmit={event => {event.preventDefault(); void create();}}>
      <label>Connection name <input dir="auto" required minLength={2} maxLength={120} value={name} disabled={attempted} onChange={event => setName(event.target.value)}/></label>
      <label>Provider type <select value={kind} disabled={attempted} onChange={event => setKind(event.target.value)}>
        <option value="nine_router">9Router</option><option value="openai_compatible">OpenAI compatible</option>
      </select></label>
      <label>Base URL <input type="url" required maxLength={500} placeholder="https://example.com/v1" value={url} disabled={attempted} onChange={event => setUrl(event.target.value)}/></label>
      <label>API key <input type="password" required autoComplete="off" maxLength={4096} value={key} disabled={attempted} onChange={event => setKey(event.target.value)}/></label>
      <ActionButton permission="manage" type="submit" disabled={busy}>{busy ? 'Saving…' : attempted ? 'Retry same request' : 'Save connection'}</ActionButton>
    </ActionForm>}
    {attempted && !busy && <p>Refresh the list before retrying. The same request ID prevents duplicates. <button type="button" onClick={() => {requestId.current=crypto.randomUUID(); setAttempted(false);}}>Start a new request</button></p>}
    {error && <p role="alert">{error} <button type="button" onClick={() => void refresh()}>Refresh connections</button></p>}
    {loading ? <p role="status">Loading connections…</p> : error ? null : !items.length ? <p className="model-connections-empty">No connections yet. Add a provider to configure models for this workspace.</p> :
      <ul className="model-connection-list">{items.map(item => <li key={item.id}>
        <div className="model-connection-top"><div><strong>{item.name}</strong><span>{item.provider_kind === 'nine_router' ? '9Router' : 'OpenAI compatible'}</span></div><span className={item.enabled?'model-connection-enabled':'model-connection-disabled'}>{item.enabled?'Enabled':'Disabled'}</span></div>
        <dl className="model-readiness">
          <div><dt>Credential</dt><dd>{item.credential_saved?'Saved':'Missing'}</dd></div>
          <div><dt>Provider connectivity</dt><dd>{item.connectivity === 'not_checked' ? 'Not checked' : item.connectivity.replaceAll('_',' ')}</dd></div>
        </dl>
        <details className="technical-details"><summary>Provider endpoint</summary><p className="model-connection-url" dir="ltr">{item.base_url}</p></details>
        <div className="model-connection-actions"><ActionButton permission="manage" type="button" disabled={busy} onClick={() => void setEnabled(item)}>{item.enabled ? 'Disable' : 'Enable'}</ActionButton>
          {item.enabled && editing?.id !== item.id && <ActionButton permission="manage" type="button" disabled={busy} onClick={() => {setReplacementKey(''); setEditing(item);}}>Edit connection</ActionButton>}</div>
        {editing?.id === item.id && <ActionForm className="model-connection-form" permission="manage" onSubmit={event => {event.preventDefault(); void saveReplacement();}}>
          <label>Edit connection name <input dir="auto" required minLength={2} maxLength={120} value={editing.name} onChange={event => setEditing({...editing, name:event.target.value})}/></label>
          <label>Edit base URL <input type="url" required maxLength={500} value={editing.base_url} onChange={event => setEditing({...editing, base_url:event.target.value})}/></label>
          <label>Replacement API key <input type="password" required autoComplete="off" maxLength={4096} value={replacementKey} onChange={event => setReplacementKey(event.target.value)}/></label>
          <ActionButton permission="manage" type="submit" disabled={busy}>Save replacement</ActionButton>
          <button type="button" disabled={busy} onClick={() => {setReplacementKey(''); setEditing(null);}}>Cancel</button>
        </ActionForm>}
        <details className="model-profiles-details" onToggle={event => {const open=event.currentTarget.open; setOpenModels(previous => {const next=new Set(previous); if(open) next.add(item.id); else next.delete(item.id); return next;});}}>
          <summary>Models for this connection</summary>{openModels.has(item.id) && <ModelProfiles workspaceId={workspaceId} connection={item}/>}
        </details>
      </li>)}</ul>}
    <details id="model-budget" tabIndex={-1} className="model-budget-details" open={budgetOpen}
      onToggle={event => setBudgetOpen(event.currentTarget.open)}>
      <summary>Budget and unresolved model requests</summary><ModelBudgetPolicy workspaceId={workspaceId}/>
    </details>
  </section>;
}
