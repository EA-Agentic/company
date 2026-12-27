import {useEffect,useRef,useState,type MouseEvent} from 'react';
import type {Blueprint,Workspace} from '../api';
import {workspacePath} from '../routes';
import {Icon,operatingModelIcon} from '../ui/Icon';
import {UiDialog,UiField} from '../ui/Primitives';

function readRecentIds(key:string):string[] {
  try {
    const value:unknown=JSON.parse(sessionStorage.getItem(key)??'[]');
    return Array.isArray(value)?value.filter((item):item is string=>typeof item==='string').slice(0,5):[];
  } catch { return []; }
}

export default function WorkspaceSwitcher({workspaces,blueprints,selected,identityId,onNavigate,workspaceType}:{
  workspaces:Workspace[];blueprints:Blueprint[];selected?:Workspace;identityId:string;onNavigate:(path:string)=>void;workspaceType?:string;
}){
  const dialog=useRef<HTMLDialogElement>(null);
  const trigger=useRef<HTMLButtonElement>(null);
  const navigating=useRef(false);
  const input=useRef<HTMLInputElement>(null);
  const [query,setQuery]=useState('');
  const storageKey=`ux1-recent-workspaces:${identityId}`;
  const [recentIds,setRecentIds]=useState<string[]>(()=>readRecentIds(storageKey));
  useEffect(()=>{setRecentIds(readRecentIds(storageKey));},[storageKey]);
  useEffect(()=>{if(!selected||selected.archived_at)return;
    setRecentIds(current=>{const next=[selected.id,...current.filter(id=>id!==selected.id)].slice(0,5);try{sessionStorage.setItem(storageKey,JSON.stringify(next));}catch{}return next;});
  },[selected?.id,selected?.archived_at,storageKey]);
  const activeWorkspaces=workspaces.filter(w=>!w.archived_at);
  const filtered=activeWorkspaces.filter(w=>w.name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const recent=recentIds.map(id=>activeWorkspaces.find(w=>w.id===id)).filter((item):item is Workspace=>!!item);
  const open=()=>{navigating.current=false;setQuery('');dialog.current?.showModal();requestAnimationFrame(()=>input.current?.focus());};
  const close=()=>dialog.current?.close();
  const navigate=(path:string,event:MouseEvent<HTMLAnchorElement>)=>{
    if(event.button||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
    event.preventDefault();navigating.current=true;close();onNavigate(path);
  };
  return <>
    <button ref={trigger} className="workspace-switcher-button" type="button" onClick={open} aria-haspopup="dialog" title={selected?.name??'All workspaces'}>
      <span className="visually-hidden">Switch workspace, current: </span>
      {workspaceType && selected ? <>
        <span className="workspace-switcher-avatar" aria-hidden="true">{Array.from(selected.name.trim() || 'W')[0].toUpperCase()}</span>
        <span className="workspace-switcher-identity"><strong className="truncate" dir="auto">{selected.name}</strong><small>{workspaceType} workspace</small></span>
      </> : <><Icon name="company"/><span className="truncate">{selected?.name??'All workspaces'}</span></>}
      <Icon name="chevronDown" size={14}/>
    </button>
    <UiDialog ref={dialog} returnFocusRef={trigger} shouldReturnFocus={()=>!navigating.current} onClose={()=>{navigating.current=false;}} className="workspace-switcher-dialog" aria-labelledby="switcher-heading">
      <header><h2 id="switcher-heading">Switch workspace</h2><button type="button" onClick={close} aria-label="Close workspace switcher"><Icon name="close"/></button></header>
      <UiField id="workspace-switcher-search" label="Find a workspace"><input dir="auto" ref={input} id="workspace-switcher-search" type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search by name"/></UiField>
      {!query.trim()&&recent.length>0&&<><p className="workspace-switcher-label">Recent</p><ul className="workspace-switcher-recent">{recent.map(w=><li key={w.id}><a href={workspacePath(w.id)} onClick={e=>navigate(workspacePath(w.id),e)} aria-current={selected?.id===w.id?'page':undefined}><bdi>{w.name}</bdi></a></li>)}</ul></>}
      <p className="workspace-switcher-label" role="status">{filtered.length ? `Active workspaces · ${filtered.length}` : 'No matching workspace. Try another name.'}</p>
      <ul className="workspace-switcher-results">
        {filtered.map(w=>{
          const model=blueprints.find(b=>b.id===w.blueprint_id)?.operating_model??'custom';
          const path=workspacePath(w.id);
          return <li key={w.id}><a href={path} title={w.name} onClick={e=>navigate(path,e)} aria-current={selected?.id===w.id?'page':undefined}>
            <Icon name={operatingModelIcon[model]}/><span dir="auto">{w.name}</span></a></li>;
        })}
      </ul>
      <a href="/" onClick={e=>navigate('/',e)}>All workspaces</a>
    </UiDialog>
  </>;
}
