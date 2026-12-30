import {lazy,Suspense,useEffect,useMemo,useRef,useState,type MouseEvent} from 'react';
import type {OrgAgent,OrgRelation,OrgTeam} from './api';
import {projectOrganization} from './features/maps/organization';
import {agentPath} from './routes';
import {relationshipLabel} from './relationshipMap';
import ChunkBoundary from './ui/ChunkBoundary';
import EntityInspector from './ui/EntityInspector';
import {UiSectionState} from './ui/Primitives';
import './TeamStructureExplorer.css';

const GraphViewer=lazy(()=>import('./features/maps/GraphViewer'));

export default function TeamStructureExplorer({workspaceId,agents:allAgents,teams:allTeams,relations:allRelations,stale,navigate}:{workspaceId:string;agents:OrgAgent[];teams:OrgTeam[];relations:OrgRelation[];stale:boolean;navigate:(path:string)=>void}){
  const agents=useMemo(()=>allAgents.filter(agent=>agent.workspace_id===workspaceId),[allAgents,workspaceId]);
  const teams=useMemo(()=>allTeams.filter(team=>team.workspace_id===workspaceId),[allTeams,workspaceId]);
  const relations=useMemo(()=>{
    const ids=new Set(agents.map(agent=>agent.id));
    return allRelations.filter(link=>ids.has(link.source_id)&&ids.has(link.target_id));
  },[agents,allRelations]);
  const [page,setPage]=useState(0);
  const roster=useRef<HTMLUListElement>(null);
  const restoreFocus=useRef(false);
  useEffect(()=>{
    if(!restoreFocus.current)return;
    restoreFocus.current=false;
    const list=roster.current;
    if(list)list.querySelector<HTMLButtonElement>('li:first-child button')?.focus();
  },[page]);
  const [lens,setLens]=useState<'teams'|'reporting'>('teams');
  const [view,setView]=useState<'map'|'list'>(()=>window.matchMedia('(max-width: 700px)').matches||agents.length>8?'list':'map');
  const [selectedId,setSelectedId]=useState<string|null>(null);
  const [query,setQuery]=useState('');
  const [status,setStatus]=useState('');
  const filtered=useMemo(()=>agents.filter(agent=>(!status||(status==='enabled')===agent.enabled)&&
    [agent.name,agent.role,...teams.filter(team=>team.member_ids.includes(agent.id)).map(team=>team.name)].join(' ').toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())),[agents,teams,query,status]);
  const pageIndex=Math.min(page,Math.max(0,Math.ceil(filtered.length/12)-1));
  const listed=filtered.slice(pageIndex*12,pageIndex*12+12);
  const projection=useMemo(()=>projectOrganization(workspaceId,agents,teams,relations),[workspaceId,agents,teams,relations]);
  const visible=useMemo(()=>({nodes:projection.nodes.filter(node=>lens==='teams'||node.kind==='agent'),
    edges:projection.edges.filter(edge=>lens==='teams'?edge.kind==='membership':edge.kind==='reports_to'),omittedReferences:projection.omittedReferences}),[projection,lens]);
  const mapAvailable=visible.nodes.length<=80;
  const showingMap=view==='map'&&mapAvailable;
  const selected=(showingMap?agents:listed).find(agent=>agent.id===selectedId);
  useEffect(()=>{
    // A roster refresh can cross the map limit without a view button click.
    if(view==='map'&&!mapAvailable)showList();
    else if(selectedId&&!agents.some(agent=>agent.id===selectedId))setSelectedId(null);
    if(page!==pageIndex&&view==='list')setPage(pageIndex);
  },[agents,view,mapAvailable,selectedId,page,pageIndex,filtered]);
  function showList(){
    if(selectedId){
      const index=filtered.findIndex(agent=>agent.id===selectedId);
      if(index<0){
        setQuery('');setStatus('');
        setPage(Math.max(0,Math.floor(agents.findIndex(agent=>agent.id===selectedId)/12)));
      }else setPage(Math.floor(index/12));
    }
    setView('list');
  }
  function changePage(next:number){
    restoreFocus.current=document.activeElement?.closest('.ux-team-roster-pages')!=null;
    setSelectedId(null);
    setPage(next);
  }
  const memberships=selected?teams.filter(team=>team.member_ids.includes(selected.id)):[];
  const related=selected?relations.filter(relation=>relation.kind==='reports_to'&&(relation.source_id===selected.id||relation.target_id===selected.id)):[];
  const open=(path:string)=>(event:MouseEvent<HTMLAnchorElement>)=>{
    if(event.button===0&&!event.metaKey&&!event.ctrlKey&&!event.shiftKey&&!event.altKey){event.preventDefault();navigate(path);}
  };
  return <section className="ux-team-explorer" aria-label="Team structure">
    <div className="ux-team-explorer-head"><div><p className="eyebrow">RECORDED STRUCTURE</p><h3>Teams and reporting</h3><p>Profiles, memberships and reporting links come from this Workspace.</p></div>
      <span>{agents.length} {agents.length===1?'profile':'profiles'} · {teams.length} {teams.length===1?'team':'teams'}</span></div>
    <div className="ux-team-explorer-controls"><div role="group" aria-label="Structure lens"><button type="button" aria-pressed={lens==='teams'} onClick={()=>{setLens('teams');setSelectedId(null);}}>Teams</button><button type="button" aria-pressed={lens==='reporting'} onClick={()=>{setLens('reporting');setSelectedId(null);}}>Reporting</button></div>
      <div role="group" aria-label="Structure view"><button type="button" aria-pressed={showingMap} disabled={!mapAvailable} onClick={()=>setView('map')}>Map</button><button type="button" aria-pressed={!showingMap} onClick={showList}>List</button></div></div>
    {stale&&<p role="status">Showing the last loaded structure. Refresh activity before relying on changes.</p>}
    {(relations.length!==allRelations.length||projection.omittedReferences>0||agents.length!==allAgents.length||teams.length!==allTeams.length)&&<p role="status">Some references are outside the loaded Workspace data and are not shown.</p>}
    {!showingMap&&<div className="ux-team-roster-tools">
      <label>Find an Agent<input dir="auto" type="search" value={query} onChange={event=>{setQuery(event.target.value);changePage(0);}} placeholder="Name, role or team…"/></label>
      <label>Profile status<select aria-label="Profile status" value={status} onChange={event=>{setStatus(event.target.value);changePage(0);}}><option value="">All profiles</option><option value="enabled">Enabled</option><option value="disabled">Disabled</option></select></label>
      <span role="status">{filtered.length} of {agents.length} profiles</span>
    </div>}
    <div className={`ux-team-explorer-body ${selected?'has-selection':''}`}><div>{showingMap?<ChunkBoundary onFallback={showList}><Suspense fallback={<UiSectionState state="loading"/>}>
      <GraphViewer projection={visible} selected={selectedId?`agent:${selectedId}`:null} onSelect={id=>setSelectedId(id?.startsWith('agent:')?id.slice(6):null)}
        ariaLabel={lens==='teams'?'Recorded team memberships':'Recorded Agent reporting'} legend={lens==='teams'?'Team → member profile':'Arrow: Agent → manager'} searchable/>
    </Suspense></ChunkBoundary>:<><ul ref={roster} className="ux-team-explorer-list">{listed.map(agent=><li key={agent.id}><button type="button" aria-pressed={selectedId===agent.id} onClick={()=>setSelectedId(agent.id)}>
      <strong dir="auto">{agent.name}</strong><small dir="auto">{agent.role} · {agent.enabled?'Enabled':'Disabled'}</small>
      <span>{lens==='teams'?teams.filter(team=>team.member_ids.includes(agent.id)).map(team=>team.name).join(', ')||'Unassigned':
        relations.filter(relation=>relation.kind==='reports_to'&&relation.source_id===agent.id).map(relation=>agents.find(other=>other.id===relation.target_id)?.name??'Unavailable profile').join(', ')||'No manager recorded'}</span>
    </button></li>)}</ul>{!filtered.length&&<p>No profiles match. <button type="button" onClick={()=>{setQuery('');setStatus('');changePage(0);}}>Clear filters</button></p>}
    {filtered.length>12&&<div className="ux-team-roster-pages"><button type="button" disabled={pageIndex===0} onClick={()=>changePage(pageIndex-1)}>Previous profiles</button><span role="status">Page {pageIndex+1} of {Math.ceil(filtered.length/12)}</span><button type="button" disabled={(pageIndex+1)*12>=filtered.length} onClick={()=>changePage(pageIndex+1)}>Next profiles</button></div>}</>}
      {!mapAvailable&&<p>Map limit is 80 loaded nodes. Use the list to inspect these profiles.</p>}</div>
      <EntityInspector className="ux-team-explorer-inspector" label="Selected profile" selected={!!selected} onDismiss={()=>setSelectedId(null)}>{selected?<><h4 dir="auto">{selected.name}</h4><p><bdi>{selected.role}</bdi> · {selected.enabled?'Enabled':'Disabled'}</p>
        <h5>Teams</h5><p>{memberships.length?memberships.map(team=>team.name).join(', '):'No team assignment recorded.'}</p>
        <h5>Reporting</h5>{related.length?<ul>{related.map(relation=><li key={relation.id}>{relation.source_id===selected.id?'Reports to':'Receives reports from'} {agents.find(agent=>agent.id===(relation.source_id===selected.id?relation.target_id:relation.source_id))?.name??'Unavailable profile'} · {relationshipLabel[relation.kind]}</li>)}</ul>:<p>No reporting link recorded.</p>}
        <a href={agentPath(workspaceId,selected.id)} onClick={open(agentPath(workspaceId,selected.id))}>Open Agent profile</a></>:<><h4>Select an Agent</h4><p>See the recorded membership and reporting links. This view does not show live execution.</p></>}</EntityInspector>
    </div>
  </section>;
}
