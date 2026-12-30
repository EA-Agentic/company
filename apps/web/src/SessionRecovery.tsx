import { useEffect, useRef, useState } from 'react';
import { api, type AuthSession } from './api';
export default function SessionRecovery({identityId, onResume, onMismatch}: {identityId?: string; onMismatch?:()=>void; onResume: (session: AuthSession) => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const returnFocus=useRef<HTMLElement|null>(null);
  const [expired, setExpired] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const expire = () => {if(!dialog.current?.open)returnFocus.current=document.activeElement instanceof HTMLElement?document.activeElement:null;setExpired(true);};
    window.addEventListener('agentic_company:session-expired', expire);
    return () => window.removeEventListener('agentic_company:session-expired', expire);
  }, []);
  useEffect(() => { if (expired && !dialog.current?.open) dialog.current?.showModal(); }, [expired]);
  async function resume() {
    setBusy(true); setError('');
    try {
      const session = await api.authSession();
      if (!session.authenticated) { setError('Sign in in the other tab first, then check again.'); return; }
      if (identityId && session.identity_id !== identityId) { onMismatch?.(); setError('The signed-in account changed. Reload to clear the previous account’s forms.'); return; }
      onResume(session); window.dispatchEvent(new Event('agentic_company:permissions-refresh'));
      dialog.current?.close(); setExpired(false);
      window.requestAnimationFrame(()=>{
        const target=returnFocus.current;
        if(target?.isConnected&&target!==document.body&&target!==document.documentElement&&!target.matches(':disabled'))target.focus();
        else document.querySelector<HTMLElement>('.workspace-page-header h1,.workspace-header h1,.view-heading')?.focus();
      });
    } catch { setError('Session check failed. Your unsaved form remains in this tab.'); }
    finally { setBusy(false); }
  }
  return <dialog onKeyDown={event => {
    if (event.key !== 'Tab') return;
    const items = [...event.currentTarget.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),input:not([disabled]),textarea:not([disabled]),select:not([disabled]),[tabindex="0"]')].filter(item => item.getClientRects().length > 0);
    if (!items.length) { event.preventDefault(); return; }
    const first = items[0], last = items[items.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === event.currentTarget)) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }} ref={dialog} className="session-recovery" aria-labelledby="session-title" onCancel={e => e.preventDefault()}>
    <h2 id="session-title">Sign in again to continue</h2>
    <p>Your unsaved form remains in this tab. Open sign-in separately, then return here. No failed action is retried automatically.</p>
    <p>Reloading or closing this tab discards unsaved text. A different account cannot resume these forms.</p>
    <a href="/api/auth/login" target="_blank" rel="noopener noreferrer">Open sign-in in a new tab ↗</a>
    <button type="button" disabled={busy} onClick={() => { void resume(); }}>{busy ? 'Checking…' : 'I signed in — check session'}</button>
    <button type="button" onClick={() => window.location.reload()}>Reload and discard unsaved forms</button>
    {error && <p role="alert">{error}</p>}
  </dialog>;
}
