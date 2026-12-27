import { GuidedTextarea } from './ui/GuidedTextarea';
import { ActionButton, ActionForm, useAccess } from './Access';
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { api, ApiError, type SkillManifest, type SkillRevision, type SkillSummary } from './api';
import './SkillBuilderPanel.css';
import ResourceHistory from './ResourceHistory';

export default function SkillBuilderPanel({ workspaceId, onSkillsChange }: {
  workspaceId: string;
  onSkillsChange?: (rows: SkillSummary[]) => void;
}) {
  const access = useAccess();
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const scopeEpoch = useRef(0);
  const status = useRef<HTMLParagraphElement>(null);
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [revisions, setRevisions] = useState<SkillRevision[]>([]);
  const [history, setHistory] = useState<Awaited<ReturnType<typeof api.skillHistory>>>([]);
  const [slug, setSlug] = useState('');
  const slugHint = useId();
  const validSlug = /^[a-z][a-z0-9-]{2,63}$/.test(slug);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [instructions, setInstructions] = useState('');
  const [scope, setScope] = useState<SkillManifest['scope']>('consultation');
  const [selectedSlug, setSelectedSlug] = useState('');
  const [selectedRev, setSelectedRev] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(()=>{ if(error || notice)status.current?.focus(); }, [error,notice]);
  const loadSequence = useRef(0);

  async function reload(target = selectedSlug, { keepRevision = true } = {}) {
    const ticket = ++loadSequence.current;
    const detail = target
      ? Promise.all([
        api.skillRevisions(workspaceId, target), api.skillHistory(workspaceId, target),
      ])
      : Promise.resolve([[], []] as const);
    const [list, [rows, events]] = await Promise.all([api.skills(workspaceId), detail]);
    if (ticket !== loadSequence.current) return;
    const scoped = rows.filter(row => row.workspace_id === workspaceId && row.slug === target);
    if(scoped.length!==rows.length || (target && !list.some(item=>item.slug===target))) {
      setSkills(list);setSelectedSlug('');setRevisions([]);setHistory([]);
      throw new Error('This skill is unavailable in the current workspace.');
    }
    setSkills(list);
    setRevisions(scoped);
    setHistory([...events]);
    setSelectedRev(previous => keepRevision && scoped.some(r => r.id === previous)
      ? previous : scoped[0]?.id ?? '');
    onSkillsChange?.(list);
  }

  useEffect(() => {
    const clear = () => {
      ++scopeEpoch.current;
      ++loadSequence.current;
      setSkills([]);setRevisions([]);setHistory([]);
      setSelectedSlug('');setSelectedRev('');
      setSlug('');setTitle('');setDescription('');setInstructions('');
      setNotice('');setError(null);setBusy(false);setLoading(false);
    };
    clear();
    setLoading(true);
    const ticket = ++loadSequence.current;
    void api.skills(workspaceId).then(rows => { if (ticket === loadSequence.current) setSkills(rows); })
      .catch(() => { if (ticket === loadSequence.current) setError('Could not load skills'); })
      .finally(()=>{if(ticket===loadSequence.current)setLoading(false);});
    window.addEventListener('agentic_company:permissions-refresh',clear);
    window.addEventListener('agentic_company:session-expired',clear);
    return () => {
      ++scopeEpoch.current;
      ++loadSequence.current;
      window.removeEventListener('agentic_company:permissions-refresh',clear);
      window.removeEventListener('agentic_company:session-expired',clear);
    };
  }, [workspaceId]);

  async function select(slugValue: string) {
    setNotice('');setLoading(true);
    setSelectedSlug(slugValue);
    setError(null);
    setRevisions([]);
    setHistory([]);
    setSelectedRev('');
    const ticket = loadSequence.current + 1;
    try {
      await reload(slugValue, { keepRevision: false });
    } catch (cause) {
      if (ticket === loadSequence.current)
        setError(cause instanceof Error ? cause.message : 'Cannot load skill revisions');
    } finally { if(ticket===loadSequence.current)setLoading(false); }
  }

  async function execute(action?: () => Promise<unknown>, target = selectedSlug) {
    if (busy || loading) return;
    const epoch=scopeEpoch.current;
    setBusy(true);setError(null);setNotice('');
    try {
      if (action) await action();
      if(epoch!==scopeEpoch.current)return;
      await reload(target);
      if(epoch===scopeEpoch.current)setNotice(action?'Skill change saved. Review the current guidance below.':'Skill revisions refreshed.');
    } catch (cause) {
      if(epoch!==scopeEpoch.current)return;
      setRevisions([]);setHistory([]);setSelectedRev('');
      setError(cause instanceof ApiError&&cause.status===409
        ? 'This skill changed. Refresh skill revisions and compare the latest guidance before acting.'
        : 'Current skill state is unconfirmed. Refresh and inspect the revisions before trying again.');
    } finally { if(epoch===scopeEpoch.current)setBusy(false); }
  }

  async function propose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const epoch=scopeEpoch.current;
    if (!validSlug) return;
    const normalized = slug.trim();
    const prior = skills.find(x => x.slug === normalized);
    await execute(async () => {
      const created = await api.proposeSkill(workspaceId, {
        slug: normalized, title: title.trim(), description: description.trim(),
        instructions: instructions.trim(),
        mode: 'advisory_prompt', scope,
      }, prior?.latest_version ?? 0);
      if(epoch!==scopeEpoch.current)return;
      setSelectedSlug(normalized);
      setSelectedRev(created.id);
      setRevisions([created]);
      setTitle('');
      setDescription('');
      setInstructions('');
    }, normalized);
  }

  const selected = skills.find(x => x.slug === selectedSlug);
  const revision = revisions.find(r => r.id === selectedRev && r.slug === selectedSlug && r.workspace_id === workspaceId);
  const active = selected?.active ? revisions.find(r => r.id === selected.revision_id &&
    r.version === selected.active_version && r.content_sha256 === selected.active_sha256 &&
    r.evaluation_state==='schema_valid') : undefined;
  const inconsistent = selected && (!revisions.some(r=>r.version===selected.latest_version &&
    r.content_sha256===selected.latest_sha256) || (selected.active && !active));
  const restoring = active && revision && revision.version < active.version;
  const diff = revision && active && revision.id !== active.id
    ? (['scope', 'title', 'description', 'instructions'] as const)
        .filter(field => revision.manifest[field] !== active.manifest[field])
        .map(field => ({field, before: active.manifest[field], after: revision.manifest[field]}))
    : [];
  return <section className="skill-builder" aria-label="Versioned advisory skills">
    <h3>Skill library</h3>
    <p>Each revision preserves its guidance. Activation selects which version Agents can use in that scope.</p>
    {loading&&<p role="status">Loading skills…</p>}
    {!loading&&!error&&!skills.length&&<p>No skills found in this workspace.</p>}
    {notice&&<p role="status" tabIndex={-1} ref={status}>{notice}</p>}
    {error && <p role="alert" ref={status} tabIndex={-1} className="skill-builder-error">{error}</p>}
    <button type="button" disabled={busy||loading} onClick={() => void execute()}>Refresh skill revisions</button>
    {skills.length > 0 && <div className="skill-builder-actions">
      <label>Review skill
        <select value={selectedSlug} disabled={busy} onChange={e => { void select(e.target.value); }}>
          <option value="">Choose a Skill</option>
          {skills.map(s => <option key={s.slug} value={s.slug}>
            {s.slug} · latest v{s.latest_version} {s.active ? ' · active v'+(s.active_version??'?') : ' · inactive'}
          </option>)}
        </select>
      </label>
      {selected && <>
        <p>Latest revision v{selected.latest_version}. {selected.active ? (active ? "Active revision v"+active.version+" is the current guidance." : "Active guidance could not be confirmed.") : "No active guidance."} Reviewing a revision does not activate it or certify native behavior.</p>
        {!loading&&!error&&inconsistent&&<p role="alert">{selected.active && !active
          ?'The active revision is unavailable. Refresh before replacing guidance.'
          :'The latest revision is unavailable. Refresh to compare again.'}</p>}
        <label>Revision
          <select aria-label="Skill revision" value={selectedRev} disabled={busy||loading||!revisions.length}
            onChange={e => {setNotice('');setSelectedRev(e.target.value);}}>
            {!revisions.length&&<option value="">No revisions loaded</option>}
            {revisions.map(r => <option value={r.id} key={r.id}>
              v{r.version} · {r.evaluation_state.replaceAll('_', ' ')}{r.id === selected.revision_id ? ' · active' : ''}
            </option>)}
          </select>
        </label>
        {revision && <div className="skill-builder-review">
          <strong dir="auto">{revision.manifest.title}</strong>
          <small>Execution scope: {revision.manifest.scope}</small>
          <details><summary>Revision fingerprint</summary><code>{revision.content_sha256}</code></details>
          <p dir="auto">{revision.manifest.description}</p>
          <p dir="auto">{revision.manifest.instructions}</p>
          <p>Schema and hash: {revision.evaluation_state === 'pending' ? 'not checked' :
              revision.evaluation_state === 'schema_valid' ? 'passed' : 'failed'}. This check does not evaluate behavior.</p>
          {active && revision.id !== active.id && <section className="template-file-review" aria-label="Active and selected revision comparison">
            <h4>Compare active v{active.version} with selected v{revision.version}</h4>
            {diff.length > 0 ? <dl>{diff.map(change => <div key={change.field}>
              <dt>{change.field}</dt>
              <dd><span>Active</span><pre dir="auto">{change.before}</pre></dd>
              <dd><span>Selected</span><pre dir="auto">{change.after}</pre></dd>
            </div>)}</dl> : <p>The selected guidance matches the active revision.</p>}
          </section>}
          {revision.evaluation?.functional_evaluation==='not_run'&&<p>Behavior tests were not run for this check.</p>}
          {active && revision.id === active.id && <p>This revision is active.</p>}
          <div className="skill-builder-buttons">
            {revision.evaluation_state === 'pending' &&
              <ActionButton permission="edit" disabled={busy} onClick={() => void execute(() =>
                api.evaluateSkill(workspaceId, revision))}>Check schema and hash</ActionButton>}
            {revision.evaluation_state === 'schema_valid' && revision.id !== selected.revision_id &&
              <ActionButton permission="manage" disabled={busy || !!inconsistent} onClick={() => void execute(() =>
                api.activateSkill(workspaceId, revision, selected.generation))}>
                {restoring ? `Restore reviewed revision v${revision.version}` : 'Activate reviewed revision'}
              </ActionButton>}
            {active && <ActionButton permission="manage" disabled={busy} onClick={() => void execute(() =>
              api.deactivateSkill(workspaceId, selected.slug, selected.generation))}>
              Deactivate
            </ActionButton>}
          </div>
          <small>Current generation {selected.generation}. Every activation changes a versioned pointer and leaves an audit event. Protected changes still require separate approval.</small>
        </div>}
        <details><summary>Exact revision history and comparison</summary>
          <ResourceHistory key={workspaceId+':'+selected.slug} workspaceId={workspaceId} resourceId={selected.slug} kind="skill" refreshVersion={selected.latest_version}/>
        </details>
      </>}
      {history.length > 0 && <div className="skill-builder-history">
        <strong>Activation history</strong>
        <ul>{[...history].reverse().map((event, index) => <li key={`${event.to_generation}-${index}`}>
          <span>Generation {event.from_generation} → {event.to_generation}: {event.kind}</span>
          <small>{event.to_revision_id ? `Revision ${event.to_revision_id.slice(0, 8)}` : 'No active revision'} · {new Date(event.timestamp).toLocaleString()}</small>
        </li>)}</ul>
        <small>History records changes to the active guidance. These entries do not identify an actor.</small>
      </div>}
    </div>}
    {access?.edit&&<details className="skill-propose"><summary>Propose a new skill or revision</summary>
    <ActionForm permission="edit" className="skill-builder-form" onSubmit={e => { void propose(e); }}>
      <label>Skill ID <input dir="ltr" spellCheck={false} value={slug} aria-describedby={slugHint} aria-invalid={!!slug && !validSlug} required
        maxLength={64} placeholder="incident-diagnosis" onChange={e => setSlug(e.target.value)} /></label>
      <small id={slugHint}>Use 3–64 characters. Start with a lowercase English letter, then use lowercase letters, digits or hyphens.</small>
      <label>Title <input dir="auto" value={title} required minLength={3} maxLength={100}
        placeholder="Incident Diagnosis" onChange={e => setTitle(e.target.value)} /></label>
      <label>Description <GuidedTextarea minimum={10} dir="auto" value={description} required minLength={10} maxLength={600}
        rows={2} onChange={e => setDescription(e.target.value)} /></label>
      <label>Execution scope <select value={scope} onChange={event=>setScope(event.currentTarget.value as SkillManifest['scope'])}>
        <option value="consultation">Specialist consultation</option>
        <option value="conversation">Assistant and Agent Chat</option>
        <option value="planning">Mission planning</option>
      </select></label>
      <label>Guidance <GuidedTextarea minimum={20} dir="auto" value={instructions} required
        minLength={20} maxLength={4000} rows={4}
        placeholder="Identify uncertainty and propose a safe next diagnostic."
        onChange={e => setInstructions(e.target.value)} /></label>
      <ActionButton permission="edit" disabled={busy || loading || !!error || !validSlug || instructions.trim().length < 20 ||
        title.trim().length < 3 || description.trim().length < 10}>Propose immutable revision</ActionButton>
    </ActionForm>
    </details>}
  </section>;
}
