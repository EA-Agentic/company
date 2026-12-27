import {useEffect, useRef, useState, type MouseEvent} from 'react';
import {ActionButton, ActionForm} from './Access';
import {api, type Goal, type ManualTask, type ManualTaskRelationships} from './api';
import {goalPath, manualTaskPath} from './routes';

type Props = {
  workspaceId: string;
  task: ManualTask;
  navigate: (path: string) => void;
  onChanged: () => Promise<void>;
};

export default function ManualTaskRelationshipsPanel({workspaceId, task, navigate, onChanged}: Props) {
  const [saved, setSaved] = useState<ManualTaskRelationships | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const generation = useRef(0);
  const [editing, setEditing] = useState(false);

  async function load() {
    const ticket = ++generation.current;
    setLoading(true); setError('');
    try {
      const result = await api.manualTaskRelationships(workspaceId, task.id);
      if (ticket === generation.current) setSaved(result);
    } catch (cause) {
      if (ticket === generation.current) setError(cause instanceof Error ? cause.message : 'Unable to load relationships.');
    } finally {
      if (ticket === generation.current) setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    return () => { generation.current++; };
  }, [workspaceId, task.id, task.version]);

  function open(path: string) {
    return (event: MouseEvent<HTMLAnchorElement>) => {
      if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
        event.preventDefault(); navigate(path);
      }
    };
  }

  return <details className="manual-task-relationships">
    <summary><strong>Relationships</strong>{error ? <small>Unavailable</small> : saved && <small>{[
      saved.goal && '1 goal',
      saved.prerequisites.length > 0 && `${saved.prerequisites.length} ${saved.prerequisites.length === 1 ? 'prerequisite' : 'prerequisites'}`,
    ].filter(Boolean).join(' · ') || 'None'}</small>}</summary>
    <div className="manual-task-relationships-heading">
      {saved && !editing && !loading && !error && <ActionButton permission="edit" type="button"
        onClick={() => setEditing(true)}>Edit relationships</ActionButton>}
    </div>
    {loading && <p role="status">Loading relationships…</p>}
    {error && <p role="alert">{error} <button type="button" onClick={() => void load()}>Retry</button></p>}
    {saved && !error && <>
      <p>Related goal {saved.goal
        ? <><a href={goalPath(workspaceId, saved.goal.id)} onClick={open(goalPath(workspaceId, saved.goal.id))}>{saved.goal.title}</a>
          {saved.goal.status === 'archived' && ' · Archived'}</>
        : '· None'}</p>
      {saved.prerequisites.length > 0 ? <ul aria-label="Prerequisites">{saved.prerequisites.map(item => <li key={item.id}>
        {item.title
          ? <a href={manualTaskPath(workspaceId, item.id)} onClick={open(manualTaskPath(workspaceId, item.id))}>{item.title}</a>
          : 'Unavailable task'}
        {' · '}{item.reported_done ? 'Owner reported done' : 'Waiting for owner report'}
      </li>)}</ul> : <p>No prerequisites.</p>}
      {!editing && saved.prerequisites.length > 0 && <button type="button" disabled={loading}
        onClick={() => void onChanged()}>Refresh prerequisite status</button>}
      {editing && <RelationshipEditor key={saved.task_version} workspaceId={workspaceId} task={task} saved={saved}
        onClose={() => setEditing(false)} onReload={async () => { setEditing(false); await onChanged(); }}
        onSaved={async result => {
          setSaved(result); setEditing(false); await onChanged();
        }}/>}
    </>}
  </details>;
}

function RelationshipEditor({workspaceId, task, saved, onClose, onReload, onSaved}: {
  workspaceId: string;
  task: ManualTask;
  saved: ManualTaskRelationships;
  onClose: () => void;
  onReload: () => Promise<void>;
  onSaved: (value: ManualTaskRelationships) => Promise<void>;
}) {
  const [goalId, setGoalId] = useState(saved.goal?.id ?? '');
  const [prerequisites, setPrerequisites] = useState(saved.prerequisites.map(item => ({id: item.id, title: item.title})));
  const [goals, setGoals] = useState<Goal[]>([]);
  const [goalCursor, setGoalCursor] = useState<string | null>(null);
  const [taskChoices, setTaskChoices] = useState<ManualTask[]>([]);
  const [taskCursor, setTaskCursor] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [searchApplied, setSearchApplied] = useState<string | null>('');
  function editSearch(value: string) {
    setSearch(value);
    if (value.trim() === searchApplied) return;
    ++taskRequest.current;
    setSearchApplied(null);
    setTaskChoices([]);
    setTaskCursor(null);
    setTasksError('');
    setLoadingTasks(false);
  }
  const [loadingGoals, setLoadingGoals] = useState(true);
  const [loadingTasks, setLoadingTasks] = useState(false);
  const [goalsError, setGoalsError] = useState('');
  const [tasksError, setTasksError] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const goalRequest = useRef(0), taskRequest = useRef(0);

  async function loadGoals(after?: string) {
    const ticket = ++goalRequest.current;
    setLoadingGoals(true); setGoalsError('');
    try {
      const page = await api.goals(workspaceId, after);
      if (ticket !== goalRequest.current) return;
      setGoals(items => after ? [...items, ...page.items.filter(item => !items.some(old => old.id === item.id))] : page.items);
      setGoalCursor(page.next_cursor);
    } catch (cause) {
      if (ticket === goalRequest.current) setGoalsError(cause instanceof Error ? cause.message : 'Unable to load goals.');
    } finally {
      if (ticket === goalRequest.current) setLoadingGoals(false);
    }
  }

  async function loadTasks(query: string, after?: string) {
    const ticket = ++taskRequest.current;
    setLoadingTasks(true); setTasksError('');
    if (!after) { setTaskChoices([]); setTaskCursor(null); }
    try {
      const page = await api.manualTasks(workspaceId, after, {q: query});
      if (ticket !== taskRequest.current) return;
      const choices = page.items.filter(item => item.id !== task.id);
      setTaskChoices(items => after ? [...items, ...choices.filter(item => !items.some(old => old.id === item.id))] : choices);
      setTaskCursor(page.next_cursor);
    } catch (cause) {
      if (ticket === taskRequest.current) setTasksError(cause instanceof Error ? cause.message : 'Unable to load tasks.');
    } finally {
      if (ticket === taskRequest.current) setLoadingTasks(false);
    }
  }

  useEffect(() => {
    void loadGoals();
    if (task.state === 'pending') void loadTasks('');
    return () => { goalRequest.current++; taskRequest.current++; };
  }, [workspaceId, task.id, task.state]);

  async function save() {
    if (busy) return;
    setBusy(true); setError('');
    try {
      const updated = await api.updateManualTaskRelationships(workspaceId, task.id, {
        expected_version: saved.task_version, goal_id: goalId || null, prerequisite_ids: prerequisites.map(item => item.id),
      });
      await onSaved(updated);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save relationships.');
    } finally {
      setBusy(false);
    }
  }

  const selected = new Set(prerequisites.map(item => item.id));
  const changed = goalId !== (saved.goal?.id ?? '') || selected.size !== saved.prerequisites.length ||
    saved.prerequisites.some(item => !selected.has(item.id));

  return <ActionForm permission="edit" className="manual-task-form manual-task-relationship-form"
    onSubmit={event => { event.preventDefault(); void save(); }}>
    <label>Related goal <select value={goalId} disabled={busy} onChange={event => setGoalId(event.target.value)}>
      <option value="">No goal</option>
      {saved.goal && !goals.some(item => item.id === saved.goal?.id) &&
        <option value={saved.goal.id}>{saved.goal.title}{saved.goal.status === 'archived' ? ' · Archived' : ''}</option>}
      {goals.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
    </select></label>
    {loadingGoals && <p role="status">Loading goals…</p>}
    {goalsError && <p role="alert">{goalsError} <button type="button" onClick={() => void loadGoals(goalCursor ?? undefined)}>Retry</button></p>}
    {goalCursor && !goalsError && <button type="button" disabled={busy || loadingGoals} onClick={() => void loadGoals(goalCursor)}>Load more goals</button>}
    {task.state === 'pending' && <div className="manual-task-prerequisite-picker">
      <h4>Prerequisites</h4>
      {prerequisites.length > 0 && <ul>{prerequisites.map(item => <li key={item.id}>{item.title ?? 'Unavailable task'}
        <button type="button" disabled={busy} aria-label={`Remove prerequisite ${item.title ?? item.id}`}
          onClick={() => setPrerequisites(rows => rows.filter(row => row.id !== item.id))}>Remove</button>
      </li>)}</ul>}
      <div className="manual-task-relationship-actions">
        <label>Find a task <input dir="auto" value={search} maxLength={100} disabled={busy} onChange={event => editSearch(event.target.value)}
          onKeyDown={event => {
            if (!event.nativeEvent.isComposing && event.key === 'Enter') { event.preventDefault(); setSearchApplied(search.trim()); void loadTasks(search.trim()); }
          }}/></label>
        <button type="button" disabled={busy} onClick={() => { setSearchApplied(search.trim()); void loadTasks(search.trim()); }}>Search tasks</button>
      </div>
      <p role="status">{searchApplied === null ? 'Search to update the available tasks.' :
        loadingTasks ? 'Loading tasks…' : tasksError ? '' :
        `${taskChoices.filter(item => !selected.has(item.id)).length} available on loaded pages.`}</p>
      <label>Add prerequisite <select value="" disabled={busy || searchApplied === null || loadingTasks || selected.size >= saved.prerequisite_limit}
        onChange={event => {
          const item = taskChoices.find(row => row.id === event.target.value);
          if (item) setPrerequisites(rows => [...rows, {id: item.id, title: item.title}]);
        }}>
        <option value="">{loadingTasks ? 'Loading tasks…' : 'Select a standalone task'}</option>
        {taskChoices.filter(item => !selected.has(item.id)).map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select></label>
      {selected.size >= saved.prerequisite_limit && <p>Task prerequisite limit reached.</p>}
      {searchApplied !== null && tasksError && <p role="alert">{tasksError} <button type="button" onClick={() => void loadTasks(searchApplied, taskCursor ?? undefined)}>Retry</button></p>}
      {searchApplied !== null && taskCursor && !tasksError && <button type="button" disabled={busy || loadingTasks}
        onClick={() => void loadTasks(searchApplied, taskCursor)}>Load more tasks</button>}
    </div>}
    {error && <p role="alert">{error} <button type="button" onClick={() => void onReload()}>Reload saved relationships</button></p>}
    <div className="manual-task-relationship-actions">
      <ActionButton permission="edit" type="submit" disabled={busy || !changed}>Save relationships</ActionButton>
      <button type="button" disabled={busy} onClick={onClose}>Cancel</button>
    </div>
  </ActionForm>;
}
