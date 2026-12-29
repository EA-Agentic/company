import WorkSearch from './WorkSearch';
import { useEffect, useId, useRef, useState, type MouseEvent, type RefObject } from 'react';
import { api, ApiError, type OrgAgent, type Project, type WorkInboxFilters, type WorkInboxItem, type WorkInboxSummary } from './api';
import { inboxAttentionPath, manualTaskPath, newManualTaskPath, workspacePath } from './routes';
import { taskEvidencePath } from './reviewLinks';
import { ActionButton, useAccess } from './Access';
import { readContextVersion } from './pendingReads';
import './WorkInbox.css';
import { Icon } from './ui/Icon';
import { UiButton } from './ui/Primitives';
import {WorkSummaryBody} from './ui/WorkSummary';
import { boardColumns, workItemStatus, workOwnerLabel } from './workBoard';
import { currentWorkSnapshot, normalizeWorkFilters, removeWorkFilter, retainWorkAfterFailure, selectWorkQuickView, workFilterChips, workInboxResultState, workQuickView, workReadScopeMatches, workSummaryScopeLabel, type WorkFilterKey, type WorkQuickView, type WorkReadScope, type WorkSnapshot } from './workInboxPresentation';
const inboxFilterCache = new Map<string, WorkInboxFilters>();
const MAX_RETURN_PAGES = 20;
type WorkView = 'list' | 'board';
export type WorkPosition = {scope: string; context: number; id: string; returnPath: string; pages: number; scrollY: number; rowTop: number; listTop: number; boardLeft: number; view: WorkView; filters: WorkInboxFilters};
export default function WorkInbox({ workspaceId, identityId, selectedTaskId, refreshKey, navigate, position, archived, attentionOnly = false }: {
    workspaceId: string;
    identityId: string;
    selectedTaskId?: string;
    refreshKey: number;
    navigate: (path: string) => void;
    position?: RefObject<WorkPosition | null>;
    archived: boolean;
    attentionOnly?: boolean;
}) {
    const access = useAccess();
    const canCreate = !!access?.edit && !archived;
    const cacheKey = identityId + ':' + workspaceId + (attentionOnly ? ':attention' : '');
    const accessIdentity = useRef(access);
    const activeKey = useRef(cacheKey);
    const accessEpoch = useRef(0);
    const pausedAccess = useRef(false);
    if (accessIdentity.current !== access || activeKey.current !== cacheKey) {
        accessIdentity.current = access;
        activeKey.current = cacheKey;
        accessEpoch.current++;
        pausedAccess.current = !access;
    }
    function currentReadScope(): WorkReadScope {
        return {key: activeKey.current, access: accessIdentity.current, epoch: accessEpoch.current, context: readContextVersion()};
    }
    const readScope = currentReadScope();
    const [loadedScope, setLoadedScope] = useState<WorkReadScope | null>(null);
    const [accessPaused, setAccessPaused] = useState(false);
    const [sessionExpired, setSessionExpired] = useState(false);
    const canShowWork = !accessPaused && workReadScopeMatches(loadedScope, readScope);
    function scopeIsCurrent(scope: WorkReadScope) {
        return !pausedAccess.current && workReadScopeMatches(scope, currentReadScope());
    }
    const savedPosition = position?.current;
    const returnPosition = savedPosition && savedPosition.scope === cacheKey && savedPosition.context === readContextVersion() ? savedPosition : null;
    const viewKey = 'agentic_company:work-view:' + cacheKey;
    const boardId = useId();
    const tagsListId = useId();
    const filterPanelId = useId();
    const searchId = useId();
    const searchInput = useRef<HTMLInputElement>(null);
    const workspaceSearchId = useId();
    const workspaceToggle = useRef<HTMLButtonElement>(null);
    const [searchScope, setSearchScope] = useState<WorkReadScope | null>(null);
    const searchOpen = workReadScopeMatches(searchScope, readScope);
    function closeSearch() {
        setSearchScope(null);
        workspaceToggle.current?.focus();
    }
    const filterToggle = useRef<HTMLButtonElement>(null);
    const allTasksButton = useRef<HTMLButtonElement>(null);
    const [workSnapshot, setWorkSnapshot] = useState<WorkSnapshot<{items: WorkInboxItem[]; cursor: string | null; summary: WorkInboxSummary | null}> | null>(null);
    const [agentSnapshot, setAgentSnapshot] = useState<WorkSnapshot<OrgAgent[]> | null>(null);
    const [projectSnapshot, setProjectSnapshot] = useState<WorkSnapshot<{items: Project[]; cursor: string | null}> | null>(null);
    const [projectLoading, setProjectLoading] = useState(false);
    const [projectError, setProjectError] = useState('');
    const [tagSnapshot, setTagSnapshot] = useState<WorkSnapshot<string[]> | null>(null);
    const work = currentWorkSnapshot(workSnapshot, readScope);
    const items = work?.items ?? [];
    const cursor = work?.cursor ?? null;
    const summary = work?.summary ?? null;
    const agents = currentWorkSnapshot(agentSnapshot, readScope) ?? [];
    const projectChoices = currentWorkSnapshot(projectSnapshot, readScope);
    const projects = projectChoices?.items ?? [];
    const projectCursor = projectChoices?.cursor ?? null;
    const knownTags = currentWorkSnapshot(tagSnapshot, readScope) ?? [];
    const [draft, setDraft] = useState<WorkInboxFilters>(() => returnPosition?.filters ?? inboxFilterCache.get(cacheKey) ?? {});
    const [filtersOpen, setFiltersOpen] = useState(false);
    const [view, setView] = useState<WorkView>(() => {
        if (attentionOnly) return 'list';
        if (returnPosition) return returnPosition.view;
        try { return window.localStorage.getItem(viewKey) === 'board' ? 'board' : 'list'; }
        catch { return 'list'; }
    });
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [failedPage, setFailedPage] = useState<string | null>(null);
    const retryPage = failedPage !== null && failedPage === cursor && !!items.length;
    const [forbidden, setForbidden] = useState(false);
    const generation = useRef(0);
    const projectGeneration = useRef(0);
    const tagsGeneration = useRef(0);
    const agentsGeneration = useRef(0);
    const receiptGeneration = useRef(0);
    const previousRefreshKey = useRef(refreshKey);
    const filters = useRef<WorkInboxFilters>(attentionOnly ? {attention: 'true'} : returnPosition?.filters ?? inboxFilterCache.get(cacheKey) ?? {});
    const loadedPages = useRef(0);
    const inbox = useRef<HTMLElement>(null);
    const [returning, setReturning] = useState(() => !!returnPosition);
    const [readingCue,setReadingCue] = useState('');
    const [readError,setReadError] = useState('');
    function invalidateRequests() {
        generation.current++;
        projectGeneration.current++;
        tagsGeneration.current++;
        agentsGeneration.current++;
        receiptGeneration.current++;
    }
    function clearMetadata() {
        setWorkSnapshot(null);
        setAgentSnapshot(null);
        setProjectSnapshot(null);
        setTagSnapshot(null);
        setProjectError('');
        setProjectLoading(false);
        setReadingCue('');
        setReadError('');
    }
    function denyAccess() {
        invalidateRequests();
        clearMetadata();
        pausedAccess.current = true;
        setLoading(false);
        setForbidden(true);
        setError('Refresh workspace access before loading this work again.');
    }
    async function load(after?: string, pages = 1) {
        const scope = readScope;
        if (!scopeIsCurrent(scope)) return;
        const ticket = ++generation.current;
        const current = () => ticket === generation.current && scopeIsCurrent(scope);
        setLoading(true);
        setFailedPage(null);
        setError('');
        setForbidden(false);
        try {
            const applied = filters.current;
            let page = await api.workInbox(workspaceId, after, applied, !after);
            const firstSummary = page.summary ?? null;
            const loaded = [...page.items];
            let count = 1;
            while (count < pages && page.next_cursor && current()) {
                page = await api.workInbox(workspaceId, page.next_cursor, applied);
                loaded.push(...page.items);
                count++;
            }
            if (!current()) return;
            setWorkSnapshot(previous => {
                if (!current()) return previous;
                const existing = currentWorkSnapshot(previous, scope);
                return {scope, value: {
                    items: Array.from(new Map((after ? [...(existing?.items ?? []), ...loaded] : loaded).map(item => [item.id, item])).values()),
                    cursor: page.next_cursor,
                    summary: after ? existing?.summary ?? null : firstSummary,
                }};
            });
            loadedPages.current = after ? loadedPages.current + count : count;
        }
        catch (cause) {
            if (current()) {
                if (cause instanceof ApiError && (cause.status === 401 || cause.status === 403)) {
                    denyAccess();
                    return;
                }
                setWorkSnapshot(previous => !current() || retainWorkAfterFailure(cause instanceof ApiError ? cause.status : undefined, previous?.scope ?? null, scope) ? previous : null);
                if (after && (!(cause instanceof ApiError) || cause.status >= 500 || cause.status === 429)) {
                    setFailedPage(after);
                }
                setError(cause instanceof Error ? cause.message : 'Unable to load work.');
            }
        }
        finally {
            if (current())
                setLoading(false);
        }
    }
    async function loadProjects(after?: string) {
        const scope = readScope;
        if (!scopeIsCurrent(scope)) return;
        const ticket = ++projectGeneration.current;
        const current = () => ticket === projectGeneration.current && scopeIsCurrent(scope);
        setProjectLoading(true);
        setProjectError('');
        try {
            const page = await api.projects(workspaceId, after);
            if (!current()) return;
            setProjectSnapshot(previous => {
                if (!current()) return previous;
                const existing = currentWorkSnapshot(previous, scope)?.items ?? [];
                const loadedIds = new Set(existing.map(old => old.id));
                return {scope, value: {items: after ? [...existing, ...page.items.filter(item => !loadedIds.has(item.id))] : page.items, cursor: page.next_cursor}};
            });
        } catch (cause) {
            if (current()) {
                if (cause instanceof ApiError && [401, 403].includes(cause.status)) { denyAccess(); return; }
                setProjectSnapshot(previous => !current() || retainWorkAfterFailure(cause instanceof ApiError ? cause.status : undefined, previous?.scope ?? null, scope) ? previous : null);
                setProjectError('Project choices could not be loaded.');
            }
        } finally {
            if (current()) setProjectLoading(false);
        }
    }
    async function loadTags() {
        const scope = readScope;
        if (!scopeIsCurrent(scope)) return;
        const ticket = ++tagsGeneration.current;
        const current = () => ticket === tagsGeneration.current && scopeIsCurrent(scope);
        try {
            const result = await api.workTags(workspaceId);
            if (current()) setTagSnapshot({scope, value: result.items});
        } catch (cause) {
            if (current()) {
                if (cause instanceof ApiError && [401, 403].includes(cause.status)) { denyAccess(); return; }
                setTagSnapshot(null);
            }
        }
    }
    async function loadAgents() {
        const scope = readScope;
        if (!scopeIsCurrent(scope)) return;
        const ticket = ++agentsGeneration.current;
        const current = () => ticket === agentsGeneration.current && scopeIsCurrent(scope);
        try {
            const rows = await api.orgAgents(workspaceId);
            if (current()) setAgentSnapshot({scope, value: rows});
        } catch (cause) {
            if (current()) {
                if (cause instanceof ApiError && [401, 403].includes(cause.status)) { denyAccess(); return; }
                setAgentSnapshot(null);
            }
        }
    }
    useEffect(() => {
        invalidateRequests();
        clearMetadata();
        setLoadedScope(null);
        setError('');
        setForbidden(false);
        setLoading(true);
        if (!access || !workReadScopeMatches(readScope, currentReadScope())) return invalidateRequests;
        pausedAccess.current = false;
        setAccessPaused(false);
        setSessionExpired(false);
        setLoadedScope(readScope);
        void load(undefined, Math.min(MAX_RETURN_PAGES, returnPosition?.pages ?? (loadedPages.current || 1)));
        if (!attentionOnly) {
            void loadProjects();
            void loadTags();
        }
        void loadAgents();
        return invalidateRequests;
    }, [cacheKey, access]);
    useEffect(() => {
        const pause = (expired: boolean) => {
            pausedAccess.current = true;
            accessEpoch.current++;
            if (position?.current?.scope === cacheKey) position.current = null;
            setReturning(false);
            if (expired) { inboxFilterCache.delete(cacheKey); filters.current = attentionOnly ? {attention:'true'} : {}; setDraft({}); loadedPages.current = 0; }
            invalidateRequests();
            clearMetadata();
            setLoadedScope(null);
            setAccessPaused(true);
            setSessionExpired(expired);
            setLoading(true);
            setError('');
            setForbidden(false);
        };
        const expire = () => pause(true);
        const refreshAccess = () => pause(false);
        window.addEventListener('agentic_company:session-expired', expire);
        window.addEventListener('agentic_company:permissions-refresh', refreshAccess);
        return () => {
            window.removeEventListener('agentic_company:session-expired', expire);
            window.removeEventListener('agentic_company:permissions-refresh', refreshAccess);
        };
    }, []);
    useEffect(() => {
        if (refreshKey !== previousRefreshKey.current) {
            previousRefreshKey.current = refreshKey;
            void load(undefined, loadedPages.current || 1);
            if (!attentionOnly) void loadTags();
        }
    }, [refreshKey]);
    useEffect(() => {
        const saved = position?.current;
        if (!canShowWork || !position || !saved || saved.scope !== cacheKey || saved.context !== readContextVersion() || selectedTaskId || loading || error || !returning) return;
        const frame = window.requestAnimationFrame(() => {
            const row = inbox.current?.querySelector<HTMLAnchorElement>(`[data-task-id="${CSS.escape(saved.id)}"]`);
            const board = inbox.current?.querySelector('.work-board');
            if (board) board.scrollLeft = saved.boardLeft;
            const list = row?.closest('.work-inbox-list');
            if (list) list.scrollTop = saved.listTop;
            if (row) {
                row.focus({preventScroll: true});
                window.scrollBy(0, row.getBoundingClientRect().top - saved.rowTop);
            } else {
                window.scrollTo(0, saved.scrollY);
            }
            position.current = null;
            setReturning(false);
        });
        return () => window.cancelAnimationFrame(frame);
    }, [cacheKey, selectedTaskId, loading, error, position, returning, canShowWork]);
    function apply(next: WorkInboxFilters) {
        if (position) position.current = null;
        setReturning(false);
        const normalized = normalizeWorkFilters(next);
        filters.current = normalized;
        inboxFilterCache.set(cacheKey, normalized);
        setWorkSnapshot(null);
        loadedPages.current = 0;
        void load();
    }
    function chooseQuickView(next: WorkQuickView) {
        const applied = selectWorkQuickView(filters.current, next);
        setDraft(applied);
        apply(applied);
    }
    function clearFilter(key: WorkFilterKey) {
        const applied = removeWorkFilter(filters.current, key);
        setDraft(applied);
        apply(applied);
        searchInput.current?.focus();
    }
    function dismissFilters() {
        // Hidden controls must not affect the next toolbar search.
        setDraft({...filters.current, q:draft.q});
        setFiltersOpen(false);
        filterToggle.current?.focus();
    }
    function clearFilters() {
        setDraft({});
        apply({});
        allTasksButton.current?.focus();
    }
    function chooseView(next: WorkView) {
        setView(next);
        try { window.localStorage.setItem(viewKey, next); } catch { /* The view still applies to the open page. */ }
    }
    const open = (path: string) => (event: MouseEvent<HTMLAnchorElement>) => {
        if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        navigate(path);
    };
    const quickView = workQuickView(filters.current);
    const chips = workFilterChips(filters.current, projects);
    const filterCount = [filters.current.kind, filters.current.owner !== 'mine' && filters.current.owner, filters.current.project_id, filters.current.tag].filter(Boolean).length;
    const filtered = chips.length > 0;
    const resultState = workInboxResultState({loading, error: !!error, forbidden, itemCount: items.length, cursor});
    async function markRead(item:WorkInboxItem) {
        const scope = readScope;
        if(!item.attention || readingCue || !canShowWork || !scopeIsCurrent(scope))return;
        const ticket = ++receiptGeneration.current;
        const current = () => ticket === receiptGeneration.current && scopeIsCurrent(scope);
        setReadingCue(item.id);
        setReadError('');
        try {
            const receipt=await api.markTaskAttentionRead(workspaceId,item.id,item.attention.cue);
            if (!current()) return;
            setWorkSnapshot(previous => {
                const value = currentWorkSnapshot(previous, scope);
                return value && current() ? {scope, value: {...value, items: value.items.map(row => row.id === item.id && row.attention?.cue === receipt.cue
                    ? {...row, attention: receipt} : row)}} : previous;
            });
        } catch(cause) {
            if (current()) {
                if (cause instanceof ApiError && [401, 403].includes(cause.status)) { denyAccess(); return; }
                setReadError(cause instanceof Error ? cause.message : 'Could not mark task as read.');
            }
        } finally {
            if (current()) setReadingCue('');
        }
    }

    const scopedAgents = agents.filter(agent => agent.workspace_id === workspaceId);
    function workCard(item: WorkInboxItem) {
        const path = item.kind === 'mission' && item.mission_id ? taskEvidencePath(workspaceId, item.mission_id, item.id, item.functional_qa) : manualTaskPath(workspaceId, item.id);
        const ownerLabel = workOwnerLabel(item, scopedAgents);
        const status = workItemStatus(item);
        return <li key={item.id}><a className="work-inbox-row" href={path}
          data-column={status.column} data-task-id={item.id} aria-current={item.id === selectedTaskId ? 'page' : undefined} onClick={event => {
            if (!scopeIsCurrent(readScope)) { event.preventDefault(); return; }
            if (position && !event.button && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                const row = event.currentTarget;
                position.current = {scope:cacheKey, context:readContextVersion(), id:item.id,
                    returnPath:attentionOnly ? inboxAttentionPath(workspaceId) : workspacePath(workspaceId,'tasks'),
                    pages:Math.min(MAX_RETURN_PAGES,loadedPages.current), scrollY:window.scrollY,
                    rowTop:row.getBoundingClientRect().top, listTop:row.closest('.work-inbox-list')?.scrollTop ?? 0,
                    boardLeft:row.closest('.work-board')?.scrollLeft ?? 0, view, filters:{...filters.current}};
                setReturning(true);
            }
            open(path)(event);
          }}>
          <div className="work-inbox-summary"><strong dir="auto">{item.title}</strong>
            {item.id===selectedTaskId && item.expected_result && <small className="work-selected-outcome" dir="auto">{item.expected_result}</small>}
            {(item.kind === 'mission' || item.priority !== 'normal' || item.due_on) && <small>
              {[item.kind === 'mission' && 'Mission', item.priority !== 'normal' && `${item.priority} priority`, item.due_on && `Due ${item.due_on}`].filter(Boolean).join(' · ')}
            </small>}
            {!!item.projects?.length && <small className="work-inbox-projects">
              {item.projects.slice(0, 2).map(project => <bdi key={project.id}>{project.name}</bdi>)}
              {item.projects.length > 2 && <span>+{item.projects.length - 2} projects</span>}
            </small>}
            {!!item.tags?.length && <span className="work-inbox-tags">{item.tags.map(tag => <span key={tag} dir="auto">{tag}</span>)}</span>}
          </div>
          <span className="work-inbox-owner"><Icon name={item.owner_type === 'agent' ? 'agent' : 'team'} size={14}/><bdi>{ownerLabel}</bdi></span>
          <span className="work-inbox-state" data-state={item.state} data-column={status.column}><span>{status.label}</span>{status.qaLabel && <small>{status.qaLabel}</small>}</span>
          <Icon name="chevronRight"/>
        </a>{item.attention&&<div className="work-inbox-attention-receipt">
          {item.attention.read ? <small>Read</small> : <UiButton variant="quiet" disabled={!!readingCue}
            aria-label={`Mark ${item.title} as read`} onClick={()=>void markRead(item)}>Mark as read</UiButton>}
        </div>}</li>;
    }
    if (!canShowWork || forbidden) return <section ref={inbox} className="work-inbox" aria-label="Workspace work inbox">
      <div className="work-inbox-header"><h2>{attentionOnly ? 'Work needing attention' : 'Work queue'}</h2></div>
      {forbidden && canShowWork ? <div className="work-inbox-notice work-inbox-error" role="alert">
        <div><strong>You do not have access to this work.</strong><p>Ask a workspace owner to check your access, then refresh it.</p></div>
        <UiButton onClick={() => window.dispatchEvent(new Event('agentic_company:permissions-refresh'))}>Refresh access</UiButton>
      </div> : <p className="work-inbox-loaded" role="status">{sessionExpired
          ? 'Your session expired. Sign in again to reload this work.'
          : 'Work is hidden while workspace access is checked.'}</p>}
    </section>;
    return <section ref={inbox} className="work-inbox" aria-label="Workspace work inbox">
    {readError&&<p role="alert">{readError}</p>}
    <div className="work-inbox-header">
      <h2 className={attentionOnly ? undefined : 'visually-hidden'}>{attentionOnly ? 'Work needing attention' : 'Work queue'}</h2>
      <div className="work-inbox-actions">
        {!attentionOnly && <UiButton variant="quiet" ref={workspaceToggle} className="work-search-toggle"
          aria-controls={workspaceSearchId} aria-expanded={searchOpen}
          aria-label="Search workspace for work, knowledge and documents" title="Search workspace for work, knowledge and documents"
          onClick={() => searchOpen ? closeSearch() : setSearchScope(readScope)}>
          <Icon name="search" size={16}/><span>Search workspace</span>
        </UiButton>}
        <UiButton variant="quiet" aria-label="Refresh" title="Refresh" disabled={loading} onClick={() => void load(undefined, loadedPages.current || 1)}><Icon name="refresh" size={15}/><span className={attentionOnly ? undefined : 'work-refresh-label'}>Refresh</span></UiButton>
        {!attentionOnly && canCreate && <ActionButton permission="edit" type="button" className="ux-button ux-button-primary work-inbox-new" onClick={() => navigate(newManualTaskPath(workspaceId))}><Icon name="add" size={16}/>New task</ActionButton>}
      </div>
    </div>
    {!attentionOnly && <WorkSearch key={cacheKey} workspaceId={workspaceId} identityId={identityId}
      panelId={workspaceSearchId} open={searchOpen} onDismiss={closeSearch}/>}
    {!attentionOnly && <form className="work-inbox-filters" onSubmit={event => {
      event.preventDefault();
      const applied = normalizeWorkFilters(draft);
      const focusInPanel = document.getElementById(filterPanelId)?.contains(document.activeElement);
      setDraft(applied);
      apply(applied);
      setFiltersOpen(false);
      if (focusInPanel) filterToggle.current?.focus();
    }}>
      <div className="work-inbox-filter-bar">
        <div className="work-inbox-quick-views" role="group" aria-label="Task quick views">
          <UiButton ref={allTasksButton} variant="quiet" aria-pressed={quickView === 'all'} onClick={() => chooseQuickView('all')}>All tasks</UiButton>
          <UiButton variant="quiet" aria-pressed={quickView === 'mine'} onClick={() => chooseQuickView('mine')}>My tasks</UiButton>
          <UiButton variant="quiet" aria-pressed={quickView === 'attention'} onClick={() => chooseQuickView('attention')}>Needs attention</UiButton>
        </div>
        <div className="work-inbox-search">
          <label className="visually-hidden" htmlFor={searchId}>Search tasks</label>
          <Icon name="search" size={16}/>
          <input ref={searchInput} id={searchId} dir="auto" type="search" placeholder="Search tasks…" value={draft.q ?? ''} maxLength={120} onChange={event => setDraft({...draft, q:event.target.value})}/>
          <UiButton type="submit" variant="quiet" disabled={loading}>Search</UiButton>
        </div>
        <UiButton ref={filterToggle} className="work-inbox-filter-toggle" variant="quiet" aria-expanded={filtersOpen}
          aria-controls={filterPanelId} onClick={() => filtersOpen ? dismissFilters() : setFiltersOpen(true)}>
          <Icon name="settings" size={15}/>Filters{filterCount > 0 && <span className="work-filter-count">{filterCount}</span>}
          <Icon name="chevronDown" size={13}/>
        </UiButton>
        <div className="work-view-switch" role="group" aria-label="Task view">
          <UiButton variant="quiet" aria-pressed={view === 'list'} onClick={() => chooseView('list')}><Icon name="tasks" size={15}/>List</UiButton>
          <UiButton variant="quiet" aria-pressed={view === 'board'} onClick={() => chooseView('board')}><Icon name="panel" size={15}/>Board</UiButton>
        </div>
      </div>
      <div id={filterPanelId} className="work-inbox-filter-options" hidden={!filtersOpen} onKeyDown={event => {
        if (event.key !== 'Escape' || event.defaultPrevented || event.nativeEvent.isComposing) return;
        event.preventDefault();
        event.stopPropagation();
        dismissFilters();
      }}>
        <div className="work-inbox-filter-fields">
          <label>Task type <select value={draft.kind ?? ''} onChange={event => setDraft({...draft, kind:event.target.value as WorkInboxFilters['kind']})}><option value="">All tasks</option><option value="mission">Mission tasks</option><option value="standalone">Standalone tasks</option></select></label>
          <label>Owner <select value={draft.owner ?? ''} onChange={event => setDraft({...draft, owner:event.target.value as WorkInboxFilters['owner']})}><option value="">All owners</option><option value="mine">My tasks</option><option value="agent">Agent tasks</option><option value="unassigned">Unassigned</option></select></label>
          <label>Project <select value={draft.project_id ?? ''} onChange={event => setDraft({...draft, project_id:event.target.value})}><option value="">All projects</option>
            {draft.project_id && !projects.some(project => project.id === draft.project_id) && <option value={draft.project_id}>Selected project</option>}
            {projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select></label>
          <label>Tag <input dir="auto" placeholder="Choose or enter a tag" value={draft.tag ?? ''} maxLength={40} list={tagsListId} onChange={event => setDraft({...draft, tag:event.target.value})}/></label>
          <datalist id={tagsListId}>{knownTags.map(label => <option key={label} value={label}/>)}</datalist>
        </div>
        <div className="work-inbox-filter-footer">
          <div className="work-inbox-project-choices">
            {projectLoading && <span role="status">Loading project choices…</span>}
            {projectCursor && <UiButton variant="quiet" disabled={projectLoading} onClick={() => void loadProjects(projectCursor)}>More projects</UiButton>}
            {projectError && <><span role="alert">{projectError}</span><UiButton variant="quiet" disabled={projectLoading} onClick={() => void loadProjects()}>Retry projects</UiButton></>}
          </div>
          <UiButton type="submit" disabled={loading}>Apply filters</UiButton>
        </div>
      </div>
      {filtered && <div className="work-inbox-applied" aria-label="Applied task filters">
        {chips.map(chip => <UiButton key={chip.key} variant="quiet" className="work-filter-chip"
          aria-label={`Remove filter: ${chip.label}`} onClick={() => clearFilter(chip.key)}><bdi>{chip.label}</bdi><Icon name="close" size={12}/></UiButton>)}
        <UiButton variant="quiet" className="work-inbox-clear" onClick={clearFilters}>Clear filters</UiButton>
      </div>}
    </form>}
    {summary && <details className="work-inbox-overview">
      <summary><span>Summary for this view</span><small>{workSummaryScopeLabel(summary)}</small></summary>
      <WorkSummaryBody summary={summary}/>
    </details>}
    {error && <div className="work-inbox-notice work-inbox-error" role="alert">
      <div><strong>{retryPage ? 'The next page could not be loaded.' : 'Tasks could not be refreshed.'}</strong>
        <p>{error}</p>
        {!!items.length && <p>Showing previously loaded tasks.</p>}
      </div>
      {retryPage && cursor
        ? <UiButton onClick={() => void load(cursor)}>Retry next page</UiButton>
        : <UiButton onClick={() => void load(undefined, Math.min(MAX_RETURN_PAGES, returning && returnPosition ? returnPosition.pages : loadedPages.current || 1))}>Retry</UiButton>}
    </div>}
    {loading && <p className="work-inbox-loaded" role="status">{items.length ? 'Refreshing tasks…' : 'Loading tasks…'}</p>}
    {resultState === 'empty' && <div className="work-inbox-empty"><span className="work-inbox-empty-icon" aria-hidden="true"><Icon name="tasks"/></span><h3>{attentionOnly ? 'No work needs attention' : filtered ? 'No matching tasks' : 'No tasks yet'}</h3>
      <p>{attentionOnly ? 'Blocked tasks and work that needs a decision appear here.' : filtered ? 'Change or clear the filters to see more work.' : archived ? 'This workspace is archived.' : canCreate ? 'Create a task with an owner and expected result, or start a mission when several tasks need to move together.' : 'Tasks will appear here when an editor creates work.'}</p>
      {!attentionOnly && filtered && <UiButton className="work-inbox-empty-clear" onClick={clearFilters}>Clear filters</UiButton>}
      {!filtered && canCreate && <div className="work-inbox-empty-actions"><ActionButton permission="edit" type="button" className="ux-button ux-button-primary work-inbox-new" onClick={() => navigate(newManualTaskPath(workspaceId))}>Create a task</ActionButton><a href={workspacePath(workspaceId, 'missions', 'new')} onClick={open(workspacePath(workspaceId, 'missions', 'new'))}>Start a mission →</a></div>}
    </div>}
    {resultState === 'partial' && <div className="work-inbox-notice" role="status"><div><strong>No matches in the tasks checked so far.</strong><p>More tasks are available to check. Load more to continue.</p></div></div>}
    {!!items.length && !loading && <p className={summary?.complete && !cursor && !error && summary.total === items.length ? "visually-hidden" : "work-inbox-loaded"} role="status">{items.length} {items.length === 1 ? 'task' : 'tasks'} loaded{cursor ? ' · More available' : ''}</p>}
    {!!items.length && (view === 'list' ?
      <div className="work-inbox-table">
        <div className="work-inbox-columns" aria-hidden="true"><span>Task</span><span>Owner</span><span>Status</span></div>
        <ul className="work-inbox-list" aria-busy={loading}>{items.map(workCard)}</ul>
      </div> :
      <>
      <label className="work-board-jump">Jump to column
        <select value="" onChange={event=>{
            const heading=document.getElementById(boardId+'-'+event.target.value);
            heading?.focus({preventScroll:true});
            heading?.scrollIntoView({block:'center',inline:'nearest'});
        }}>
          <option value="" disabled>Choose a column</option>
          {boardColumns.map(([key,label])=><option key={key} value={key}>{label} ({items.filter(item=>workItemStatus(item).column===key).length})</option>)}
        </select>
      </label>
      <div className="work-board" tabIndex={0} aria-label="Task board" role="region" aria-busy={loading}>{boardColumns.map(([key, label]) => {
        const cards = items.filter(item => workItemStatus(item).column === key);
        return <section className="work-board-column" data-column={key} key={key} aria-label={label}>
          <h3 id={boardId+'-'+key} tabIndex={-1}>{label} <span>{cards.length}</span></h3>
          {cards.length ? <ul className="work-inbox-list">{cards.map(workCard)}</ul> : <p>No loaded tasks</p>}
        </section>;
      })}</div></>)}
    {!error && cursor && <div className="work-inbox-pagination"><UiButton disabled={loading} onClick={() => void load(cursor)}>Load more work<Icon name="chevronDown" size={14}/></UiButton></div>}
  </section>;
}
