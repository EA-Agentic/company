import BrandWeave from './ui/BrandWeave';
import { AccessProvider } from './Access';
import SessionRecovery from './SessionRecovery';
import { lazy, Suspense, useCallback, useEffect, useRef, useState, type FormEvent, type MouseEvent } from 'react';
import { api, ApiError, setCSRFToken, type AuthSession, type Blueprint, type OperatingModel, type Project, type Workspace } from './api';
import { useRoute } from './useRoute';
import { projectPath, workspacePath } from './routes';
import { workspaceAreas, workspaceSections, overviewSections } from './workspaceNavigation';
import WorkspaceSwitcher from './shell/WorkspaceSwitcher';
import MobileWorkspaceNav from './shell/MobileWorkspaceNav';
import './shell/WorkspaceShell.css';
import AccountMenu from './shell/AccountMenu';
import { Icon, operatingModelIcon } from './ui/Icon';
import BrandMark from './ui/BrandMark';
import AppearanceMenu from './ui/AppearanceMenu';
import LocalSample from './ui/LocalSample';
import ReleaseDetails from './ui/ReleaseDetails';
import WorkspaceCommandMenu from './ui/CommandMenu';
import ComponentSheet from './ui/ComponentSheet';
import ChunkBoundary from './ui/ChunkBoundary';
import './WorkspaceDirectory.css';
import { invalidateReadContext, readContextVersion } from './pendingReads';
const modelNames: Record<OperatingModel, string> = { company: 'Company', team: 'Team', project: 'Project', mission: 'Mission', custom: 'Custom' };
const WorkspaceView = lazy(() => import('./WorkspaceView'));

type ShellIdentity = Pick<AuthSession,'mode'|'identity_id'>;

export default function App() {
    const [blocked,setBlocked]=useState<ShellIdentity|null>(null);
    const [restoring,setRestoring]=useState(false);
    const generation=useRef(0);
    const withdraw=useCallback((identity:ShellIdentity)=>{
        ++generation.current;
        invalidateReadContext();
        setCSRFToken(null);
        document.title='Agentic Company';
        setBlocked(identity);
        setRestoring(false);
    },[]);
    const retry=useCallback(async()=>{
        if(!blocked)return;
        const ticket=++generation.current;
        setRestoring(true);
        try {
            const session=await api.authSession();
            if(ticket===generation.current && session.authenticated &&
               session.mode===blocked.mode && session.identity_id===blocked.identity_id &&
               (blocked.identity_id||blocked.mode==='local'))setBlocked(null);
        } catch {
            // Leave all identity-bound views detached on a failed check.
        } finally {
            if(ticket===generation.current)setRestoring(false);
        }
    },[blocked]);
    useEffect(()=>{
        if(!blocked)return;
        const check=()=>{void retry();};
        window.addEventListener('agentic_company:permissions-refresh',check);
        return ()=>{++generation.current;window.removeEventListener('agentic_company:permissions-refresh',check);};
    },[blocked,retry]);
    if(blocked)return <main className="content signin-page">
        <h1>Workspace access paused</h1>
        <p role="alert">Session changed. Reload the workspace to continue.</p>
        <button type="button" onClick={()=>window.location.reload()}>Reload workspace</button>
        <button type="button" disabled={restoring} onClick={()=>void retry()}>Retry access</button>
    </main>;
    return <ApplicationShell withdraw={withdraw}/>;
}

function ApplicationShell({withdraw}:{withdraw:(identity:ShellIdentity)=>void}) {
    const { route, navigate } = useRoute();
    const [accountPaused,setAccountPaused]=useState(false);
    const [commandOpen, setCommandOpen] = useState(false);
    const commandTrigger = useRef<HTMLButtonElement>(null);
    const [compactNavigation, setCompactNavigation] = useState(() => {
        try { return localStorage.getItem('agentic-company:compact-navigation') === 'true'; }
        catch { return false; }
    });
    const [projectLinks, setProjectLinks] = useState<{workspaceId: string; items: Project[]} | null>(null);
    const [auth, setAuth] = useState<AuthSession | null>(null);
    const onSessionChanged=useCallback(()=>{
        if(auth)withdraw({mode:auth.mode,identity_id:auth.identity_id});
    },[auth?.mode,auth?.identity_id,withdraw]);
    const [blueprints, setBlueprints] = useState<Blueprint[]>([]);
    const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
    const [blueprintId, setBlueprintId] = useState('blank');
    const [name, setName] = useState('');
    const [description, setDescription] = useState('');
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [createOutcomeUnknown, setCreateOutcomeUnknown] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const savingRef = useRef(false);
    const loadSequence = useRef(0);
    const load = useCallback(async () => {
        const ticket = ++loadSequence.current;
        invalidateReadContext();
        setCSRFToken(null);
        setLoading(true);
        setError(null);
        setAuth(null);
        setWorkspaces([]);
        setBlueprints([]);
        try {
            const session = await api.authSession();
            if (ticket !== loadSequence.current)
                return;
            setAuth(session);
            setCSRFToken(session.csrf_token ?? null);
            if (!session.authenticated) {
                setWorkspaces([]);
                return;
            }
            const [catalog, items] = await Promise.all([api.blueprints(), api.workspaces()]);
            if (ticket !== loadSequence.current)
                return;
            setBlueprints(catalog);
            setWorkspaces(items);
        }
        catch (cause) {
            if (ticket === loadSequence.current)
                setError(cause instanceof Error ? cause.message : 'Unable to load workspaces.');
        }
        finally {
            if (ticket === loadSequence.current)
                setLoading(false);
        }
    }, []);
    useEffect(() => { void load(); return () => { ++loadSequence.current; }; }, [load]);
    function startCreate(id = 'blank') {
        if (!auth?.platform_admin) return;
        setBlueprintId(id);
        setName('');
        setDescription('');
        setError(null);
        setCreateOutcomeUnknown(false);
        navigate('/workspaces/new');
    }
    async function createWorkspace(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!auth?.platform_admin || name.trim().length < 2 || savingRef.current || createOutcomeUnknown)
            return;
        savingRef.current = true;
        setSaving(true);
        setError(null);
        try {
            const created = await api.createWorkspace({ name: name.trim(), description: description.trim(), blueprint_id: blueprintId });
            setWorkspaces(items => [created, ...items]);
            navigate(workspacePath(created.id));
        }
        catch (cause) {
            const unknown = !(cause instanceof ApiError) || cause.status === 0 || cause.status >= 500;
            setCreateOutcomeUnknown(unknown);
            setError(unknown ? 'Workspace creation result is unknown. Check your workspaces before starting a new request.' :
                cause instanceof Error ? cause.message : 'Could not create workspace.');
        }
        finally {
            savingRef.current = false;
            setSaving(false);
        }
    }
    const selected = route.screen === 'workspace' ? workspaces.find(w => w.id === route.workspaceId) : undefined;
    const currentTab = route.screen === 'workspace' ? route.tab : undefined;
    const selectedId = selected?.id;
    useEffect(() => { setCommandOpen(false); }, [selectedId]);
    useEffect(() => {
        setProjectLinks(null);
        if (!selectedId) return;
        const workspaceId = selectedId;
        let generation = 0;
        function clear() { generation++; setProjectLinks(null); }
        function refresh() {
            const ticket = ++generation;
            const context = readContextVersion();
            setProjectLinks(null);
            void api.projects(workspaceId).then(result => {
                if (ticket === generation && context === readContextVersion()) {
                    setProjectLinks({workspaceId, items: result.items.filter(
                        project => project.workspace_id === workspaceId && project.status === 'active')});
                }
            }).catch(() => {});
        }
        refresh();
        window.addEventListener('agentic_company:session-expired', clear);
        window.addEventListener('agentic_company:permissions-refresh', refresh);
        return () => {
            generation++;
            window.removeEventListener('agentic_company:session-expired', clear);
            window.removeEventListener('agentic_company:permissions-refresh', refresh);
        };
    }, [selectedId, auth?.identity_id]);
    const projectShortcuts = selectedId && projectLinks?.workspaceId === selectedId ? projectLinks.items.slice(0, 5) : [];
    function toggleNavigation() {
        const next = !compactNavigation;
        setCompactNavigation(next);
        try { localStorage.setItem('agentic-company:compact-navigation', String(next)); }
        catch { /* The current page can still use the selected width. */ }
    }
    const navigationTab = route.screen === 'workspace' && route.taskId ? 'tasks' : currentTab;
    const activeSection = workspaceSections.find(section => section.tab === navigationTab);
    const activeArea = workspaceAreas.find(area => area.area === activeSection?.area);
    const areaSections = workspaceSections.filter(section => section.area === activeArea?.area);
    const selectingOverview = !!selected && currentTab === 'overview';
    useEffect(() => {
        function update() {
            const hash = window.location.hash.slice(1);
            if (!selectingOverview || !hash || !overviewSections.some(section => section.id === hash)) return;
            const target = document.getElementById(hash);
            if (!target) return;
            const container = target.closest('details');
            if (container) container.open = true;
            target.focus({preventScroll: true});
            target.scrollIntoView({block: 'start'});
        }
        update();
        window.addEventListener('hashchange', update);
        window.addEventListener('popstate', update);
        return () => {
            window.removeEventListener('hashchange', update);
            window.removeEventListener('popstate', update);
        };
    }, [selectingOverview, selected?.id]);
    useEffect(() => {
        if (!selected) document.title = route.screen === 'create' ? 'New workspace · Agentic Company' : 'Agentic Company';
    }, [selected, route.screen]);

    const activeWorkspaces = workspaces.filter(workspace => !workspace.archived_at);
    const archivedWorkspaces = workspaces.filter(workspace => workspace.archived_at);
    const selectedBlueprint = blueprints.find(b => b.id === blueprintId);
    const link = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
        if (event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
            event.preventDefault();
            navigate(path);
        }
    };
    const workspaceCard = (workspace: Workspace) => {
        const path = workspacePath(workspace.id);
        const model = blueprints.find(blueprint => blueprint.id === workspace.blueprint_id)?.operating_model ?? 'custom';
        return <a className="workspace-directory-card" key={workspace.id} href={path} onClick={link(path)}>
            <span className="workspace-card-icon"><Icon name={operatingModelIcon[model]} size={20}/></span>
            <div className="directory-identity"><strong dir="auto">{workspace.name}</strong>
              {workspace.description && <p dir="auto">{workspace.description}</p>}
              <small>{modelNames[model]} workspace</small>
            </div>
            <Icon name="chevronRight" size={18}/>
        </a>;
    };
    const brand = <><span className="brand-mark"><BrandMark size={36}/></span>
        <strong className="brand-wordmark">Agentic Company</strong></>;
    if (!loading && auth && !auth.authenticated)
        return <main className="content signin-page">
    <div className="brand">{brand}</div><h1>Sign in to Agentic Company</h1>
    <p>Use your organization account to access your workspaces.</p>
    <a className="primary-button" href="/api/auth/login">Continue to sign in</a></main>;
    const workspaceSwitcher = auth?.authenticated && <WorkspaceSwitcher key={`workspace-switcher:${auth.identity_id ?? 'local'}`}
        workspaces={activeWorkspaces} blueprints={blueprints} selected={selected} identityId={auth.identity_id ?? 'local'}
        onNavigate={navigate} workspaceType={selected ? modelNames[blueprints.find(item=>item.id===selected.blueprint_id)?.operating_model ?? 'custom'] : undefined}/>;
    return <div className="app-shell" data-workspace={!!selected}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <SessionRecovery identityId={auth?.identity_id} onMismatch={()=>{
        // An expired session may resume its pending Task only as the original user.
        setAccountPaused(true);setCommandOpen(false);document.title='Agentic Company';
    }} onResume={session => { setAccountPaused(false);setAuth(session); setCSRFToken(session.csrf_token ?? null); }}/>
    <div className="app-workspace-shell" style={accountPaused?{display:'none'}:undefined} data-workspace={!!selected} data-wide-navigation={!compactNavigation}>
        {selected && <aside className="workspace-sidebar">
          <a className="brand" href="/" onClick={link('/')} aria-label="Agentic Company, all workspaces">{brand}</a>
          <div className="workspace-sidebar-switcher">{workspaceSwitcher}</div>
          <nav className="app-area-nav" id="workspace-area-navigation" aria-label="Workspace areas">
            {workspaceAreas.map(area => {
                const path = workspacePath(selected.id, area.tab);
                return <a key={area.area} data-area={area.area} href={path} onClick={link(path)} title={area.label}
                  aria-current={activeArea === area ? areaSections.length === 1 ? 'page' : 'true' : undefined}>
                  <Icon name={area.icon} size={18}/><span>{area.label}</span>
                </a>;
            })}
          </nav>
          {!!projectShortcuts.length && <nav className="workspace-project-shortcuts" aria-label="Project shortcuts">
            <p>Projects</p>
            {projectShortcuts.map(project => {
                const path = projectPath(selected.id, project.id);
                return <a key={project.id} href={path} onClick={link(path)} dir="auto"><span/>{project.name}</a>;
            })}
          </nav>}
          <div className="workspace-sidebar-account">
            <span className="workspace-user-avatar" aria-hidden="true">{Array.from(auth?.display_name?.trim() || 'You')[0].toUpperCase()}</span>
            <div><strong dir="auto">{auth?.display_name || 'You'}</strong><small>{auth?.mode === 'local' ? 'Local access' : 'Workspace member'}</small></div>
          </div>
        </aside>}
      <div className="app-workspace-body">
      <header className="app-header">
        <div className="topbar app-masthead">
          {selected && navigationTab && <MobileWorkspaceNav workspaceId={selected.id} active={navigationTab} navigate={navigate} openCommands={() => setCommandOpen(true)}/>}
          {selected ? <div className="workspace-breadcrumb">
            <a href={workspacePath(selected.id)} onClick={link(workspacePath(selected.id))} dir="auto">{selected.name}</a>
            <Icon name="chevronRight" size={14}/>
            <strong>{activeArea?.label}</strong>
            {activeSection && activeSection.label !== activeArea?.label && !['tasks', 'reviews'].includes(activeSection.tab) &&
              <><Icon name="chevronRight" size={14}/><span>{activeSection.label}</span></>}
          </div> : <div className="app-brand-group">
            <a className="brand" href="/" onClick={link('/')} aria-label="Agentic Company, all workspaces">{brand}</a>
            {auth?.authenticated && <ReleaseDetails/>}
          </div>}
          {auth?.authenticated && <div className="app-header-controls">
            {selected ? <ReleaseDetails/> : workspaceSwitcher}
            {selected && <button ref={commandTrigger} type="button" className="app-rail-toggle"
                aria-label="Find a page or action" title="Find a page or action · Ctrl K" aria-haspopup="dialog"
                aria-expanded={commandOpen} aria-controls="workspace-command-dialog" onClick={() => setCommandOpen(true)}>
                <Icon name="search" size={18}/>
            </button>}
            <AppearanceMenu/>
            {selected && <button type="button" className="app-rail-toggle" aria-controls="workspace-area-navigation"
              aria-label={compactNavigation ? 'Expand workspace navigation' : 'Compact workspace navigation'}
              aria-expanded={!compactNavigation} title={compactNavigation ? 'Expand navigation' : 'Compact navigation'} onClick={toggleNavigation}>
              <Icon name="panel" size={19}/>
            </button>}
            {auth.mode === 'oidc' && <AccountMenu key={`account:${auth.identity_id}`} displayName={auth.display_name} onSignOut={() => {
                void api.logout().then(() => { setCSRFToken(null); window.location.assign('/'); }).catch((cause: Error) => setError(cause.message));
            }}/>}
          </div>}
        </div>
      </header>
      {selected && activeArea && areaSections.length > 1 && <nav className="app-section-nav" data-area={activeArea.area} aria-label={`${activeArea.label} sections`}>
        {areaSections.map(section => {
            const path = workspacePath(selected.id, section.tab);
            return <a key={section.tab} href={path} onClick={link(path)} aria-current={navigationTab === section.tab ? 'page' : undefined}>{section.label}</a>;
        })}
      </nav>}
    <main className={`main-area${currentTab === 'assistant' ? ' workspace-assistant-area' : ''}${currentTab === 'overview' && selected ? ' workspace-overview-area' : ''}`} id="main-content" tabIndex={-1}>
      <div className="content">
        {error && <div className="error-banner" role="alert">{error} <button onClick={() => { void load(); }}>Retry loading</button></div>}
        {loading && <p className="quiet" role="status">Loading your workspaces…</p>}
        {!loading && auth?.authenticated && route.screen === 'home' && <>
          <div className="workspace-directory-page">
            <header className="directory-intro">
              <BrandWeave/>
              <div><h1>Your workspaces</h1><p>Choose a workspace to open its projects, team and knowledge.</p></div>
              {auth.platform_admin && !error && <button type="button" className="primary-button" onClick={() => startCreate()}>
                <Icon name="add"/> {workspaces.length ? 'New workspace' : 'Create your first workspace'}</button>}
            </header>
            {!error && <>
              {activeWorkspaces.length > 0 && <><h2 className="directory-label">Active workspaces <span>{activeWorkspaces.length}</span></h2>
                <section className="workspace-directory" aria-label="Active workspaces">{activeWorkspaces.map(workspaceCard)}</section></>}
              {!activeWorkspaces.length && !auth.platform_admin && <div className="directory-empty">
                <Icon name="overview" size={25}/>
                <div><h2>No active workspaces</h2><p>Ask an administrator to add you to a workspace.</p></div>
              </div>}
              {auth.mode === 'local' && auth.platform_admin && !workspaces.length && <LocalSample/>}
              {auth.platform_admin && <details className="directory-templates">
                <summary>Workspace templates</summary>
                <div className="blueprint-grid">{blueprints.map(b => <button className="blueprint-card" key={b.id} onClick={() => startCreate(b.id)}>
                  <div className="card-top"><span className="card-icon"><Icon name={operatingModelIcon[b.operating_model]}/></span><Icon name="chevronRight"/></div>
                  <strong>{b.name}</strong><p>{b.description}</p></button>)}</div>
              </details>}
              {archivedWorkspaces.length > 0 && <details className="workspace-archive">
                <summary>Archived workspaces ({archivedWorkspaces.length})</summary>
                <section className="workspace-directory" aria-label="Archived workspaces">{archivedWorkspaces.map(workspaceCard)}</section>
              </details>}
            </>}
          </div>
        </>}
        {!loading && auth?.authenticated && route.screen === 'create' && <>
          <a className="text-button" href="/" onClick={link('/')}>← All workspaces</a>
          <div className="page-heading"><h1>New workspace</h1></div>
          {!auth.platform_admin ? <p role="status">A platform administrator can create workspaces.</p>
            : <form onSubmit={event => { void createWorkspace(event); }} className="create-layout">
            <section className="form-panel form-details"><h2>Workspace details</h2>
              <label htmlFor="workspace-name">Workspace name</label><input dir="auto" id="workspace-name" required minLength={2} maxLength={120} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Product research"/>
              <label htmlFor="workspace-description">Description <span>(optional)</span></label><textarea dir="auto" id="workspace-description" maxLength={500} value={description} onChange={e => setDescription(e.target.value)} rows={3}/>
              <p className="quiet">Suggested roles: {selectedBlueprint?.starter_roles.join(' · ') || 'Add roles when needed'}. Agent profiles are configured separately in Team.</p>
              <button className="primary-button wide" disabled={!auth?.platform_admin || !selectedBlueprint || saving || createOutcomeUnknown || name.trim().length < 2}>{saving ? 'Creating…' : createOutcomeUnknown ? 'Check workspaces before retrying' : 'Create workspace →'}</button>
              {createOutcomeUnknown && <a href="/">Check your workspaces</a>}</section>
            <details className="form-panel create-templates" open={blueprintId !== 'blank' ? true : undefined}>
              <summary>{blueprintId === 'blank' ? 'Use a workspace template' : `Template · ${selectedBlueprint?.name ?? ''}`}</summary>
              <div className="template-options">{blueprints.map(b => <button type="button" key={b.id} aria-pressed={blueprintId === b.id} className={`template-option ${blueprintId === b.id ? 'selected' : ''}`} onClick={() => setBlueprintId(b.id)}>
                <span className="template-icon"><Icon name={operatingModelIcon[b.operating_model]}/></span>
                <span><strong>{b.name}</strong><small>{b.description}</small></span><span className="radio-circle"/>
              </button>)}</div>
            </details>
          </form>}
        </>}
        {!loading && auth?.authenticated && route.screen === 'workspace' && (selected ?
            <ChunkBoundary key={selected.id} message="The workspace interface could not load. Reload to try again."
              actionLabel="Reload workspace" onFallback={() => window.location.reload()}>
              <Suspense fallback={<p className="quiet" role="status">Opening workspace…</p>}>
                <AccessProvider onSessionChanged={onSessionChanged} identityId={auth.identity_id} sessionMode={auth.mode} key={`${auth.identity_id ?? 'local'}:${selected.id}`} workspaceId={selected.id}>
                  <WorkspaceCommandMenu workspaceId={selected.id} archived={!!selected.archived_at}
                    projects={selected.id === projectLinks?.workspaceId ? projectLinks.items : []}
                    open={commandOpen} onOpenChange={setCommandOpen} triggerRef={commandTrigger} navigate={navigate}/>
                  <WorkspaceView workspace={selected} blueprint={blueprints.find(b => b.id === selected.blueprint_id)}
                    identityId={auth.identity_id ?? 'local'} route={route} navigate={navigate}
                    onWorkspaceChange={workspace => setWorkspaces(rows => rows.map(row =>
                      row.id === workspace.id && (row.version ?? 0) <= (workspace.version ?? 0) ? workspace : row
                    ))}/>
                </AccessProvider>
              </Suspense>
            </ChunkBoundary> :
            <section className="empty-state"><h1>Workspace unavailable</h1><p>This workspace is not in your accessible list. It may have been removed, or you may need access.</p><a href="/" onClick={link('/')}>Return to your workspaces</a></section>)}
        {!loading && route.screen === 'not-found' && window.location.pathname === '/__design/components' && <ComponentSheet/>}
        {!loading && route.screen === 'not-found' && window.location.pathname !== '/__design/components' &&
          <section className="empty-state"><h1>Page not found</h1><a href="/" onClick={link('/')}>Return to workspaces</a></section>}
      </div>
    </main>
      </div>
    </div>
  </div>;
}
