import {useRef,useState} from 'react';
import BrandMark from './BrandMark';
import {Icon,iconNames} from './Icon';
import {UiBadge,UiButton,UiDialog,UiEmpty,UiField,UiPageHeader,UiPanel,UiSectionState} from './Primitives';
import TaskDependencyMap from '../TaskDependencyMap';
import type {MissionTask} from '../api';
import './ComponentSheet.css';

const colors=[
  ['Page','--ux-page'],['Sidebar','--ux-sidebar'],['Surface','--ux-surface'],['Raised','--ux-raised'],
  ['Text','--ux-text'],['Muted','--ux-muted'],['Line','--ux-line'],['Control','--ux-control'],
  ['Accent','--ux-accent'],['Focus','--ux-focus'],['Action','--ux-action'],['Action hover','--ux-action-hover'],
  ['Lead action','--ux-lead-action'],['Lead hover','--ux-lead-action-hover'],['On lead action','--ux-on-lead-action'],
  ['Navigation','--ux-nav-background'],['Nav ink','--ux-nav-ink'],['Nav muted','--ux-nav-muted'],
  ['Nav selection','--ux-nav-selection'],['Nav accent','--ux-nav-accent'],
  ['Success','--ux-success'],['Warning','--ux-warning'],['Warning surface','--ux-warning-surface'],
  ['Danger','--ux-danger'],['Danger text','--ux-danger-text'],['Danger surface','--ux-danger-surface'],
  ['Danger border','--ux-danger-border'],['Info','--ux-info'],['Orange','--ux-orange'],['Research','--ux-research'],
];
const fixtureWorkspace='00000000-0000-4000-8000-000000000001';
const fixtureMission='00000000-0000-4000-8000-000000000002';
function demoTask(id:string,title:string,prerequisite_ids:string[]):MissionTask{return {
  id,workspace_id:fixtureWorkspace,mission_id:fixtureMission,plan_sha256:'fixture',task_key:title.toLowerCase().replaceAll(' ','-'),title,
  expected_result:'Synthetic fixture result',required_capabilities:[],owner_agent_id:null,state:'pending',readiness:'not_ready',
  attempts:0,attempt_limit:1,version:1,prerequisite_ids,waiting_for_ids:prerequisite_ids,waiting_for_delegated_child_ids:[],
  evidence_kind:null,evidence_ref_id:null,evidence_sha256:null,review_note:null,review_level:null,consultation_id:null,consultation_state:null,created_at:null,
};}
const demoTasks=[
  demoTask('00000000-0000-4000-8000-000000000011','Collect input',[]),
  demoTask('00000000-0000-4000-8000-000000000012','Check sources',[]),
  demoTask('00000000-0000-4000-8000-000000000013','Draft proposal',['00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000012']),
  demoTask('00000000-0000-4000-8000-000000000014','Review result',['00000000-0000-4000-8000-000000000013']),
];

export default function ComponentSheet(){
  const dialog=useRef<HTMLDialogElement>(null);
  const trigger=useRef<HTMLButtonElement>(null);
  const [query,setQuery]=useState('');
  const [exampleSubmits,setExampleSubmits]=useState(0);
  return <main className="ux-component-sheet">
    <header><div className="ux-sheet-brand"><span className="brand-mark"><BrandMark size={24}/></span><strong>agentic_company.</strong></div>
      <p className="eyebrow">UX1 DEVELOPMENT SHEET</p><h1>Visual language and states</h1><p>Local preview only. Synthetic examples; no application data or actions.</p></header>
    <UiPanel><h2>Colors</h2><div className="ux-sheet-swatches">{colors.map(([name,token])=><div key={token}><span style={{background:`var(${token})`}}/><strong>{name}</strong><code>{token}</code></div>)}</div></UiPanel>
    <UiPanel><h2>Spacing, radius and type</h2><div className="ux-sheet-measures">{['--ux-space-1','--ux-space-2','--ux-space-3','--ux-space-4','--ux-space-5','--ux-space-6','--ux-space-8'].map(token=><div key={token}><span style={{width:`var(${token})`}}/><code>{token}</code></div>)}</div>
      <div className="ux-sheet-radii"><span style={{borderRadius:'var(--ux-radius-control)'}}>Control radius</span><span style={{borderRadius:'var(--ux-radius-panel)'}}>Panel radius</span></div>
      <div className="ux-sheet-type"><span className="heading">Heading</span><span className="body">Body</span><span className="label">Label</span><span className="meta">Metadata</span></div></UiPanel>
    <UiPanel><h2>Type and language</h2><h3>One clear action for each step</h3><p>Workspace, Agent, Task and Review keep their own meaning. Right-to-left content such as <bdi dir="rtl">{'\u0645\u0631\u0627\u062c\u0639\u0629 \u0627\u0644\u0646\u062a\u064a\u062c\u0629'}</bdi> and mixed-direction identifiers such as <bdi>SKU-42</bdi> should remain readable.</p>
      <UiField id="ux-sheet-search" className="ux-sheet-field" label="Search or describe work"><input dir="auto" id="ux-sheet-search" value={query} onChange={event=>setQuery(event.target.value)} placeholder="Search workspaces"/></UiField></UiPanel>
    <UiPanel><h2>Page header</h2><UiPageHeader kicker="WORKSPACE" title="A clear page title" description="Context first, then one primary action." action={<UiButton variant="primary">Open work</UiButton>}/></UiPanel>
    <UiPanel><h2>Buttons and states</h2><div className="ux-sheet-actions"><UiButton variant="primary">Continue</UiButton><UiButton>Open details</UiButton><UiButton variant="quiet">Cancel</UiButton><UiButton disabled>Unavailable</UiButton>
      <UiButton pending>Saving…</UiButton><UiButton className="ux-button-error">Action failed</UiButton>
      <UiButton ref={trigger} onClick={()=>dialog.current?.showModal()}>Open dialog</UiButton></div>
      <p className="ux-sheet-error" role="alert">Example error state: the requested action could not be completed.</p>
      <p className="ux-sheet-focus-hint">Use Tab to inspect the visible keyboard focus state.</p>
      <form onSubmit={event=>{event.preventDefault();setExampleSubmits(value=>value+1);}}><UiButton>Inspect without submit</UiButton><span className="ux-sheet-submit-count">Form submissions: {exampleSubmits}</span></form>
      <div className="ux-sheet-badges"><UiBadge domain="profile">Configured</UiBadge><UiBadge domain="task" tone="success">Ready</UiBadge><UiBadge domain="review" tone="warning">Needs review</UiBadge><UiBadge domain="run" tone="danger">Failed</UiBadge><UiBadge domain="operation" tone="info">Recorded</UiBadge></div>
      <UiDialog ref={dialog} returnFocusRef={trigger} aria-labelledby="ux-sheet-dialog-title"><h3 id="ux-sheet-dialog-title">Example dialog</h3><p>Escape closes this example and returns focus.</p><UiButton onClick={()=>dialog.current?.close()}>Close</UiButton></UiDialog></UiPanel>
    <div className="ux-sheet-pair"><UiPanel><h2>Empty</h2><UiEmpty icon="team" title="No Agent profiles">Add a profile when the work needs one.</UiEmpty></UiPanel>
      <UiPanel><h2>Loading, empty, ready and access states</h2><UiSectionState state="loading"/><UiSectionState state="empty"/><UiSectionState state="ready"><p className="ux-sheet-ready-state">The current workspace data is available.</p></UiSectionState><UiSectionState state="error" onRetry={()=>{}}/><UiSectionState state="forbidden"/><UiSectionState state="stale" onRetry={()=>{}}/></UiPanel></div>
    <UiPanel><h2>Brand at 16 and 32</h2><div className="ux-sheet-brand-sizes"><BrandMark size={16}/><BrandMark size={32}/>
      <span className="ux-sheet-mono light"><BrandMark size={24}/></span><span className="ux-sheet-mono dark"><BrandMark size={24}/></span></div><h2>Semantic icons</h2>
      <div className="ux-sheet-icons">{iconNames.map(name=><div key={name}><div><Icon name={name} size={16}/><Icon name={name} size={20}/><Icon name={name} size={24}/></div><span>{name}</span></div>)}</div></UiPanel>
    <UiPanel><h2>Task map fixture</h2><p>Two parallel prerequisites feed one Task. This is synthetic and read only.</p>
      <TaskDependencyMap workspaceId={fixtureWorkspace} missionId={fixtureMission} tasks={demoTasks} agents={[]} navigate={()=>{}}/></UiPanel>
  </main>;
}
