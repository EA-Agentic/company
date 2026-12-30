import { createContext, useMemo, useCallback, useContext, useEffect, useRef, useState, type ButtonHTMLAttributes, type ComponentPropsWithRef, type ReactNode } from 'react';
import { discardAssistantDrafts, hasAssistantDrafts } from './assistantThreadDrafts';
import { api, ApiError } from './api';
import { managedLeaseDeadline, setAccess, type Capabilities } from './accessState';
const Context = createContext<Capabilities | null>(null);
const DeniedContext = createContext(false);
export function useWorkspaceAccessDenied() { return useContext(DeniedContext); }
export function useAccess() { return useContext(Context); }
// Limit an archived surface without altering the authenticated workspace capability cache.
export function ReadOnlyWorkspaceBoundary({children}: {children: ReactNode}) {
    const access = useAccess();
    const readOnly = useMemo(() => access && ({
        ...access, edit: false, review: false, manage: false, operations: [],
    }), [access]);
    return <Context.Provider value={readOnly}>{children}</Context.Provider>;
}
export function ActionButton({ permission = 'edit', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & {
    permission?: 'edit' | 'review' | 'manage';
}) {
    const access = useAccess();
    return access?.[permission] ? <button {...props}/> : null;
}
class SessionChanged extends Error {}

export function AccessProvider({ workspaceId, identityId, sessionMode, children, onSessionChanged }: {
    onSessionChanged?: () => void;
    identityId?: string;
    sessionMode: string;
    workspaceId: string;
    children: ReactNode;
}) {
    const [data, setData] = useState<Capabilities | null>(null);
    const [error, setError] = useState('');
    const [denied, setDenied] = useState(false);
    const [managedGuard, setManagedGuard] = useState(false);
    const sequence = useRef(0);
    const leaseDeadline = useRef(0);
    // A changed identity must detach the workspace until both checks pass.
    // Recoverable permission failures keep unrelated Task recovery state mounted.
    const [withdrawn, setWithdrawn] = useState(false);
    const readAccess = useCallback(async (initial = false) => {
        async function verifySession() {
            const session = await api.authSession();
            if (!session.authenticated || session.mode !== sessionMode || session.identity_id !== identityId ||
                (!identityId && sessionMode !== 'local')) {
                throw new SessionChanged('Session changed. Reload the workspace to continue.');
            }
        }
        let next: Capabilities;
        try {
            next = await api.capabilities(workspaceId);
        } catch (cause) {
            // A replacement account may not have access to this workspace at all.
            if (cause instanceof ApiError && (cause.status===403 || cause.status===404)) await verifySession();
            throw cause;
        }
        if (!initial || hasAssistantDrafts()) await verifySession();
        return next;
    }, [workspaceId, identityId, sessionMode]);
    const refresh = useCallback(async (initial = false) => {
        const ticket = ++sequence.current;
        setAccess(workspaceId, null);
        setData(null);
        setError('');
        try {
            const started = Date.now();
            const next = await readAccess(initial);
            if (sequence.current === ticket) {
                setDenied(false);
                setManagedGuard(next.role_source === "managed");
                if (next.role_source === "managed") {
                    leaseDeadline.current = managedLeaseDeadline(started, next.managed_fresh_for);
                    if (Date.now() >= leaseDeadline.current) {
                        discardAssistantDrafts();
                        setError("Directory access expired. Sign in again to continue.");
                        return;
                    }
                }
                if (!next.edit) discardAssistantDrafts();
                setWithdrawn(false);
                setAccess(workspaceId, next);
                setData(next);
            }
        }
        catch (cause) {
            if (sequence.current === ticket) {
                discardAssistantDrafts();
                if (cause instanceof SessionChanged) onSessionChanged?.();
                if (cause instanceof ApiError && (cause.status === 403 || cause.status === 404)) setDenied(true);
                else if (!(cause instanceof ApiError)) setWithdrawn(true);
                setError(cause instanceof Error ? cause.message : 'Access unavailable');
            }
        }
    }, [workspaceId, readAccess, onSessionChanged]);
    useEffect(() => {
        void refresh(true);
        const expire = () => { ++sequence.current; discardAssistantDrafts(); setAccess(workspaceId, null); setData(null); setError('Session expired. Sign in again to continue.'); };
        const update = () => { void refresh(); };
        window.addEventListener('agentic_company:session-expired', expire);
        window.addEventListener('agentic_company:permissions-refresh', update);
        return () => { ++sequence.current; discardAssistantDrafts(); setAccess(workspaceId, null); window.removeEventListener('agentic_company:session-expired', expire); window.removeEventListener('agentic_company:permissions-refresh', update); };
    }, [refresh, workspaceId]);
    useEffect(() => {
        if (data?.role_source !== "managed") return;
        let cancelled = false;
        let checking = false;
        const ticket = sequence.current;
        const invalidate = () => {
            if (cancelled || sequence.current !== ticket) return;
            ++sequence.current; setAccess(workspaceId, null); setData(null);
            setError("Managed access must be revalidated. Sign in again if access has expired.");
            window.dispatchEvent(new Event("agentic_company:permissions-refresh"));
        };
        const check = async () => {
            if (cancelled || sequence.current !== ticket) return;
            if (Date.now() >= leaseDeadline.current) { invalidate(); return; }
            if (checking || document.hidden) return;
            const started = Date.now();
            checking = true;
            try {
                const next = await readAccess();
                if (cancelled || sequence.current !== ticket) return;
                const deadline = Math.min(leaseDeadline.current, managedLeaseDeadline(started, next.managed_fresh_for));
                if (next.role_source !== "managed" || Date.now() >= deadline) {
                    invalidate(); return;
                }
                leaseDeadline.current = deadline;
                if (!next.edit) discardAssistantDrafts();
                setAccess(workspaceId, next); setData(next);
            } catch (cause) {
                if (cause instanceof SessionChanged && !cancelled && sequence.current === ticket) {
                    discardAssistantDrafts();
                    onSessionChanged?.();
                } else invalidate();
            }
            finally { checking = false; }
        };
        const interval = window.setInterval(() => { void check(); }, 15000);
        const expiry = window.setTimeout(invalidate, Math.max(0, leaseDeadline.current - Date.now()));
        const focus = () => { void check(); };
        document.addEventListener("visibilitychange", focus);
        window.addEventListener("focus", focus);
        return () => { cancelled = true; window.clearInterval(interval); window.clearTimeout(expiry); window.removeEventListener("focus", focus); document.removeEventListener("visibilitychange", focus); };
    }, [data, workspaceId, readAccess, onSessionChanged]);
    return <DeniedContext.Provider value={denied}><Context.Provider value={data}>
    {data?.mode !== 'local' && <div className="access-status" role="status">{data ? <><strong>{data.role + ' access'}{data.role_source === 'managed' ? ' · Directory-managed' : ''}</strong>
      <span>{data.manage ? 'Manage setup, draft work and review independently.' : data.review ? 'Review evidence. Editing work requires an editor.' : data.edit ? 'Draft work. Approval requires an independent reviewer.' : data.role_source === 'managed' ? 'Read-only directory lease. Sign in again when it expires.' : 'Read-only. Ask an administrator if you need to contribute.'}</span>
      <button type="button" onClick={() => { void refresh(); }}>Refresh access</button></> : error ? <><span>{error}</span><button type="button" onClick={() => { void refresh(); }}>Retry access</button></> : 'Checking workspace access…'}</div>}
    {withdrawn ? null : managedGuard && !data ? <p role="status">Workspace content hidden until access is confirmed. <a href="/api/auth/login">Sign in again</a></p> : children}
    {data?.mode === 'local' && <details className="local-access-details"><summary>Local operator access</summary>
      <div><p>Manage setup, draft work and review independently.</p><button type="button" onClick={() => { void refresh(); }}>Refresh access</button></div>
    </details>}
  </Context.Provider></DeniedContext.Provider>;
}
export function ActionForm({ permission = 'edit', children, onSubmit, ...props }: ComponentPropsWithRef<'form'> & {
    permission?: 'edit' | 'review' | 'manage';
}) {
    const access = useAccess();
    return <form {...props} onSubmit={event => { if (!access?.[permission]) {
        event.preventDefault();
        return;
    } onSubmit?.(event); }}><fieldset className="permission-fields" disabled={!access?.[permission]}>{children}</fieldset></form>;
}
