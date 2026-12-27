import { CreationActions, useCreation } from './CreationActions';
import {useEffect,useRef,useState,type FormEvent,type MouseEvent} from 'react';
import {ActionButton,ActionForm} from './Access';
import {api,type Goal,type GoalObservation,type ManualTask,type Mission} from './api';
import GoalReviewPanel,{GoalProgressStatus} from './GoalReviewPanel';
import GoalSchedulePanel from './GoalSchedulePanel';
import GoalMissionsPanel from './GoalMissionsPanel';
import {goalPath,manualTaskPath,workspacePath} from './routes';
import {Icon} from './ui/Icon';
import './GoalsPanel.css';

const blank=()=>({title:'',description:'',metric_name:'',metric_unit:'',baseline_value:'',target_value:'',
  direction:'increase' as 'increase'|'decrease',horizon_on:''});

export default function GoalsPanel({archived, workspaceId,goalId,navigate,missions,onMissionChange}:{archived?: boolean; workspaceId:string;goalId?:string;
  missions:Mission[];onMissionChange:(mission:Mission)=>void;navigate:(path:string)=>void}){
  const [goals,setGoals]=useState<Goal[]>([]);
  const [cursor,setCursor]=useState<string|null>(null);
  const [showArchived,setShowArchived]=useState(false);
  const [listLoading,setListLoading]=useState(true);
  const [listError,setListError]=useState('');
  const [showCreate,setShowCreate]=useState(false);
  const [form,setForm]=useState(blank);
  const [createRequestId,setCreateRequestId]=useState(()=>crypto.randomUUID());
  const [goal,setGoal]=useState<Goal|null>(null);
  const [observations,setObservations]=useState<GoalObservation[]>([]);
  const [observationCursor,setObservationCursor]=useState<string|null>(null);
  const [selectedReview,setSelectedReview]=useState<string|null>(null);
  const [reviewRefresh,refreshReviews]=useState(0);
  const [observationValue,setObservationValue]=useState('');
  const [observationNote,setObservationNote]=useState('');
  const [observationRequestId,setObservationRequestId]=useState(()=>crypto.randomUUID());
  const [detailLoading,setDetailLoading]=useState(false);
  const [detailError,setDetailError]=useState('');
  const [busy,setBusy]=useState(false);
  const [actionError,setActionError]=useState('');
  const listTicket=useRef(0),detailTicket=useRef(0);
  const currentGoal=useRef('');
  currentGoal.current=workspaceId+':'+(goalId??'');
  const open=(path:string)=>(event:MouseEvent<HTMLAnchorElement>)=>{
    if(event.button===0&&!event.metaKey&&!event.ctrlKey&&!event.shiftKey&&!event.altKey){event.preventDefault();navigate(path);}
  };
  async function loadGoals(after?:string){
    const ticket=++listTicket.current;setListLoading(true);setListError('');
    try{
      const page=await api.goals(workspaceId,after,showArchived);
      if(ticket!==listTicket.current)return;
      setGoals(previous=>after?[...previous,...page.items.filter(item=>!previous.some(old=>old.id===item.id))]:page.items);
      setCursor(page.next_cursor);
    }catch(cause){if(ticket===listTicket.current){setGoals([]);setCursor(null);setListError(cause instanceof Error?cause.message:'Goals unavailable.');}}
    finally{if(ticket===listTicket.current)setListLoading(false);}
  }
  useEffect(()=>{setGoals([]);setCursor(null);void loadGoals();return()=>{listTicket.current++;};},[workspaceId,showArchived]);
  async function loadDetail(){
    if(!goalId)return;
    const ticket=++detailTicket.current;setDetailLoading(true);setDetailError('');
    try{
      const [item,page]=await Promise.all([api.goal(workspaceId,goalId),api.goalObservations(workspaceId,goalId)]);
      if(ticket!==detailTicket.current)return;
      setGoal(item);setObservations(page.items);setObservationCursor(page.next_cursor);
      refreshReviews(value=>value+1);
    }catch(cause){if(ticket===detailTicket.current){setGoal(null);setObservations([]);setObservationCursor(null);setDetailError(cause instanceof Error?cause.message:'Goal unavailable.');}}
    finally{if(ticket===detailTicket.current)setDetailLoading(false);}
  }
  useEffect(()=>{setGoal(null);setObservations([]);setSelectedReview(null);setActionError('');void loadDetail();return()=>{detailTicket.current++;};},[workspaceId,goalId]);
  const creation = useCreation();
  function cancelCreation() {
    if (busy) return;
    setShowCreate(false);
    requestAnimationFrame(() => document.getElementById('new-goal')?.focus());
  }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !creation.begin()) return;
    setBusy(true);setActionError('');
    try{
      const saved=await api.createGoal(workspaceId,{request_id:createRequestId,...form,
        title:form.title.trim(),description:form.description.trim(),metric_name:form.metric_name.trim(),
        metric_unit:form.metric_unit.trim()});
      if (!creation.live()) return;
      creation.reset();
      setForm(blank());setCreateRequestId(crypto.randomUUID());setShowCreate(false);
      void loadGoals();navigate(goalPath(workspaceId,saved.id));
    }catch (cause) {
      if (!creation.live()) return;
      creation.failed(cause);
      setActionError(cause instanceof Error ? cause.message : 'Goal could not be created.');
    } finally {
      creation.finish();
      if (creation.mounted.current) setBusy(false);
    }
  }
  async function changeStatus(){
    if(!goal||busy||!goal.owner_is_current_user)return;
    setBusy(true);setActionError('');
    try{
      const saved=await api.updateGoalStatus(workspaceId,goal.id,goal.version,
        goal.status==='active'?'archived':'active');
      setGoal(saved);void loadGoals();
    }catch(cause){setActionError(cause instanceof Error?cause.message:'Goal status could not be changed.');}
    finally{setBusy(false);}
  }
  async function report(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(!goal||busy)return;
    setBusy(true);setActionError('');
    try{
      await api.addGoalObservation(workspaceId,goal.id,{request_id:observationRequestId,
        measured_value:observationValue.trim(),evidence_note:observationNote.trim()});
      setObservationValue('');setObservationNote('');setObservationRequestId(crypto.randomUUID());
      await loadDetail();
    }catch(cause){setActionError((cause instanceof Error?cause.message:'Reported value could not be saved.')+
      ' Refresh observations before changing or retrying this request.');}
    finally{setBusy(false);}
  }
  async function loadMoreObservations(){
    if(!goal||!observationCursor||busy)return;
    setBusy(true);setActionError('');
    try{
      const page=await api.goalObservations(workspaceId,goal.id,observationCursor);
      setObservations(previous=>[...previous,...page.items.filter(item=>!previous.some(old=>old.id===item.id))]);
      setObservationCursor(page.next_cursor);
    }catch(cause){setActionError(cause instanceof Error?cause.message:'More reports could not be loaded.');}
    finally{setBusy(false);}
  }
  if(!goalId)return <section className="goals-panel" aria-label="Workspace goals">
    <div className="goals-intro"><p>Set a measurable target and review progress toward it.</p>
      {!archived && <ActionButton id="new-goal" permission="edit" type="button" className="primary-button"
        aria-expanded={showCreate} disabled={busy} onClick={() => showCreate ? cancelCreation() : setShowCreate(true)}>＋ New goal</ActionButton>}</div>
    {!archived && showCreate&&<ActionForm className="creation-form goal-form" onSubmit={event=>{void create(event);}}><h3>Define the outcome</h3>
      <small>All fields are required unless marked optional.</small>
      <label>Goal title<input disabled={busy || creation.uncertain} dir="auto" autoFocus required pattern=".*\S.*\S.*" minLength={2} maxLength={120} value={form.title} onChange={event=>setForm({...form,title:event.target.value})} placeholder="e.g. Reduce returns"/></label>
      <div className="goal-fields-two"><label>Metric name<input disabled={busy || creation.uncertain} dir="auto" required pattern=".*\S.*\S.*" minLength={2} maxLength={120} value={form.metric_name} onChange={event=>setForm({...form,metric_name:event.target.value})} placeholder="Return rate"/></label>
        <label>Unit<input disabled={busy || creation.uncertain} dir="auto" required pattern=".*\S.*" maxLength={40} value={form.metric_unit} onChange={event=>setForm({...form,metric_unit:event.target.value})} placeholder="percent"/></label></div>
      <div className="goal-fields-three"><label>Baseline<input disabled={busy || creation.uncertain} dir="auto" required inputMode="decimal" value={form.baseline_value} onChange={event=>setForm({...form,baseline_value:event.target.value})} placeholder="12.5"/></label>
        <label>Target<input disabled={busy || creation.uncertain} dir="auto" required inputMode="decimal" value={form.target_value} onChange={event=>setForm({...form,target_value:event.target.value})} placeholder="9.25"/></label>
        <label>Direction<select disabled={busy || creation.uncertain} value={form.direction} onChange={event=>setForm({...form,direction:event.target.value as 'increase'|'decrease'})}><option value="increase">Increase</option><option value="decrease">Decrease</option></select></label></div>
      <label>Time horizon<input disabled={busy || creation.uncertain} dir="auto" required type="date" value={form.horizon_on} onChange={event=>setForm({...form,horizon_on:event.target.value})}/></label>
      <p className="goal-form-note">The metric and target stay fixed after creation. Use exact decimal values; reported values are not verified progress.</p>
      <details><summary>Optional description</summary><label>Description <span>(optional)</span><textarea disabled={busy || creation.uncertain} dir="auto" maxLength={500} rows={2} value={form.description} onChange={event=>setForm({...form,description:event.target.value})}/></label></details>
      <CreationActions busy={busy} uncertain={creation.uncertain} error={actionError}
        label="Create goal" cancel={cancelCreation} restart={() => {
          creation.reset();
          setCreateRequestId(crypto.randomUUID());
          setActionError('');
        }}/></ActionForm>}
    {!showCreate && actionError&&<p role="alert" className="goal-alert">{actionError}</p>}
    <div className="goals-toolbar"><label><input type="checkbox" checked={showArchived} onChange={event=>setShowArchived(event.target.checked)}/> Show archived</label>
      <button type="button" disabled={listLoading} onClick={()=>void loadGoals()}>Refresh</button></div>
    {listError&&<p role="alert" className="goal-alert">Goals could not be loaded: {listError}</p>}
    {listLoading&&<p role="status">Loading goals…</p>}
    {!listLoading&&!listError&&!goals.length&&<div className="goals-empty"><span aria-hidden="true"><Icon name="goal"/></span><h3>No goals yet</h3><p>Start with one measurable outcome. Tasks and missions can exist without a Goal.</p></div>}
    {!listLoading&&!listError&&<ul className="goals-list">{goals.map(item=><li key={item.id}><a href={goalPath(workspaceId,item.id)} onClick={open(goalPath(workspaceId,item.id))}>
      <span className="goal-card-icon" aria-hidden="true"><Icon name="goal"/></span><span><strong dir="auto">{item.title}</strong><small dir="auto">{item.metric_name}: {item.baseline_value} → {item.target_value} {item.metric_unit}</small></span>
      <span className="goal-card-meta">{item.status}<small>By {item.horizon_on}</small></span><b aria-hidden="true"><Icon name="chevronRight"/></b></a></li>)}</ul>}
    {cursor&&!listError&&<button type="button" disabled={listLoading} onClick={()=>void loadGoals(cursor)}>Load more goals</button>}
  </section>;
  const back=workspacePath(workspaceId,'goals');
  return <section className="goals-panel goal-detail" aria-label="Goal details">
    <a href={back} className="workspace-back-link" onClick={open(back)}>← All goals</a>
    {detailLoading&&<p role="status">Loading goal…</p>}
    {detailError&&<p role="alert" className="goal-alert">Goal could not be loaded: {detailError} <button type="button" onClick={()=>void loadDetail()}>Retry</button></p>}
    {goal&&!detailLoading&&<>
      <div className="goal-detail-heading"><div><h2 dir="auto">{goal.title}</h2>
        {goal.status === 'archived' && <span className="goal-owner-note">Archived</span>}
        {goal.description && <p dir="auto">{goal.description}</p>}</div>
        {goal.owner_is_current_user?<ActionButton permission="edit" type="button" disabled={busy} onClick={()=>void changeStatus()}>{goal.status==='active'?'Archive goal':'Restore goal'}</ActionButton>:<span className="goal-owner-note">Owned by another member</span>}</div>
      {actionError&&<p role="alert" className="goal-alert">{actionError}</p>}
      <div className="goal-metric-grid"><div><span>Metric</span><strong>{goal.metric_name}</strong><small>{goal.metric_unit}</small></div>
        <div><span>Baseline</span><strong>{goal.baseline_value}</strong><small>{goal.metric_unit}</small></div>
        <div><span>Target · {goal.direction}</span><strong>{goal.target_value}</strong><small>{goal.metric_unit}</small></div>
        <div><span>Time horizon</span><strong>{goal.horizon_on}</strong><small>{goal.owner_is_current_user?'You own this goal':'Workspace goal'}</small></div></div>
      <GoalProgressStatus workspaceId={workspaceId} goalId={goal.id} refresh={reviewRefresh}/>
      <GoalMissionsPanel key={workspaceId + goal.id} workspaceId={workspaceId} goal={goal}
        missions={missions} onMissionChange={onMissionChange} navigate={navigate}/>
      <GoalTaskList key={workspaceId + ':' + goal.id} workspaceId={workspaceId} goalId={goal.id} navigate={navigate}/>
      <GoalSchedulePanel key={goal.id} workspaceId={workspaceId} goal={goal} onOpenReport={item=>{
        if(currentGoal.current!==workspaceId+':'+goal.id)return;
        setObservations(previous=>previous.some(row=>row.id===item.id) ? previous :
          [...previous,item].sort((a,b)=>b.created_at.localeCompare(a.created_at) || b.id.localeCompare(a.id)));
        setSelectedReview(item.id);
        refreshReviews(value=>value+1);
        requestAnimationFrame(()=>document.getElementById(`goal-observation-${item.id}`)?.scrollIntoView({block:'nearest'}));
      }}/>
      <div className="goal-report-heading"><div><p className="eyebrow">REPORTED VALUES</p><h3>Measurement history</h3>
        <p>Open a report to see its review history and supporting evidence.</p></div></div>
      {goal.status==='active'&&<ActionForm className="goal-form goal-report-form" onSubmit={event=>{void report(event);}}><h4>Add a reported value</h4>
        <label>Measured value<input required inputMode="decimal" value={observationValue} onChange={event=>setObservationValue(event.target.value)} placeholder={`In ${goal.metric_unit}`}/></label>
        <label>Basis for this report<textarea dir="auto" required minLength={10} maxLength={1000} rows={3} value={observationNote} onChange={event=>setObservationNote(event.target.value)} placeholder="Where did this value come from?"/></label>
        <p className="goal-form-note">This note is saved as unverified. A later independent review must check its source.</p>
        <button type="submit" disabled={busy}>{busy?'Saving…':'Save reported value'}</button></ActionForm>}
      {observations.length?<ul className="goal-observations">{observations.map(item=><li key={item.id} id={`goal-observation-${item.id}`}><div><strong>{item.measured_value} {goal.metric_unit}</strong>
        <small>{item.created_at.slice(0,10)} · {item.recorded_by_current_user?'Reported by you':'Reported by a member'}</small></div>
        <p dir="auto">{item.evidence_note}</p>
        <button type="button" aria-expanded={selectedReview===item.id} onClick={()=>setSelectedReview(selectedReview===item.id?null:item.id)}>
          {selectedReview===item.id?'Hide review':'Open review'}
        </button>
        {selectedReview===item.id&&<GoalReviewPanel key={item.id} workspaceId={workspaceId} goalId={goal.id}
          observationId={item.id} independent={!item.recorded_by_current_user} active={goal.status==='active'}
          onSaved={()=>refreshReviews(value=>value+1)}/>}
      </li>)}</ul>:<div className="goal-no-reports">No measurement yet.</div>}
      {observationCursor&&<button type="button" disabled={busy} onClick={()=>void loadMoreObservations()}>Load more reports</button>}
      <button type="button" className="goal-refresh" disabled={detailLoading} onClick={()=>void loadDetail()}>Refresh goal</button>
    </>}
  </section>;
}

function GoalTaskList({workspaceId, goalId, navigate}: {workspaceId: string; goalId: string; navigate: (path: string) => void}) {
  const [tasks, setTasks] = useState<ManualTask[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const generation = useRef(0);

  async function load(after?: string) {
    const ticket = ++generation.current;
    setLoading(true); setError('');
    try {
      const page = await api.manualTasks(workspaceId, after, {goal_id: goalId});
      if (ticket !== generation.current) return;
      setTasks(items => after ? [...items, ...page.items.filter(item => !items.some(old => old.id === item.id))] : page.items);
      setCursor(page.next_cursor);
    } catch (cause) {
      if (ticket === generation.current) setError(cause instanceof Error ? cause.message : 'Unable to load related tasks.');
    } finally {
      if (ticket === generation.current) setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    return () => { generation.current++; };
  }, [workspaceId, goalId]);

  return <section className="goal-related-tasks" aria-label="Related tasks">
    <h3>Related tasks</h3>
    {loading && <p role="status">Loading related tasks…</p>}
    {error && <p role="alert">{error} <button type="button" onClick={() => void load(cursor ?? undefined)}>Retry</button></p>}
    {!loading && !error && tasks.length === 0 && <p>No tasks linked to this goal.</p>}
    {tasks.length > 0 && <ul>{tasks.map(task => {
      const path = manualTaskPath(workspaceId, task.id);
      const label = task.state === 'human_reported_done' ? 'Owner reported done'
        : task.unfinished_prerequisites ? 'Waiting for prerequisites'
        : task.state === 'human_in_progress' ? 'In progress' : 'Pending';
      return <li key={task.id}><a href={path} onClick={event => {
        if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
          event.preventDefault(); navigate(path);
        }
      }}>{task.title}</a><span>{label}</span></li>;
    })}</ul>}
    {cursor && !error && <button type="button" disabled={loading} onClick={() => void load(cursor)}>Load more tasks</button>}
  </section>;
}
