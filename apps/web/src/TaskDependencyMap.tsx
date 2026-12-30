import { lazy, Suspense, useMemo, useRef, useState } from 'react';
import type { MissionTask, OrgAgent } from './api';
import { taskPath } from './routes';
import { taskStatus } from './taskStatus';
import { taskGraphLayers } from './taskGraphLayers';
import { projectTaskDependencies } from './features/maps/tasks';
import ChunkBoundary from './ui/ChunkBoundary';
import EntityInspector from './ui/EntityInspector';
import { UiSectionState } from './ui/Primitives';
import './TaskDependencyMap.css';
const GraphViewer = lazy(() => import('./features/maps/GraphViewer'));
export default function TaskDependencyMap({ workspaceId, missionId, tasks, agents:allAgents, navigate }: {
    workspaceId: string;
    missionId: string;
    tasks: MissionTask[];
    agents: OrgAgent[];
    navigate: (path: string) => void;
}) {
    const agents = allAgents.filter(agent=>agent.workspace_id===workspaceId);
    const [view, setView] = useState<'map' | 'list'>(() => window.matchMedia('(max-width: 700px)').matches || tasks.length > 12 ? 'list' : 'map');
    const stages = useRef<HTMLDivElement>(null);
    const [selectedId, setSelectedId] = useState<string | null>(null);
    const scoped = tasks.filter(task => task.workspace_id === workspaceId && task.mission_id === missionId);
    const layers = taskGraphLayers(scoped);
    const projection = useMemo(() => projectTaskDependencies(workspaceId, missionId, tasks), [workspaceId, missionId, tasks]);
    const byId = new Map(scoped.map(task => [task.id, task]));
    const dependents = new Map<string,string[]>();
    for(const task of scoped){
        for(const prerequisite of task.prerequisite_ids){
            const keys=dependents.get(prerequisite) ?? [];
            keys.push(task.task_key);
            dependents.set(prerequisite,keys);
        }
    }
    const selected = selectedId ? byId.get(selectedId) : null;
    return <section className="task-dependency-map" aria-label="Task dependency map">
    <div className="task-dependency-heading"><div><p>WORK GRAPH</p><h4>Task dependencies</h4></div>
      <span>{scoped.length} loaded Tasks</span></div>
    {layers === null || projection === null ? <p role="alert">The recorded Task graph cannot be shown safely. Refresh Tasks and inspect their dependencies.</p> : <>
      {<div className="task-dependency-controls" role="group" aria-label="Task graph view"><button type="button" aria-pressed={view === 'map'} onClick={() => setView('map')}>Map</button><button type="button" aria-pressed={view === 'list'} onClick={() => setView('list')}>List</button></div>}
      {view === 'map' ? <div className="task-dependency-layout"><ChunkBoundary onFallback={() => setView('list')}><Suspense fallback={<UiSectionState state="loading"/>}><GraphViewer projection={projection} selected={selectedId ? `task:${selectedId}` : null} onSelect={id => setSelectedId(id?.startsWith('task:') ? id.slice(5) : null)} ariaLabel="Recorded Task prerequisites" legend="Arrow: prerequisite → dependent" direction="LR" searchable/></Suspense></ChunkBoundary>
        <EntityInspector className="task-dependency-selection" label="Selected Task" selected={!!selected} onDismiss={() => setSelectedId(null)}>{selected ? <><strong>{selected.title}</strong><span>{taskStatus(selected, agents).label}</span>
          <span>Owner: {selected.owner_agent_id ? agents.find(agent => agent.id === selected.owner_agent_id)?.name ?? 'Unavailable Agent' : 'No Agent owner recorded'}</span>
          <span>{selected.prerequisite_ids.filter(id=>byId.has(id)).length} loaded prerequisites · {dependents.get(selected.id)?.length??0} loaded dependents</span>
          {selected.prerequisite_ids.some(id=>!byId.has(id))&&<span role="status">Some prerequisites are unavailable.</span>}
          <button type="button" onClick={()=>{
            setView('list');
            requestAnimationFrame(()=>{
              const link=Array.from(stages.current?.querySelectorAll('a')??[]).find(node=>node.dataset.taskId===selected.id);
              if(link&&document.activeElement===document.body)link.focus();
            });
          }}>Find in stage list</button>
          <a href={taskPath(workspaceId, missionId, selected.id)} onClick={event => { if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                    event.preventDefault();
                    navigate(taskPath(workspaceId, missionId, selected.id));
                } }}>Open Task details</a></> : <><strong>Select a Task</strong><span>Inspect recorded prerequisites and ownership. This map does not start work.</span></>}</EntityInspector></div> :
                <div ref={stages} className="task-dependency-stages" tabIndex={0} role="region" aria-label="Task stages and recorded dependencies">{layers.map((layer, index) => <div className="task-dependency-stage" key={index}>
        <h5>Stage {index + 1}</h5>
        <ul>{layer.map(task => {
                            const path = taskPath(workspaceId, missionId, task.id);
                            const status = taskStatus(task, agents);
                            return <li key={task.id}>
            <a href={path} data-task-id={task.id} aria-current={task.id===selectedId?"true":undefined} onClick={event => { if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                                event.preventDefault();
                                navigate(path);
                            } }}>
              <small dir="auto">{task.task_key}</small><strong dir="auto">{task.title}</strong><span className={'mission-state ' + status.tone}>{status.label}</span>
            </a>
            {!!task.prerequisite_ids.length && <p>After: {task.prerequisite_ids.map(id => byId.get(id)?.task_key ?? 'Unavailable prerequisite').join(', ')}</p>}
            {dependents.has(task.id) && <p>Required by: <bdi>{dependents.get(task.id)?.join(', ')}</bdi></p>}
          </li>;
                        })}</ul>
      </div>)}</div>}
      {projection.omittedReferences > 0 && <p role="status">{projection.omittedReferences} Task records were outside this Workspace or Mission and are omitted.</p>}
    </>}
    <p className="task-dependency-note">{view === 'map' ? 'Arrows point from each prerequisite to its dependent Task.' : 'Stages show recorded prerequisites.'} Review and execution have separate states; a later Task has not automatically started.</p>
  </section>;
}
