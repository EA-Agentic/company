import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from 'react';
import { ActionButton, ActionForm, useAccess } from './Access';
import { api, type Goal, type GoalMissionSummary, type Mission } from './api';
import { missionStatus } from './missionStatus';
import { taskPath, workspacePath } from './routes';

export default function GoalMissionsPanel({ workspaceId, goal, missions, onMissionChange, navigate }: {
  workspaceId: string; goal: Goal; missions: Mission[];
  onMissionChange: (mission: Mission) => void; navigate: (path: string) => void;
}) {
  const canEdit = useAccess()?.edit && goal.status === 'active';
  const [items, setItems] = useState<GoalMissionSummary[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [mode, setMode] = useState<'create' | 'link' | null>(null);
  const [objective, setObjective] = useState('');
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState(false);
  const generation = useRef(0), mutation = useRef(false), mounted = useRef(true);
  const requestId = useRef(crypto.randomUUID());
  const available = missions.filter(mission => !mission.goal_id);

  async function load(after?: string) {
    const ticket = ++generation.current;
    setLoading(true); setError('');
    try {
      const page = await api.goalMissions(workspaceId, goal.id, after);
      if (generation.current !== ticket) return;
      setItems(previous => after
        ? [...previous, ...page.items.filter(item => !previous.some(old => old.id === item.id))]
        : page.items);
      setCursor(page.next_cursor);
    } catch (cause) {
      if (generation.current === ticket) setError(cause instanceof Error ? cause.message : 'Missions unavailable.');
    } finally {
      if (generation.current === ticket) setLoading(false);
    }
  }

  useEffect(() => {
    mounted.current = true;
    void load();
    const expire = () => {
      ++generation.current;
      setItems([]); setCursor(null); setLoading(false); setError('Refresh access to load Missions.');
    };
    const refresh = () => { void load(); };
    window.addEventListener('agentic_company:session-expired', expire);
    window.addEventListener('agentic_company:permissions-refresh', refresh);
    return () => {
      mounted.current = false;
      ++generation.current;
      window.removeEventListener('agentic_company:session-expired', expire);
      window.removeEventListener('agentic_company:permissions-refresh', refresh);
    };
  }, [workspaceId, goal.id]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canEdit || mutation.current || !mode) return;
    mutation.current = true;
    setBusy(true); setActionError('');
    try {
      const mission = mode === 'create'
        ? await api.createGoalMission(workspaceId, goal.id, objective.trim(), requestId.current)
        : await api.linkGoalMission(workspaceId, goal.id, selected);
      if (!mounted.current) return;
      onMissionChange(mission);
      if (mode === 'create') {
        navigate(workspacePath(workspaceId, 'missions', mission.id));
      } else {
        setSelected(''); setMode(null);
        await load();
      }
    } catch (cause) {
      if (mounted.current) setActionError(cause instanceof Error ? cause.message : 'Mission could not be saved.');
    } finally {
      mutation.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  const open = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(path);
  };

  return <section className="goal-related-tasks goal-missions" aria-label="Goal missions">
    <div className="goal-mission-heading"><h3>Missions</h3>
      {canEdit && <div><ActionButton type="button" disabled={busy} aria-expanded={mode === 'create'}
        onClick={() => { setMode(mode === 'create' ? null : 'create'); setActionError(''); }}>Start a mission</ActionButton>
        {available.length > 0 && <ActionButton type="button" disabled={busy} aria-expanded={mode === 'link'}
          onClick={() => { setMode(mode === 'link' ? null : 'link'); setActionError(''); }}>Link existing mission</ActionButton>}</div>}
    </div>
    {mode && canEdit && <ActionForm className="goal-form" onSubmit={event => { void submit(event); }}>
      {mode === 'create'
        ? <label>Mission objective<textarea dir="auto" required minLength={10} maxLength={5000} rows={3}
          value={objective} onChange={event => setObjective(event.target.value)}/></label>
        : <label>Existing mission<select required value={selected} onChange={event => setSelected(event.target.value)}>
          <option value="">Choose a mission</option>
          {available.map(mission => <option key={mission.id} value={mission.id}>{mission.objective.slice(0, 160)}</option>)}
        </select></label>}
      {actionError && <p role="alert">{actionError}</p>}
      <button type="submit" disabled={busy || (mode === 'create' ? objective.trim().length < 10 : !selected)}>
        {busy ? 'Saving…' : mode === 'create' ? 'Save mission to goal' : 'Link mission to goal'}
      </button>
    </ActionForm>}
    {loading && <p role="status">Loading missions…</p>}
    {error && <p role="alert">{error} <button type="button" onClick={() => { void load(); }}>Retry</button></p>}
    {!loading && !error && !items.length && <p>No missions linked to this goal.</p>}
    {items.length > 0 && <ul>{items.map(mission => {
      const path = workspacePath(workspaceId, 'missions', mission.id);
      const reviewed = mission.latest_reviewed_task;
      const evidencePath = reviewed && taskPath(workspaceId, mission.id, reviewed.id);
      return <li key={mission.id}>
        <div><a href={path} onClick={open(path)} dir="auto">{mission.objective}</a>
          {reviewed && evidencePath && <small>Reviewed task · <a href={evidencePath} onClick={open(evidencePath)} dir="auto">{reviewed.title}</a></small>}</div>
        <span>{mission.state === 'draft' ? 'Draft' : missionStatus(mission).label}</span>
      </li>;
    })}</ul>}
    {cursor && !error && <button type="button" disabled={loading} onClick={() => { void load(cursor); }}>Load more missions</button>}
  </section>;
}
