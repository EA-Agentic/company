import { GuidedTextarea } from './ui/GuidedTextarea';
import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState, type ClipboardEvent } from 'react';
import { ActionButton, ActionForm, useAccess } from './Access';
import { api, ApiError, type AssistantSettings, type Conversation, type ConversationMessage, type ConversationReadiness as ConversationReadinessData, type ConversationTurn, type MessageAttachmentRef, type OrgAgent, type Project, type ProjectExecution, type ProjectContext, type SelectedReferences, type ToolGrant } from './api';
import { formatModelAmount } from './budgetAmounts';
import './ConversationsPanel.css';
import ConversationReadiness from './ConversationReadiness';
import RunInspectionPanel from './RunInspectionPanel';
import { addAttachmentFiles, ConversationAttachments, emptyAttachmentDraft, pastedFiles, SavedConversationAttachments, uploadDraftAttachments, type AttachmentDraft } from './ConversationAttachments';
import {DraftCapacity, RequestComposerInput, RequestComposerLabel} from './ui/RequestComposer';
import { ConversationSummary } from './ConversationSummary';
import ConversationCompaction, {summaryRequest} from './ConversationCompaction';
import { MemoryProposalFromReply } from './MemoryStudio';
import { responseRequestStatus } from './conversationTurnStatus';
import { manualTaskPath, newManualTaskPath, projectPath, taskPath, workspacePath } from './routes';
import RunReferencePicker from './RunReferencePicker';
import SuggestedKnowledge from './SuggestedKnowledge';
import { readToolLabel } from './ToolGrantsPanel';
import { Icon } from './ui/Icon';
import RelatedTasksSearch from './RelatedTasksSearch';
import AssistantProjectContext from './AssistantProjectContext';
import AssistantContext, {type AssistantSection} from './AssistantContext';
import './AssistantDesk.css';
import { parseTaskDraft, taskDraftInstructions, visibleTaskRequest, type TaskDraft } from './taskDraft';
import { AssistantActions, AssistantQuote, assistantReplyText, assistantRequestText, isRepairWorkConfirmation } from './AssistantFlow';
import {readContextVersion} from './pendingReads';
import AssistantActivityPanel from './AssistantActivityPanel';
import {assistantThreadDrafts, type RepairTarget, type ThreadDraft} from './assistantThreadDrafts';
import { useLinkedSection } from './useLinkedSection';
import {persianSpeechLanguage} from './persianSpeechLanguage';
const SafeMarkdown = lazy(() => import('./ui/SafeMarkdown'));
const ResponseEvidence = lazy(() => import('./ResponseEvidence'));
function isAssistantThread(item:Conversation) {
    return item.assistant_mode === true;
}
export default function ConversationsPanel({ workspaceId, startNew, taskAssistant, assistantDesk, initialAgentId, initialConversationId, initialDraft, onNewAssistantDraftChange, newAssistantProject, onNewAssistantProjectChange, newAssistantFiles, onNewAssistantFilesChange, onOpenConversation, onCreated, onOpenTaskAssistant }: {
    workspaceId: string;
    startNew?: boolean;
    taskAssistant?: boolean;
    assistantDesk?: {workspaceName:string;identityId:string;archived:boolean};
    initialAgentId?: string;
    initialConversationId?: string;
    initialDraft?: string;
    onNewAssistantDraftChange?: (content: string) => void;
    newAssistantProject?: ProjectContext | null;
    onNewAssistantProjectChange?: (project: ProjectContext | null) => void;
    newAssistantFiles?: typeof emptyAttachmentDraft;
    onNewAssistantFilesChange?: (next: typeof emptyAttachmentDraft) => void;
    onOpenConversation?: (id: string) => void;
    onCreated?: (id: string) => void;
    onOpenTaskAssistant?: () => void;
}) {
    const [conversations, setConversations] = useState<Conversation[]>([]);
    const [agents, setAgents] = useState<OrgAgent[]>([]);
    const [agentDirectoryLoaded, setAgentDirectoryLoaded] = useState(false);
    const [cursor, setCursor] = useState<string | null>(null);
    const [selected, setSelected] = useState<Conversation | null>(null);
    const [creating, setCreating] = useState(!!initialAgentId || !!startNew);
    const [mobileListOpen, setMobileListOpen] = useState(!!startNew && !assistantDesk);
    const [messages, setMessages] = useState<ConversationMessage[]>([]);
    const [messageCursor, setMessageCursor] = useState<number | null>(null);
    const [turns, setTurns] = useState<ConversationTurn[]>([]);
    const [repairTarget, setRepairTarget] = useState<RepairTarget | null>(null);
    const [activityRevision, setActivityRevision] = useState(0);
    const [turnCursor, setTurnCursor] = useState<string | null>(null);
    const [pendingTurn, setPendingTurn] = useState<string | null>(null);
    const [title, setTitle] = useState(taskAssistant && startNew ? 'Task assistant' : '');
    const [agent, setAgent] = useState('');
    const [projects, setProjects] = useState<Project[]>([]);
    const [projectCursor, setProjectCursor] = useState<string|null>(null);
    const [projectId, setProjectId] = useState('');
    const [checkoutId, setCheckoutId] = useState('');
    const [projectExecution, setProjectExecution] = useState<ProjectExecution|null>(null);
    const [projectError, setProjectError] = useState('');

    const [content, setContent] = useState(initialDraft ?? '');
    const access = useAccess();
    const canEdit = access?.edit === true;
    const [attachmentDrafts, setAttachmentDrafts] = useState<Record<string, AttachmentDraft[]>>({});
    const [attachmentNotice, setAttachmentNotice] = useState('');
    const draftRef = useRef(initialDraft ?? '');
    const threadDrafts = useRef(new Map<string, string>());
    const privateDrafts = assistantDesk ? assistantThreadDrafts(assistantDesk.identityId, workspaceId) : null;
    const newDraft = privateDrafts?.get('new');
    const newRetry = startNew && newDraft?.pending?.content === initialDraft?.trim() &&
        newDraft?.pending?.context_project_id === newAssistantProject?.id &&
        (newDraft?.files ?? []).map(item => item.requestId).join(',') ===
        (newAssistantFiles?.attachments ?? []).map(item => item.requestId).join(',') ? newDraft?.pending : null;
    function saveDraft(id: string | undefined, patch: ThreadDraft) {
        if (privateDrafts && id) privateDrafts.set(id, {...privateDrafts.get(id), ...patch});
    }
    const writeInFlight = useRef(false);
    const [pendingCreate, setPendingCreate] = useState(false);
    const [pendingMessage, setPendingMessage] = useState(!!newRetry);
    const pendingMessageText = useRef<string | null>(null);
    const pendingMessageFiles = useRef<MessageAttachmentRef[] | null>(null);
    const [busy, setBusy] = useState(false);
    const [loading, setLoading] = useState(true);
    const [messageLoading, setMessageLoading] = useState(false);
    const [turnLoading, setTurnLoading] = useState(false);
    const [error, setError] = useState('');
    const createId = useRef(crypto.randomUUID());
    const messageId = useRef(crypto.randomUUID());
    const turnId = useRef(crypto.randomUUID());
    const listGeneration = useRef(0);
    const messageGeneration = useRef(0);
    const turnGeneration = useRef(0);
    const selectedRef = useRef<Conversation | null>(null);
    const threadHeading = useRef<HTMLHeadingElement>(null);
    const routeConversationRef = useRef(initialConversationId);
    const previousStartNew = useRef(startNew);
    const [settings,setSettings] = useState<AssistantSettings|null>(null);
    const [settingsError,setSettingsError] = useState(false);
    const [settingsRefresh,setSettingsRefresh] = useState(0);
    const [contextSection,setContextSection] = useState<AssistantSection>('work');
    const [contextCollapsed,setContextCollapsed] = useState(true);
    const [mobileContextOpen,setMobileContextOpen] = useState(false);
    const assistantPending = useRef<Parameters<typeof api.submitAssistantRequest>[1] | null>(newRetry ?? null);
    const previousDrafts = useRef(privateDrafts);
    useLayoutEffect(() => {
        const revoked = !!assistantDesk && (assistantDesk.archived || (!!access && !access.edit));
        if (previousDrafts.current === privateDrafts && !revoked) return;
        previousDrafts.current = privateDrafts;
        if (revoked) privateDrafts?.clear();
        // An unsent new request belongs to the identity-keyed workspace form.
        // Session recovery verifies that same identity before enabling it again.
        if (assistantDesk && startNew && !revoked && !assistantPending.current) return;
        draftRef.current = '';
        assistantPending.current = null;
        setPendingMessage(false);
        setContent('');
        setRepairTarget(null);
        setAttachmentDrafts({});
        onNewAssistantDraftChange?.('');
        onNewAssistantFilesChange?.(emptyAttachmentDraft);
        onNewAssistantProjectChange?.(null);
    }, [privateDrafts, !!assistantDesk, assistantDesk?.archived, startNew, access, onNewAssistantDraftChange, onNewAssistantFilesChange, onNewAssistantProjectChange]);
    const visibleRepairVersions = useRef(new Map<string,{revision:string;projectId:string;missionId:string}>());
    const recordWorkPlan = useCallback((turnId:string,version:string|null,projectId:string|null,missionId:string|null)=>{
        if (version && projectId && missionId) visibleRepairVersions.current.set(turnId,{revision:version,projectId,missionId});
        else visibleRepairVersions.current.delete(turnId);
    },[]);
    const pinKey = `agentic_company:assistant-pins:${assistantDesk?.identityId}:${workspaceId}`;
    const [pinned,setPinned] = useState<string[]>(() => {
        if (!assistantDesk) return [];
        try {
            const stored:unknown = JSON.parse(window.localStorage.getItem(pinKey) ?? '[]');
            return Array.isArray(stored) ? stored.filter((id):id is string => typeof id==='string').slice(0,40) : [];
        } catch { return []; }
    });
    const composer = useRef<HTMLTextAreaElement>(null);
    const agentSelect = useRef<HTMLSelectElement>(null);
    const showCreate = creating || (!loading && conversations.length === 0);
    const assistantInThread = !!selected?.agent_id && !selected.project_id && !startNew &&
        (taskAssistant || messages.some(item => visibleTaskRequest(item.content) !== item.content));
    const drafting = !assistantDesk && assistantInThread;
    const messageLimit = assistantDesk ? 5000 : drafting ? 12000 - taskDraftInstructions.length : 12000;
    const chatRows = assistantDesk ? conversations.filter(isAssistantThread).sort((a,b) =>
        Number(pinned.includes(b.id))-Number(pinned.includes(a.id))) : conversations;
    const projectsGeneration = useRef(0);
    useEffect(() => {
        if (!assistantDesk) return;
        let current = true;
        setSettingsError(false);
        void api.assistantSettings(workspaceId).then(next => {
            if (current) setSettings(next);
        }).catch(() => {if (current) setSettingsError(true);});
        return () => {current=false;};
    }, [workspaceId,!!assistantDesk,settingsRefresh]);
    async function loadProjects(after?: string) {
        const ticket = ++projectsGeneration.current;
        try {
            const page = await api.projects(workspaceId, after);
            if (ticket !== projectsGeneration.current) return;
            setProjects(previous => after ? [...previous, ...page.items] : page.items);
            setProjectCursor(page.next_cursor);
            setProjectError('');
        } catch {
            if (ticket === projectsGeneration.current) setProjectError('Projects could not be loaded.');
        }
    }
    useEffect(() => {
        if (showCreate && !taskAssistant) void loadProjects();
        return () => { projectsGeneration.current++; };
    }, [workspaceId,showCreate,taskAssistant]);
    useEffect(() => {
        setProjectExecution(null);
        setCheckoutId('');
        if (!projectId) return;
        let current = true;
        api.projectExecution(workspaceId,projectId).then(result => {
            if (current) setProjectExecution(result);
        }).catch(() => {
            if (current) setProjectError('Project execution settings are unavailable.');
        });
        return () => { current = false; };
    }, [workspaceId,projectId]);
    async function loadConversations(after?: string) {
        const ticket = ++listGeneration.current;
        try {
            const page = await api.conversations(workspaceId, after, assistantDesk ? true : taskAssistant ? undefined : false);
            if (ticket !== listGeneration.current)
                return;
            setConversations(rows => after ? [...rows, ...page.items.filter(item => !rows.some(row => row.id === item.id))] : page.items);
            if (!after && !selectedRef.current && page.items.length && !draftRef.current && !initialAgentId && !startNew)
                openConversation(page.items[0], false);
            if (after && initialConversationId && !selectedRef.current) {
                const match = page.items.find(item => item.id === initialConversationId && item.workspace_id === workspaceId &&
                    (!assistantDesk || isAssistantThread(item)));
                if (match)
                    openConversation(match, false);
            }
            setCursor(page.next_cursor);
            setError('');
        }
        catch (cause) {
            if (ticket === listGeneration.current)
                setError(cause instanceof Error ? cause.message : 'Could not load conversations');
        }
        finally {
            if (ticket === listGeneration.current)
                setLoading(false);
        }
    }
    async function loadTargetConversation(id: string) {
        const ticket = ++listGeneration.current;
        selectedRef.current = null;
        setSelected(null);
        setMessages([]);
        setTurns([]);
        setConversations([]);
        setCursor(null);
        setLoading(true);
        setError('');
        try {
            const [target, page] = await Promise.allSettled([api.conversation(workspaceId, id),
                api.conversations(workspaceId, undefined, assistantDesk ? true : taskAssistant ? undefined : false)]);
            if (ticket !== listGeneration.current)
                return;
            if (page.status === 'fulfilled') {
                setConversations(page.value.items);
                setCursor(page.value.next_cursor);
            }
            if (target.status === 'fulfilled' && target.value.workspace_id === workspaceId && target.value.id === id &&
                (!assistantDesk || isAssistantThread(target.value))) {
                if (page.status === 'fulfilled')
                    setConversations([target.value, ...page.value.items.filter(item => item.id !== id)]);
                else
                    setConversations([target.value]);
                openConversation(target.value, false);
            }
            else
                setError('Conversation unavailable in this workspace. Open the list or check your access.');
        }
        catch (cause) {
            if (ticket === listGeneration.current)
                setError(cause instanceof Error ? cause.message : 'Could not load conversation');
        }
        finally {
            if (ticket === listGeneration.current)
                setLoading(false);
        }
    }
    async function loadMessages(conversation: Conversation, after?: number) {
        const ticket = ++messageGeneration.current;
        setMessageLoading(true);
        try {
            const page = await api.conversationMessages(workspaceId, conversation.id, after);
            if (ticket !== messageGeneration.current)
                return;
            setMessages(rows => after ? [...rows, ...page.items.filter(item => !rows.some(row => row.id === item.id))].sort((a, b) => a.sequence - b.sequence) : page.items);
            setMessageCursor(page.next_cursor);
            setError('');
        }
        catch (cause) {
            if (ticket === messageGeneration.current)
                setError(cause instanceof Error ? cause.message : 'Could not load messages');
        }
        finally {
            if (ticket === messageGeneration.current)
                setMessageLoading(false);
        }
    }
    async function loadTurns(conversation: Conversation, after?: string, signal?: AbortSignal) {
        const ticket = ++turnGeneration.current;
        setTurnLoading(true);
        try {
            const page = await api.conversationTurns(workspaceId, conversation.id, after, signal);
            if (ticket !== turnGeneration.current || signal?.aborted)
                return;
            setTurns(rows => after ? [...rows, ...page.items.filter(item => !rows.some(row => row.id === item.id))] : page.items);
            setTurnCursor(page.next_cursor);
            if (assistantDesk) setActivityRevision(value => value + 1);
        }
        catch (cause) {
            if (ticket === turnGeneration.current && !signal?.aborted)
                setError(cause instanceof Error ? cause.message : 'Could not load response requests');
        }
        finally {
            if (ticket === turnGeneration.current)
                setTurnLoading(false);
        }
    }
    useEffect(() => {
        let active = true;
        if (initialConversationId)
            void loadTargetConversation(initialConversationId);
        else
            void loadConversations();
        api.orgAgents(workspaceId).then(rows => {
            if (active) {
                setAgents(rows);
                setAgentDirectoryLoaded(true);
            }
        }).catch(() => { if (active) setAgents([]); });
        return () => { active = false; listGeneration.current++; messageGeneration.current++; turnGeneration.current++; };
    }, [workspaceId]);
    useEffect(() => {
        if (initialConversationId === routeConversationRef.current)
            return;
        routeConversationRef.current = initialConversationId;
        if (!initialConversationId)
            return;
        if (selectedRef.current?.id === initialConversationId)
            return;
        const known = conversations.find(item => item.id === initialConversationId && item.workspace_id === workspaceId &&
            (!assistantDesk || isAssistantThread(item)));
        if (known)
            openConversation(known, false);
        else
            void loadTargetConversation(initialConversationId);
    }, [initialConversationId]);
    useEffect(() => {
        if (previousStartNew.current === startNew) return;
        previousStartNew.current = startNew;
        setCreating(!!startNew);
        if (startNew) {
            setMobileListOpen(!assistantDesk);
            if (assistantDesk) {
                selectedRef.current = null;
                setSelected(null);
                setRepairTarget(null);
                assistantPending.current = newRetry ?? null;
                setPendingMessage(!!newRetry);
                setContent(initialDraft ?? '');
            }
        } else if (!initialConversationId && !selectedRef.current && conversations.length) {
            openConversation(conversations[0], false);
        }
    }, [startNew]);
    useEffect(() => {
        if (taskAssistant && startNew) {
            setCreating(true);
            setMobileListOpen(!assistantDesk);
            setProjectId('');
            setTitle(previous => previous || 'Task assistant');
        }
    }, [startNew, taskAssistant]);
    useEffect(() => {
        if (!initialAgentId || !agents.length)
            return;
        const match = agents.find(item => item.id === initialAgentId && item.enabled);
        if (match) {
            setAgent(match.id);
            setCreating(true);
        }
        else
            setError('This Agent profile is unavailable. Choose another enabled Agent.');
    }, [initialAgentId, agents]);
    const hasQueuedTurn = turns.some(row => row.state === 'queued');
    useEffect(() => {
        if (!selected || !hasQueuedTurn)
            return;
        let remaining = 20;
        let request: AbortController | null = null;
        async function refresh() {
            if (request || document.hidden || !remaining || !selected) return;
            const controller = new AbortController();
            request = controller;
            remaining--;
            try { await loadTurns(selected, undefined, controller.signal); }
            finally { if (request === controller) request = null; }
        }
        function resume() {
            if (document.hidden) { request?.abort(); request = null; }
            else { remaining = 20; void refresh(); }
        }
        const timer = window.setInterval(() => void refresh(), 3000);
        document.addEventListener('visibilitychange', resume);
        return () => { request?.abort(); window.clearInterval(timer); document.removeEventListener('visibilitychange', resume); };
    }, [workspaceId, selected?.id, hasQueuedTurn]);
    function openConversation(item: Conversation, updateRoute = true) {
        if (busy || pendingCreate || pendingMessage || pendingTurn)
            return;
        setMobileListOpen(false);
        if (selectedRef.current && !(assistantDesk && startNew))
            threadDrafts.current.set(selectedRef.current.id, content);
        selectedRef.current = item;
        setSelected(item);
        setMessages([]);
        setMessageCursor(null);
        const restored = privateDrafts?.get(item.id);
        setContent((privateDrafts ? restored?.text : threadDrafts.current.get(item.id)) ?? '');
        if (privateDrafts) {
            setRepairTarget(restored?.target ?? null);
            setAttachmentDrafts(previous => ({...previous, [item.id]:restored?.files ?? []}));
            assistantPending.current = restored?.pending ?? null;
            setPendingMessage(!!restored?.pending);
        }
        setError('');
        setTurns([]);
        setTurnCursor(null);
        void loadTurns(item);
        void loadMessages(item);
        if (updateRoute) {
            setCreating(false);
            onOpenConversation?.(item.id);
            window.requestAnimationFrame(() => threadHeading.current?.focus({ preventScroll: true }));
        }
    }
    const threadPanel = useRef<HTMLDivElement>(null);
    // Record focus before React detaches the editor. The draft store is
    // scoped to this identity and workspace and is discarded on denial.
    useLayoutEffect(() => {
        if (!privateDrafts || !selected || startNew) return;
        const id = selected.id;
        const remember = () => {
            const field = composer.current;
            const draft = privateDrafts.get(id);
            if (!field || !draft || field !== document.activeElement) return;
            draft.selection = [field.selectionStart, field.selectionEnd, field.selectionDirection];
        };
        window.addEventListener('agentic_company:permissions-refresh', remember, true);
        return () => window.removeEventListener('agentic_company:permissions-refresh', remember, true);
    }, [privateDrafts, selected?.id, startNew]);
    // Access checks can replace the form without changing the selected thread.
    const [threadForm, setThreadForm] = useState<HTMLFormElement | null>(null);
    useLayoutEffect(() => {
        const panel = threadPanel.current;
        if (!assistantDesk || !selected || startNew || !panel) return;
        const field = composer.current;
        const draft = privateDrafts?.get(selected.id);
        if (threadForm && field && threadForm.contains(field) && draft?.selection && canEdit) {
            const selection = draft.selection;
            delete draft.selection;
            if (document.activeElement === document.body && field.value === (draft.text ?? '') && !field.disabled) {
                field.focus({preventScroll:true});
                field.setSelectionRange(...selection);
            }
        }
        const viewport = window.visualViewport;
        const shell = panel.closest('.content');
        const appShell = panel.closest('.app-shell');
        function fit() {
            if (!panel) return;
            const viewportHeight = viewport?.height ?? window.innerHeight;
            const usableTop = viewport?.offsetTop ?? 0;
            const usableBottom = viewportHeight + usableTop;
            const narrow = window.innerWidth <= 850;
            const shortThread = narrow && viewportHeight <= 360;
            appShell?.toggleAttribute('data-compact-assistant-short', shortThread);
            const room = Math.floor(usableBottom - Math.max(usableTop, panel.getBoundingClientRect().top) - 8);
            // Fit below the toolbar. If the keyboard leaves almost no room,
            // allow document scrolling to reveal the active control.
            const height = narrow
                ? Math.max(1, Math.min(Math.floor(viewportHeight) - 8, Math.max(200, room)))
                : Math.max(290, room);
            const value = height + 'px';
            if (panel.style.getPropertyValue('--assistant-thread-room') !== value) {
                panel.style.setProperty('--assistant-thread-room', value);
            }
            const active = document.activeElement;
            if (!narrow || !(active instanceof HTMLElement) || !panel.contains(active)) return;
            const form = active.closest('.assistant-composer');
            if (!form) return;
            const submit = form.querySelector('.assistant-send');
            const focusBox = active.getBoundingClientRect();
            const bottom = submit?.getBoundingClientRect().bottom ?? focusBox.bottom;
            // Keep both controls visible when they fit. In tighter spaces,
            // preserve keyboard focus instead of scrolling past the active field.
            const target = active instanceof HTMLTextAreaElement && submit && bottom - focusBox.top <= panel.clientHeight - 10
                ? submit : active;
            const bounds = panel.getBoundingClientRect();
            const targetBox = target.getBoundingClientRect();
            const overflow = targetBox.bottom - bounds.bottom + 5;
            if (overflow > 0) panel.scrollTop += Math.ceil(overflow);
            else if (focusBox.top < bounds.top + 5) panel.scrollTop -= Math.ceil(bounds.top + 5 - focusBox.top);
            const actual = target.getBoundingClientRect();
            const top = active.getBoundingClientRect().top;
            if (actual.bottom > usableBottom - 8) {
                window.scrollBy({top: Math.ceil(actual.bottom - usableBottom + 8), behavior: 'instant'});
            } else if (top < usableTop + 8) {
                window.scrollBy({top: Math.floor(top - usableTop - 8), behavior: 'instant'});
            }
        }
        fit();
        const observer = new ResizeObserver(fit);
        observer.observe(panel);
        if (threadForm && panel.contains(threadForm)) observer.observe(threadForm);
        panel.addEventListener('focusin', fit);
        for (const child of shell?.children ?? []) {
            if (!child.contains(panel)) observer.observe(child);
        }
        const toolbar = panel.closest('.assistant-desk')?.querySelector('.assistant-toolbar');
        if (toolbar) observer.observe(toolbar);
        window.addEventListener('resize', fit);
        viewport?.addEventListener('resize', fit);
        return () => {
            observer.disconnect();
            panel.removeEventListener('focusin', fit);
            appShell?.removeAttribute('data-compact-assistant-short');
            window.removeEventListener('resize', fit);
            viewport?.removeEventListener('resize', fit);
        };
    }, [!!assistantDesk, selected?.id, startNew, mobileListOpen, mobileContextOpen, contextCollapsed, threadForm, privateDrafts, canEdit]);
    function showContext(section:AssistantSection) {
        setContextSection(section);
        setContextCollapsed(false);
        setMobileContextOpen(true);
        setMobileListOpen(false);
    }
    function togglePin(id:string) {
        const next = pinned.includes(id) ? pinned.filter(item=>item!==id) : [id,...pinned].slice(0,40);
        setPinned(next);
        try {window.localStorage.setItem(pinKey,JSON.stringify(next));} catch { /* The pin still applies in this view. */ }
    }
    function updateAssistantDraft(next: string) {
        setContent(next);
        if (assistantDesk && !startNew) saveDraft(selected?.id, {text:next});
        if (assistantDesk && startNew) {
            draftRef.current = next;
            onNewAssistantDraftChange?.(next);
        }
    }
    function appendContext(text:string) {
        if (content.includes(text)) return;
        const next = [content.trim(),text].filter(Boolean).join('\n\n');
        if (next.length > messageLimit) {
            setError('This context will not fit in the message. Shorten the draft to add it.');
            return;
        }
        updateAssistantDraft(next);
        setError('');
        setMobileContextOpen(false);
        window.requestAnimationFrame(() => {
            const field = composer.current ?? agentSelect.current;
            field?.focus();
            // Native focus can leave a partly visible draft behind the sticky tabs.
            if (!newAssistantDraft || !field || field !== composer.current) return;
            const tabs = field.closest('.app-shell')?.querySelector('.app-section-nav');
            const top = tabs?.getBoundingClientRect().bottom ?? 0;
            const bounds = field.getBoundingClientRect();
            const style = getComputedStyle(field);
            const ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
            if (bounds.top - ring < top || bounds.bottom + ring > window.innerHeight) {
                field.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
            }
        });
    }
    const selectedRepair = !startNew && repairTarget?.conversationId === selected?.id ? repairTarget : null;
    const newAssistantDraft = !!assistantDesk && !!startNew;
    const needsAssistantAgent = newAssistantDraft && !pendingMessage && agentDirectoryLoaded && !agents.some(item => item.enabled);
    const attachmentKey = newAssistantDraft ? 'assistant-draft' : selected?.id;
    const mayAttach = !!attachmentKey && canEdit && (newAssistantDraft || !selected?.project_id) && !assistantDesk?.archived;
    const sharedFiles = newAssistantDraft ? newAssistantFiles : undefined;
    const activeAttachments = sharedFiles?.attachments ?? (attachmentKey ? attachmentDrafts[attachmentKey] ?? [] : []);
    useEffect(() => setAttachmentNotice(''), [attachmentKey]);

    function addAttachments(files: File[]) {
        if (!attachmentKey || !mayAttach || !files.length || pendingMessage || writeInFlight.current) return;
        const next = addAttachmentFiles(activeAttachments, files);
        if (sharedFiles && onNewAssistantFilesChange) {
            onNewAssistantFilesChange(next);
        } else {
            saveDraft(selected?.id, {files: next.attachments});
            setAttachmentDrafts(drafts => ({ ...drafts, [attachmentKey]: next.attachments }));
            setAttachmentNotice(next.notice);
        }
    }

    function pasteAttachments(event: ClipboardEvent<HTMLFormElement>) {
        if (!mayAttach || pendingMessage || writeInFlight.current) return;
        const files = pastedFiles(event.clipboardData);
        if (!files.length) return;
        event.preventDefault();
        addAttachments(files);
    }

    function removeAttachment(requestId: string) {
        if (!attachmentKey || !mayAttach || pendingMessage || writeInFlight.current) return;
        const attachments = activeAttachments.filter(file => file.requestId !== requestId);
        if (sharedFiles && onNewAssistantFilesChange) {
            onNewAssistantFilesChange({attachments, notice: ''});
        } else {
            saveDraft(selected?.id, {files: attachments});
            setAttachmentDrafts(drafts => ({ ...drafts, [attachmentKey]: attachments }));
            setAttachmentNotice('');
        }
    }

    function clearAttachments(key: string | undefined) {
        if (!key) return;
        if (key === 'assistant-draft') onNewAssistantFilesChange?.(emptyAttachmentDraft);
        setAttachmentDrafts(drafts => {
            const next = { ...drafts };
            delete next[key];
            return next;
        });
        setAttachmentNotice('');
    }

    async function sendToAssistant() {
        if (writeInFlight.current || assistantDesk?.archived || needsAssistantAgent || !content.trim()) return;
        const origin = window.location.pathname;
        const accessVersion = readContextVersion();
        const current = () => !!threadPanel.current && window.location.pathname === origin && accessVersion === readContextVersion();
        assistantPending.current ??= {request_id:crypto.randomUUID(), content:content.trim(),
            conversation_id:startNew ? undefined : selected?.id,
            context_project_id:startNew ? newAssistantProject?.id : undefined,
            repair_mission_id: selectedRepair?.id,
            expected_repair_project_id: selectedRepair?.projectId && !activeAttachments.length &&
                isRepairWorkConfirmation(content.trim()) ? selectedRepair.projectId : undefined,
            expected_repair_plan_sha256: selectedRepair?.revision && !activeAttachments.length &&
                isRepairWorkConfirmation(content.trim()) ? selectedRepair.revision : undefined};
        const draftKey = assistantPending.current.conversation_id ?? 'new';
        saveDraft(draftKey, {pending:assistantPending.current, files:activeAttachments});
        writeInFlight.current=true;
        setBusy(true);
        setPendingMessage(true);
        setError('');
        try {
            const pending = assistantPending.current;
            pending.attachments ??= await uploadDraftAttachments(workspaceId, activeAttachments);
            if (!current()) return;
            if (pending.conversation_id && !pending.repair_mission_id && !pending.expected_repair_plan_sha256 && !pending.attachments.length &&
                isRepairWorkConfirmation(pending.content)) {
                const versions = turns.filter(turn=>turn.conversation_id===pending.conversation_id)
                    .map(turn=>visibleRepairVersions.current.get(turn.id)).filter(Boolean);
                const observed = versions.length === 1 ? versions[0] : undefined;
                if (observed) {
                    pending.repair_mission_id = observed.missionId;
                    pending.expected_repair_plan_sha256 = observed.revision;
                    pending.expected_repair_project_id = observed.projectId;
                }
            }
            const result = await api.submitAssistantRequest(workspaceId, pending);
            if (!current()) return;
            clearAttachments(attachmentKey);
            if (selectedRef.current?.id !== result.conversation.id) {
                listGeneration.current++;
                messageGeneration.current++;
                turnGeneration.current++;
                setLoading(false);
                setMessages([result.message]);
                setTurns([result.turn]);
                setMessageCursor(null);
                setTurnCursor(null);
                setMessageLoading(false);
                setTurnLoading(false);
                selectedRef.current=result.conversation;
                setSelected(result.conversation);
                setConversations(rows=>[result.conversation,...rows.filter(row=>row.id!==result.conversation.id)]);
                onCreated?.(result.conversation.id);
            } else {
                setMessages(rows=>[...rows.filter(row=>row.id!==result.message.id),result.message]
                    .sort((left,right)=>left.sequence-right.sequence));
                setTurns(rows=>[result.turn,...rows.filter(row=>row.id!==result.turn.id)]);
            }
            assistantPending.current=null;
            if (pending.conversation_id) setContent('');
            else {
                updateAssistantDraft('');
                onNewAssistantProjectChange?.(null);
            }
            privateDrafts?.delete(draftKey);
            const ref = result.repair_reference;
            if (ref && selectedRef.current?.id === result.conversation.id) {
                const target = {conversationId:result.conversation.id, id:ref.id, title:ref.title,
                    revision:ref.plan_sha256, projectId:ref.project_id};
                setRepairTarget(target);
                saveDraft(result.conversation.id, {target});
            }
            threadDrafts.current.delete(result.conversation.id);
            setPendingMessage(false);
        } catch (cause) {
            if (!current()) return;
            if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500) {
                saveDraft(draftKey, {pending:null});
                assistantPending.current=null;
                setPendingMessage(false);
            }
            setError(cause instanceof Error ? cause.message : 'Could not submit your Assistant request.');
        } finally {
            writeInFlight.current=false;
            setBusy(false);
        }
    }
    async function create() {
        if (busy || writeInFlight.current || (taskAssistant && !agent) ||
            (!taskAssistant && projectId && !projectExecution?.can_execute))
            return;
        writeInFlight.current = true;
        setBusy(true);
        setPendingCreate(true);
        setError('');
        try {
            const item = await api.createConversation(workspaceId, { request_id: createId.current, title: title.trim(), agent_id: agent || null,
                ...(!taskAssistant && projectId ? {project_id:projectId, ...(checkoutId ? {checkout_id:checkoutId} : {})} : {}) });
            createId.current = crypto.randomUUID();
            setPendingCreate(false);
            setTitle('');
            setAgent('');
            setProjectId('');
            setCreating(false);
            setMobileListOpen(false);
            selectedRef.current = item;
            setConversations(rows => [item, ...rows.filter(row => row.id !== item.id)]);
            setSelected(item);
            setMessages([]);
            setMessageCursor(null);
            setContent('');
            setTurns([]);
            setTurnCursor(null);
            void loadTurns(item);
            void loadMessages(item);
            onCreated?.(item.id);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not create conversation');
        }
        finally {
            writeInFlight.current = false;
            setBusy(false);
        }
    }
    async function send() {
        if (!selected || busy || writeInFlight.current ||
            (!pendingMessageText.current && (!content.trim() || content.trim().length > messageLimit)))
            return;
        writeInFlight.current = true;
        setBusy(true);
        setPendingMessage(true);
        pendingMessageText.current ??= content.trim() + (drafting ? taskDraftInstructions : '');
        setError('');
        try {
            pendingMessageFiles.current ??= await uploadDraftAttachments(workspaceId, activeAttachments);
            const item = await api.createConversationMessage(workspaceId, selected.id, {
                request_id: messageId.current, content: pendingMessageText.current,
                attachments: pendingMessageFiles.current,
            });
            messageId.current = crypto.randomUUID();
            pendingMessageText.current = null;
            pendingMessageFiles.current = null;
            setPendingMessage(false);
            setContent('');
            clearAttachments(attachmentKey);
            threadDrafts.current.delete(selected.id);
            setMessages(rows => [...rows.filter(row => row.id !== item.id), item].sort((a, b) => a.sequence - b.sequence));
        }
        catch (cause) {
            if (!pendingMessageFiles.current && cause instanceof ApiError && cause.status >= 400 && cause.status < 500) {
                pendingMessageText.current = null;
                setPendingMessage(false);
            }
            setError(cause instanceof Error ? cause.message : 'Could not save message');
        }
        finally {
            writeInFlight.current = false;
            setBusy(false);
        }
    }
    async function requestResponse(message: ConversationMessage) {
        if (!selected || busy || writeInFlight.current || (pendingTurn && pendingTurn !== message.id))
            return;
        writeInFlight.current = true;
        setBusy(true);
        setPendingTurn(message.id);
        setError('');
        try {
            const result = await api.createConversationTurn(workspaceId, selected.id, { request_id: turnId.current, message_id: message.id });
            setTurns(rows => [result, ...rows.filter(row => row.id !== result.id)]);
            turnId.current = crypto.randomUUID();
            setPendingTurn(null);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not record response request');
        }
        finally {
            writeInFlight.current = false;
            setBusy(false);
        }
    }
    const createForm = showCreate && <ActionForm id="conversation-create-form" permission="edit" className="conversation-form" onSubmit={event => { event.preventDefault(); void create(); }}>
        <label>Conversation title<input dir="auto" autoFocus={creating && !assistantDesk} required maxLength={120} value={title} disabled={pendingCreate} onChange={event => setTitle(event.target.value)}/></label>
        {taskAssistant && !assistantDesk && <p className="conversation-assistant-copy">Choose an Agent to help draft a Workspace task. You review and save the task yourself.</p>}
        <label>{taskAssistant ? 'Agent' : 'Agent (optional)'}<select ref={agentSelect} required={taskAssistant} value={agent} disabled={pendingCreate} onChange={event => setAgent(event.target.value)}>
          <option value="">{taskAssistant ? 'Select an Agent' : 'No Agent (private notes)'}</option>{agents.filter(item => item.enabled).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        {!taskAssistant && <><label>Project (optional)<select value={projectId} disabled={pendingCreate} onChange={event => {
          setProjectExecution(null); setCheckoutId(''); setProjectError(''); setProjectId(event.target.value);
        }}><option value="">Workspace conversation</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
        {projectCursor && <button type="button" disabled={pendingCreate} onClick={() => void loadProjects(projectCursor ?? undefined)}>Load more projects</button>}
        {projectError && <p role="alert">{projectError}</p>}
        {projectId && projectExecution && !projectExecution.can_execute && <p role="status">Ask a Workspace administrator for this project's execution access.</p>}
        {projectExecution?.can_execute && projectExecution.checkouts.some(item => item.enabled) && <label>Target checkout (optional)
          <select value={checkoutId} disabled={pendingCreate} onChange={event => setCheckoutId(event.target.value)}>
            <option value="">No checkout</option>{projectExecution.checkouts.filter(item => item.enabled).map(item =>
              <option key={item.checkout_id} value={item.checkout_id}>{item.revision_sha.slice(0,12)}</option>)}
          </select></label>}</>}
        <ActionButton permission="edit" type="submit" disabled={busy || !!pendingTurn || pendingMessage || (taskAssistant ? !agent : !!projectId && !projectExecution?.can_execute)}>{pendingCreate ? 'Retry same request' : 'Create conversation'}</ActionButton>
      </ActionForm>;
    const awaitingWrite = busy || pendingCreate || pendingMessage || !!pendingTurn || !!assistantDesk?.archived;
    const attachmentPicker = mayAttach && <ConversationAttachments attachments={activeAttachments} disabled={busy || pendingMessage}
      notice={sharedFiles?.notice ?? attachmentNotice} onSelect={addAttachments} onRemove={removeAttachment}/>;
    const partialHistory = !!assistantDesk && !!(messageCursor || turnCursor);
    const latestMessage = selected && !startNew && !messageCursor && !partialHistory ? messages.at(-1) : undefined;
    const latestTurn = latestMessage && turns.find(turn => turn.message_id === latestMessage.id);
    const taskNativeTarget = turns.find(turn => turn.conversation_id === selected?.id && turn.task_native_target)?.task_native_target;
    const linkedTurn = turns.find(turn => window.location.hash === '#assistant-turn-' + turn.id);
    useLinkedSection('assistant-turn-', !!assistantDesk && !!linkedTurn &&
        messages.some(item => item.id === linkedTurn.message_id), linkedTurn?.id);
    function jumpToTurn(turnId: string, reply = false) {
        const article = document.getElementById(`assistant-turn-${turnId}`);
        const target = (reply && article?.querySelector<HTMLElement>('.conversation-agent-response')) || article;
        const transcript = target?.closest<HTMLElement>('.conversation-transcript');
        if (!target || !transcript) return false;
        target.focus({preventScroll: true});
        transcript.scrollTop += target.getBoundingClientRect().top - transcript.getBoundingClientRect().top;
        return true;
    }
    const assistantComposer = !canEdit ? <p role="status">{access ? 'Editor access is required to send a request.' : 'Checking workspace access…'}</p> : <>
      {latestTurn && (latestTurn.state !== 'completed' || !latestTurn.response_available) &&
        <div className="assistant-request-status">
          <p role="status">{latestTurn.state === 'blocked' && !latestTurn.run_id && !assistantDesk?.archived
            ? 'Review the model quote or setup for this request.' : responseRequestStatus(latestTurn)}</p>
          <button type="button" onClick={() => jumpToTurn(latestTurn.id)}>Open latest request ↑</button>
        </div>}
      <ActionForm ref={startNew ? undefined : setThreadForm} permission="edit" className="conversation-form assistant-composer" onPaste={pasteAttachments}
        onSubmit={event=>{event.preventDefault();void sendToAssistant();}}>
        {selectedRepair && <div className="assistant-repair-target">
          <span>Following up on <bdi>{selectedRepair.title}</bdi></span>
          <button type="button" disabled={awaitingWrite} onClick={() => {setRepairTarget(null);saveDraft(selected?.id,{target:null});}}>Clear selection</button>
        </div>}
        <div className="assistant-message-label"><RequestComposerLabel htmlFor="assistant-message">Message the Assistant</RequestComposerLabel>
          <DraftCapacity id="assistant-capacity" value={content} limit={messageLimit}/>
          {latestTurn?.response_available && <button type="button" onClick={() => jumpToTurn(latestTurn.id, true)}>View latest reply ↑</button>}
        </div>
        <RequestComposerInput dir="auto" id="assistant-message" textareaRef={composer} value={content} maxLength={messageLimit} required
          placeholder={newAssistantDraft ? 'For example, draft a launch brief with risks and next steps…' : 'What do you need help with?'} disabled={pendingMessage || !!assistantDesk?.archived}
          describedBy={content.length >= messageLimit - 100 ? "assistant-capacity" : undefined} onChange={updateAssistantDraft}/>
        {newAssistantDraft ? <div className="assistant-request-tools">
          {onNewAssistantProjectChange && canEdit &&
          <AssistantProjectContext workspaceId={workspaceId} project={newAssistantProject ?? null}
            onChange={onNewAssistantProjectChange} disabled={awaitingWrite}/>}
          {attachmentPicker}
        </div> : attachmentPicker}
        <div className="assistant-composer-bar">
          <small>{needsAssistantAgent ? <>Enable an agent in <a href={workspacePath(workspaceId, 'team')}>Team</a> to save this request.</>
            : 'Review model setup and cost after saving.'}</small>
          <ActionButton className="assistant-send" type="submit" disabled={busy || !content.trim() || needsAssistantAgent || !!assistantDesk?.archived}>
            {busy ? 'Preparing…' : pendingMessage ? 'Retry request' : 'Save request'} <Icon name="chevronRight" size={15}/>
          </ActionButton>
        </div>
      </ActionForm>
    </>;
    const pendingCreateHelp = pendingCreate && !busy && <p>Check the list before starting a new request. <button type="button" onClick={() => { createId.current = crypto.randomUUID(); setPendingCreate(false); }}>Start a new request</button></p>;
    const relatedSearch = assistantInThread && <RelatedTasksSearch key={`related:${selected?.id}`} workspaceId={workspaceId}
      disabled={awaitingWrite} addContext={appendContext}/>;
    // Do not expose cached private messages while workspace access is unverified.
    if (!access) return <p role="status">Checking workspace access…</p>;
    return <section className={`conversations-panel${assistantDesk ? ' assistant-desk' : ''}`} aria-label={assistantDesk ? 'Assistant workspace' : 'Private conversations'}>
    {error && <p className="conversations-error" role="alert">{error}</p>}
    {assistantDesk && <div className="assistant-toolbar">
      <div className="assistant-toolbar-actions">
        <button type="button" className="assistant-history-toggle" aria-controls="conversation-sidebar" aria-expanded={mobileListOpen} onClick={() => {
            setMobileListOpen(old=>!old);setMobileContextOpen(false);
        }}><Icon name="chat" size={15}/> History</button>
        <button type="button" className="assistant-context-shortcut" onClick={()=>showContext('decisions')}><Icon name="review" size={15}/> Needs a decision</button>
        <button type="button" className="assistant-context-shortcut" onClick={()=>showContext('work')}><Icon name="project" size={15}/> Project summary</button>
        {selected && !startNew && <ActionButton aria-label="New conversation" disabled={awaitingWrite} type="button" onClick={onOpenTaskAssistant}>
          <Icon name="add" size={15}/> <span className="new-conversation-label">New conversation</span><span className="new-conversation-short" aria-hidden="true">New</span>
        </ActionButton>}
      </div>
      <button type="button" className="assistant-context-desktop" aria-controls="assistant-context" aria-expanded={!contextCollapsed}
        onClick={()=>setContextCollapsed(value=>!value)}>{contextCollapsed ? 'Show context' : 'Hide context'}</button>
      <button type="button" className="assistant-context-mobile" aria-controls="assistant-context" aria-expanded={mobileContextOpen} onClick={()=>{
          setMobileContextOpen(value=>!value);setMobileListOpen(false);
      }}><Icon name="settings" size={15}/> Context</button>
    </div>}
    {!taskAssistant && onOpenTaskAssistant && <div className="conversation-assistant-entry">
      <ActionButton type="button" disabled={busy || pendingCreate || pendingMessage || !!pendingTurn}
        onClick={onOpenTaskAssistant}>Open Assistant</ActionButton>
    </div>}
    {!assistantDesk && selected && !(taskAssistant && startNew) && <div className="conversation-mobile-tools">
      <button type="button" aria-expanded={mobileListOpen} aria-controls="conversation-sidebar"
        onClick={() => setMobileListOpen(value => !value)}><Icon name="chat" size={16}/> Conversations <Icon name="chevronDown" size={15}/></button>
      {!mobileListOpen && <ActionButton permission="edit" type="button" className="conversation-new-button" disabled={busy || pendingCreate}
        onClick={() => {
            if (taskAssistant) onOpenTaskAssistant?.();
            else { setCreating(true); setMobileListOpen(true); }
        }}>{taskAssistant ? 'New assistant chat' : 'New chat'}</ActionButton>}
    </div>}
    <div className="conversations-layout" data-context-collapsed={contextCollapsed} data-history-open={mobileListOpen}>
      <aside id="conversation-sidebar" className={assistantDesk ? 'assistant-history' : selected && !mobileListOpen ? 'mobile-collapsed' : undefined}
        data-history-open={mobileListOpen}>
      <div className="conversation-list-heading"><h2>Your conversations</h2>
        {assistantDesk ? <ActionButton type="button" className="conversation-new-button" disabled={awaitingWrite} onClick={()=>{
            setMobileListOpen(false);
            if (startNew) composer.current?.focus();
            else onOpenTaskAssistant?.();
        }}><Icon name="add" size={15}/> New</ActionButton> :
          !!conversations.length && (creating || !showCreate) && <ActionButton permission="edit" type="button" className="conversation-new-button" aria-expanded={showCreate} aria-controls={showCreate ? 'conversation-create-form' : undefined} disabled={busy || pendingCreate} onClick={() => setCreating(value => !value)}>{creating ? 'Cancel' : <><Icon name="add" size={15}/> New</>}</ActionButton>}</div>
      {!assistantDesk && createForm}
      {!assistantDesk && pendingCreateHelp}
      {loading ? <p role="status">Loading…</p> : !chatRows.length && !error ? <p className="conversation-list-empty">Your conversations will appear here.</p> : <ul className="conversation-list">{chatRows.map(item => <li key={item.id}>
        <button type="button" aria-pressed={selected?.id === item.id && (!assistantDesk || !startNew)} disabled={busy || pendingCreate || pendingMessage || !!pendingTurn} onClick={() => openConversation(item)}><strong dir="auto" lang={persianSpeechLanguage(item.title)}>{item.title}</strong><small dir="auto">{item.assistant_mode ? 'Workspace Assistant' : item.agent_id ? 'Specialist · '+(agents.find(agent => agent.id === item.agent_id)?.name ?? 'Agent unavailable') : 'Private notes'}</small></button>
        {assistantDesk && <button className="assistant-pin" type="button" aria-label={`Pin ${item.title}`} aria-pressed={pinned.includes(item.id)} onClick={()=>togglePin(item.id)}><Icon name="pin" size={14}/></button>}
      </li>)}</ul>}
      {cursor && <button type="button" onClick={() => void loadConversations(cursor)}>Load more conversations</button>}
    </aside><div ref={threadPanel} className={`conversation-content ${!assistantDesk && (!selected || (taskAssistant && startNew)) ? 'conversation-content-empty' : ''}`}>
    {selected && !(taskAssistant && startNew) ? <>
      <header className="conversation-thread-header"><div><span className="conversation-private-badge">{selected.assistant_mode ? 'Workspace Assistant' : selected.agent_id ? 'Private specialist conversation' : 'Private notes'}</span><h2 ref={threadHeading} tabIndex={-1} dir="auto" lang={persianSpeechLanguage(selected.title)}>{selected.title}</h2>{!assistantDesk && selected.agent_id && <p>{agents.find(item => item.id === selected.agent_id)?.name ?? 'Agent profile unavailable'}</p>}</div>{!!selected.agent_id && <button type="button" disabled={turnLoading} onClick={() => void loadTurns(selected) } aria-label="Refresh responses" title="Refresh responses"><Icon name="refresh" size={16}/><span>Refresh responses</span></button>}</header>
      {assistantDesk && <AssistantActivityPanel key={`${workspaceId}:${selected.id}`} workspaceId={workspaceId} conversationId={selected.id}
        visibleReply={latestTurn?.state === 'completed' && latestTurn.response_available} partialHistory={partialHistory}
        refreshKey={`${activityRevision}:${turns[0]?.id ?? ''}:${turns[0]?.state ?? ''}`}
        onRefresh={() => void loadTurns(selected)} onJump={jumpToTurn}
        onSelectRepair={canEdit && !awaitingWrite ? (id, title, revision, projectId) => {
            const target = {conversationId: selected.id, id, title, revision, projectId};
            setRepairTarget(target);
            saveDraft(selected.id,{target});
            window.requestAnimationFrame(() => composer.current?.focus());
        } : undefined} selectedRepairId={selectedRepair?.id} latestRepairId={latestMessage?.repair_mission_id}/>}
      <div className="conversation-transcript" key={`${workspaceId}:${selected.id}`}>
      {selected.project_id && <p className="conversation-project"><a href={workspacePath(workspaceId, 'projects') + '/' + selected.project_id}>Project scope</a>
          {selected.checkout_revision_sha && <> · Checkout <code>{selected.checkout_revision_sha.slice(0,12)}</code></>}</p>}
      {!assistantDesk && !!selected.agent_id && <ReadinessDetails key={`readiness:${selected.id}`} workspaceId={workspaceId} conversationId={selected.id}/>}
      {!assistantDesk && relatedSearch}
      <div className="conversation-messages" role="region" aria-label="Saved messages">{messages.length ? messages.map(item => {
                const turn = turns.find(row => row.message_id === item.id);
                const message = visibleTaskRequest(selected.assistant_mode ? assistantRequestText(item.content) : item.content);
                const longPrompt = message.length > 280 && turn?.state === 'completed' && turn.response_available;
                const rawReply = turn?.response_text ?? '';
                const reply = selected.assistant_mode ? assistantReplyText(rawReply) : rawReply;
                const canReturnToDraft = !!assistantDesk && canEdit && !awaitingWrite && !taskNativeTarget &&
                    !!turn && turn.id === latestTurn?.id;
                return <article key={item.id} id={assistantDesk && turn ? `assistant-turn-${turn.id}` : undefined}
                  tabIndex={assistantDesk && turn ? -1 : undefined} className="conversation-message"><div className="conversation-user-message"><small>You · saved {selected.agent_id ? 'request' : 'note'} {item.sequence}</small>
          {longPrompt ? <details className="conversation-long-message">
            <summary><span className="conversation-message-preview" dir="auto" lang={persianSpeechLanguage(message)}>{Array.from(message).slice(0, 160).join('')}…</span>
              <span className="conversation-message-toggle"><Icon name="chevronDown" size={14}/> View full message</span>
            </summary><p dir="auto" lang={persianSpeechLanguage(message)}>{message}</p>
          </details> : <p dir="auto" lang={persianSpeechLanguage(message)}>{message}</p>}
          {item.project_context && <p className="assistant-message-project">
            Project context · <a href={projectPath(workspaceId, item.project_context.id)}><bdi>{item.project_context.name}</bdi></a>
          </p>}
          {!!item.attachments?.length && <SavedConversationAttachments workspaceId={workspaceId} attachments={item.attachments}/>}</div>
          {turn ? <>{!(turn.state === 'completed' && turn.response_available) && !(assistantDesk && turn.state==='blocked' && !turn.run_id && !assistantDesk.archived) && <p role="status">{responseRequestStatus(turn)}</p>}
            {turn.state === 'completed' && !turn.response_available &&
              ['REFERENCE_INVALID', 'TOOL_SOURCE_INVALID', 'PROJECT_SCOPE_INVALID'].includes(turn.blocked_reason) &&
              <p>The source or its access changed during the request. Usage was recorded and the reply was withheld.</p>}
            {turn.state === 'completed' && ['RUN_CANCELLED', 'TOOL_CONTINUATION_STOPPED', 'TOOL_CALL_REPEATED'].includes(turn.blocked_reason) &&
              <p>The run stopped between model calls. Recorded usage was charged to the budget.</p>}
            {turn.state === 'completed' && turn.response_available && <div className="conversation-agent-response" tabIndex={-1}
              onKeyDown={event => {
                if (!canReturnToDraft || event.key !== 'Escape' || event.defaultPrevented ||
                    event.target !== event.currentTarget || event.nativeEvent.isComposing) return;
                event.preventDefault();
                event.stopPropagation();
                composer.current?.focus();
              }}><small>{turn.decision?.kind === 'input_required' ? 'Waiting for your input' : turn.decision?.kind === 'final' ? (turn.decision.text_delivery ? 'Native Task text deliverable' : 'Native result · output references') : turn.response_origin === 'workspace' ? 'Workspace update' : assistantDesk ? 'Assistant' : 'Agent response'}</small>
            {turn.decision?.kind === 'input_required' ? <section className="conversation-native-decision" aria-label="Required input">
              <p>{turn.decision.question}</p>
              {Object.entries(turn.decision.answer_schema.properties).map(([key, field]) => <p key={key} className="conversation-native-decision-field">
                <strong>{field.title}</strong>{field.description ? <> · {field.description}</> : null}
                <span>Required · {field.type}{field.type === 'string' && field.maxLength ? ` · up to ${field.maxLength} characters` : ''}</span>
              </p>)}
              {turn.task_input_target ? <p className="quiet">This request belongs to an exact Task attempt. <a href={taskPath(workspaceId, turn.task_input_target.mission_id, turn.task_input_target.task_id)}>Open Task to review and answer</a>.</p> :
              <p className="quiet">This request is saved and waiting for the required detail.</p>}
            </section> : <>
              {turn.grounding_state === 'unverified' && <p role="alert">This paid response did not meet the selected-reference citation format. Its claims are unverified; review them before use.</p>}
              {turn.grounding_state === 'no_answer' && <p>No answer was found in the selected references.</p>}
              {turn.grounding_state === 'conflicting_sources' && <p role="status">The model reported conflicting sources. Compare the cited passages before using this reply.</p>}
              {!!reply && <div className="conversation-response-text safe-markdown" dir="auto" lang={persianSpeechLanguage(reply)}><Suspense fallback={<p>{reply}</p>}><SafeMarkdown text={reply}/></Suspense></div>}
              {reply && canReturnToDraft && <button type="button" className="assistant-return-to-draft"
                onClick={() => composer.current?.focus()}>Back to message</button>}
              {turn.decision?.kind === 'final' && turn.decision.text_delivery && <p className="quiet">
                Recorded text · SHA-256 <code>{turn.decision.text_delivery.content_sha256.slice(0,12)}</code>.
                {turn.task_native_target && <> <a href={taskPath(workspaceId, turn.task_native_target.mission_id, turn.task_native_target.task_id)}>Open Task to attach and review the document</a>.</>}
                {' '}Not independently reviewed or published.
              </p>}
              {turn.decision?.kind === 'final' && !turn.decision.text_delivery && <p className="quiet">Output reference integrity is separate from task review, functional QA and publication.</p>}
              {turn.decision?.kind === 'final' && turn.decision.output_refs.length > 0 && <ul className="conversation-native-output-list">
                {turn.decision.output_refs.map(output => <li key={output.output_ref}>
                  <strong>{output.title ?? output.output_ref}</strong>
                  <code>{output.output_ref}</code>
                  <span>Verified reference · SHA-256 <code>{output.content_sha256.slice(0,12)}</code></span>
                </li>)}
              </ul>}
              {(turn.grounding_state === 'cited' || turn.grounding_state === 'conflicting_sources') && <Suspense fallback={<p>Loading recorded reference controls…</p>}><ResponseEvidence workspaceId={workspaceId} conversationId={selected.id} turnId={turn.id} references={turn.response_evidence}/></Suspense>}
              {!turn.decision && (assistantDesk ? turn.response_origin !== 'workspace' && (turn.grounding_state === null || turn.grounding_state === 'cited') &&
                <AssistantActions workspaceId={workspaceId} turnId={turn.id} archived={assistantDesk.archived}
                  refreshKey={`${activityRevision}:${turns.find(item=>item.response_origin==='workspace')?.id ?? ''}`}
                  onWorkPlan={recordWorkPlan} onActionApplied={() => setActivityRevision(value => value + 1)}/> :
                !selected.project_id && !selected.assistant_mode && (turn.grounding_state === null || turn.grounding_state === 'cited') &&
                <TaskFromResponse workspaceId={workspaceId} conversationId={selected.id} turnId={turn.id} savedTaskId={turn.saved_task_id}
                  responseText={rawReply} draft={parseTaskDraft(rawReply)} assistantMode={assistantInThread}/>)}
            </>}</div>}
            {turn.run_id && <RunInspectionPanel key={turn.run_id} runId={turn.run_id} archived={!!assistantDesk?.archived} workspaceId={workspaceId} conversationId={selected.id} turnId={turn.id}
              onTurnChange={next => setTurns(rows => rows.map(row => row.id === next.id ? next : row))}/>}
            {!turn.decision && !selected.project_id && !assistantDesk?.archived && turn.state === 'completed' && turn.response_origin !== 'workspace' && turn.response_available && (turn.grounding_state === null || turn.grounding_state === 'cited') && <RememberResponse workspaceId={workspaceId} turnId={turn.id} responseText={turn.response_text ?? ''}/>}
            {!!selected.agent_id && !assistantDesk?.archived && turn.state === 'blocked' &&
              (!turn.run_id || turn.blocked_reason === 'RUN_PAUSED') &&
              (assistantDesk ? <AssistantQuote workspaceId={workspaceId} turn={turn} allowRepair={!item.repair_mission_id}
                onNewConversation={awaitingWrite ? undefined : onOpenTaskAssistant}
                onStarted={next=>setTurns(rows=>rows.map(row=>row.id===next.id ? next : row))}/> :
              <StartTurnControl workspaceId={workspaceId} conversationId={selected.id} agentId={selected.agent_id} agentName={agents.find(item => item.id === selected.agent_id)?.name} project={selected} turn={turn} messages={messages} onStarted={next => setTurns(rows => rows.map(row => row.id === next.id ? next : row))}/>)}</> : !!selected.agent_id && !assistantDesk?.archived &&
                        <ActionButton permission="edit" type="button" className="conversation-request-button" disabled={busy || turnLoading || !!turnCursor || pendingCreate || pendingMessage || (!!pendingTurn && pendingTurn !== item.id)} onClick={() => void requestResponse(item)}>{pendingTurn === item.id ? 'Retry same response request' : 'Prepare Agent response'}</ActionButton>}
        </article>;
            }) : <div className="conversation-no-messages"><span aria-hidden="true"><Icon name="chat"/></span><h3>{selected.agent_id ? 'Start with a message' : 'Start with a note'}</h3><p>{messageLoading ? 'Loading messages…' : selected.agent_id ? 'Write what you need help with. You can request a model response after the message is saved.' : 'Choose an Agent when you start a new chat to get replies.'}</p></div>}</div>
      {partialHistory && <p role="status">Only part of this conversation is loaded. Load the remaining history to find the latest reply.</p>}
      {messageCursor && <button type="button" disabled={messageLoading} onClick={() => void loadMessages(selected, messageCursor)}>Load more messages</button>}
      {!assistantDesk && !selected.project_id && !!messages.length && <details key={`summary:${selected.id}`}>
        <summary>Save a private summary</summary>
        <ConversationSummary workspaceId={workspaceId} conversationId={selected.id} messages={messages}/>
      </details>}
      {turnCursor && <button type="button" disabled={turnLoading} onClick={() => void loadTurns(selected, turnCursor)}>Load more response requests</button>}
      {pendingTurn && !busy && <p>Refresh response requests before starting a new request. <button type="button" onClick={() => void loadTurns(selected)}>Refresh requests</button> <button type="button" onClick={() => { turnId.current = crypto.randomUUID(); setPendingTurn(null); }}>Start a new request</button></p>}
      </div>
      {taskNativeTarget ? <p role="status">This Run belongs to a Task. Open its <a href={taskPath(workspaceId, taskNativeTarget.mission_id, taskNativeTarget.task_id)}>Task detail</a> for further work.</p> : assistantDesk ? assistantComposer : <ActionForm permission="edit" className="conversation-form conversation-composer" onPaste={pasteAttachments} onSubmit={event => { event.preventDefault(); void send(); }}>
        <RequestComposerLabel htmlFor="conversation-message-input">{drafting ? 'Describe the task' : 'Your message'}</RequestComposerLabel><RequestComposerInput textareaRef={composer} id="conversation-message-input" dir="auto" required maxLength={messageLimit} value={content} disabled={pendingMessage} placeholder={drafting ? 'Describe the work and the expected result…' : 'Describe a goal, question, or decision…'} onChange={setContent}/>
        {!drafting&&selected?.agent_id&&messages.length>0&&canEdit&&<details>
          <summary>Prepare a summary for later turns</summary>
          <p>Insert a request in an empty draft. Save it, then review the normal model quote before starting.
            Use no attachments, references or tools. For long conversations, first review excerpts for that request.
            To reuse the reply, choose the message immediately after it as the first recent message in Optional conversation compaction.</p>
          <button type="button" disabled={awaitingWrite||!!content||!!activeAttachments.length}
            onClick={()=>{setContent(summaryRequest);composer.current?.focus();}}>Insert summary request</button>
        </details>}
        {drafting && <details className="conversation-task-format"><summary>Task draft instructions</summary><p>These instructions are appended to this saved message and will be sent if you confirm a model response.</p><pre>{taskDraftInstructions.trim()}</pre></details>}
        {attachmentPicker}
        <div className="conversation-composer-footer"><small>{selected.agent_id ? 'Save your message, then confirm the model response.' : 'Only you can read this conversation.'}</small><ActionButton permission="edit" type="submit" disabled={busy || messageLoading || pendingCreate || !!pendingTurn || content.trim().length > messageLimit}>{pendingMessage ? 'Retry same message' : drafting ? 'Save task request' : 'Save message'}</ActionButton></div>
      </ActionForm>}
      {!assistantDesk && pendingMessage && !busy && <p>Refresh messages to check the result before starting a new request. <button type="button" onClick={() => void loadMessages(selected)}>Refresh messages</button> <button type="button" onClick={() => { messageId.current = crypto.randomUUID(); pendingMessageText.current = null; pendingMessageFiles.current = null; setPendingMessage(false); }}>Start a new request</button></p>}
    </> : assistantDesk && startNew ? <div className="assistant-welcome">
      <div className="assistant-welcome-heading"><span className="assistant-emblem"><Icon name="agent" size={18}/></span>
        <div><h2>What would you like to get done?</h2>
          <p>Describe the result you need. You can review the plan before anything runs.</p></div>
      </div>
      {assistantDesk.archived ? <p>This workspace is archived. Open a saved conversation from History.</p> : assistantComposer}
      {!assistantDesk.archived && canEdit && <p className="assistant-manual-task">
        <a href={newManualTaskPath(workspaceId)}>Create a task manually</a> without a model connection.
      </p>}
      {!assistantDesk.archived && canEdit && <div className="assistant-starters" role="group" aria-label="Example requests">
        <span className="assistant-starter-label">Add to your draft</span>
        <ActionButton disabled={awaitingWrite} type="button" onClick={()=>appendContext('Create a task to ')}><Icon name="tasks" size={16}/> Draft a task</ActionButton>
        <ActionButton disabled={awaitingWrite} type="button" onClick={()=>appendContext('Which agents are available, and what work can they handle?')}><Icon name="agent" size={16}/> Review agents</ActionButton>
        <ActionButton disabled={awaitingWrite} type="button" onClick={()=>appendContext('Help me create an agent for ')}><Icon name="add" size={16}/> Design an agent</ActionButton>
        <ActionButton disabled={awaitingWrite} type="button" onClick={()=>appendContext('Find a specialist and ask them about ')}><Icon name="chat" size={16}/> Ask a specialist</ActionButton>
      </div>}
    </div> : initialConversationId && !loading ? <div className={assistantDesk ? 'assistant-welcome' : undefined}><h2>Conversation unavailable</h2><p>This private conversation is unavailable in this workspace. Open the list or check your access.</p><a href={workspacePath(workspaceId, assistantDesk ? 'assistant' : 'conversations')}>{assistantDesk ? 'Back to Assistant' : 'Back to conversations'}</a></div> :
            <><h2>Start a conversation</h2><p>Choose an Agent for replies or keep a private notebook.</p></>}
    </div>
    {assistantDesk && <aside id="assistant-context" className="assistant-context" data-context-open={mobileContextOpen}
      aria-label="Workspace context">
      <AssistantContext workspaceId={workspaceId} workspaceName={assistantDesk.workspaceName}
        section={contextSection} onSection={setContextSection} agents={agents} settings={settings} settingsError={settingsError}
        onRefreshSettings={()=>setSettingsRefresh(value=>value+1)} onSettings={setSettings} archived={assistantDesk.archived}
        onCompose={appendContext} composerReady={!awaitingWrite && (!!selected || !!startNew)}
        turns={selected && !startNew ? turns : []}>{relatedSearch}</AssistantContext>
    </aside>}
    </div>
  </section>;
}

function ReadinessDetails({ workspaceId, conversationId }: {
    workspaceId: string;
    conversationId: string;
}) {
    const [open, setOpen] = useState(false);
    return <details onToggle={event => setOpen(event.currentTarget.open)}><summary>Check response setup</summary>
    {open && <ConversationReadiness workspaceId={workspaceId} conversationId={conversationId}/>}
  </details>;
}
function StartTurnControl({ workspaceId, conversationId, agentId, agentName, project, turn, messages, onStarted }: {
    workspaceId: string;
    conversationId: string;
    agentId: string | null;
    agentName?: string;
    project: Pick<Conversation, 'project_id' | 'checkout_id' | 'checkout_revision_sha'>;
    turn: ConversationTurn;
    messages: ConversationMessage[];
    onStarted: (turn: ConversationTurn) => void;
}) {
    const [open, setOpen] = useState(false);
    const [readiness, setReadiness] = useState<ConversationReadinessData | null>(null);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);
    const [selectedReferences, setSelectedReferences] = useState<SelectedReferences | null>(null);
    const [referencesPending, setReferencesPending] = useState(false);
    const [includeSuggested, setIncludeSuggested] = useState(true);
    const [grants, setGrants] = useState<ToolGrant[]>([]);
    const [grantUnavailable, setGrantUnavailable] = useState(false);
    const [toolGrantId, setToolGrantId] = useState('');
    const [extraGrantIds, setExtraGrantIds] = useState<string[]>([]);
    const [outputLimit, setOutputLimit] = useState('');
    const [modelPreset, setModelPreset] = useState('default');
    const [harnessProfile, setHarnessProfile] = useState<import('./api').HarnessName|''>('');
    const [modelPresets, setModelPresets] = useState<{preset_key:string;model_profile_id?:string;model_name?:string;enabled:boolean;version:number}[]>([]);
    const refreshGeneration = useRef(0);
    const startInFlight = useRef(false);
    useEffect(() => () => { refreshGeneration.current++; }, []);
    async function refresh(selectedGrant = toolGrantId, extraGrants = extraGrantIds, selectedPreset = modelPreset,
                           selectedHarness = harnessProfile) {
        const ticket = ++refreshGeneration.current;
        const bundle = selectedGrant && (extraGrants.length || selectedHarness) ? [selectedGrant, ...extraGrants] : undefined;
        const outputTokens = outputLimit === '' ? undefined : Number(outputLimit);
        if (outputTokens !== undefined && (!Number.isInteger(outputTokens) || outputTokens < 1 || outputTokens > 2048)) {
            setError('Enter a whole number from 1 to 2,048 for the response token limit.');
            return;
        }
        try {
            const [ready, available, presets] = await Promise.allSettled([
                api.conversationReadiness(workspaceId, conversationId, bundle ? undefined : selectedGrant || undefined,
                    turn.id, outputTokens, bundle, selectedPreset, selectedGrant ? selectedHarness || undefined : undefined),
                agentId ? api.toolGrants(workspaceId, agentId) : Promise.resolve({ items: [] as ToolGrant[] }),
                agentId ? api.agentModelPresets(workspaceId, agentId) : Promise.resolve({default:null,preset_keys:[],items:[]}),
            ]);
            if (ticket !== refreshGeneration.current)
                return;
            if (ready.status === 'rejected')
                throw ready.reason;
            setGrantUnavailable(available.status === 'rejected');
            setGrants(available.status === 'fulfilled' ? available.value.items : []);
            if (presets.status === 'fulfilled') {
                const configured = [
                    ...(presets.value.default?.enabled ? [presets.value.default] : []),
                    ...presets.value.items.filter(item => item.enabled),
                ];
                setModelPresets(configured);
                if (selectedPreset !== 'default' && !configured.some(item => item.preset_key === selectedPreset)) {
                    setModelPreset('default');
                    setReadiness(null);
                    return;
                }
            } else {
                setModelPresets([]);
                if (selectedPreset !== 'default') {
                    setModelPreset('default');
                    setReadiness(null);
                    return;
                }
            }
            if (selectedGrant && available.status === 'rejected')
                throw new Error('Tool grant choices are unavailable. Clear the grant and refresh before continuing.');
            setReadiness(ready.value);
            setError('');
        }
        catch (cause) {
            if (ticket === refreshGeneration.current) {
                setReadiness(null);
                setError(cause instanceof Error ? cause.message : 'Unable to check model setup');
            }
        }
    }
    const reservationAmount = readiness?.max_reservation_microcredits ?? readiness?.max_reservation_microusd;
    const scopedGrants = grants.filter(grant => {
        if (grant.status !== 'active' || grant.used_calls >= grant.max_calls) return false;
        if ('project_id' in grant.scope && grant.scope.project_id) return grant.scope.project_id === project.project_id;
        if (!project.project_id) return true;
        return grant.tool_key === 'repository.inspect' && 'checkout_id' in grant.scope &&
            grant.scope.checkout_id === project.checkout_id && grant.scope.revision_sha === project.checkout_revision_sha;
    });
    const bundleIds = toolGrantId && (extraGrantIds.length || harnessProfile) ? [toolGrantId, ...extraGrantIds] : [];
    const selectedKeys = new Set(scopedGrants.filter(grant => bundleIds.includes(grant.id) || grant.id === toolGrantId).map(grant => grant.tool_key));
    const bundleQuote = readiness?.capability_bundle;
    const bundleReady = bundleIds.length === 0 || Boolean(bundleQuote && readiness?.context_sha256 &&
        (bundleQuote.harness_profile?.name ?? '') === harnessProfile &&
        bundleQuote.tools.length === bundleIds.length && bundleQuote.tools.every(tool => bundleIds.includes(tool.grant_id)));
    const suggestions = !toolGrantId && !referencesPending && !selectedReferences ? readiness?.suggested_knowledge ?? [] : [];
    const referencesToSend = selectedReferences ?? (includeSuggested && suggestions.length ? {knowledge:suggestions,memory:[]} : null);
    async function start() {
        if (!readiness?.ready || readiness.history_state === 'unavailable' || readiness.capacity_revision == null || readiness.price_revision == null || reservationAmount == null || busy || startInFlight.current || (referencesPending && !selectedReferences) || (toolGrantId && selectedReferences) || !bundleReady)
            return;
        startInFlight.current = true;
        setBusy(true);
        setError('');
        try {
            const next = await api.startConversationTurn(workspaceId, conversationId, turn.id, {
                expected_capacity_revision: readiness.capacity_revision, expected_price_revision: readiness.price_revision,
                model_preset: modelPreset, expected_model_preset_version: readiness.model_preset_version ?? 0,
                output_tokens: readiness.output_tokens,
                ...(readiness.reservation_currency === 'codex_credit' ? {confirm_max_reservation_microcredits:reservationAmount} :
                  {confirm_max_reservation_microusd:reservationAmount}),
                expected_context_sha256: readiness.context_sha256,
                ...(referencesToSend ? { selected_references: referencesToSend, confirm_reference_send: true } : {}),
                ...(bundleIds.length && bundleQuote ? {tool_grant_ids:bundleIds, confirm_workspace_read:true,
                    ...(harnessProfile ? {harness_profile:harnessProfile} : {}),
                    expected_capability_sha256:bundleQuote.sha256, expected_native_quote_sha256:bundleQuote.quote_sha256} :
                    toolGrantId ? { tool_grant_id: toolGrantId, confirm_workspace_read: true } : {})
            });
            onStarted(next);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Unable to start response');
            setReadiness(null);
        }
        finally {
            startInFlight.current = false;
            setBusy(false);
        }
    }
    const resuming = turn.state === 'blocked' && turn.blocked_reason === 'RUN_PAUSED';
    return <details className="conversation-response-setup" onToggle={event => { setOpen(event.currentTarget.open); if (event.currentTarget.open)
        void refresh(); }}>
    <summary>{resuming ? 'Resume Agent response' : 'Start Agent response'}</summary>{(open || referencesPending) && <>
      {resuming && <p className="quiet">Continue from the last verified boundary. Previous read receipts are revalidated; changed permissions or an unknown provider result require review instead of replay.</p>}
      {error && <p role="alert">{error} <button type="button" onClick={() => void refresh()}>Refresh response setup</button></p>}
      {modelPresets.length > 1 && <label>Model preset
        <select value={modelPreset} disabled={busy} onChange={event => {
            const next = event.target.value;
            setModelPreset(next);
            setReadiness(null);
            void refresh(toolGrantId, extraGrantIds, next);
        }}>
          {modelPresets.map(item => <option key={item.preset_key} value={item.preset_key}>
            {({default:'Configured default',economy:'Economy',balanced:'Balanced',vision:'Vision',tool_use:'Tool use',structured_output:'Structured output'} as Record<string,string>)[item.preset_key] ?? item.preset_key}
            {item.model_name ? ` · ${item.model_name}` : ''}
          </option>)}
        </select>
      </label>}
      {!turn.run_id&&<ConversationCompaction workspaceId={workspaceId} conversationId={conversationId}
        targetId={turn.message_id} messages={messages} recorded={readiness?.compaction_sha256} disabled={busy}
        onRecorded={()=>{setReadiness(null);void refresh();}}/>}
      <RunReferencePicker workspaceId={workspaceId} conversationId={conversationId} projectScoped={!!project.project_id}
        onChange={setSelectedReferences} onPendingChange={setReferencesPending}/>
      {agentId && <label>{project.project_id ? 'Project read grant' : 'Workspace read grant'} <select value={toolGrantId} disabled={busy} onChange={event => {
                    const next = event.target.value;
                    setToolGrantId(next);
                    setExtraGrantIds([]);
                    if (!next) setHarnessProfile('');
                    setReadiness(null);
                    void refresh(next, [], modelPreset, next ? harnessProfile : '');
                }}>
        <option value="">No tool access</option>
        {scopedGrants.map(grant => <option key={grant.id} value={grant.id}>{readToolLabel(grant)} · {grant.used_calls}/{grant.max_calls} calls · expires {new Date(grant.expires_at).toLocaleString()}</option>)}
      </select></label>}
      {toolGrantId && <label>Read harness
        <select value={harnessProfile} disabled={busy} onChange={event=>{
            const next=event.target.value as import('./api').HarnessName|'';
            setHarnessProfile(next);setReadiness(null);
            void refresh(toolGrantId,extraGrantIds,modelPreset,next);
        }}>
          <option value="">Existing read limits</option>
          <option value="fast">Fast · up to 2 model calls</option>
          <option value="research">Research · up to 4 model calls</option>
          <option value="engineering">Engineering · up to 4 model calls</option>
          <option value="high_assurance">High assurance · up to 3 model calls</option>
        </select>
        <small>Profiles restrict existing read grants. No write, delegation or review bypass is authorized.</small>
      </label>}
      {bundleQuote?.harness_profile && <p className="quiet">Harness v{bundleQuote.harness_profile.version}: at most {bundleQuote.model_call_limit} model calls, {bundleQuote.harness_profile.max_context_tokens.toLocaleString()} context tokens per call and {bundleQuote.harness_profile.max_output_tokens.toLocaleString()} output tokens per call. Existing grant and quoted budget limits still apply.</p>}
      {toolGrantId && <details open={extraGrantIds.length > 0 || undefined}>
        <summary>Additional read capabilities</summary>
        <p>Choose up to two additional grants for different tools. Knowledge reads require a finite approved source scope. Each tool retains its own limits; a bundle never grants write access.</p>
        {scopedGrants.filter(grant => grant.id !== toolGrantId).map(grant => {
            const checked = extraGrantIds.includes(grant.id);
            return <label key={grant.id}><input type="checkbox" checked={checked}
                disabled={busy || (!checked && (extraGrantIds.length >= 2 || selectedKeys.has(grant.tool_key)))}
                onChange={event => {
                    const next = event.target.checked ? [...extraGrantIds, grant.id] : extraGrantIds.filter(id => id !== grant.id);
                    setExtraGrantIds(next);
                    setReadiness(null);
                    void refresh(toolGrantId, next);
                }}/>{readToolLabel(grant)} · {grant.max_calls - grant.used_calls} calls remaining</label>;
        })}
      </details>}
      {grantUnavailable && <p>Tool grant choices are unavailable for this access. A response without Workspace read tools can still be requested if model setup is ready.</p>}
      <details><summary>Response limit</summary>
        <label>Maximum output tokens <input type="number" min={1} max={2048} step={1} value={outputLimit} disabled={busy}
          placeholder="Use model default" onChange={event => {
            refreshGeneration.current++;
            setOutputLimit(event.target.value);
            setReadiness(null);
          }}/></label>
        <button type="button" disabled={busy} onClick={() => void refresh()}>Check maximum reservation</button>
      </details>
      {!readiness ? <p role="status">{outputLimit ? 'Check the reservation for this response limit.' : 'Checking model setup and maximum reservation…'}</p> : readiness.ready && reservationAmount != null ?
                <><p>The conversation context{readiness.image_input && <> and {readiness.image_input.image_count} attached {readiness.image_input.image_count === 1 ? 'image' : 'images'}</>} will be shared with {readiness.recipient_name
                  ? <bdi>{readiness.recipient_name}</bdi> : 'the configured model provider'} for <bdi>{agentName ?? 'this agent'}</bdi>.</p>
                <p>Maximum reserved for this request: {formatModelAmount(reservationAmount, readiness.reservation_currency)}.
                  {readiness.output_tokens ? ` Up to ${readiness.output_tokens.toLocaleString()} output tokens per model call.` : ''}</p>
          {readiness.history_state === 'unavailable' && <p role="status">{readiness.history_blocker === 'PRIOR_TURN_UNRESOLVED'
            ? 'An earlier request is still pending or has an unknown result. You can start a separate chat while this reply is on hold.'
            : 'Conversation history is unavailable for this response.'} <button type="button" onClick={() => void refresh()}>Check again</button></p>}
          {(readiness.omitted_prior_replies ?? 0) > 0 && <p role="status">Earlier replies affected by changed or unavailable references will be skipped ({readiness.omitted_prior_replies}).</p>}
          {selectedReferences && <p>{selectedReferences.knowledge.length + selectedReferences.memory.length} reviewed references will be sent with this request.</p>}
          <SuggestedKnowledge sources={suggestions} enabled={includeSuggested} onChange={setIncludeSuggested}/>
          {!toolGrantId && readiness.knowledge_suggestions_unavailable && <p role="status">Matching Knowledge excerpts could not be loaded.</p>}
          {toolGrantId && <p>The Agent may use the selected read {bundleIds.length ? 'capability bundle' : 'grant'} for up to {(readiness.model_call_limit ?? 2) - 1} tool calls. The reservation covers up to {readiness.model_call_limit ?? 2} model calls.</p>}
          {bundleQuote && bundleReady && <section aria-label="Quoted read capabilities">
            <p>This quote binds the selected grants, model, conversation context and maximum reservation to this turn.</p>
            <ul>{bundleQuote.tools.map(tool => <li key={tool.grant_id}>{tool.tool_key} · grant revision {tool.grant_version} · {tool.remaining_calls} calls remaining · expires {new Date(tool.expires_at).toLocaleString()}</li>)}</ul>
          </section>}
          {bundleIds.length > 0 && !bundleReady && <p role="status">Refresh to review the exact capability bundle before starting.</p>}
          {toolGrantId && selectedReferences && <p role="alert">Choose either selected references or a read grant for this response.</p>}
          <ActionButton permission="edit" type="button" disabled={busy || readiness.history_state === 'unavailable' || (referencesPending && !selectedReferences) || Boolean(toolGrantId && selectedReferences) || !bundleReady} onClick={() => void start()}>Confirm and queue response</ActionButton></> :
                <p>{readiness.setup_blocker === 'TOOL_BUNDLE_SOURCE_SCOPE_REQUIRED' ? 'A Knowledge grant in this bundle needs a finite approved source scope. Review the Agent grant or choose a single grant.' :
                    readiness.setup_blocker?.startsWith('TOOL_BUNDLE_') ? 'The selected capability bundle is unavailable or has changed. Review the grants and refresh.' :
                    readiness.attachment_blocker === 'ATTACHMENT_TOOL_BUNDLE_UNSUPPORTED' ? 'Image input cannot be combined with a read capability bundle.' :
                    readiness.setup_blocker === 'TOOL_GRANT_UNAVAILABLE' ? 'This read grant or one of its sources is no longer available. Choose another grant.' :
                    readiness.setup_blocker?.endsWith('_MODEL_QUOTA_EXCEEDED') ? 'Native Run capacity is full for this scope. Wait for settlement or reconcile unknown outcomes, then refresh.' :
                    readiness.project_blocker === 'PROJECT_CATALOG_CREDENTIAL_UNAVAILABLE' ? 'The Agent is missing its read credential for this Staging catalog.' :
                    readiness.project_blocker?.startsWith('PROJECT_BUDGET_') ? 'Project budget is missing or has insufficient balance.' :
                    readiness.project_blocker ? 'Project access or selected checkout is unavailable.' :
                    'Model, price, limits or budget are not ready. Check model settings and refresh.'}</p>}
    </>}
  </details>;
}
function TaskFromResponse({ workspaceId, conversationId, turnId, savedTaskId, responseText, draft, assistantMode }: {
    workspaceId: string;
    conversationId: string;
    turnId: string;
    savedTaskId?: string;
    responseText: string;
    draft: TaskDraft | null;
    assistantMode: boolean;
}) {
    const [title, setTitle] = useState(draft?.title ?? '');
    const [expectedResult, setExpectedResult] = useState(draft?.expected_result ?? (assistantMode ? '' : Array.from(responseText).slice(0, 600).join('')));
    const [attempted, setAttempted] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [createdId, setCreatedId] = useState('');
    const [createAnother, setCreateAnother] = useState(false);
    const requestId = useRef(crypto.randomUUID());
    const receipt = createdId || savedTaskId;
    async function create() {
        if (busy || (receipt && !createAnother))
            return;
        setBusy(true);
        setAttempted(true);
        setError('');
        try {
            const task = await api.createTaskFromReply(workspaceId, conversationId, turnId, { request_id: requestId.current,
                title: title.trim(), expected_result: expectedResult.trim(), owner_agent_id: null,
                assign_to_self: true, priority: 'normal', due_on: null, confirm_workspace_visibility: true });
            setCreatedId(task.id);
            setCreateAnother(false);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Unable to save task');
        }
        finally {
            setBusy(false);
        }
    }
    return <details className="conversation-task-draft" open={!!receipt}>
    <summary>{receipt ? 'Saved task' : draft ? 'Review task draft' : 'Create a task from this response'}</summary>
    {receipt && <p><a href={manualTaskPath(workspaceId, receipt)}>Open task</a>
      {!createAnother && <button type="button" onClick={() => {
        setAttempted(false);
        setError('');
        requestId.current = crypto.randomUUID();
        setCreateAnother(true);
      }}>Draft another task</button>}</p>}
    {(!receipt || createAnother) && <>
      <p>Review this draft before saving. Tasks are visible to workspace members; this response is private.</p>
      <ActionForm permission="edit" onSubmit={event => { event.preventDefault(); void create(); }}>
        <label>Task title<input dir="auto" required minLength={3} maxLength={400} value={title} disabled={attempted} onChange={event => setTitle(event.target.value)}/></label>
        <label>Expected result<GuidedTextarea minimum={10} dir="auto" required minLength={10} maxLength={600} value={expectedResult} disabled={attempted} onChange={event => setExpectedResult(event.target.value)}/></label>
        <p>Owner: you. The task is saved as pending; no Agent work starts automatically.</p>
        <ActionButton permission="edit" type="submit" disabled={busy}>{busy ? 'Saving…' : attempted ? 'Retry same request' : 'Save task'}</ActionButton>
      </ActionForm>
      {error && <p role="alert">{error}</p>}
      {attempted && !busy && <p>Check the task list if the result is uncertain. Retrying uses the same request ID and draft.
        <button type="button" onClick={() => { requestId.current = crypto.randomUUID(); setAttempted(false); setError(''); }}>Start a new task draft</button></p>}
    </>}
  </details>;
}
function RememberResponse({ workspaceId, turnId, responseText }: {
    workspaceId: string;
    turnId: string;
    responseText: string;
}) {
    const [content, setContent] = useState(Array.from(responseText).slice(0, 2000).join(''));
    const [attempted, setAttempted] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [saved, setSaved] = useState(false);
    const requestId = useRef(crypto.randomUUID());
    async function remember() {
        if (busy || saved)
            return;
        setBusy(true);
        setAttempted(true);
        setError('');
        try {
            await api.createMemory(workspaceId, { request_id: requestId.current, kind: 'fact', content,
                visibility: 'private', confirm_workspace_visibility: false, source_turn_id: turnId, expires_at: null });
            setSaved(true);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Unable to save memory');
        }
        finally {
            setBusy(false);
        }
    }
    return <details className="conversation-task-draft"><summary>Remember a point from this response</summary>
    <MemoryProposalFromReply workspaceId={workspaceId} turnId={turnId} responseText={responseText}/>
    {saved ? <p>Private memory saved as a model suggestion. <a href={workspacePath(workspaceId, 'knowledge')}>Open Knowledge → Memory</a></p> : <>
      <p>Review and correct the text. This stays private and unverified; it is not added to Agent context automatically.</p>
      <ActionForm permission="edit" onSubmit={event => { event.preventDefault(); void remember(); }}>
        <label>Memory text<textarea dir="auto" required maxLength={2000} value={content} disabled={attempted} onChange={event => setContent(event.target.value)}/></label>
        <ActionButton permission="edit" type="submit" disabled={busy}>{attempted ? 'Retry same save' : 'Save private memory'}</ActionButton>
      </ActionForm>
      {error && <p role="alert">{error}</p>}
      {attempted && !busy && <button type="button" onClick={() => { requestId.current = crypto.randomUUID(); setAttempted(false); setError(''); }}>Start a new memory request</button>}
    </>}
  </details>;
}
