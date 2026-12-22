import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { InvitationLanding, readInvitationFragment } from './WorkspaceInvitations';
import { initDensity, applyAppearance, readAppearance } from './ui/appearance';
import './style.css';
import './WorkspaceFlow.css';
import './PlatformDesign.css';
import './ui/tokens.css';

document.documentElement.classList.add('agentic-company-ui');
initDensity(document.documentElement);
applyAppearance(document.documentElement, readAppearance(() => window.localStorage));

const root=ReactDOM.createRoot(document.getElementById('root')!);
const invitation = readInvitationFragment(window.location.hash);
if(invitation){
  // The token stays in this tab's memory, not browser history or storage.
  window.history.replaceState(window.history.state,'',window.location.pathname+window.location.search);
  root.render(<React.StrictMode><InvitationLanding invitation={invitation}/></React.StrictMode>);
}else if(new URLSearchParams(window.location.search).has('ux1-sheet')){
  void import('./ui/ComponentSheet').then(({default:ComponentSheet})=>root.render(<React.StrictMode><ComponentSheet/></React.StrictMode>));
}else root.render(<React.StrictMode><App/></React.StrictMode>);
