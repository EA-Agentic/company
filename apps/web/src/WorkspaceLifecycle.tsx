import { useEffect, useId, useState } from 'react';
import { ActionButton, ActionForm, useAccess } from './Access';
import { api, type Workspace, type WorkspaceLifecycleUpdate } from './api';

export default function WorkspaceLifecycle({ workspace, onChange }: {
    workspace: Workspace;
    onChange: (workspace: Workspace) => void;
}) {
    const access = useAccess();
    const nameHint = useId();
    const [name, setName] = useState(workspace.name);
    const [description, setDescription] = useState(workspace.description);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [message, setMessage] = useState('');
    useEffect(() => {
        setName(workspace.name);
        setDescription(workspace.description);
    }, [workspace.id, workspace.name, workspace.description, workspace.version]);
    if (!access?.manage || workspace.version === undefined) return null;

    const dirty = name.trim() !== workspace.name || description.trim() !== workspace.description;
    async function save(update: Omit<WorkspaceLifecycleUpdate, 'expected_version'>) {
        if (busy || workspace.version === undefined) return;
        setBusy(true);
        setError('');
        setMessage('');
        try {
            const result = await api.updateWorkspace(workspace.id, {...update, expected_version: workspace.version});
            onChange(result);
            setMessage(update.status === 'archived' ? 'Workspace archived.'
                : update.status === 'active' ? 'Workspace reopened.' : 'Workspace settings saved.');
        } catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not update Workspace settings.');
        } finally {
            setBusy(false);
        }
    }
    async function refresh() {
        if (busy) return;
        setBusy(true);
        setError('');
        setMessage('');
        try {
            const current = await api.workspace(workspace.id);
            onChange(current);
            setName(current.name);
            setDescription(current.description);
        } catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not load current Workspace settings.');
        } finally {
            setBusy(false);
        }
    }

    return <details className="settings-disclosure">
        <summary>Workspace name and status</summary>
        <ActionForm permission="manage" className="form-panel" onSubmit={event => {
            event.preventDefault();
            if (dirty) void save({name: name.trim(), description: description.trim()});
        }}>
            <label>Workspace name <input aria-describedby={nameHint} dir="auto" value={name} minLength={2} maxLength={120} required
                disabled={busy} onChange={event => setName(event.target.value)}/></label>
            <small className="ux-writing-hint" id={nameHint}>{name.trim().length < 2 ? 'Enter at least 2 characters after trimming spaces.' : 'The name appears in the workspace switcher.'}</small>
            <label>Description <textarea dir="auto" value={description} maxLength={500} rows={3}
                disabled={busy} onChange={event => setDescription(event.target.value)}/></label>
            <ActionButton permission="manage" type="submit" className="primary-button"
                disabled={busy || !dirty || name.trim().length < 2}>Save workspace settings</ActionButton>
            {error && <p role="alert" className="error-banner">{error}</p>}
            {error && <button type="button" disabled={busy} onClick={() => void refresh()}>Load saved settings</button>}
            {message && <p role="status">{message}</p>}
            <p>Archiving stops new work. Work already submitted can finish and remains available for review.</p>
            <ActionButton permission="manage" type="button" disabled={busy || dirty}
                onClick={() => void save({status: workspace.archived_at ? 'active' : 'archived'})}>
                {workspace.archived_at ? 'Reopen workspace' : 'Archive workspace'}
            </ActionButton>
        </ActionForm>
    </details>;
}
