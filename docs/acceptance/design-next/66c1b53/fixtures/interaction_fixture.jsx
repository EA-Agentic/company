import {useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {AccessProvider} from '__WEB__/src/Access';
import {api} from '__WEB__/src/api';
import {GuidedTextarea} from '__WEB__/src/ui/GuidedTextarea';
import WorkspaceCommandMenu from '__WEB__/src/ui/CommandMenu';
import ManualTaskRelationshipsPanel from '__WEB__/src/ManualTaskRelationshipsPanel';
import SkillBuilderPanel from '__WEB__/src/SkillBuilderPanel';
import MemoryPanel from '__WEB__/src/MemoryPanel';
import PatchProposalPanel from '__WEB__/src/PatchProposalPanel';
import ModelProfiles from '__WEB__/src/ModelProfiles';
import '__WEB__/src/ui/tokens.css';

const fx = window.fixture = { navigations: [], patch: [], models: [], pending: {}, disabled: false };
const defer = (name, value) => new Promise(resolve => { fx.pending[name] = () => resolve(value); });
const allowed = {mode:'local',role:'owner',edit:true,manage:true,review:true,operations:[]};
api.capabilities = async () => {
    if (fx.holdAccess) {
        fx.holdAccess = false;
        return defer('access', allowed);
    }
    return fx.revoked ? {...allowed,edit:false,review:false,manage:false} : allowed;
};
api.workspace = async () => ({id:'test'});
api.manualTaskRelationships = async () => ({task_version:1,goal:null,
    prerequisites:[{id:'saved',title:'Saved prerequisite',reported_done:false}],prerequisite_limit:10});
api.goals = async () => ({items:[],next_cursor:null});
api.manualTasks = async (_, cursor, filters) => {
    if (filters.q === 'late') return defer('tasks',{items:[{id:'stale',title:'Stale choice'}],next_cursor:null});
    if (filters.q === 'fresh' && cursor) return defer('pagination',{items:[{id:'page',title:'Stale second page'}],next_cursor:null});
    if (filters.q === 'retry' && !fx.retried) { fx.retried = true; throw Error('Fixture list unavailable'); }
    return {items:[{id:'choice',title:'Current choice'}],next_cursor:filters.q === 'fresh'?'more':null};
};
api.skills = async () => [];
api.memoryRecords = async () => ({items:[],next_cursor:null});
const hit=(id,revision)=>({record_id:id,revision,content_sha256:id,kind:'fact',confidence_basis:'self_reported',snippet:'Fixture '+id});
api.searchMemory = async () => ({items:[hit('first',1),hit('second',2)]});
api.previewReferences = async (_, __, [item]) => defer('preview'+item.record_id,
    {items:[{...item,kind:'memory_note',allowed:true,text:'Preview '+item.record_id}]});
api.memoryRecord = async (_, id) => {
    const revision = id === 'first' ? 1 : 2;
    return defer('memory'+id,{id,workspace_id:'test',revision,current_revision:revision,content_sha256:id,
        kind:'fact',confidence_basis:'self_reported',visibility:'private',content:'Detail '+id,expired:id==='second',
        source_unavailable:false,version:revision,expires_at:null});
};
api.checkouts = async () => [{id:'checkout',state:'ready'}];
api.worktrees = async () => [{id:'first',state:'ready',task_label:'First tree',branch:'fixture'},
                             {id:'second',state:'ready',task_label:'Second tree',branch:'fixture'}];
api.patchStatus = async () => null;
api.requestPatch = async (...values) => {
    fx.patch.push(values);
    await defer('patch',null);
    throw Error('Fixture stopped before calling provider');
};
api.modelProfiles = async () => ({items:[],next_cursor:null});
api.createModelProfile = async (_, __, payload) => {
    fx.models.push(payload);
    throw Error('Fixture stopped before handing off registration');
};
api.discoverModels = async () => { throw Error('Provider request forbidden in this fixture'); };

function Guidance() {
    const [value,setValue] = useState('');
    return <><label>Example instruction<GuidedTextarea minimum={10} value={value}
        aria-describedby="instruction-context" onChange={event=>setValue(event.target.value)}/></label>
        <p id="instruction-context">Example context</p><button>Other focus</button></>;
}
function Commands() {
    const [open,setOpen]=useState(false);
    const trigger = useRef(null);
    const projects = [{id:'allowed',workspace_id:'test',name:'Allowed project'},
                      {id:'foreign',workspace_id:'unrelated',name:'Foreign project'}];
    return <><button ref={trigger} onClick={()=>setOpen(true)}>Open test commands</button>
        <WorkspaceCommandMenu workspaceId="test" projects={projects} archived={false} open={open}
            onOpenChange={setOpen} triggerRef={trigger} navigate={path=>fx.navigations.push(path)}/></>;
}
window.mountFixture = kind => {
    const component = {
        guidance:<Guidance/>, commands:<Commands/>,
        relationships:<ManualTaskRelationshipsPanel workspaceId="test" task={{id:'task',version:1,state:'pending'}}
            navigate={()=>{}} onChanged={async ()=>{}}/>,
        skill:<SkillBuilderPanel workspaceId="test" onSkillsChange={()=>{}}/>,
        memory:<MemoryPanel workspaceId="test"/>,
        patch:<PatchProposalPanel workspaceId="test" missionId="fixture" onQueued={()=>{}}/>,
        model:<ModelProfiles workspaceId="test" connection={{id:'connection',name:'Fixture',enabled:true,version:7}}/>,
        disabled:<ModelProfiles workspaceId="test" connection={{id:'connection',name:'Fixture',enabled:false,version:7}}/>,
    }[kind];
    createRoot(document.getElementById('root')).render(<AccessProvider workspaceId="test">{component}</AccessProvider>);
};
