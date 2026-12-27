import type {ComponentPropsWithRef,HTMLAttributes,ReactNode,RefObject} from 'react';
import {Icon,type IconName} from './Icon';

export function UiButton({children,variant='secondary',type='button',className='',pending=false,disabled,...props}:ComponentPropsWithRef<'button'>&{variant?:'primary'|'secondary'|'quiet'|'destructive';pending?:boolean}){
  return <button {...props} type={type} disabled={disabled||pending} aria-busy={pending||undefined} className={`ux-button ux-button-${variant} ${className}`}>{children}</button>;
}
export function UiBadge({children,tone='neutral',domain}:{children:ReactNode;tone?:'neutral'|'success'|'warning'|'danger'|'info';domain?:'profile'|'task'|'run'|'operation'|'review'}){
  return <span className={`ux-badge ux-badge-${tone}`} data-domain={domain}>{children}</span>;
}
export function UiEmpty({icon,title,children,action}:{icon?:IconName;title:string;children?:ReactNode;action?:ReactNode}){
  return <div className="ux-empty">{icon&&<Icon name={icon}/>}<strong>{title}</strong>{children&&<p>{children}</p>}{action}</div>;
}
export function UiSectionState({state,children,onRetry,subject}:{subject?:string;state:'loading'|'error'|'forbidden'|'empty'|'ready'|'stale';children?:ReactNode;onRetry?:()=>void}){
  if(state==='ready')return <>{children}</>;
  if(state==='loading')return <p className="ux-section-state" role="status">{subject ? `Loading ${subject}…` : 'Loading…'}</p>;
  if(state==='error')return <div className="ux-section-state" role="alert"><span>Could not load this section.</span> {onRetry&&<UiButton aria-label={subject ? `Try again: ${subject}` : undefined} onClick={onRetry}>Try again</UiButton>}</div>;
  if(state==='forbidden')return <p className="ux-section-state" role="status">This section is unavailable for your access.</p>;
  if(state==='stale')return <div className="ux-section-state" role="status">Showing previously loaded information. {onRetry&&<UiButton aria-label={subject ? `Refresh: ${subject}` : undefined} onClick={onRetry}>Refresh</UiButton>}</div>;
  return <p className="ux-section-state" role="status">Nothing here yet.</p>;
}
export function UiPanel({children,className='',...props}:HTMLAttributes<HTMLElement>){return <section {...props} className={`ux-panel ${className}`}>{children}</section>;}
export function UiField({id,label,children,className=''}:{id:string;label:string;children:ReactNode;className?:string}){
  return <div className={`ux-field ${className}`}><label htmlFor={id}>{label}</label>{children}</div>;
}
export function UiPageHeader({title,kicker,description,action,className=''}:{title:string;kicker?:string;description?:string;action?:ReactNode;className?:string}){
  return <header className={`ux-page-header ${className}`}><div>{kicker&&<p className="eyebrow">{kicker}</p>}<h1>{title}</h1>{description&&<p>{description}</p>}</div>{action}</header>;
}
export function UiDialog({returnFocusRef,shouldReturnFocus,className='',onClose,onKeyDown,...props}:ComponentPropsWithRef<'dialog'>&{returnFocusRef?:RefObject<HTMLElement|null>;shouldReturnFocus?:()=>boolean}){
  return <dialog {...props} className={`ux-dialog ${className}`} onClose={event=>{const restore=shouldReturnFocus?.()??true;onClose?.(event);if(restore && returnFocusRef?.current?.isConnected && !returnFocusRef.current.closest('[inert],[hidden]'))returnFocusRef.current.focus();}}
    onKeyDown={event=>{onKeyDown?.(event);if(event.defaultPrevented||event.key!=='Tab')return;
      const focusable=[...event.currentTarget.querySelectorAll<HTMLElement>('a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),summary,[tabindex]:not([tabindex="-1"])')]
        .filter(item=>item.tabIndex>=0 && !item.closest('[inert],[hidden]') && item.getClientRects().length>0 && getComputedStyle(item).visibility==='visible');
      if(!focusable.length){event.preventDefault();event.currentTarget.focus();return;}
      const first=focusable[0],last=focusable[focusable.length-1],active=document.activeElement;
      if(event.shiftKey&&(active===first||active===event.currentTarget||!event.currentTarget.contains(active))){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&(active===last||!event.currentTarget.contains(active))){event.preventDefault();first.focus();}
    }}/>
}
export function UiDrawer(props:ComponentPropsWithRef<typeof UiDialog>){return <UiDialog {...props} className={`ux-drawer ${props.className??''}`}/>;}
