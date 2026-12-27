import { CreationActions, useCreation } from './CreationActions';
import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from 'react';
import { ActionButton, ActionForm } from './Access';
import { api, type Mission, type Project, type ProjectWork, type WorkInboxItem } from './api';
import { manualTaskPath, projectPath, taskPath, workspacePath } from './routes';
import { Icon } from './ui/Icon';
import ProjectWorkMap from './ProjectWorkMap';
import ProjectSites from './ProjectSites';
import ProjectExecutionSetup from './ProjectExecutionSetup';
import ProjectExternalOperations from './ProjectExternalOperations';
import './ProjectsPanel.css';
export default function ProjectsPanel({archived,  workspaceId, projectId, missions, navigate }: {
    archived?: boolean; workspaceId: string;
    projectId?: string;
    missions: Mission[];
    navigate: (path: string) => void;
}) {
    const [projects, setProjects] = useState<Project[]>([]);
    const [cursor, setCursor] = useState<string | null>(null);
    const [showArchived, setShowArchived] = useState(false);
    const [listLoading, setListLoading] = useState(true);
    const [listError, setListError] = useState('');
    const [showCreate, setShowCreate] = useState(false);
    const [name, setName] = useState('');
    const [description, setDescription] = useState('');
    const [requestId, setRequestId] = useState(() => crypto.randomUUID());
    const [project, setProject] = useState<Project | null>(null);
    const [work, setWork] = useState<ProjectWork | null>(null);
    const [workView, setWorkView] = useState<'map' | 'list'>('list');
    const [detailLoading, setDetailLoading] = useState(false);
    const [detailError, setDetailError] = useState('');
    const [busy, setBusy] = useState(false);
    const [actionError, setActionError] = useState('');
    const [editing, setEditing] = useState(false);
    const [editName, setEditName] = useState('');
    const [editDescription, setEditDescription] = useState('');
    const [editAliases, setEditAliases] = useState('');
    const [linking, setLinking] = useState(false);
    const [linkKind, setLinkKind] = useState<'task' | 'mission'>('task');
    const [selectedWorkId, setSelectedWorkId] = useState('');
    const [taskCandidates, setTaskCandidates] = useState<WorkInboxItem[]>([]);
    const [candidateCursor, setCandidateCursor] = useState<string | null>(null);
    const [candidateError, setCandidateError] = useState('');
    const listTicket = useRef(0), detailTicket = useRef(0);
    const open = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
        if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
            event.preventDefault();
            navigate(path);
        }
    };
    async function loadProjects(after?: string) {
        const ticket = ++listTicket.current;
        setListLoading(true);
        setListError('');
        try {
            const page = await api.projects(workspaceId, after, showArchived);
            if (ticket !== listTicket.current)
                return;
            setProjects(previous => after ? [...previous, ...page.items.filter(item => !previous.some(old => old.id === item.id))] : page.items);
            setCursor(page.next_cursor);
        }
        catch (cause) {
            if (ticket === listTicket.current) {
                setProjects([]);
                setCursor(null);
                setListError(cause instanceof Error ? cause.message : 'Projects unavailable.');
            }
        }
        finally {
            if (ticket === listTicket.current)
                setListLoading(false);
        }
    }
    useEffect(() => { setProjects([]); setCursor(null); void loadProjects(); return () => { listTicket.current++; }; }, [workspaceId, showArchived]);
    async function loadDetail() {
        if (!projectId)
            return;
        const ticket = ++detailTicket.current;
        setDetailLoading(true);
        setDetailError('');
        try {
            const [item, links] = await Promise.all([api.project(workspaceId, projectId), api.projectWork(workspaceId, projectId)]);
            if (ticket !== detailTicket.current)
                return;
            setProject(item);
            setWork(links);
            setEditName(item.name);
            setEditDescription(item.description);
            setEditAliases(item.aliases?.join('\n') ?? '');
        }
        catch (cause) {
            if (ticket === detailTicket.current) {
                setProject(null);
                setWork(null);
                setDetailError(cause instanceof Error ? cause.message : 'Project unavailable.');
            }
        }
        finally {
            if (ticket === detailTicket.current)
                setDetailLoading(false);
        }
    }
    useEffect(() => { setProject(null); setWork(null); setWorkView('list'); setEditing(false); setLinking(false); void loadDetail(); return () => { detailTicket.current++; }; }, [workspaceId, projectId]);
    const creation = useCreation();
    function cancelCreation() {
        if (busy) return;
        setShowCreate(false);
        requestAnimationFrame(() => document.getElementById('new-project')?.focus());
    }
    async function create(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy || !creation.begin()) return;
        setBusy(true);
        setActionError('');
        try {
            const saved = await api.createProject(workspaceId, { request_id: requestId, name: name.trim(), description: description.trim() });
            if (!creation.live()) return;
            creation.reset();
            setName('');
            setDescription('');
            setRequestId(crypto.randomUUID());
            setShowCreate(false);
            void loadProjects();
            navigate(projectPath(workspaceId, saved.id));
        } catch (cause) {
            if (!creation.live()) return;
            creation.failed(cause);
            setActionError(cause instanceof Error ? cause.message : 'Project could not be created.');
        } finally {
            creation.finish();
            if (creation.mounted.current) setBusy(false);
        }
    }
    async function save(status: Project['status']) {
        if (!project || busy || editName.trim().length < 2)
            return;
        setBusy(true);
        setActionError('');
        try {
            const saved = await api.updateProject(workspaceId, project.id, { expected_version: project.version,
                name: editName.trim(), description: editDescription.trim(),
                aliases: editAliases.split('\n').map(alias => alias.trim()).filter(Boolean), status });
            setProject(saved);
            setEditing(false);
            void loadProjects();
        }
        catch (cause) {
            setActionError(cause instanceof Error ? cause.message : 'Project could not be updated.');
        }
        finally {
            setBusy(false);
        }
    }
    async function loadCandidates(after?: string) {
        setCandidateError('');
        try {
            const page = await api.workInbox(workspaceId, after);
            setTaskCandidates(previous => after ? [...previous, ...page.items.filter(item => !previous.some(old => old.id === item.id))] : page.items);
            setCandidateCursor(page.next_cursor);
        }
        catch (cause) {
            setCandidateError(cause instanceof Error ? cause.message : 'Tasks unavailable.');
        }
    }
    async function changeLink(kind: 'task' | 'mission', id: string, add: boolean) {
        if (!project || busy)
            return;
        setBusy(true);
        setActionError('');
        try {
            if (kind === 'task')
                await (add ? api.linkProjectTask(workspaceId, project.id, id) : api.unlinkProjectTask(workspaceId, project.id, id));
            else
                await (add ? api.linkProjectMission(workspaceId, project.id, id) : api.unlinkProjectMission(workspaceId, project.id, id));
            setSelectedWorkId('');
            setLinking(false);
            await loadDetail();
        }
        catch (cause) {
            setActionError((cause instanceof Error ? cause.message : 'Project work could not be changed.') + ' Refresh the project before retrying.');
        }
        finally {
            setBusy(false);
        }
    }
    async function loadMoreWork(kind: 'task' | 'mission') {
        if (!project || !work)
            return;
        const after = kind === 'task' ? work.next_task_cursor : work.next_mission_cursor;
        if (!after)
            return;
        setBusy(true);
        setActionError('');
        try {
            const page = await api.projectWork(workspaceId, project.id, kind, after);
            setWork(previous => previous ? kind === 'task' ? { ...previous, tasks: [...previous.tasks, ...page.tasks], next_task_cursor: page.next_task_cursor } :
                { ...previous, missions: [...previous.missions, ...page.missions], next_mission_cursor: page.next_mission_cursor } : previous);
        }
        catch (cause) {
            setActionError(cause instanceof Error ? cause.message : 'More project work could not be loaded.');
        }
        finally {
            setBusy(false);
        }
    }
    if (!projectId)
        return <section className="projects-panel" aria-label="Workspace projects">
    <div className="projects-intro"><p>Group related tasks and missions around a shared outcome.</p>
      {!archived && <ActionButton id="new-project" permission="edit" type="button" className="primary-button"
        aria-expanded={showCreate} disabled={busy} onClick={() => showCreate ? cancelCreation() : setShowCreate(true)}>＋ New project</ActionButton>}</div>
    {!archived && showCreate && <ActionForm className="creation-form project-create" onSubmit={event => { void create(event); }}><h3>Name the project</h3>
      <small>All fields are required unless marked optional.</small>
      <label>Project name<input disabled={busy || creation.uncertain} dir="auto" autoFocus required pattern=".*\S.*\S.*" minLength={2} maxLength={120} value={name} onChange={event => setName(event.target.value)} placeholder="e.g. Store catalog"/></label>
      <details><summary>Optional description</summary><label>Description <span>(optional)</span><textarea disabled={busy || creation.uncertain} dir="auto" maxLength={500} rows={3} value={description} onChange={event => setDescription(event.target.value)} placeholder="What work belongs here?"/></label></details>
      <CreationActions busy={busy} uncertain={creation.uncertain} error={actionError}
        label="Create project" cancel={cancelCreation} restart={() => {
          creation.reset();
          setRequestId(crypto.randomUUID());
          setActionError('');
        }}/></ActionForm>}
    {!showCreate && actionError && <p role="alert" className="project-alert">{actionError}</p>}
    <div className="projects-list-toolbar"><label><input type="checkbox" checked={showArchived} onChange={event => setShowArchived(event.target.checked)}/> Show archived</label>
      <button type="button" disabled={listLoading} onClick={() => void loadProjects()}>Refresh</button></div>
    {listError && <p role="alert" className="project-alert">Projects could not be loaded: {listError}</p>}
    {listLoading && <p role="status">Loading projects…</p>}
    {!listLoading && !listError && !projects.length && <div className="projects-empty"><span aria-hidden="true"><Icon name="project"/></span><h3>No projects yet</h3><p>Create one when several tasks or missions share an outcome. Individual work can still stand alone.</p></div>}
    {!listLoading && !listError && projects.length > 0 && <div className="projects-directory">
      <div className="projects-columns" aria-hidden="true"><span>Project</span><span>Status</span></div>
      <ul className="projects-list">{projects.map(item => <li key={item.id}><a href={projectPath(workspaceId, item.id)} onClick={open(projectPath(workspaceId, item.id))}>
        <span className="project-card-icon"><Icon name="project" size={17}/></span>
        <span><strong dir="auto">{item.name}</strong>{item.description && <small dir="auto">{item.description}</small>}</span>
        <span className="project-card-status" data-status={item.status}>{item.status}</span><Icon name="chevronRight" size={15}/>
      </a></li>)}</ul>
    </div>}
    {cursor && !listError && <button type="button" disabled={listLoading} onClick={() => void loadProjects(cursor)}>Load more projects</button>}
  </section>;
    const back = workspacePath(workspaceId, 'projects');
    return <section className="projects-panel project-detail" aria-label="Project details">
    <a href={back} className="workspace-back-link" onClick={open(back)}>← All projects</a>
    {detailLoading && <p role="status">Loading project…</p>}
    {detailError && <p role="alert" className="project-alert">Project could not be loaded: {detailError} <button type="button" onClick={() => void loadDetail()}>Retry</button></p>}
    {project && !detailLoading && <>
      <div className="project-detail-heading"><div><p className="eyebrow">{project.status === 'archived' ? 'ARCHIVED PROJECT' : 'PROJECT'}</p><h2>{project.name}</h2><p>{project.description || 'Group related missions and tasks here.'}</p></div>
        <ActionButton permission="edit" type="button" onClick={() => { setEditing(value => !value); setActionError(''); }}>{editing ? 'Cancel' : 'Edit project'}</ActionButton></div>
      {actionError && <p role="alert" className="project-alert">{actionError}</p>}
      {editing && <ActionForm className="project-create" onSubmit={event => { event.preventDefault(); void save(project.status); }}><h3>Edit project</h3>
        <label>Project name<input dir="auto" required minLength={2} maxLength={120} value={editName} onChange={event => setEditName(event.target.value)}/></label>
        <label>Description <span>(optional)</span><textarea dir="auto" rows={3} maxLength={500} value={editDescription} onChange={event => setEditDescription(event.target.value)}/></label>
        <label>Alternate names <span>(one per line)</span><textarea dir="auto" rows={2} maxLength={1451}
          value={editAliases} onChange={event => setEditAliases(event.target.value)}/></label>
        <div className="project-form-actions"><button type="submit" disabled={busy || editName.trim().length < 2}>{busy ? 'Saving…' : 'Save changes'}</button>
          <button type="button" disabled={busy} onClick={() => void save(project.status === 'active' ? 'archived' : 'active')}>{project.status === 'active' ? 'Archive project' : 'Restore project'}</button></div></ActionForm>}
      <ProjectSites key={project.id} workspaceId={workspaceId} projectId={project.id} projectName={project.name}
        projectVersion={project.version} archived={project.status === 'archived'}/>
      <div className="project-work-heading"><div><h3>Missions and tasks</h3></div>
        <ActionButton permission="edit" type="button" disabled={project.status === 'archived'} onClick={() => { setLinking(value => !value); setSelectedWorkId(''); if (!linking)
            void loadCandidates(); }}>{linking ? 'Cancel' : <>{<Icon name="add"/>} Add existing work</>}</ActionButton></div>
      {work && <div className="project-work-view" role="group" aria-label="Project work view"><button type="button" aria-pressed={workView === 'list'} onClick={() => setWorkView('list')}>List</button><button type="button" aria-pressed={workView === 'map'} onClick={() => setWorkView('map')}>Map</button></div>}
      {linking && <div className="project-link-form"><label>Work type <select value={linkKind} onChange={event => { setLinkKind(event.target.value as 'task' | 'mission'); setSelectedWorkId(''); }}><option value="task">Task</option><option value="mission">Mission</option></select></label>
        <label>Choose work <select value={selectedWorkId} onChange={event => setSelectedWorkId(event.target.value)}><option value="">Select {linkKind}</option>
          {linkKind === 'task' ? taskCandidates.filter(item => !work?.tasks.some(link => link.id === item.id)).map(item => <option key={item.id} value={item.id}>{item.title}</option>) :
                    missions.filter(item => !work?.missions.some(link => link.id === item.id)).map(item => <option key={item.id} value={item.id}>{item.objective}</option>)}</select></label>
        <button type="button" disabled={!selectedWorkId || busy} onClick={() => void changeLink(linkKind, selectedWorkId, true)}>{busy ? 'Saving…' : 'Add to project'}</button>
        {linkKind === 'task' && candidateCursor && <button type="button" onClick={() => void loadCandidates(candidateCursor)}>Load more tasks</button>}
        {candidateError && <p role="alert">{candidateError}</p>}
      </div>}
      {work && workView === 'map' && true && <ProjectWorkMap workspaceId={workspaceId} project={project} work={work} navigate={navigate} onList={() => setWorkView('list')}/>}
      {work && (workView === 'list') && <div className="project-work-grid"><section><h4>Missions <span>{work.missions.length}{work.next_mission_cursor ? '+' : ''}</span></h4>
        {work.missions.length ? <ul>{work.missions.map(item => <li key={item.id}><a href={workspacePath(workspaceId, 'missions', item.id)} onClick={open(workspacePath(workspaceId, 'missions', item.id))}><strong dir="auto">{item.objective}</strong><small>{item.state.replaceAll('_', ' ')}</small></a>
          <ActionButton permission="edit" type="button" disabled={busy} onClick={() => void changeLink('mission', item.id, false)} aria-label={`Unlink from project — ${item.objective} in ${project.name}`}>Unlink from project</ActionButton></li>)}</ul> : <p>No linked missions.</p>}
        {work.next_mission_cursor && <button type="button" disabled={busy} onClick={() => void loadMoreWork('mission')}>Load more missions</button>}</section>
        <section><h4>Tasks <span>{work.tasks.length}{work.next_task_cursor ? '+' : ''}</span></h4>
          {work.tasks.length ? <ul>{work.tasks.map(item => {
                        const path = item.mission_id ? taskPath(workspaceId, item.mission_id, item.id) : manualTaskPath(workspaceId, item.id);
                        return <li key={item.id}><a href={path} onClick={open(path)}><strong dir="auto">{item.title}</strong><small>{item.state.replaceAll('_', ' ')}</small></a>
            <ActionButton permission="edit" type="button" disabled={busy} onClick={() => void changeLink('task', item.id, false)} aria-label={`Unlink from project — ${item.title} in ${project.name}`}>Unlink from project</ActionButton></li>;
                    })}</ul> : <p>No linked tasks.</p>}
          {work.next_task_cursor && <button type="button" disabled={busy} onClick={() => void loadMoreWork('task')}>Load more tasks</button>}</section></div>}
      <details className="settings-disclosure"><summary>Execution and external operations</summary>
        <ProjectExecutionSetup key={project.id} workspaceId={workspaceId} projectId={project.id} archived={project.status === 'archived'}/>
        <ProjectExternalOperations key={project.id + ':operations'} workspaceId={workspaceId} projectId={project.id} archived={project.status === 'archived'}/>
      </details>
      <button type="button" className="project-refresh" disabled={detailLoading} onClick={() => void loadDetail()}>Refresh project</button>
    </>}
  </section>;
}
