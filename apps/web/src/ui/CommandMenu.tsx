import { useEffect, useRef, useState, type RefObject } from 'react';
import { useAccess } from '../Access';
import { api, type Project } from '../api';
import { newManualTaskPath, projectPath, workspaceAssistantPath, workspacePath } from '../routes';
import { workspaceAreas, workspaceSections } from '../workspaceNavigation';
import { commandAvailable, commandPermission } from './commandAccess';
import './CommandMenu.css';

type WorkspaceCommandMenuProps = {
    workspaceId: string;
    projects: Project[];
    archived: boolean;
    open: boolean;
    onOpenChange: (open: boolean) => void;
    triggerRef: RefObject<HTMLButtonElement | null>;
    navigate: (path: string) => void;
};

export default function WorkspaceCommandMenu({workspaceId, projects, archived, open, onOpenChange, triggerRef, navigate}: WorkspaceCommandMenuProps) {
    const access = useAccess();
    const dialog = useRef<HTMLDialogElement>(null);
    const input = useRef<HTMLInputElement>(null);
    const opener = useRef<HTMLElement | null>(null);
    const [query, setQuery] = useState('');
    const [activeIndex, setActiveIndex] = useState(0);
    const requestVersion = useRef(0);
    const [checking, setChecking] = useState(false);
    const [selectionError, setSelectionError] = useState('');
    const pages = access ? workspaceSections.filter(section => commandAvailable(`page:${section.tab}`, access, archived)).map(section => ({
        id: `page:${section.tab}`,
        label: section.label,
        detail: section.area === 'tasks' ? 'Work' : workspaceAreas.find(area => area.area === section.area)?.label ?? 'Workspace',
        path: workspacePath(workspaceId, section.tab),
        kind: 'page' as const,
    })) : [];
    const secondary = projects.filter(project => project.workspace_id === workspaceId).map(project => ({
        id: `project:${project.id}`,
        label: project.name,
        detail: 'Project',
        path: projectPath(workspaceId, project.id),
        kind: 'record' as const,
    }));
    const actions = commandAvailable('action:new-task', access, archived) ? [
        {id: 'action:new-task', label: 'Create a task', detail: 'Start useful work without model setup',
            path: newManualTaskPath(workspaceId), kind: 'action' as const},
        {id: 'action:new-mission', label: 'Plan a mission', detail: 'Break an outcome into accountable work',
            path: workspacePath(workspaceId, 'missions', 'new'), kind: 'action' as const},
        {id: 'action:new-assistant', label: 'Start an Assistant conversation', detail: 'Prepare a request for an Agent',
            path: workspaceAssistantPath(workspaceId), kind: 'action' as const},
    ] : [];
    const commands = access ? [...pages, ...secondary, ...actions] : [];
    const normalized = query.trim().toLocaleLowerCase();
    const filtered = commands.filter(command => !normalized ||
        `${command.label} ${command.detail}`.toLocaleLowerCase().includes(normalized));
    const choose = async (command: typeof commands[number]) => {
        if (checking || !access) return;
        const permission = commandPermission(command.id);
        if (permission) {
            const ticket = ++requestVersion.current;
            setChecking(true);
            setSelectionError('');
            try {
                const [current, workspace] = await Promise.all([
                    api.capabilities(workspaceId),
                    command.kind === 'action' ? api.workspace(workspaceId) : null,
                ]);
                if (ticket !== requestVersion.current || !dialog.current?.open) return;
                if (!commandAvailable(command.id, current, !!workspace?.archived_at)) {
                    setSelectionError('This command is no longer available in this workspace.');
                    window.dispatchEvent(new Event('agentic_company:permissions-refresh'));
                    return;
                }
            } catch {
                if (ticket === requestVersion.current) setSelectionError('Could not confirm access. Try again.');
                return;
            } finally {
                if (ticket === requestVersion.current) setChecking(false);
            }
        }
        onOpenChange(false);
        navigate(command.path);
    };
    useEffect(() => {
        setSelectionError('');
    }, [workspaceId, open]);
    useEffect(() => {
        // Refresh invalidates pending checks but must preserve a completed denial.
        setChecking(false);
        return () => { ++requestVersion.current; };
    }, [workspaceId, open, access, archived]);
    useEffect(() => {
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.isComposing || !(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'k' || open) return;
            const target = event.target as HTMLElement | null;
            if (target?.isContentEditable || target?.closest('input,textarea,select,[contenteditable="true"]')) return;
            event.preventDefault();
            onOpenChange(true);
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [open, onOpenChange]);
    useEffect(() => {
        const element = dialog.current;
        if (!element) return;
        if (open && !element.open) {
            const active = document.activeElement;
            opener.current = active instanceof HTMLElement && active !== document.body ? active : null;
            setQuery('');
            setActiveIndex(0);
            element.showModal();
            window.requestAnimationFrame(() => input.current?.focus());
        } else if (!open && element.open) {
            element.close();
        }
    }, [open]);
    useEffect(() => {
        if (activeIndex >= filtered.length) setActiveIndex(Math.max(0, filtered.length - 1));
    }, [activeIndex, filtered.length]);
    useEffect(() => {
        if (open) dialog.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({block: 'nearest'});
    }, [open, query, activeIndex]);
    return <dialog ref={dialog} className="workspace-command-dialog" id="workspace-command-dialog"
        aria-labelledby="workspace-command-title"
        onCancel={event => {event.preventDefault(); onOpenChange(false);}}
        onClose={() => {
            const previous = opener.current;
            window.requestAnimationFrame(() => {
                if (dialog.current?.open) return;
                if (previous?.isConnected && previous.getClientRects().length) previous.focus();
                else triggerRef.current?.focus();
            });
        }}>
        <div className="workspace-command-content">
            <header>
                <p className="eyebrow">WORKSPACE COMMAND</p>
                <h2 id="workspace-command-title">Find a page or action</h2>
                <p>Search only the pages, projects and actions available in this workspace.</p>
            </header>
            <label className="visually-hidden" htmlFor="workspace-command-search">Find a page or action</label>
            <input dir="auto" ref={input} id="workspace-command-search" type="search" role="combobox" aria-expanded="true"
                aria-controls="workspace-command-results" aria-autocomplete="list"
                aria-activedescendant={filtered[activeIndex] ? `workspace-command-${filtered[activeIndex].id}` : undefined}
                value={query} onChange={event => {
                    ++requestVersion.current;
                    setChecking(false);
                    setSelectionError('');
                    setQuery(event.target.value);
                    setActiveIndex(0);
                }}
                onKeyDown={event => {
                    if (event.nativeEvent.isComposing) return;
                    if (event.key === 'Escape') {event.preventDefault(); onOpenChange(false);}
                    else if (event.key === 'ArrowDown') {event.preventDefault(); setActiveIndex(index => Math.max(0, Math.min(filtered.length - 1, index + 1)));}
                    else if (event.key === 'ArrowUp') {event.preventDefault(); setActiveIndex(index => Math.max(0, index - 1));}
                    else if (event.key === 'Enter' && filtered[activeIndex]) {event.preventDefault(); void choose(filtered[activeIndex]);}
                }}
                placeholder="Find a page or action…" autoComplete="off"/>
            <p role="status" className={access && filtered.length ? 'visually-hidden' : undefined}>
                {!access ? 'Checking workspace access…' : filtered.length
                    ? `${filtered.length} ${filtered.length === 1 ? 'result' : 'results'}. Use the arrow keys to select.`
                    : 'No matching pages or actions.'}
            </p>
            <div id="workspace-command-results" className="workspace-command-results" role="listbox" aria-label="Available pages and actions">
                {filtered.map((command, index) => <button key={command.id} type="button"
                        id={`workspace-command-${command.id}`} role="option" tabIndex={-1} onMouseDown={event => event.preventDefault()} aria-selected={activeIndex === index}
                        onMouseMove={() => setActiveIndex(index)} onClick={() => void choose(command)}>
                        <span><strong dir="auto">{command.label}</strong><small>{command.detail}</small></span>
                        <small className="workspace-command-kind">{command.kind === 'action' ? 'Action' : command.kind === 'record' ? 'Project' : 'Page'}</small>
                    </button>)}
            </div>
            {checking && <p role="status">Checking current access…</p>}
            {selectionError && <p role="alert">{selectionError}</p>}
            <footer><span>Use ↑ ↓ and Enter to navigate</span><button type="button" className="text-button" onClick={() => onOpenChange(false)}>Close · Esc</button></footer>
        </div>
    </dialog>;
}
