import { GuidedTextarea } from './ui/GuidedTextarea';
import CodeDiff from './CodeDiff';
import { ActionButton, ActionForm } from './Access';
import { useEffect, useState, type FormEvent } from 'react';
import { api, type Checkout, type GitWorktree, type PatchProposal } from './api';
import './PatchProposalPanel.css';
import ReviewRevision, {reviewRevisionMatches} from './ReviewRevision';
import { codeReadiness } from './codeReadiness';
import { workspacePath } from './routes';

type Props = { workspaceId: string; missionId: string; onQueued: () => void };
const ACTIVE = new Set(['queued', 'reading', 'ready_for_model', 'drafting']);

export default function PatchProposalPanel({ workspaceId, missionId, onQueued }: Props) {
  const [worktrees, setWorktrees] = useState<GitWorktree[]>([]);
  const [checkouts, setCheckouts] = useState<Checkout[]>([]);
  const [allTrees, setAllTrees] = useState<GitWorktree[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [selectedTree, setSelectedTree] = useState('');
  const [filePath, setFilePath] = useState('');
  const files = filePath.split('\n').map(path => path.trim()).filter(Boolean);
  const invalidFiles = files.length > 8 || new Set(files).size !== files.length || files.some(path => path.length > 300);
  const [instruction, setInstruction] = useState('');
  const [consent, setConsent] = useState(false);
  const [reviewedIdentity, setReviewedIdentity] = useState<string|null>(null);
  const [proposal, setProposal] = useState<PatchProposal | null>(null);
  const manifest = proposal?.manifest;
  const validManifest = !!manifest && manifest.scope.workspace_id === workspaceId &&
    manifest.scope.worktree_id === proposal.worktree_id && proposal.mission_id === missionId &&
    manifest.snapshot_sha256 === proposal.preimage_sha256 && manifest.proposal_sha256 === proposal.proposed_sha256 &&
    manifest.changes.length >= 2 && manifest.changes.length === proposal.file_paths?.length &&
    manifest.changes.every((entry, index) => entry.path === proposal.file_paths?.[index] && !!entry.diff);
  const proposalIdentity = proposal ? JSON.stringify([proposal.id, proposal.proposed_sha256, proposal.preimage_sha256]) : '';
  const reviewed = !!proposalIdentity && reviewedIdentity === proposalIdentity;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    setLoaded(false); setLoadError(null); setError(null);
    setProposal(null); setReviewedIdentity(null); setConsent(false);
    void Promise.all([api.patchStatus(workspaceId, missionId), api.checkouts(workspaceId)])
      .then(async ([patch, checkouts]) => {
        const groups = await Promise.all(checkouts.filter(c => c.state === 'ready')
          .map(c => api.worktrees(workspaceId, c.id)));
        if (!active) return;
        const everyTree = groups.flat();
        const trees = everyTree.filter(t => t.state === 'ready');
        setCheckouts(checkouts); setAllTrees(everyTree);
        setProposal(patch);
        setWorktrees(trees);
        setSelectedTree(current => trees.some(tree => tree.id === current) ? current : trees[0]?.id ?? '');
      })
      .catch(cause => { if (active) { setProposal(null); setReviewedIdentity(null); setLoadError(cause instanceof Error ? cause.message : 'Could not load code proposal'); } })
      .finally(() => { if (active) setLoaded(true); });
    return () => { active = false; };
  }, [workspaceId, missionId, reloadKey]);

  useEffect(() => {
    if (!proposal || !ACTIVE.has(proposal.state)) return;
    let active = true;
    const poll = window.setInterval(() => {
      void api.patchStatus(workspaceId, missionId)
        .then(result => { if (active) { setProposal(result); setError(null); } })
        .catch(() => { if (active) setError('Could not refresh proposed change'); });
    }, 2000);
    return () => { active = false; window.clearInterval(poll); };
  }, [workspaceId, missionId, proposal?.state]);

  async function request(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!consent || !selectedTree || !files.length || invalidFiles || instruction.trim().length < 10 || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.requestPatch(workspaceId, missionId, selectedTree, files, instruction.trim());
      setProposal(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not request patch');
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      setProposal(await api.retryPatch(workspaceId, missionId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Retry unavailable');
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    if (busy || !loaded || loadError || error || !reviewed || !proposal?.proposed_sha256 || (proposal.file_paths ? !validManifest : proposal.replacement === null) || !reviewRevisionMatches('patch',proposal.proposed_sha256)) return;
    setBusy(true);
    setError(null);
    try {
      await api.acceptPatch(workspaceId, missionId, proposal.id, proposal.proposed_sha256);
      onQueued();
    } catch (cause) {
      setError((cause instanceof Error ? cause.message : 'Execution status is unknown') + '. Refresh code options before another decision.');
      setReviewedIdentity(null);
    } finally {
      setBusy(false);
    }
  }

  const readiness = codeReadiness(checkouts, allTrees);
  return <div className="patch-panel">
    <h3>Code change proposal</h3>
    <p>Select up to eight existing text files. The model can suggest changes but cannot edit the files.</p>
    {error && <p className="mission-error" role="alert">{error}</p>}
    {!loaded && <p>Loading patch options…</p>}
    {loadError && <p role="alert">Code options could not be loaded: {loadError}. No readiness is assumed.</p>}
    {loaded && <button type="button" disabled={busy} onClick={() => setReloadKey(value => value + 1)}>Refresh code options</button>}
    {loaded && !loadError && !proposal && <div className="code-readiness" role="status">
      <strong>{readiness.label}</strong><p>{readiness.next}</p>
      <a href={workspacePath(workspaceId, 'settings')}>Open repository setup →</a>
      <p>For code changes only. Advisory Tasks can continue without a repository.</p>
    </div>}
    {loaded && !loadError && !proposal && worktrees.length > 0 && (
      <ActionForm permission="edit" onSubmit={(event) => { void request(event); }} className="patch-form">
        <label>Worktree
          <select disabled={busy} aria-label="Patch worktree" value={selectedTree} onChange={e => { setSelectedTree(e.target.value); setConsent(false); }}>
            {worktrees.map(t => <option key={t.id} value={t.id}>{t.task_label} · {t.branch}</option>)}
          </select>
        </label>
        <label>Relative source files, one path per line
          <textarea dir="ltr" spellCheck={false} disabled={busy} aria-label="Patch file path" value={filePath} maxLength={2407} rows={2}
            placeholder="src/example.py" onChange={e => { setFilePath(e.target.value); setConsent(false); }} />
          {invalidFiles && <span role="alert">Use up to eight different paths of 300 characters or fewer.</span>}
        </label>
        <label>Requested change
          <GuidedTextarea minimum={10} dir="auto" disabled={busy} aria-label="Patch instruction" value={instruction} rows={3} minLength={10} maxLength={1200}
            placeholder="Describe the exact changes and what to preserve."
            onChange={e => { setInstruction(e.target.value); setConsent(false); }} />
        </label>
        <small>Changing the worktree, files or instruction clears your consent.</small>
        <label className="patch-check">
          <input type="checkbox" disabled={busy} checked={consent} onChange={e => setConsent(e.target.checked)} />
          I agree to send the contents of the selected files to the configured model provider.
        </label>
        <ActionButton permission="edit" disabled={busy || !consent || !selectedTree || !files.length || invalidFiles || instruction.trim().length < 10}>
          {busy ? 'Queueing…' : 'Ask Agent for a patch'}
        </ActionButton>
      </ActionForm>
    )}
    {proposal && <>
      <ReviewRevision kind="patch" revision={proposal.proposed_sha256}/>
      <p className="patch-status">State: <strong>{proposal.state.replaceAll('_', ' ')}</strong>
        {proposal.error_code ? ' · ' + proposal.error_code : ''}</p>
      {ACTIVE.has(proposal.state) && <small>Two independent workers process the snapshot and the draft. No file has been edited.</small>}
      {proposal.file_paths && <p>Selected files: {proposal.file_paths.join(' · ')}</p>}
      {proposal.file_paths && proposal.phase === 'model' && ['failed', 'interrupted'].includes(proposal.state) &&
        <p role="alert">The model outcome needs inspection. Do not send this request again.</p>}
      {(!proposal.file_paths || proposal.phase === 'snapshot' || proposal.state === 'blocked') &&
       ['blocked', 'failed', 'interrupted'].includes(proposal.state) && (
        <ActionButton permission="edit" type="button" disabled={busy} onClick={() => { void retry(); }}>Retry explicitly</ActionButton>
      )}
      {proposal.state === 'proposed' && proposal.file_paths && (!validManifest || !manifest ?
        <p role="alert">The complete change set could not be verified. Refresh code options.</p> :
        <section className="patch-manifest" aria-label="Complete change set">
          <p dir="auto">{proposal.rationale}</p>
          <p>Base revision: <code>{manifest.scope.revision}</code><br/>Proposed SHA: <code>{manifest.proposal_sha256}</code></p>
          {manifest.changes.map(change => <section key={change.path}>
            <h4 dir="ltr">{change.path}</h4>
            <pre dir="ltr" tabIndex={0} aria-label={'Changes to ' + change.path}>{change.diff}</pre>
            <details><summary>File hashes</summary>
              <p>Original: <code>{change.before_sha256}</code><br/>Proposed: <code>{change.after_sha256}</code></p>
            </details>
          </section>)}
          <p>Approval stages one private candidate. Source files stay unchanged. No tests or release will run.</p>
          <label className="patch-check">
            <input type="checkbox" checked={reviewed} onChange={e => setReviewedIdentity(e.target.checked ? proposalIdentity : null)} />
            I reviewed all {manifest.changes.length} changes and approve this exact candidate.
          </label>
          <ActionButton permission="review" type="button" disabled={!reviewed || busy || !!error || !reviewRevisionMatches('patch', proposal.proposed_sha256)}
            onClick={() => { void apply(); }}>{busy ? 'Queueing…' : 'Stage reviewed candidate'}</ActionButton>
        </section>)}
      {proposal.state === 'proposed' && !proposal.file_paths && proposal.original !== null && proposal.replacement !== null && <>
        <p className="patch-rationale">{proposal.rationale}</p>
        <p>Original SHA: <code>{proposal.preimage_sha256}</code><br/>Proposed SHA: <code>{proposal.proposed_sha256}</code></p>
        <CodeDiff key={proposal.id+proposal.proposed_sha256} original={proposal.original} replacement={proposal.replacement}/>
        {proposal.suggested_tests.length > 0 &&
          <p className="patch-tests">Suggested tests (not run): {proposal.suggested_tests.join(' · ')}</p>}
        <p><strong>Not tested or applied.</strong> Review the exact replacement before you authorize one file edit.</p>
        <label className="patch-check">
          <input type="checkbox" checked={reviewed} onChange={e => setReviewedIdentity(e.target.checked ? proposalIdentity : null)} />
          I reviewed the original and proposed code and explicitly approve this file edit.
        </label>
        <ActionButton permission="review" type="button" disabled={!reviewed || busy || !loaded || !!loadError || !!error || !reviewRevisionMatches('patch',proposal.proposed_sha256)} onClick={() => { void apply(); }}>
          {busy ? 'Queueing…' : 'Apply reviewed change (no tests or release)'}
        </ActionButton>
      </>}
    </>}
  </div>;
}
