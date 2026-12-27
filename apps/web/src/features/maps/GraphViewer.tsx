import {useEffect,useMemo,useRef,useState} from 'react';
import {Background,Controls,Handle,MarkerType,Panel,Position,ReactFlow,useReactFlow,type Edge,type Node,type NodeProps} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import './GraphViewer.css';
import type {MapNode,MapProjection} from './types';
import {layoutMap} from './layout';

type FlowNode=Node<MapNode&{direction:'TB'|'LR'},'entity'>;
const nodeTypes={entity:({data,selected}:NodeProps<FlowNode>)=><div className={`ux-graph-node ux-graph-${data.kind} ${selected?'selected':''}`}>
  <Handle type="target" position={data.direction==='TB'?Position.Top:Position.Left} isConnectable={false}/>
  <strong dir="auto">{data.label}</strong><span>{data.detail}</span>
  <Handle type="source" position={data.direction==='TB'?Position.Bottom:Position.Right} isConnectable={false}/>
</div>};

function layout(projection:MapProjection,direction:'TB'|'LR'):{nodes:FlowNode[];edges:Edge[]}{
  const arranged=layoutMap(projection,direction);
  return {nodes:arranged.nodes.map(node=>({id:node.id,type:'entity',data:{...node,direction},position:{x:node.x,y:node.y},draggable:false,connectable:false,selectable:true})),
    edges:arranged.edges.map(edge=>({id:edge.id,source:edge.source,target:edge.target,label:edge.kind==='membership'||edge.kind==='project_membership'||arranged.edges.length>3?undefined:edge.label,
      type:'smoothstep',animated:false,markerEnd:edge.kind==='membership'||edge.kind==='project_membership'||edge.kind==='peers'?undefined:{type:MarkerType.ArrowClosed,color:'var(--ux-accent)',width:15,height:15},
      style:{stroke:edge.kind==='membership'||edge.kind==='project_membership'?'var(--ux-control)':'var(--ux-accent)',strokeWidth:1.5},labelStyle:{fill:'var(--ux-muted)',fontSize:11}}))};
}

function ResetMap({reset}:{reset:()=>void}){
  const flow=useReactFlow();
  return <Panel position="top-right"><button className="ux-graph-reset" type="button" onClick={()=>{reset();void flow.fitView({padding:0.2,maxZoom:1,duration:0});}}>Reset map</button></Panel>;
}

export default function GraphViewer({projection,selected,onSelect,ariaLabel,legend,direction='TB',searchable=false}:{projection:MapProjection;selected:string|null;onSelect:(id:string|null)=>void;
  ariaLabel:string;legend:string;direction?:'TB'|'LR';searchable?:boolean}){
  const [selectedEdge,setSelectedEdge]=useState<string|null>(null);
  const [query,setQuery]=useState('');
  const graphRef=useRef<HTMLDivElement>(null);
  const keyboardEdgeRef=useRef(false);
  const flow=useMemo(()=>layout(projection,direction),[projection,direction]);
  useEffect(()=>{setSelectedEdge(current=>current&&projection.edges.some(edge=>edge.id===current)?current:null);},[projection]);
  useEffect(()=>{setSelectedEdge(null);},[ariaLabel]);
  useEffect(()=>{setQuery('');},[ariaLabel]);
  useEffect(()=>{
    if(!selectedEdge||!keyboardEdgeRef.current)return;
    keyboardEdgeRef.current=false;
    const frame=window.requestAnimationFrame(()=>{
      const match=[...graphRef.current?.querySelectorAll<SVGElement>('.react-flow__edge')??[]]
        .find(item=>item.getAttribute('data-id')===selectedEdge);
      (match??graphRef.current)?.focus();
    });
    return()=>window.cancelAnimationFrame(frame);
  },[selectedEdge]);
  const related=useMemo(()=>{
    const ids=new Set(selected?[selected]:[]);
    if(selected)for(const edge of projection.edges){if(edge.source===selected)ids.add(edge.target);if(edge.target===selected)ids.add(edge.source);}
    return ids;
  },[projection,selected]);
  const edge=projection.edges.find(item=>item.id===selectedEdge);
  const label=(id:string)=>projection.nodes.find(node=>node.id===id)?.label??'Unavailable record';
  const term=query.trim().toLocaleLowerCase();
  const matches=term?projection.nodes.filter(node=>(node.label+' '+node.detail).toLocaleLowerCase().includes(term)):[];
  const matchIds=new Set(matches.map(node=>node.id));
  return <div className="ux-graph-shell">{searchable&&<div className="ux-graph-search"><label>Search loaded map <input dir="auto" type="search" value={query} onChange={event=>setQuery(event.target.value)} placeholder="Find a shown node"/></label>
    {term&&<span role="status">{matches.length} match{matches.length===1?'':'es'} in loaded map</span>}</div>}
    {term&&matches.length>0&&<div className="ux-graph-search-results" role="group" aria-label="Matching loaded nodes">{matches.slice(0,8).map(node=><button type="button" key={node.id} onClick={()=>{setSelectedEdge(null);onSelect(node.id);}}>{node.label}</button>)}
      {matches.length>8&&<span>Refine search for more results.</span>}</div>}
    <div ref={graphRef} className="ux-graph" role="region" aria-label={ariaLabel} tabIndex={-1} onKeyDownCapture={event=>{
    if(event.key==='Escape'){setSelectedEdge(null);onSelect(null);return;}
    if(event.key!=='Enter'&&event.key!==' ')return;
    const target=event.target;
    if(!(target instanceof Element))return;
    const edgeId=target.closest('.react-flow__edge')?.getAttribute('data-id');
    if(edgeId&&projection.edges.some(item=>item.id===edgeId)){event.preventDefault();keyboardEdgeRef.current=true;setSelectedEdge(edgeId);onSelect(null);return;}
    const id=target.closest('.react-flow__node')?.getAttribute('data-id');
    if(id&&projection.nodes.some(node=>node.id===id)){event.preventDefault();setSelectedEdge(null);onSelect(id);}
  }}>
    <ReactFlow nodes={flow.nodes.map(node=>({...node,selected:node.id===selected,className:selected&&!related.has(node.id)||!selected&&term&&!matchIds.has(node.id)?'ux-graph-dimmed':''}))}
      edges={flow.edges.map(item=>({...item,selected:item.id===selectedEdge,ariaLabel:`${label(item.source)} to ${label(item.target)}: ${projection.edges.find(edge=>edge.id===item.id)?.label??'relationship'}`,
        interactionWidth:24,style:{...item.style,opacity:selected&&item.source!==selected&&item.target!==selected?0.3:1}}))}
      nodeTypes={nodeTypes} nodesDraggable={false} nodesConnectable={false} elementsSelectable zoomOnScroll={false}
      nodesFocusable edgesFocusable onNodeClick={(_,node)=>{setSelectedEdge(null);onSelect(node.id);}}
      onEdgeClick={(_,item)=>{setSelectedEdge(item.id);onSelect(null);}}
      onPaneClick={()=>{setSelectedEdge(null);onSelect(null);}}
      fitView fitViewOptions={{padding:0.2,maxZoom:1}} minZoom={0.3} maxZoom={1.5} proOptions={{hideAttribution:true}}>
      <Background color="var(--ux-line)" gap={24}/><div role="group" aria-label="Map controls"><Controls aria-label="" showInteractive={false}/></div>
      <ResetMap reset={()=>{setSelectedEdge(null);setQuery('');onSelect(null);}}/>
    </ReactFlow>
    <div className="ux-graph-legend">{legend}</div>
  </div>{edge&&<div className="ux-graph-edge-detail" role="status"><div><strong>{edge.label}</strong><span>{label(edge.source)} → {label(edge.target)}</span><span>{edge.provenance==='configured'?'Configured relationship':'Recorded association'}</span></div>
    <button type="button" onClick={()=>setSelectedEdge(null)} aria-label="Close relationship details">Close</button></div>}</div>;
}
