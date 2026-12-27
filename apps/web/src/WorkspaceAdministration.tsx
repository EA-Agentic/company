import {useEffect, useRef, useState} from 'react';
import {ActionButton, useAccess} from './Access';
import {readContextVersion} from './pendingReads';
import {api, ApiError, type MemberRole, type OperationsSnapshot, type WorkspaceAudit, type WorkspaceMember} from './api';
import './WorkspaceAdministration.css';
import RetentionReviewPanel from './RetentionReviewPanel';
import SetupGuide from './SetupGuide';
import WorkspaceInvitations from './WorkspaceInvitations';
import IdentityMappingPreview from './IdentityMappingPreview';
import ServiceIdentityPanel from './ServiceIdentityPanel';

const roles: {value:MemberRole; label:string; access:string}[] = [
  {value:'viewer',label:'Viewer',access:'Read workspace work and available evidence.'},
  {value:'editor',label:'Editor',access:'Create and edit work and report outcomes.'},
  {value:'reviewer',label:'Reviewer',access:'Read work and record review decisions.'},
  {value:'admin',label:'Admin',access:'Manage workspace access and configuration, edit work and review.'},
];
const auditActions = [
  ['membership_grant', 'Member access saved'],
  ['membership_revoke', 'Member access removed'],
  ['invitation_create', 'Invitation created'],
  ['invitation_revoke', 'Invitation revoked'],
  ['invitation_accept', 'Invitation accepted'],
  ['identity_mapping_activate', 'Identity mapping revision activated'],
  ['identity_managed_block', 'Managed identity block changed'],
  ['identity_service_grant', 'Service grant created'],
  ['identity_service_revoke', 'Service grant revoked'],
  ['access_denied', 'Access denied'],
  ['credential_profile_denied', 'Credential access denied'],
  ['authorized_mutation', 'Authorized change requested'],
  ['audit_export', 'Audit exported'],
];

export default function WorkspaceAdministration({workspaceId,identityId}:{workspaceId:string;identityId:string}) {
  const access = useAccess();
  const [open,setOpen] = useState(false);
  if (!access?.manage) return null;
  return <details id="identity-operations" className="settings-disclosure" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary id="workspace-members">Members, identity, audit and operations</summary>
    {open && <Administration key={workspaceId+":"+identityId} workspaceId={workspaceId} identityId={identityId} currentRole={access.role} oidc={access.mode==='oidc'}/>}
  </details>;
}

function Administration({workspaceId,identityId,oidc,currentRole}:{workspaceId:string;identityId:string;oidc:boolean;currentRole:string}) {
  const access=useAccess();
  const writing=useRef(false);
  const feedback=useRef<HTMLParagraphElement>(null);
  const [memberRevision,setMemberRevision]=useState(0);
  const [members,setMembers] = useState<WorkspaceMember[]|null>(null);
  const [audit,setAudit] = useState<WorkspaceAudit[]|null>(null);
  const [auditAction,setAuditAction] = useState('');
  const [auditCursor,setAuditCursor] = useState<string|null>(null);
  const [auditLoading,setAuditLoading] = useState(false);
  const [auditError,setAuditError] = useState('');
  const [exportCursor,setExportCursor] = useState<string>();
  const [exporting,setExporting] = useState(false);
  const [exportNotice,setExportNotice] = useState('');
  const [exportError,setExportError] = useState('');
  const [errors,setErrors] = useState<string[]>([]);
  const [loading,setLoading] = useState(true);
  const [saving,setSaving] = useState(false);
  const [message,setMessage] = useState('');
  const [subject,setSubject] = useState('');
  const [role,setRole] = useState<MemberRole>('viewer');
  const [removing,setRemoving] = useState('');
  const [query,setQuery] = useState('');
  const generation = useRef(0);
  const auditGeneration = useRef(0);
  const exportGeneration = useRef(0);
  const subjectField = useRef<HTMLInputElement>(null);

  useEffect(()=>{
    if(message||errors.length)feedback.current?.focus();
  },[message,errors]);

  async function refresh(){
    const token=++generation.current;
    setMessage('');setRemoving('');
    setLoading(true);
    setErrors([]);
    const [memberResult] = await Promise.allSettled([
      oidc?api.workspaceMembers(workspaceId):Promise.resolve([]),
    ]);
    if(token!==generation.current)return;
    setMembers(memberResult.status==='fulfilled'?memberResult.value:null);
    setErrors([
      ...(memberResult.status==='rejected'?['Member access could not be loaded.']:[]),
    ]);
    setLoading(false);
    return memberResult.status==='fulfilled'?memberResult.value:null;
  }

  async function loadAudit(action: string, after?: string) {
    const token = ++auditGeneration.current;
    setAuditLoading(true);
    setAuditError('');
    if (!after) {
      setAudit(null);
      setAuditCursor(null);
    }
    try {
      const page = await api.workspaceAuditPage(workspaceId, action, after);
      if (token !== auditGeneration.current) return;
      setAudit(events => after ? [...(events ?? []), ...page.items] : page.items);
      setAuditCursor(page.next_cursor);
    } catch {
      if (token === auditGeneration.current) setAuditError(
        after ? 'Older audit events could not be loaded. Refresh the history or try again.' : 'Audit history could not be loaded.',
      );
    } finally {
      if (token === auditGeneration.current) setAuditLoading(false);
    }
  }

  async function refreshAll() {
    const [rows]=await Promise.all([refresh(), oidc ? loadAudit(auditAction) : undefined]);
    return rows;
  }

  useEffect(()=>{
    void refreshAll();
    return()=>{generation.current+=1; auditGeneration.current+=1; exportGeneration.current+=1;};
  },[workspaceId,oidc]);

  async function exportAudit(after?: string) {
    if (exporting) return;
    const token = ++exportGeneration.current;
    const action = auditAction || null;
    setExporting(true);
    setExportNotice('');
    setExportError('');
    try {
      const result = await api.exportWorkspaceAudit(workspaceId, action, after);
      if (token !== exportGeneration.current) return;
      if (result.workspace_id !== workspaceId || result.action !== action) {
        throw new Error('The export does not match the current workspace and filter.');
      }
      const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2) + '\n'], {
        type: 'application/json',
      }));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'workspace-security-audit.json';
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      const count = result.items.length;
      setExportCursor(result.truncated ? result.items[count - 1]?.id : undefined);
      setExportNotice(`Downloaded ${count} ${count === 1 ? 'event' : 'events'}.${result.truncated ? ' Older matching events are available.' : ''}`);
    } catch (error) {
      if (token === exportGeneration.current) setExportError(
        error instanceof Error ? error.message : 'Audit export could not be downloaded.',
      );
    } finally {
      if (token === exportGeneration.current) setExporting(false);
    }
  }

  async function update(remove?: WorkspaceMember){
    if(writing.current||!access?.manage||!oidc||loading||!members)return;
    if(remove?removing!==remove.principal_id:!subject||subject!==subject.trim())return;
    writing.current=true;
    const context=readContextVersion();
    const ticket=generation.current;
    const current=()=>context===readContextVersion()&&ticket===generation.current;
    setSaving(true);setErrors([]);setMessage('');
    const target=remove?.subject??subject;
    try{
      const result=remove?await api.removeWorkspaceMember(workspaceId,remove.principal_id)
        :await api.setWorkspaceMember(workspaceId,target,role);
      if(!current())return;
      setSubject('');setRole('viewer');setRemoving('');
      setMemberRevision(n=>n+1);
      if((remove?.principal_id??result?.principal_id)===identityId){
        window.dispatchEvent(new Event('agentic_company:permissions-refresh'));
        return;
      }
      const rows=await refreshAll();
      if(!rows||context!==readContextVersion()||generation.current!==ticket+1)return;
      const member=rows.find(row=>row.subject===target);
      if(remove&&!member)setMessage('Member access removed.');
      else if(result&&member?.principal_id===result.principal_id&&member.role===result.role&&member.role===role){
        setMessage('Member access saved. Current role is '+roles.find(item=>item.value===member.role)?.label+'.');
      }else setErrors(['Member access changed during the update. Review the current list before making another change.']);
    }catch(cause){
      if(!current())return;
      setRemoving('');setMembers(null);setMemberRevision(n=>n+1);
      setErrors([cause instanceof ApiError&&cause.status===409?
        'Member access changed. Refresh and review the current role before submitting again.':
        'Member change unconfirmed. Refresh and inspect current access before trying again.']);
    }finally{writing.current=false;setSaving(false);}
  }

  const memberSubjects=new Map(members?.map(member=>[member.principal_id,member.subject]));
  const matches=(audit??[]).filter(event=>[
    event.action,event.method,event.route,event.status_code,event.request_id,event.target_role,event.principal_id,event.target_principal_id,
    event.principal_id&&memberSubjects.get(event.principal_id),event.target_principal_id&&memberSubjects.get(event.target_principal_id),
  ].join(' ').toLowerCase().includes(query.toLowerCase().trim()));
  return <div className="workspace-administration">
    <div className="workspace-admin-toolbar"><button type="button" disabled={loading||saving||auditLoading} onClick={()=>void refreshAll()}>Refresh</button></div>
    {loading&&<p role="status">Loading workspace administration…</p>}

    <a href="#operations">Review worker observations and run outcomes</a>
    {oidc?<>
      <section aria-labelledby="workspace-members-heading"><h3 id="workspace-members-heading">Workspace members</h3>
        <p>Your effective role is <strong>{roles.find(option=>option.value===currentRole)?.label??currentRole}</strong>
          {access?.role_source==='manual'?' from a direct grant':access?.role_source==='platform'?' from platform access':access?.role_source==='managed'?' from managed identity':''}.</p>
        <p>These permissions apply to people. Configure Agent profiles in Team.</p>
        <p className="quiet">Save access grants the exact subject immediate access and cancels their pending invitations. To require acceptance, <a href="#workspace-invitations-heading">invite a person</a>.</p>
        {message&&<p ref={feedback} tabIndex={-1} role="status">{message}</p>}
        {errors.length>0&&<p ref={feedback} tabIndex={-1} role="alert">{errors.join(' ')}</p>}
        <form className="workspace-member-form" onSubmit={event=>{
          event.preventDefault();void update();
        }}>
          <label>Identity provider subject <input ref={subjectField} disabled={saving||!members} autoComplete="off" required maxLength={255} value={subject} onChange={event=>setSubject(event.target.value)}/></label>
          <div className="workspace-role-field">
            <label htmlFor="workspace-member-role">Role</label>
            <select disabled={saving||!members} id="workspace-member-role" value={role} aria-describedby="workspace-role-description" onChange={event=>setRole(event.target.value as MemberRole)}>
              {roles.map(option=><option key={option.value} value={option.value}>{option.label}</option>)}
            </select>
          </div>
          <button type="submit" disabled={saving||loading||!members||!subject||subject!==subject.trim()}>Save access</button>
        </form>
        {subject!==subject.trim()&&<p role="alert">Remove leading or trailing spaces from the exact subject.</p>}
        <p id="workspace-role-description" className="quiet">{roles.find(option=>option.value===role)?.access} Workspace access changes take effect for subsequent requests.</p>
        {members?.length===0&&<p>No workspace-specific grants.</p>}
        {!!members?.length&&<ul className="workspace-member-list">{members.map(member=><li key={member.principal_id}>
          <div><strong><bdi>{member.subject}</bdi>{member.principal_id===identityId?' (you)':''}</strong><small>{roles.find(item=>item.value===member.role)?.label}</small></div>
          {removing===member.principal_id?<div className="workspace-member-actions">
            <p>Remove <bdi>{member.subject}</bdi> from this workspace and invalidate their pending invitations?</p>
            <button type="button" disabled={saving||loading} onClick={()=>void update(member)}>Confirm removal</button>
            <button type="button" disabled={saving} onClick={()=>setRemoving('')}>Cancel</button></div>:
            <div className="workspace-member-actions"><button type="button" disabled={saving||loading} onClick={()=>{setRemoving('');setSubject(member.subject);setRole(member.role);subjectField.current?.focus();}}>Edit access</button>
              <button type="button" disabled={saving||loading} onClick={()=>setRemoving(member.principal_id)}>Remove access</button></div>}
        </li>)}</ul>}
      </section>
      {members&&<WorkspaceInvitations key={memberRevision} workspaceId={workspaceId} roles={roles} onChanged={()=>void loadAudit(auditAction)}/>}
      <IdentityMappingPreview workspaceId={workspaceId}/>
      <ServiceIdentityPanel workspaceId={workspaceId}/>
      <section aria-labelledby="workspace-audit-heading"><h3 id="workspace-audit-heading">Security audit</h3>
        <div className="workspace-audit-filters">
          <label>Filter by action <select value={auditAction} disabled={exporting} onChange={event=>{
            const action = event.target.value;
            setExportCursor(undefined);
            setExportError('');
            setExportNotice('');
            setAuditAction(action);
            void loadAudit(action);
          }}>
            <option value="">All actions</option>
            {auditActions.map(([value, label])=><option key={value} value={value}>{label}</option>)}
          </select></label>
          <label>Search loaded events <input dir="auto" type="search" value={query} onChange={event=>setQuery(event.target.value)}/></label>
        </div>
        <p className="quiet">Each download includes up to 500 events for the selected action.</p>
        <ActionButton type="button" permission="manage" disabled={exporting} onClick={()=>void exportAudit()}>
          {exporting ? 'Preparing export…' : 'Export audit JSON'}
        </ActionButton>
        {exportCursor && <ActionButton type="button" permission="manage" disabled={exporting}
          onClick={()=>void exportAudit(exportCursor)}>Export older events</ActionButton>}
        {exportNotice&&<p role="status">{exportNotice}</p>}
        {exportError&&<p role="alert">{exportError}</p>}
        {auditLoading&&<p role="status">Loading audit events…</p>}
        {auditError&&<p role="alert">{auditError}{!auditCursor&&<> <button type="button" onClick={()=>void loadAudit(auditAction)}>Retry audit history</button></>}</p>}
        {audit&&<p>{matches.length} of {audit.length} loaded events</p>}
        {audit?.length===0&&<p>No audit events for this action filter.</p>}
        {!!audit?.length&&matches.length===0&&<p>No loaded events match your search.</p>}
        {!!matches.length&&<ul className="workspace-audit-list">{matches.map(event=><li key={event.id}>
          <strong>{event.action.replaceAll('_',' ')} · {event.status_code || 'Requested'}</strong>
          <small><time dateTime={new Date(event.created_at*1000).toISOString()}>{new Date(event.created_at*1000).toLocaleString()}</time> · {event.method} {event.route}</small>
          <small>Actor {event.principal_id ? <bdi>{memberSubjects.get(event.principal_id)??event.principal_id}</bdi> : 'Unavailable'} · Request <code>{event.request_id}</code></small>
          {event.target_principal_id&&<small>Target <bdi>{memberSubjects.get(event.target_principal_id)??event.target_principal_id}</bdi>
            {event.target_role&&<> · {roles.find(option=>option.value===event.target_role)?.label??event.target_role}</>}</small>}
        </li>)}</ul>}
        {auditCursor&&<button type="button" disabled={auditLoading} onClick={()=>void loadAudit(auditAction,auditCursor)}>Load older events</button>}
      </section>
    </>:<p className="quiet">Local mode uses one trusted operator. Workspace member roles, invitations and the security audit require OIDC mode.</p>}
  </div>;
}

export function WorkspaceOperations({workspaceId}:{workspaceId:string}) {
  const [open,setOpen]=useState(false);
  return <details id="operations" className="settings-disclosure" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>Operations and recovery</summary>
    {open && <Snapshot workspaceId={workspaceId}/>}
  </details>;
}

function Snapshot({workspaceId}:{workspaceId:string}) {
  const [operations,setOperations]=useState<OperationsSnapshot|null>(null);
  const [error,setError]=useState(false);
  const [revision,setRevision]=useState(0);
  useEffect(()=>{
    let current=true;
    setOperations(null);
    setError(false);
    api.operationsSnapshot(workspaceId).then(value=>{
      if(current)setOperations(value);
    }).catch(()=>{if(current)setError(true);});
    return ()=>{current=false;};
  },[workspaceId,revision]);
  return <div className="workspace-administration">
    <div className="workspace-admin-toolbar">
      <button type="button" disabled={!operations&&!error} onClick={()=>setRevision(n=>n+1)}>Refresh operations</button>
    </div>
    {error ? <p role="alert">Operations could not be loaded. Refresh operations to check access.</p>
      : !operations && <p role="status">Loading operations…</p>}
    <section aria-labelledby="workspace-operations-heading"><h3 id="workspace-operations-heading">Operations</h3>
      {operations&&<><dl className="workspace-operation-metrics">
        <div><dt>Queued</dt><dd>{operations.active.queued??0}</dd></div>
        <div><dt>Dispatching</dt><dd>{operations.active.dispatching??0}</dd></div>
        <div data-unresolved={(operations.active.unknown??0)>0}><dt>Unknown outcomes</dt><dd>{operations.active.unknown??0}</dd></div>
        <div><dt>Completed runs created in the last 24 hours</dt><dd>{operations.recent.completed??0}</dd></div>
      </dl>
      {operations.oldest_queued_at&&<p>Oldest queued run <time dateTime={operations.oldest_queued_at}>{new Date(operations.oldest_queued_at).toLocaleString()}</time>. Check recorded worker observations if the queue stops moving.</p>}
      {(operations.active.unknown??0)>0&&<p>Check provider receipts before submitting another request.
        {' '}<a href="#unknown-model-runs">Review unresolved model requests</a></p>}
      <p className="quiet">Observed <time dateTime={operations.observed_at}>{new Date(operations.observed_at).toLocaleString()}</time></p>
      {operations.failures.length>0&&<div><h4>Run diagnostics in the last 24 hours</h4><ul>{operations.failures.map(item=><li key={item.reason}><code>{item.reason}</code> · {item.count}</li>)}</ul></div>}</>}
    </section>
    {operations&&<RetentionReviewPanel key={workspaceId} workspaceId={workspaceId}/>}
    <SetupGuide workspaceId={workspaceId}/>
  </div>;
}
