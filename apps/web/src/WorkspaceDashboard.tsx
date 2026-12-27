import {useEffect, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode} from 'react';
import {api, ApiError, type Mission, type OperatingModel, type OrgAgent, type OverviewResources, type ProjectContext, type ReviewInbox} from './api';
import {addAttachmentFiles, ConversationAttachments, emptyAttachmentDraft, pastedFiles} from './ConversationAttachments';
import {useAccess} from './Access';
import {agentPath, newConversationPath, newManualTaskPath, workspaceAssistantPath, workspacePath} from './routes';
import {overviewActions} from './overviewModel';
import {readContextVersion} from './pendingReads';
import {currentHomeSource, homeSourceState, homeTaskPath, projectHomeOverview, type HomeSource, type HomeSourceState, type HomeTaskPage} from './homeOverview';
import {workItemStatus, workOwnerLabel} from './workBoard';
import OverviewMap from './OverviewMap';
import {readOverviewQuery} from './overviewQuery';
import OverviewSites from './OverviewSites';
import {Icon} from './ui/Icon';
import AssistantProjectContext from './AssistantProjectContext';
import {UiBadge, UiButton, UiPanel, UiSectionState} from './ui/Primitives';
import {WorkSummaryBody} from './ui/WorkSummary';
import {DraftCapacity, RequestComposerInput, RequestComposerLabel} from './ui/RequestComposer';
import {workSummaryScopeLabel} from './workInboxPresentation';
import './WorkspaceDashboard.css';
import './UX1Dashboard.css';

type SourceValues = {reviews: ReviewInbox; tasks: HomeTaskPage; resources: OverviewResources; agents: OrgAgent[]};
type DashboardData = {[Key in keyof SourceValues]: HomeSource<SourceValues[Key]>};
function emptyData(workspaceId: string, context: string, state: HomeSourceState = 'loading'): DashboardData {
    return {reviews: {workspaceId, context, state, value: null}, tasks: {workspaceId, context, state, value: null},
        resources: {workspaceId, context, state, value: null}, agents: {workspaceId, context, state, value: null}};
}
const initials = (name: string) => Array.from(name.trim()).slice(0, 2).join('').toUpperCase();

export default function WorkspaceDashboard({heading, workspaceId, blueprintId, operatingModel, identityId, missions, missionLoading, missionError, onRefreshMissions, navigate, archived, assistantDraft, onAssistantDraftChange, assistantProject, onAssistantProjectChange, draftFiles, onDraftFilesChange}: {
    heading: (subtitle: string) => ReactNode;
    workspaceId: string; blueprintId: string; operatingModel: OperatingModel; identityId: string;
    missions: Mission[]; missionLoading: boolean; missionError: string | null; onRefreshMissions: () => Promise<void>;
    navigate: (path: string) => void; archived: boolean;
    assistantDraft: string; onAssistantDraftChange: (text: string) => void;
    assistantProject: ProjectContext | null; onAssistantProjectChange: (project: ProjectContext | null) => void;
    draftFiles: typeof emptyAttachmentDraft; onDraftFilesChange: (next: typeof emptyAttachmentDraft) => void;
}) {
    const access = useAccess();
    const accessIdentity = useRef(access);
    const accessEpoch = useRef(0);
    if (accessIdentity.current !== access) {accessIdentity.current = access; accessEpoch.current++;}
    const context = `${readContextVersion()}:${accessEpoch.current}`;
    const [data, setData] = useState<DashboardData>(() => emptyData(workspaceId, context));
    const [missionContext, setMissionContext] = useState<string | null>(null);
    const [sessionExpired, setSessionExpired] = useState(false);
    const generation = useRef(0);
    const currentWorkspace = useRef(workspaceId);
    currentWorkspace.current = workspaceId;
    const [preservedExample, setPreservedExample] = useState('');
    const promptField = useRef<HTMLTextAreaElement>(null);
    const contextDisclosure = useRef<HTMLDetailsElement>(null);
    const architectureDisclosure = useRef<HTMLDetailsElement>(null);
    async function refresh() {
        const ticket = ++generation.current;
        setData(emptyData(workspaceId, context));
        setMissionContext(null);
        const current = () => ticket === generation.current && currentWorkspace.current === workspaceId
            && context === `${readContextVersion()}:${accessEpoch.current}`;
        async function load<Key extends keyof SourceValues>(key: Key, request: () => Promise<SourceValues[Key]>) {
            try {
                const value = await request();
                if (current()) setData(previous => ({...previous, [key]: {workspaceId, context, state: 'ready', value}}));
            } catch (cause) {
                if (current()) setData(previous => ({...previous, [key]: {workspaceId, context,
                    state: cause instanceof ApiError && cause.status === 403 ? 'forbidden' : 'error', value: null}}));
            }
        }
        await Promise.all([load('reviews', () => api.reviews(workspaceId, 0)),
            load('tasks', () => api.workInbox(workspaceId, undefined, {}, true)), load('resources', () => api.overviewResources(workspaceId)),
            load('agents', () => api.orgAgents(workspaceId)),
            onRefreshMissions().then(() => {
                if (current()) setMissionContext(context);
            }).catch(() => {
                // The parent owns the mission error state. Mark this generation as
                // settled so Home can show that failure instead of staying in loading.
                if (current()) setMissionContext(context);
            })]);
    }
    useEffect(() => {
        const reload = () => {generation.current++; setSessionExpired(false); setMissionContext(null); setData(emptyData(workspaceId, context));};
        const expire = () => {generation.current++; setSessionExpired(true); setMissionContext(null); setData(emptyData(workspaceId, context, 'forbidden'));};
        if (access) {setSessionExpired(false); void refresh();}
        else {generation.current++; setMissionContext(null); setData(emptyData(workspaceId, context));}
        window.addEventListener('agentic_company:permissions-refresh', reload);
        window.addEventListener('agentic_company:session-expired', expire);
        return () => {generation.current++; window.removeEventListener('agentic_company:permissions-refresh', reload);
            window.removeEventListener('agentic_company:session-expired', expire);};
    }, [workspaceId, access]);
    // Keep a new request compact, then grow only as its actual text needs more room.
    // Measure before paint and on responsive width changes so a desktop-sized initial
    // layout cannot leave the mobile placeholder clipped after the viewport narrows.
    useLayoutEffect(() => {
        const field = promptField.current;
        const prompt = field?.closest('.overview-prompt');
        if (!field || !prompt) return;
        const resize = () => {
            const promptWidth = prompt.getBoundingClientRect().width;
            const minHeight = promptWidth <= 260 ? 62 : 38;
            field.style.minHeight = `${minHeight}px`;
            field.style.height = 'auto';
            field.style.height = `${Math.min(154, Math.max(minHeight, field.scrollHeight))}px`;
        };
        resize();
        const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(resize);
        observer?.observe(prompt);
        window.addEventListener('resize', resize);
        return () => {
            observer?.disconnect();
            window.removeEventListener('resize', resize);
        };
    }, [assistantDraft, access?.edit, archived, sessionExpired]);
    const open = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
        if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
            event.preventDefault(); navigate(path);
        }
    };
    const canRead = !!access && !sessionExpired;
    useLayoutEffect(() => {
        if (!canRead) return;
        // A selected inspector must never open inside a collapsed disclosure.
        const revealSelection = () => {
            const disclosure = architectureDisclosure.current;
            if (disclosure && readOverviewQuery(window.location.search).entityId) disclosure.open = true;
        };
        revealSelection();
        window.addEventListener('popstate', revealSelection);
        return () => window.removeEventListener('popstate', revealSelection);
    }, [canRead, workspaceId]);
    const state = (key: keyof DashboardData) => canRead ? homeSourceState(workspaceId, data[key], context) : 'loading';
    const canStartWork = !!access?.edit && !archived && !sessionExpired;
    const canReview = !!access?.review && !sessionExpired;
    const model = projectHomeOverview(workspaceId, {...data, context, canRead, canReview, archived,
        missions: {workspaceId, context: missionContext ?? '', state: sessionExpired ? 'forbidden' : missionLoading || missionContext !== context ? 'loading' : missionError ? 'error' : 'ready', value: missions}});
    const reviews = canReview ? currentHomeSource(workspaceId, data.reviews, context) : null;
    const resources = model.resources;
    const team = model.agents;
    const actions = overviewActions(workspaceId, {reviews, reviewLoading: state('reviews') === 'loading',
        reviewForbidden: state('reviews') === 'forbidden', missions: model.missions,
        missionError: !!missionError || sessionExpired, missionLoading, tasks: model.tasks,
        taskLoading: state('tasks') === 'loading', taskForbidden: state('tasks') === 'forbidden', resources,
        agentCount: state('agents') === 'ready' ? team.length : undefined,
        canEdit: canStartWork, canReview, canManage: !!access?.manage && !sessionExpired, archived});
    const loading = Object.values(data).some(source => homeSourceState(workspaceId, source, context) === 'loading');
    const refreshAll = () => {if (canRead) void refresh();};
    const focus = actions.focus;
    const needsYou = actions.needsYou.filter(item => item.path !== focus.path);
    const showFocus = canRead && (!canStartWork || actions.needsYou.length > 0 || model.reviewCount === 0);
    const examples = [
        {label: 'Prepare a brief', icon: 'knowledge', prompt: 'Help me prepare a brief for '},
        {label: 'Plan a project', icon: 'project', prompt: 'Help me plan the work for '},
        {label: 'Review a result', icon: 'review', prompt: 'Help me review the result of '},
    ] as const;
    const addFiles = (files: File[]) => {
        onDraftFilesChange(addAttachmentFiles(draftFiles.attachments, files));
        if (contextDisclosure.current) contextDisclosure.current.open = true;
    };
    const hasFailure = Object.values(data).some(source => ['error', 'forbidden', 'stale'].includes(homeSourceState(workspaceId, source, context)));
    const focusLoading = !canRead || state('tasks') === 'loading' || state('resources') === 'loading' || missionLoading || missionContext !== context;
    const focusFailure = ['error', 'forbidden', 'stale'].includes(state('tasks')) || ['error', 'forbidden', 'stale'].includes(state('resources')) || !!missionError;
    const taskScope = model.taskPagePartial
        ? `Showing ${model.personalTasks.length} of ${model.personalTaskCount} open tasks assigned to you in the loaded page. More work may exist.`
        : model.personalTaskCount > model.personalTasks.length ? `Showing ${model.personalTasks.length} of ${model.personalTaskCount} open tasks assigned to you.`
        : `${model.personalTaskCount} open ${model.personalTaskCount === 1 ? 'task' : 'tasks'} assigned to you.`;
    const leadWithDecision = focus.kind === 'review' || focus.kind === 'mission';
    const nextAction = showFocus && <section className="overview-focus" aria-label="Next action" data-kind={focus.kind}>
            <span className="overview-focus-icon"><Icon name={focus.kind === 'review' ? 'review' : 'activity'} size={18}/></span>
            <div><h2>{focus.kind === 'review' && model.reviewCount !== null
              ? `${model.reviewCount} ${model.reviewCount === 1 ? 'decision needs' : 'decisions need'} review` : focus.title}</h2>
              <p dir="auto">{focus.description}</p></div>
            <a className="ux-dashboard-primary" href={focus.path} onClick={open(focus.path)}>{focus.action}<Icon name="chevronRight" size={15}/></a>
          </section>;
    return <section className="workspace-dashboard ux-dashboard" aria-label="Workspace overview">
      {heading(showFocus && focus.kind === 'review' && model.reviewCount !== null
        ? 'Check the result and its evidence before you decide.' : model.subtitle)}
      <div className="overview-home-grid">
        <div className="overview-console">
          {leadWithDecision && nextAction}
          {canStartWork && <section className="overview-command" aria-label="Start work">
            <form className="ux-dashboard-composer" onPaste={event => {
                const files = pastedFiles(event.clipboardData);
                if (!files.length) return;
                event.preventDefault(); addFiles(files);
            }} onSubmit={event => {event.preventDefault(); navigate(workspaceAssistantPath(workspaceId));}}>
              <header><h2>What would you like to get done?</h2>
                <p id="ux-overview-draft-help" role="status">{preservedExample
                  ? `Your draft is unchanged. Clear it to use “${preservedExample}”.`
                  : 'Start a draft here. Review the plan and cost before running it.'}</p>
                <DraftCapacity id="overview-capacity" value={assistantDraft} limit={5000}/></header>
              <RequestComposerLabel className="visually-hidden" htmlFor="ux-overview-draft">Ask the Assistant</RequestComposerLabel>
              <div className="overview-prompt">
                <RequestComposerInput id="ux-overview-draft" textareaRef={promptField} dir="auto" rows={1} maxLength={5000}
                  value={assistantDraft} onChange={value => {
                    setPreservedExample('');
                    onAssistantDraftChange(value);
                  }}
                  placeholder="Prepare a brief, plan a project…" describedBy={assistantDraft.length >= 4900 ? 'ux-overview-draft-help overview-capacity' : 'ux-overview-draft-help'}/>
                <UiButton variant="primary" type="submit">{assistantDraft.trim() || assistantProject || draftFiles.attachments.length ? 'Continue in Assistant' : 'Open Assistant'}<Icon name="chevronRight" size={16}/></UiButton>
              </div>
              <div className="overview-composer-footer">
              <div className="overview-prompt-examples" aria-label="Example requests" role="group">
                {examples.map(example => <UiButton key={example.label} onClick={() => {
                    if (assistantDraft.trim()) {
                        setPreservedExample(example.label);
                    } else {
                        setPreservedExample('');
                        onAssistantDraftChange(example.prompt);
                    }
                    promptField.current?.focus();
                }}><Icon name={example.icon} size={14}/>{example.label}</UiButton>)}
              </div>
              <details className="overview-context" ref={contextDisclosure}>
                <summary><span>Context &amp; files</span><span className="overview-context-selection">
                  {assistantProject ? <><Icon name="project" size={13}/><bdi>{assistantProject.name}</bdi></> : 'No project selected'}
                  {draftFiles.attachments.length > 0 && <span>· {draftFiles.attachments.length} {draftFiles.attachments.length === 1 ? 'attachment' : 'attachments'}</span>}
                </span></summary>
                <div className="overview-prompt-tools">
                  <AssistantProjectContext workspaceId={workspaceId} project={assistantProject} onChange={onAssistantProjectChange}/>
                  <ConversationAttachments attachments={draftFiles.attachments} notice={draftFiles.notice} disabled={!canStartWork}
                    onSelect={addFiles} onRemove={id => onDraftFilesChange({attachments: draftFiles.attachments.filter(file => file.requestId !== id), notice: ''})}/>
                </div>
              </details>
              </div>
            </form>
          </section>}
          {!leadWithDecision && nextAction}
          <section className="overview-projects" aria-labelledby="overview-projects-title">
            <div className="ux-dashboard-section-head"><h2 id="overview-projects-title">Work in focus</h2>
              <a href={workspacePath(workspaceId, 'tasks')} onClick={open(workspacePath(workspaceId, 'tasks'))}>View all work <Icon name="chevronRight" size={14}/></a></div>
            {model.cards.length ? <div className="overview-project-grid">{model.cards.map(card =>
              <a className="overview-project-card" data-kind={card.kind} key={`${card.kind}:${card.id}`} href={card.path} onClick={open(card.path)}>
                <div className="overview-project-card-top"><span><Icon name={card.kind === 'mission' ? 'mission' : card.kind === 'project' ? 'project' : 'tasks'} size={18}/></span>
                  <UiBadge tone={card.tone}>{card.status}</UiBadge></div>
                <div className="overview-project-intro"><h3 dir="auto">{card.title}</h3>{(card.kind !== 'task' || card.description !== 'Task') && <p dir="auto">{card.description}</p>}</div>
                <div className="overview-card-outcome"><Icon name="knowledge" size={15}/><div><small>{card.outcomeLabel}</small><p dir="auto">{card.outcome}</p></div></div>
                <footer><span className="overview-participants" aria-label="Assigned participants">
                  {card.participants.slice(0, 3).map(person => <span className="overview-agent-avatar" key={person.id} title={person.name} aria-label={person.name}>{initials(person.name)}</span>)}
                  {card.participants.length > 3 && <span className="overview-participant-more">+{card.participants.length - 3}</span>}
                  {!card.participants.length && <span>Open {card.kind}</span>}</span>
                  {(card.kind !== 'task' || card.participants.length > 0) && <span>{card.taskLabel}</span>}<Icon name="chevronRight" size={15}/></footer>
              </a>)}</div> : focusLoading ? <UiSectionState subject="Work in focus" state="loading"/> : focusFailure
                ? <UiSectionState subject="Work in focus" state={state('tasks') === 'forbidden' && state('resources') === 'forbidden' ? 'forbidden' : 'error'} onRetry={sessionExpired ? undefined : refreshAll}/>
                : <div className="overview-empty-card"><Icon name="project" size={21}/><div><strong>{canStartWork ? 'Your next outcome starts here' : 'No work to show'}</strong>
                  <p>{canStartWork ? 'Bring a request to the Assistant or create your first task.'
                    : archived ? 'This workspace is archived.' : 'Work will appear here when an editor creates it.'}</p></div>
                  {canStartWork && <a href={newManualTaskPath(workspaceId)} onClick={open(newManualTaskPath(workspaceId))}>Create a task<Icon name="chevronRight" size={14}/></a>}</div>}
            {model.cards.length > 0 && (model.taskPagePartial || model.projectPreviewPartial) && <p className="overview-preview-note">This preview uses loaded work. Open a project or mission for its full details.</p>}
          {model.workSummary && <details className="overview-work-summary">
            <summary><span><Icon name="tasks" size={16}/>Task breakdown</span><small>{workSummaryScopeLabel(model.workSummary)}</small><Icon name="chevronRight" size={16}/></summary>
            <WorkSummaryBody summary={model.workSummary}/>
          </details>}
          </section>
          <section id="workspace-activity" tabIndex={-1} aria-label="Your open tasks">
            <div className="ux-dashboard-section-head"><h2>Next on your list</h2>
              {canStartWork && <a href={newManualTaskPath(workspaceId)} onClick={open(newManualTaskPath(workspaceId))}><Icon name="add" size={14}/>New task</a>}
              <a href={workspacePath(workspaceId, 'tasks')} onClick={open(workspacePath(workspaceId, 'tasks'))}>All tasks <Icon name="chevronRight" size={14}/></a></div>
            {state('tasks') !== 'ready' ? <UiSectionState subject="Next on your list" state={state('tasks')} onRetry={state('tasks') === 'forbidden' ? undefined : refreshAll}/> : <>
              {model.personalTasks.length ? <ul className="ux-dashboard-work-list">{model.personalTasks.map(task => {
                const path = homeTaskPath(workspaceId, task), status = workItemStatus(task);
                return <li key={task.id}><a href={path} onClick={open(path)}><Icon name="tasks" size={16}/><span><strong dir="auto">{task.title}</strong>
                  <small>{task.projects?.map(project => <bdi key={project.id}>{project.name} · </bdi>)}<bdi>{workOwnerLabel(task, team)}</bdi></small></span>
                  <UiBadge domain="task" tone={status.column === 'attention' || status.column === 'review' ? 'warning' : 'neutral'}>{status.label}{status.qaLabel && ' · ' + status.qaLabel}</UiBadge>
                </a></li>;
              })}</ul> : <p className="overview-empty">{model.taskPagePartial ? 'No open tasks assigned to you in the loaded page.' : 'No open tasks are assigned to you.'}</p>}
              <p className="overview-preview-note">{taskScope}</p></>}
          </section>
          {canStartWork && <details className="overview-other-starts"><summary>Other ways to start</summary>
            <nav className="ux-dashboard-create" aria-label="Other ways to start">
              <a href={workspacePath(workspaceId, 'missions', 'new')} onClick={open(workspacePath(workspaceId, 'missions', 'new'))}><Icon name="mission" size={16}/>Plan a mission</a>
              <a href={newConversationPath(workspaceId)} onClick={open(newConversationPath(workspaceId))}><Icon name="chat" size={16}/>Chat with an agent</a>
            </nav></details>}
          {(hasFailure || missionError) && <p className="dashboard-warning" role="alert">
            {Object.values(data).some(source => source.state === 'forbidden') ? 'Some sections are unavailable for your access.' : 'Some work could not be loaded. The preview shows only available records.'}</p>}
          {resources?.sites?.items.length ? <OverviewSites workspaceId={workspaceId} sites={resources.sites} open={open}/> : null}
          {canRead && <details className="overview-architecture" id="workspace-architecture" ref={architectureDisclosure}>
            <summary>Workspace architecture</summary>
            <OverviewMap workspaceId={workspaceId} blueprintId={blueprintId} operatingModel={operatingModel} identityId={identityId}
              navigate={navigate} missions={model.missions} tasks={model.tasks} missionLoading={missionLoading}
              missionError={!!missionError || sessionExpired} taskLoading={state('tasks') === 'loading'} resources={resources} resourceLoading={state('resources') === 'loading'}/>
          </details>}
        </div>
        <aside className="overview-rail" aria-label="Workspace context">
          <section aria-label="Your team"><div className="ux-dashboard-section-head"><h2>Your team</h2>
            <a href={workspacePath(workspaceId, 'team')} onClick={open(workspacePath(workspaceId, 'team'))}>Meet the team <Icon name="chevronRight" size={14}/></a></div>
            {state('agents') !== 'ready' ? <UiSectionState subject="Your team" state={state('agents')} onRetry={state('agents') === 'forbidden' ? undefined : refreshAll}/>
              : team.length ? <ul className="overview-roster">{team.slice(0, 4).map(agent => {
                const path = agentPath(workspaceId, agent.id);
                return <li key={agent.id}><a href={path} onClick={open(path)}><span className="overview-agent-avatar" aria-hidden="true">{initials(agent.name)}</span>
                  <span><strong dir="auto">{agent.name}</strong><small dir="auto">{agent.role}{!agent.enabled && ' · Disabled'}</small></span><Icon name="chevronRight" size={15}/></a></li>;
              })}</ul> : <p className="overview-empty">{access?.manage && !archived ? 'Add an agent profile to bring your team into this workspace.' : 'No agent profiles are available in this workspace.'}</p>}
            <a className="overview-architecture-link" href="#workspace-architecture" onClick={() => {if (architectureDisclosure.current) architectureDisclosure.current.open = true;}}>Explore architecture <Icon name="chevronRight" size={14}/></a>
          </section>
          <section aria-label="Workspace resources"><div className="ux-dashboard-section-head"><h2>Workspace resources</h2></div>
            {resources ? <ul className="overview-context-list">
              <li><a href={workspacePath(workspaceId, 'knowledge')} onClick={open(workspacePath(workspaceId, 'knowledge'))}><Icon name="knowledge" size={16}/><span>Knowledge sources</span><strong>{resources.visible_knowledge_sources}</strong></a></li>
              <li><a href={workspacePath(workspaceId, 'conversations')} onClick={open(workspacePath(workspaceId, 'conversations'))}><Icon name="chat" size={16}/><span>Your conversations</span><strong>{resources.my_conversations}</strong></a></li>
              <li><a href={workspacePath(workspaceId, 'tasks')} onClick={open(workspacePath(workspaceId, 'tasks'))}><Icon name="tasks" size={16}/><span>Standalone tasks</span><strong>{resources.standalone_tasks}</strong></a></li>
            </ul> : <UiSectionState subject="Workspace resources" state={state('resources')} onRetry={state('resources') === 'forbidden' ? undefined : refreshAll}/>}
          </section>
          {needsYou.length > 0 && <details className="overview-activity"><summary>More to check · {needsYou.length}</summary>
            <UiPanel className="ux-dashboard-attention" aria-label="More to check"><ul>{needsYou.map(item => <li key={item.path}>
              <a href={item.path} onClick={open(item.path)}><strong>{item.title}</strong><small dir="auto">{item.description}</small><small>{item.action}</small></a>
            </li>)}</ul></UiPanel></details>}
          {!sessionExpired && <UiButton className="overview-refresh" variant="quiet" onClick={refreshAll} disabled={loading || missionLoading}><Icon name="refresh" size={14}/>Refresh overview</UiButton>}
        </aside>
      </div>
    </section>;
}
