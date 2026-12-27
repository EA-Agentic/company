import { useRef, useState, type FormEvent } from 'react';
import { ActionButton, ActionForm } from './Access';
import { api, type Goal, type GoalCheckIn, type GoalObservation, type GoalSchedule } from './api';
import { manualTaskPath } from './routes';

const displayUtc = (value: string) => new Date(value).toISOString().slice(0, 16).replace('T', ' ') + ' UTC';

export default function GoalSchedulePanel({ workspaceId, goal, onOpenReport }: {
    workspaceId:string; goal:Goal; onOpenReport:(observation:GoalObservation) => void;
}) {
    const [schedule, setSchedule] = useState<GoalSchedule|null>(null);
    const [checkIns, setCheckIns] = useState<GoalCheckIn[]>([]);
    const [cursor, setCursor] = useState<string|null>(null);
    const [days, setDays] = useState('7');
    const [start, setStart] = useState('');
    const [selected, setSelected] = useState('');
    const [value, setValue] = useState('');
    const [note, setNote] = useState('');
    const [loaded, setLoaded] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const pending = useRef<{intent:string; key:string}|null>(null);
    const canEdit = goal.owner_is_current_user && goal.status === 'active';

    async function run(action: () => Promise<void>) {
        if (busy) return;
        setBusy(true);
        setError('');
        try { await action(); }
        catch (cause) { setError(cause instanceof Error ? cause.message : 'Check-in schedules unavailable.'); }
        finally { setBusy(false); }
    }
    async function load() {
        const [current, page] = await Promise.all([
            api.goalSchedule(workspaceId, goal.id), api.goalCheckIns(workspaceId, goal.id),
        ]);
        setSchedule(current);
        if (current) {
            setDays(String(current.every_days));
            setStart(new Date(current.starts_at).toISOString().slice(0, 19));
        }
        setCheckIns(page.items);
        setCursor(page.next_cursor);
        setLoaded(true);
    }
    async function save(every_days: number, starts_at: string, enabled: boolean) {
        const updated = await api.saveGoalSchedule(workspaceId, goal.id, {
            every_days, starts_at, enabled, expected_version:schedule?.version ?? 0,
        });
        setSchedule(updated);
    }
    function scheduleForm(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        void run(async () => save(Number(days), new Date(start + 'Z').toISOString(), schedule?.enabled ?? true));
    }
    function report(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const body = { measured_value:value.trim(), evidence_note:note.trim() };
        const intent = JSON.stringify([selected, body]);
        const key = pending.current?.intent === intent ? pending.current.key : crypto.randomUUID();
        pending.current = { intent, key };
        void run(async () => {
            const saved = await api.reportGoalCheckIn(workspaceId, goal.id, selected, { ...body, request_id:key });
            setCheckIns(rows => rows.map(row => row.id === selected ? { ...row, observation_id:saved.id } : row));
            setSelected('');
            setValue('');
            setNote('');
            pending.current = null;
            onOpenReport(saved);
        });
    }

    return <details className="goal-related-tasks" onToggle={event => {
        if (event.currentTarget.open && !loaded) void run(load);
    }}>
        <summary>Scheduled check-ins</summary>
        {error && <p className="goal-alert" role="alert">{error}</p>}
        <button type="button" disabled={busy} onClick={() => void run(load)}>Refresh check-ins</button>
        {loaded && <p role="status">{schedule ? !schedule.enabled ? 'Schedule paused'
            : schedule.next_due_at ? `Next check-in ${displayUtc(schedule.next_due_at)}` : 'Schedule finished'
            : 'No schedule configured.'}</p>}
        {loaded && canEdit && <ActionForm className="goal-form" onSubmit={scheduleForm}>
            <div className="goal-fields-two">
                <label>Repeat every (days)<input type="number" min={1} max={90} required value={days}
                    onChange={event => setDays(event.target.value)}/></label>
                <label>First check-in time (UTC)<input type="datetime-local" step={1} required value={start}
                    onChange={event => setStart(event.target.value)}/></label>
            </div>
            <button type="submit" disabled={busy}>{schedule ? 'Save schedule' : 'Enable schedule'}</button>
            {schedule && <ActionButton type="button" disabled={busy}
                onClick={() => void run(() => save(schedule.every_days, schedule.starts_at, !schedule.enabled))}>
                {schedule.enabled ? 'Pause schedule' : 'Resume schedule'}
            </ActionButton>}
        </ActionForm>}
        {!!checkIns.length && <ul>{checkIns.map(item => <li key={item.id}>
            <a href={manualTaskPath(workspaceId, item.task_id)}>{displayUtc(item.scheduled_for)}</a>
            {item.observation_id ? <button type="button" disabled={busy} onClick={() => void run(async () => {
                if (item.observation_id) onOpenReport(await api.goalObservation(workspaceId, goal.id, item.observation_id));
            })}>Open reported value</button>
                : canEdit && <ActionButton type="button" disabled={busy} onClick={() => setSelected(item.id)}>
                    Report measured value
                </ActionButton>}
        </li>)}</ul>}
        {selected && canEdit && <ActionForm className="goal-form" onSubmit={report}>
            <h4>Report scheduled measurement</h4>
            <label>Check-in value<input inputMode="decimal" required value={value}
                onChange={event => setValue(event.target.value)}/></label>
            <label>Measurement evidence<textarea dir="auto" rows={3} required minLength={10} maxLength={1000} value={note}
                onChange={event => setNote(event.target.value)}/></label>
            <button type="submit" disabled={busy}>Save for review</button>
        </ActionForm>}
        {cursor && <button type="button" disabled={busy} onClick={() => void run(async () => {
            const page = await api.goalCheckIns(workspaceId, goal.id, cursor);
            setCheckIns(rows => [...rows, ...page.items]);
            setCursor(page.next_cursor);
        })}>Load earlier check-ins</button>}
    </details>;
}
