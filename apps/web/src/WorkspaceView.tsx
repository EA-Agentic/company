import BrandWeave from './ui/BrandWeave';
import { ActionButton, ReadOnlyWorkspaceBoundary, useAccess, useWorkspaceAccessDenied } from './Access';
import { Fragment, lazy, Suspense, useEffect, useRef, useState, type MouseEvent } from 'react';
import type { Blueprint, ProjectContext, Workspace } from './api';
import type { Route, WorkspaceTab } from './routes';
import { conversationPath, inboxAttentionPath, manualTaskPath, taskAssistantPath, workspaceAssistantPath, workspacePath } from './routes';
import { useMissions } from './useMissions';
import { hasSpaNavigation } from './useRoute';
import WorkspaceDashboard from './WorkspaceDashboard';
import { workspaceSections } from './workspaceNavigation';
import { Icon } from './ui/Icon';
import ChunkBoundary from './ui/ChunkBoundary';
import {emptyAttachmentDraft} from './ConversationAttachments';
import type { WorkPosition } from './WorkInbox';
import {readContextVersion} from './pendingReads';
const ReviewInbox = lazy(() => import('./ReviewInbox'));
const SkillImprovements = lazy(() => import('./SkillImprovements'));
const ProcessImprovements = lazy(() => import('./ProcessImprovements'));
const DirectorPanel = lazy(() => import('./DirectorPanel'));
const MissionsPanel = lazy(() => import('./MissionsPanel'));
const ManualTasks = lazy(() => import('./ManualTasks'));
const OrganizationPanel = lazy(() => import('./OrganizationPanel'));
const AgentDetail = lazy(() => import('./AgentDetail'));
const SourcesPanel = lazy(() => import('./SourcesPanel'));
const ModelConnections = lazy(() => import('./ModelConnections'));
const WorkspaceOperations = lazy(() => import('./WorkspaceAdministration').then(module => ({default: module.WorkspaceOperations})));
const WorkspaceAdministration = lazy(() => import('./WorkspaceAdministration'));
const WorkspaceVersionControl = lazy(() => import('./WorkspaceVersionControl'));
const WorkspaceRegistry = lazy(() => import('./WorkspaceRegistry'));
const McpServers = lazy(() => import('./McpServers'));
const KnowledgePanel = lazy(() => import('./KnowledgePanel'));
const ProjectsPanel = lazy(() => import('./ProjectsPanel'));
const GoalsPanel = lazy(() => import('./GoalsPanel'));
const RoutinePanel = lazy(() => import('./RoutinePanel'));
const WorkspaceLifecycle = lazy(() => import('./WorkspaceLifecycle'));
const WorkInbox = lazy(() => import('./WorkInbox'));
const ConversationsPanel = lazy(() => import('./ConversationsPanel'));
export default function WorkspaceView({ workspace, blueprint, identityId, route, navigate, onWorkspaceChange }: {
    workspace: Workspace;
    blueprint?: Blueprint;
    identityId: string;
    route: Extract<Route, {
        screen: 'workspace';
    }>;
    navigate: (path: string) => void;
    onWorkspaceChange: (workspace: Workspace) => void;
}) {
    const ArchiveBoundary = workspace.archived_at ? ReadOnlyWorkspaceBoundary : Fragment;
    const access = useAccess();
    const workspaceAccessDenied = useWorkspaceAccessDenied();
    const store = useMissions(workspace.id);
    const [objective, setObjective] = useState('');
    const [assistantDraft, setAssistantDraft] = useState('');
    const [assistantProject, setAssistantProject] = useState<ProjectContext | null>(null);
    const [draftFiles, setDraftFiles] = useState(emptyAttachmentDraft);
    const [taskListVersion, setTaskListVersion] = useState(0);
    const heading = useRef<HTMLHeadingElement>(null);
    const workPosition = useRef<WorkPosition | null>(null);
    const returned=workPosition.current;
    const workReturn=returned && returned.context===readContextVersion() && returned.id===route.taskId && (returned.scope===identityId+':'+workspace.id || returned.scope===identityId+':'+workspace.id+':attention') ? returned.returnPath : undefined;
    const routeKey = [workspace.id, route.tab, route.newTask, route.newConversation, route.taskAssistant, route.missionId, route.taskId, route.projectId, route.goalId, route.agentId, route.agentView, route.sourceId, route.sourceRevision, route.improvementId, route.inboxView].join(':');
    const previousRoute = useRef(routeKey);
    useEffect(() => {
        const changed = previousRoute.current !== routeKey;
        previousRoute.current = routeKey;
        if (window.location.hash || (!changed && !hasSpaNavigation()))
            return;
        const frame = window.requestAnimationFrame(() => {
            // The queue and its parent can schedule focus for the same frame.
            // Keep the exact restored row when the child already handled return.
            const active = document.activeElement;
            if (!route.taskId && returned?.context === readContextVersion() &&
                active instanceof HTMLElement && active.matches('.work-inbox-row') &&
                active.dataset.taskId === returned.id) return;
            heading.current?.focus({preventScroll: true});
        });
        return () => window.cancelAnimationFrame(frame);
    }, [routeKey]);
    const go = (tab: WorkspaceTab, missionId?: string) => navigate(workspacePath(workspace.id, tab, missionId));
    const selectedMission = store.missions.find(m => m.id === route.missionId);
    const isNew = route.tab === 'missions' && route.missionId === 'new';
    const detail = route.tab === 'missions' && !!route.missionId && !isNew;
    const fromReview = detail && new URLSearchParams(window.location.search).has('review');
    const title = route.newTask ? 'Create a task' : route.taskId ? 'Task details' : route.projectId ? 'Project details' : route.goalId ? 'Goal details' : route.sourceId ? 'Knowledge source' : route.agentView ? 'Agent configuration' : route.agentId ? 'Agent profile' : isNew ? 'Start a mission' : detail ? 'Mission details' : route.taskAssistant ? 'Task assistant' : workspaceSections.find(item => item.tab === route.tab)!.label;
    useEffect(() => { document.title = `${title} · ${workspace.name} · Agentic Company`; }, [title, workspace.name]);
    const open = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
        if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
            event.preventDefault();
            navigate(path);
        }
    };
    return <>
    {route.tab !== 'overview' && <header className={detail && !route.taskId ? 'workspace-page-header mission-detail-header' : 'workspace-page-header'}><div><h1 ref={heading} tabIndex={-1}>{title}</h1></div>
        {route.tab === 'missions' && !workspace.archived_at && !isNew && !detail && !route.taskId && store.missions.length > 0 && <ActionButton permission="edit" className="primary-button" onClick={() => go('missions', 'new')}>Start a mission <span>{<Icon name="add"/>}</span></ActionButton>}
      </header>}
    {workspace.archived_at && <p role="status" className="quiet">Archived workspace. Existing work remains available for review.</p>}
    {route.tab !== 'overview' && store.error && <div className="error-banner" role="alert">{store.error}
      <button disabled={!!store.busy} onClick={() => { void store.refresh(); }}>Refresh missions</button></div>}
    {store.pollPaused && <p role="status" className="quiet">Automatic Mission checks are paused. {route.tab==='overview'?<button type="button" onClick={()=>{void store.refresh();}}>Refresh missions</button>:'Use Refresh missions to check again.'}</p>}
    <ChunkBoundary key={route.tab} message="This workspace section could not load. You can open another section or reload this page. Reloading may discard unsaved edits." actionLabel="Reload this page" onFallback={() => window.location.reload()}>
    <Suspense fallback={<p role="status">Loading workspace section…</p>}>
    {route.tab === 'overview' && <WorkspaceDashboard heading={subtitle => <header className="workspace-header">
      <div><p className="workspace-home-kicker"><bdi>{workspace.name}</bdi> · Workspace</p>
        <h1 ref={heading} tabIndex={-1}>Let’s move work forward.</h1>
        <p>{subtitle}</p></div>
      <BrandWeave/>
    </header>} workspaceId={workspace.id} blueprintId={workspace.blueprint_id} operatingModel={blueprint?.operating_model ?? 'custom'} identityId={identityId} missions={store.missions} missionLoading={store.loading} missionError={store.error} onRefreshMissions={store.refresh} navigate={navigate} archived={!!workspace.archived_at} assistantDraft={assistantDraft} onAssistantDraftChange={setAssistantDraft}
      assistantProject={assistantProject} onAssistantProjectChange={setAssistantProject} draftFiles={draftFiles} onDraftFilesChange={setDraftFiles}/>}
    {route.tab === 'missions' && <>
      {fromReview && <a href={workspacePath(workspace.id,'reviews')} onClick={open(workspacePath(workspace.id,'reviews'))}
        className="workspace-back-link">← Decisions</a>}
      {(detail || isNew) && !route.taskId && <button className={detail ? 'text-button workspace-back-link mission-detail-back' : 'text-button workspace-back-link'} onClick={() => go('missions')}>← All missions</button>}
      {isNew && workspace.archived_at ? <p role="status">Mission creation is unavailable in this archived workspace.</p>
        : isNew && (workspaceAccessDenied || (access && !access.edit)) ? <p role="status">Creating a mission requires editor access.</p>
        : isNew ? <DirectorPanel workspaceId={workspace.id} defaultPerspective={blueprint?.operating_model ?? 'custom'} objective={objective} onObjectiveChange={setObjective} busy={!!store.busy} onCancel={() => go('missions')} onSubmit={async () => {
                    const id = await store.create(objective);
                    if (id) {
                        setObjective('');
                        go('missions', id);
                    }
                    return !!id;
                }}/> : detail && !store.loading && !selectedMission ? <div className="empty-state"><h3>{store.error ? 'Unable to load mission' : 'Mission unavailable'}</h3><p>{store.error ? 'Refresh before deciding what to do next.' : 'This mission is not in the current workspace. Return to the list or refresh.'}</p>
          <button onClick={() => { void store.refresh(); }}>Refresh missions</button></div> :
                <MissionsPanel archived={!!workspace.archived_at} workspaceId={workspace.id} store={store} missionId={route.missionId} taskId={route.taskId} navigate={navigate} returnPath={workReturn} onOpen={id => go('missions', id)}/>}
    </>}
    {(route.tab === 'conversations' || route.tab === 'assistant') && <ConversationsPanel key={`${workspace.id}:${route.tab}`} workspaceId={workspace.id}
      startNew={route.newConversation} taskAssistant={route.taskAssistant || route.tab === 'assistant'} initialAgentId={route.newConversationAgentId}
      assistantDesk={route.tab === 'assistant' ? {workspaceName:workspace.name,identityId,archived:!!workspace.archived_at} : undefined}
      initialConversationId={route.conversationId} initialDraft={route.tab === 'assistant' ? assistantDraft : undefined}
      onNewAssistantDraftChange={setAssistantDraft} newAssistantProject={assistantProject} onNewAssistantProjectChange={setAssistantProject}
      newAssistantFiles={draftFiles} onNewAssistantFilesChange={setDraftFiles}
      onOpenConversation={id => navigate(route.tab === 'assistant' ? workspaceAssistantPath(workspace.id, id) : conversationPath(workspace.id, id))}
      onCreated={id => navigate(route.tab === 'assistant' ? workspaceAssistantPath(workspace.id, id) : route.taskAssistant ? taskAssistantPath(workspace.id, id) : conversationPath(workspace.id, id))}
      onOpenTaskAssistant={() => navigate(workspaceAssistantPath(workspace.id))}/>}
    {route.tab === 'knowledge' && <ArchiveBoundary><KnowledgePanel key={workspace.id} workspaceId={workspace.id} sourceId={route.sourceId} revision={route.sourceRevision} navigate={navigate}/></ArchiveBoundary>}
    {route.tab === 'reviews' && <>
        {!route.improvementId && <nav className="inbox-views" aria-label="Inbox views">
          <a href={workspacePath(workspace.id,'reviews')} onClick={open(workspacePath(workspace.id,'reviews'))}
            aria-current={route.inboxView ? undefined : 'page'}>Decisions</a>
          <a href={inboxAttentionPath(workspace.id)} onClick={open(inboxAttentionPath(workspace.id))}
            aria-current={route.inboxView === 'attention' ? 'page' : undefined}>Work needing attention</a>
        </nav>}
        {route.inboxView === 'attention' ?
          <WorkInbox archived={!!workspace.archived_at} key={`${identityId}:${workspace.id}:attention`} workspaceId={workspace.id} identityId={identityId}
            refreshKey={taskListVersion} navigate={navigate} position={workPosition} attentionOnly/> :
          <>
            {!route.improvementId && <ReviewInbox key={identityId+':'+workspace.id} workspaceId={workspace.id} navigate={navigate}/>}
            <SkillImprovements key={workspace.id} workspaceId={workspace.id} improvementId={route.improvementId} navigate={navigate}/>
            {!route.improvementId && <ProcessImprovements key={workspace.id} workspaceId={workspace.id}/>}
          </>}
    </>}
    {route.tab === 'tasks' && (route.newTask ? <>
      <a className="text-button workspace-back-link" href={workspacePath(workspace.id, 'tasks')} onClick={open(workspacePath(workspace.id, 'tasks'))}>← All tasks</a>
      {workspace.archived_at ? <p role="status">Task creation is unavailable in this archived workspace.</p>
        : workspaceAccessDenied || (access && !access.edit) ? <p role="status">Creating a task requires editor access.</p>
        : <ManualTasks key={identityId + ':' + workspace.id + ':new'} workspaceId={workspace.id} navigate={navigate} showList={false}
        onCreated={taskId => navigate(manualTaskPath(workspace.id, taskId))}/>}
    </> : <div className={`workspace-task-layout${route.taskId ? ' has-task-detail' : ''}`}>
      <WorkInbox archived={!!workspace.archived_at} key={`${identityId}:${workspace.id}`} workspaceId={workspace.id} identityId={identityId}
        selectedTaskId={route.taskId} refreshKey={taskListVersion} navigate={navigate} position={workPosition}/>
      {route.taskId && <ArchiveBoundary><ManualTasks key={workspace.id + route.taskId} workspaceId={workspace.id} taskId={route.taskId}
        navigate={navigate} returnPath={workReturn} onChanged={() => setTaskListVersion(version => version + 1)}/></ArchiveBoundary>}
    </div>)}
    {route.tab === 'projects' && <ProjectsPanel archived={!!workspace.archived_at} key={workspace.id} workspaceId={workspace.id} projectId={route.projectId} missions={store.missions} navigate={navigate}/>}
    {route.tab === 'goals' && <><GoalsPanel archived={!!workspace.archived_at} key={workspace.id} workspaceId={workspace.id} goalId={route.goalId} navigate={navigate}
      missions={store.missions} onMissionChange={store.remember}/>{!route.goalId&&<RoutinePanel key={workspace.id+':'+identityId} workspaceId={workspace.id} archived={!!workspace.archived_at}/>}</>}
    {route.tab === 'team' && <ArchiveBoundary>{route.agentId ? <AgentDetail key={`${workspace.id}:${route.agentId}`} workspaceId={workspace.id} agentId={route.agentId} initialView={route.agentView} navigate={navigate}/> : <OrganizationPanel workspaceId={workspace.id} navigate={navigate}/>}</ArchiveBoundary>}
    {route.tab === 'settings' && access && <SettingsHub key={JSON.stringify([workspace.id,identityId,access.mode,access.role,access.manage,workspace.archived_at])}
      workspace={workspace} identityId={identityId} onWorkspaceChange={onWorkspaceChange}/>}
    </Suspense>
    </ChunkBoundary>
  </>;
}

function SettingsHub({workspace,identityId,onWorkspaceChange}:{
  workspace:Workspace;identityId:string;onWorkspaceChange:(workspace:Workspace)=>void;
}) {
  const access=useAccess();
  const configure=access?.manage && !workspace.archived_at;
  const [repositories,setRepositories]=useState(false);
  const [registryOpen,setRegistryOpen]=useState(false);
  const stack=useRef<HTMLDivElement>(null);
  const picker=useRef<HTMLElement>(null);

  function followHash(){
    const id=window.location.hash.slice(1);
    const target=id && document.getElementById(id);
    const group=target && target.closest('.workspace-settings-stack > *');
    if(!stack.current)return;
    picker.current?.querySelectorAll('a').forEach(link=>{
      const section=document.getElementById(link.hash.slice(1));
      if(group && section && (group===section || group.contains(section))) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    });
    for(const child of stack.current.children) {
      child.toggleAttribute('data-current-setting',child===group);
    }
    if(!target||!group)return;
    const panel=target.closest('details') ?? target.querySelector(':scope > details');
    if(panel instanceof HTMLDetailsElement)panel.open=true;
    const focus=(panel===target && id!=='model-budget') || (target.tabIndex===-1 && !target.hasAttribute('tabindex'))
      ? panel?.querySelector('summary') ?? target : target;
    if(focus instanceof HTMLElement){
      focus.focus({preventScroll:true});
      focus.scrollIntoView({block:'start'});
    }
  }

  useEffect(()=>{
    // This component mounts inside the lazy panel boundary, after deep-link targets exist.
    let frame=requestAnimationFrame(followHash);
    const changed=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(followHash);};
    window.addEventListener('hashchange',changed);
    return ()=>{cancelAnimationFrame(frame);window.removeEventListener('hashchange',changed);};
  },[]);
  return <>
    <p className="settings-intro">{workspace.archived_at
      ? 'This workspace is archived. Configuration changes require an administrator to reopen it.'
      : configure ? 'Manage this workspace. Opening a setting does not start a run.'
      : 'Ask a workspace administrator to manage connections, spending, access or operations.'}</p>
    <nav ref={picker} tabIndex={-1} className="settings-purpose-links" aria-label="Settings areas"
      onClick={event=>{
        const link=event.target instanceof Element && event.target.closest('a');
        if(link && link.hash===window.location.hash)followHash();
      }}>
      {configure && <>
        <a href="#model-settings">Models and spending</a>
        <a href="#workspace-members">Members and access</a>
        <a href="#tool-connections">Tools and connections</a>
        <a href="#operations">Operations and recovery</a>
      </>}
      <a href="#repository-setup">Repositories</a>
      <a href="#version-control">Configuration versions</a>
      {access?.manage && workspace.version!==undefined && <a href="#workspace-lifecycle">Workspace</a>}
    </nav>
    <div ref={stack} className="workspace-settings-stack">
      {configure && <>
        <WorkspaceAdministration workspaceId={workspace.id} identityId={identityId}/>
        <section id="tool-connections"><McpServers workspaceId={workspace.id}/></section>
        <WorkspaceOperations workspaceId={workspace.id}/>
      </>}
      <details className="settings-disclosure" id="repository-setup" tabIndex={-1}
        onToggle={event=>setRepositories(event.currentTarget.open)}>
        <summary>Repositories and code sources</summary>
        {repositories && <Suspense fallback={<p role="status">Loading repositories…</p>}>
          {workspace.archived_at
            ? <ReadOnlyWorkspaceBoundary><SourcesPanel workspaceId={workspace.id}/></ReadOnlyWorkspaceBoundary>
            : <SourcesPanel workspaceId={workspace.id}/>}
        </Suspense>}
      </details>
      <details className="settings-disclosure" id="version-control" tabIndex={-1}>
        <summary>Native configuration version control</summary>
        <WorkspaceVersionControl workspaceId={workspace.id} archived={!!workspace.archived_at}/>
        <details className="settings-disclosure" onToggle={event=>setRegistryOpen(event.currentTarget.open)}>
          <summary>Private registry</summary>
          {registryOpen&&<Suspense fallback={<p role="status">Loading private registry…</p>}>
            <WorkspaceRegistry workspaceId={workspace.id} archived={!!workspace.archived_at}/>
          </Suspense>}
        </details>
      </details>
      {access?.manage && workspace.version!==undefined && <section id="workspace-lifecycle">
        <WorkspaceLifecycle workspace={workspace} onChange={onWorkspaceChange}/>
      </section>}
      {configure && <ModelConnections workspaceId={workspace.id}/>}
      <button className="settings-return" type="button" onClick={()=>picker.current?.focus()}>Back to settings areas</button>
    </div>
  </>;
}
