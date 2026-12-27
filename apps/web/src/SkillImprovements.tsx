import { GuidedTextarea } from './ui/GuidedTextarea';
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { ActionButton, useAccess } from './Access';
import { api, type ConversationTurn, type OrgAgent, type SkillImprovement, type SkillImprovementSummary, type SkillSummary, type ConfigBranch, type SkillImprovementStage } from './api';
import { AssistantQuote } from './AssistantFlow';
import CodeDiff from './CodeDiff';
import { conversationPath, skillImprovementPath, taskPath, workspacePath } from './routes';
import {readContextVersion} from './pendingReads';
import './SkillImprovements.css';

type Navigate = (path: string) => void;

function message(error: unknown) {
    return error instanceof Error ? error.message : 'The request could not be saved.';
}

export function SkillImprovementDraft({workspaceId, missionId, taskId, feedbackVersion, navigate}: {
    workspaceId: string; missionId: string; taskId: string; feedbackVersion: number; navigate: Navigate;
}) {
    const access = useAccess();
    const skillField = useId();
    const [open, setOpen] = useState(false);
    const [skills, setSkills] = useState<SkillSummary[] | null>(null);
    const [slug, setSlug] = useState('');
    const [summary, setSummary] = useState('');
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);
    const request = useRef<{input: string; id: string} | null>(null);
    useEffect(() => {
        if (!open || !access?.manage) return;
        let active = true;
        void api.skills(workspaceId).then(items => {
            if (active) setSkills(items.filter(skill => skill.active));
        }).catch(error => { if (active) setError(message(error)); });
        return () => { active = false; };
    }, [workspaceId, open, access?.manage]);

    if (!access?.manage) return null;

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!slug || summary.trim().length < 15 || busy) return;
        const input = JSON.stringify([slug, summary.trim()]);
        if (request.current?.input !== input) request.current = {input, id: crypto.randomUUID()};
        setError('');
        setBusy(true);
        try {
            const item = await api.proposeSkillImprovement(workspaceId, {
                request_id: request.current.id, mission_id: missionId, task_id: taskId,
                feedback_version: feedbackVersion, slug, shared_summary: summary.trim(),
            });
            navigate(skillImprovementPath(workspaceId, item.id));
        } catch (error) {
            setError(message(error));
        } finally {
            setBusy(false);
        }
    }

    return <div className="skill-improvement-draft">
        <ActionButton permission="manage" type="button" aria-expanded={open} onClick={() => setOpen(value => !value)}>
            {open ? 'Close improvement draft' : 'Improve a Skill from this review'}
        </ActionButton>
        {open && <form onSubmit={event => void submit(event)}>
            <div>
                <label htmlFor={skillField}>Active Skill</label>
                <select id={skillField} required value={slug} onChange={event => setSlug(event.target.value)} disabled={busy}>
                    <option value="">Choose a Skill</option>
                    {skills?.map(skill => <option key={skill.slug} value={skill.slug}>{skill.slug}</option>)}
                </select>
            </div>
            {skills?.length === 0 && <p role="status">Activate a Skill in Team before proposing a revision.</p>}
            <label>Shareable feedback summary
                <GuidedTextarea minimum={15} required dir="auto" rows={3} minLength={15} maxLength={800} value={summary}
                    placeholder="Describe the change the Skill should make in similar tasks."
                    onChange={event => setSummary(event.target.value)} disabled={busy}/>
            </label>
            <small>This comparison covers visual intake. Share a summary of the feedback and keep private details in the Task review.</small>
            {error && <p role="alert">{error}</p>}
            <ActionButton permission="manage" type="submit" disabled={busy || !slug || summary.trim().length < 15}>
                {busy ? 'Opening review…' : 'Prepare proposal request'}
            </ActionButton>
        </form>}
    </div>;
}

const reviewStatus: Record<SkillImprovement['state'], string> = {
    source_changed: 'The source review or its access changed.',
    skill_changed: 'The active Skill changed. Start a proposal against the current version.',
    no_proposal: 'The recorded response did not contain a valid change.',
    awaiting_proposal: 'Waiting for a proposal',
    proposed: 'Ready to compare',
    evaluating: 'Comparing the two versions',
    proposal_changed: 'The evaluated proposal changed. Activation is unavailable.',
    evaluation_inconclusive: 'The comparison did not establish improvement on every required case.',
    ready: 'Ready for approval',
    applied: 'Revision activated',
};

const outcomeNames: Record<string, string> = {
    inspect_and_propose: 'Inspect and propose',
    clarify_target: 'Clarify target',
    answer_with_citation:'Answer with citation',request_evidence:'Request evidence',
    report_conflict:'Report conflict',seek_approval:'Seek approval',
};

type Evaluation = NonNullable<SkillImprovement['evaluation']>;

function recordedCheck(evaluation: Evaluation, side: 'baseline' | 'candidate', id: string) {
    const result = evaluation[side];
    const expected = evaluation.expected?.[id];
    const actual = result.outcomes?.[id];
    const check = result.checks?.[id];
    if (!expected || !actual || typeof check !== 'boolean' || check !== (expected === actual)) return null;
    return check;
}

function hasCaseScores(evaluation: Evaluation, side: 'baseline' | 'candidate') {
    const ids = Object.keys(evaluation.scenarios);
    const result = evaluation[side];
    const sameCases = (values: Record<string,unknown> | null | undefined) =>
        !!values && Object.keys(values).length === ids.length &&
        ids.every(id => Object.prototype.hasOwnProperty.call(values, id));
    return ids.length > 0 && ids.length === evaluation.case_count
        && sameCases(evaluation.expected) && sameCases(result.outcomes) && sameCases(result.checks)
        && result.turn.state === 'completed'
        && ids.every(id => recordedCheck(evaluation, side, id) !== null)
        && result.score === ids.filter(id => result.checks?.[id]).length;
}

function ComparisonEvidence({evaluation}: {evaluation: Evaluation}) {
    return <div className="skill-comparison">
        <details>
            <summary>Evaluation scenarios</summary>
            <p>{evaluation.policy ?? 'Suite unavailable'} · {evaluation.suite_sha256 ?? 'No suite fingerprint'}</p>
            {Object.entries(evaluation.scenarios).map(([id, scenario]) =>
                <p key={id}><strong>{id.replaceAll('_', ' ')}</strong> · {scenario}</p>)}
        </details>
        {Object.keys(evaluation.scenarios).map(id => {
            const expected = evaluation.expected?.[id];
            return <section key={id} className="skill-case">
                <h4>{id.replaceAll('_', ' ')}</h4>
                <p>Expected · {expected ? outcomeNames[expected] ?? expected : 'Not recorded'}</p>
                <dl>{(['baseline', 'candidate'] as const).map(side => {
                    const result = evaluation[side];
                    const outcome = result.outcomes?.[id];
                    const check = recordedCheck(evaluation, side, id);
                    return <div key={side}>
                        <dt>{side === 'baseline' ? 'Baseline' : 'Candidate'}</dt>
                        <dd>{outcome ? outcomeNames[outcome] ?? outcome : 'No result'}
                            {' · '}{check === null ? 'Not scored' : check ? 'Passed' : 'Failed'}</dd>
                    </div>;
                })}</dl>
            </section>;
        })}
    </div>;
}

function ImprovementRun({workspaceId, label, turn, outputTokens, refresh}: {
    workspaceId: string; label: string; turn: ConversationTurn; outputTokens?: number; refresh: () => void;
}) {
    if (turn.state === 'blocked' && turn.run_id === null) {
        return <AssistantQuote workspaceId={workspaceId} turn={turn} label={label} outputTokens={outputTokens} onStarted={refresh}/>;
    }
    return <p className="quiet">{label} · {turn.state === 'unknown' ? 'Outcome unknown' : turn.state}
        {' · '}<a href={conversationPath(workspaceId, turn.conversation_id)}>Open run</a>
    </p>;
}

function StageConfigurationChange({workspaceId,item,refresh}:{workspaceId:string;item:SkillImprovement;refresh:()=>void}) {
    const [branches,setBranches]=useState<ConfigBranch[]>([]);
    const [selected,setSelected]=useState('');
    const [reason,setReason]=useState('');
    const [confirmed,setConfirmed]=useState(false);
    const [busy,setBusy]=useState(false);
    const [error,setError]=useState('');
    const [loaded,setLoaded]=useState(false);
    const request=useRef<{intent:string;id:string}|null>(null);
    const active=useRef(true);
    useEffect(()=>{active.current=true;return()=>{active.current=false}},[]);
    const main=branches.find(b=>b.name==='main'&&b.protected);
    const clean=branches.filter(b=>!b.protected&&!!main?.head_commit_id&&b.head_commit_id===main.head_commit_id);
    const branch=clean.find(b=>b.name===selected);
    async function load() {
        const version=readContextVersion();setBusy(true);setError('');setConfirmed(false);
        try {
            const result=await api.configBranches(workspaceId);
            if(!active.current||version!==readContextVersion())return;
            setBranches(result.items);setSelected('');setLoaded(true);
        } catch(e){if(active.current&&version===readContextVersion())setError(message(e))}
        finally{if(active.current)setBusy(false)}
    }
    async function stage() {
        if(busy||!confirmed||reason.trim().length<10||!main?.head_commit_id||!branch?.head_commit_id||!item.latest_skill_version||!item.review_sha256||!item.candidate_sha256)return;
        const body:Omit<SkillImprovementStage,'request_id'>={source_branch:branch.name,expected_source_generation:branch.generation,expected_source_head:branch.head_commit_id,expected_main_generation:main.generation,expected_main_head:main.head_commit_id,expected_latest_skill_version:item.latest_skill_version,review_sha256:item.review_sha256,candidate_sha256:item.candidate_sha256,reason:reason.trim(),confirm_workspace_candidate:true};
        const intent=JSON.stringify(body);
        if(request.current?.intent!==intent)request.current={intent,id:crypto.randomUUID()};
        const version=readContextVersion();setBusy(true);setError('');
        try {
            await api.stageSkillImprovement(workspaceId,item.id,{...body,request_id:request.current.id});
            if(active.current&&version===readContextVersion())refresh();
        } catch(e){if(active.current&&version===readContextVersion())setError(message(e))}
        finally{if(active.current)setBusy(false)}
    }
    return <div className="skill-improvement-actions">
        <p>Stage the reviewed instructions in a clean native configuration branch. Independent evaluation and merge are required; staging never activates the Skill.</p>
        <ActionButton permission="manage" disabled={busy} onClick={()=>void load()}>Load configuration branches</ActionButton>
        {loaded&&!clean.length&&<p>No clean unprotected branch at the protected head. Create one in <a href={workspacePath(workspaceId,'settings')}>Configuration repository settings</a>.</p>}
        {clean.length>0&&<label>Native branch<select value={selected} disabled={busy} onChange={e=>{setSelected(e.target.value);setConfirmed(false)}}><option value="">Select a branch</option>{clean.map(b=><option key={b.name} value={b.name}>{b.name} · generation {b.generation}</option>)}</select></label>}
        {branch&&<p>Exact base: <code>{branch.head_commit_id}</code></p>}
        <label>Shareable change reason<GuidedTextarea minimum={10} dir="auto" value={reason} maxLength={1000} disabled={busy} onChange={e=>{setReason(e.target.value);setConfirmed(false)}}/></label>
        <label><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> Publish the exact reviewed candidate instructions to the workspace configuration repository.</label>
        <ActionButton permission="manage" disabled={busy||!branch||!confirmed||reason.trim().length<10} onClick={()=>void stage()}>Stage evaluated configuration change</ActionButton>
        {error&&<p role="alert">{error}</p>}
    </div>;
}

function ImprovementDetail({workspaceId, improvementId}: {workspaceId: string; improvementId: string}) {
    const [item, setItem] = useState<SkillImprovement | null>(null);
    const [agents, setAgents] = useState<OrgAgent[]>([]);
    const [evaluator, setEvaluator] = useState('');
    const [suites,setSuites]=useState<Awaited<ReturnType<typeof api.skillEvaluationSuites>>['items']>([]);
    const [suiteId,setSuiteId]=useState('');
    const suite=suites.find(value=>value.suite_id===suiteId);
    const [approvedHash, setApprovedHash] = useState('');
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);
    const [revision, setRevision] = useState(0);
    const refresh = () => setRevision(value => value + 1);

    useEffect(() => {
        let active = true;
        setError('');
        void api.skillImprovement(workspaceId, improvementId)
            .then(detail => { if (active) setItem(detail); })
            .catch(error => { if (active) { setItem(null); setError(message(error)); } });
        return () => { active = false; };
    }, [workspaceId, improvementId, revision]);
    useEffect(() => {
        if (item?.state !== 'proposed') return;
        let active = true;
        void Promise.all([api.orgAgents(workspaceId),api.skillEvaluationSuites(workspaceId)]).then(([rows,page]) => {
            if (active) {setAgents(rows.filter(agent => agent.enabled && agent.id !== item.proposer_id));
                setSuites(page.items);setSuiteId(old=>page.items.some(value=>value.suite_id===old)?old:page.items[0]?.suite_id??'');}
        }).catch(error => { if (active) {setSuites([]);setError(message(error));} });
        return () => { active = false; };
    }, [workspaceId, item?.state, item?.proposer_id]);
    const hasQueuedRun = [item?.proposal_turn, item?.evaluation?.baseline.turn, item?.evaluation?.candidate.turn]
        .some(turn => turn?.state === 'queued');
    useEffect(() => {
        if (!hasQueuedRun) return;
        let attempts = 0;
        const timer = window.setInterval(() => {
            if (!document.hidden && ++attempts <= 20) setRevision(value => value + 1);
            if (attempts >= 20) window.clearInterval(timer);
        }, 2500);
        return () => window.clearInterval(timer);
    }, [hasQueuedRun]);

    async function record(action: () => Promise<unknown>) {
        if (busy) return;
        setError('');
        setBusy(true);
        try {
            await action();
            refresh();
        } catch (error) {
            setError(message(error));
        } finally {
            setBusy(false);
        }
    }

    if (!item) return <>{error ? <p role="alert">{error} <button onClick={refresh}>Retry</button></p>
        : <p role="status">Loading improvement…</p>}</>;

    const reviewHash = item.review_sha256;
    const candidateHash = item.candidate_sha256;
    const evaluation = item.evaluation;
    const scored = evaluation && !!evaluation.baseline.turn.id && !!evaluation.candidate.turn.id &&
        evaluation.baseline.turn.id !== evaluation.candidate.turn.id &&
        (!evaluation.baseline.turn.run_id || evaluation.baseline.turn.run_id !== evaluation.candidate.turn.run_id) &&
        hasCaseScores(evaluation, 'baseline') && hasCaseScores(evaluation, 'candidate');
    const canReview = item.state === 'ready' && !!reviewHash && !!candidateHash && scored &&
        evaluation.comparable && evaluation.improved && evaluation.candidate.score === evaluation.case_count &&
        evaluation.baseline.score !== null && evaluation.baseline.score < evaluation.candidate.score &&
        typeof item.suite_pinned === 'boolean' && (!item.suite_pinned || !!evaluation.suite_sha256);
    return <article className="skill-improvement-detail">
        <div className="skill-improvement-heading">
            <div><h3>{item.slug}</h3><p role="status">{item.state === 'ready' && !canReview ? 'Review unavailable' : reviewStatus[item.state]}</p></div>
            <button type="button" onClick={refresh} disabled={busy}>Refresh status</button>
        </div>
        {item.base_version != null && <p>Baseline · Skill version {item.base_version}</p>}
        {item.mission_id && item.task_id && <p>
            <a href={taskPath(workspaceId, item.mission_id, item.task_id)}>Task review v{item.feedback_version}</a>
        </p>}
        {error && <p role="alert">{error}</p>}
        {item.state === 'awaiting_proposal' && item.proposal_turn &&
            <ImprovementRun workspaceId={workspaceId} turn={item.proposal_turn} label="Improvement proposal" outputTokens={1200} refresh={refresh}/>}
        {item.before !== undefined && item.after !== undefined && <>
            <p dir="auto">{item.reason}</p>
            <details open={item.state === 'ready' || item.state === 'proposed'}>
                <summary>Compare instructions</summary>
                <CodeDiff original={item.before} replacement={item.after}/>
            </details>
        </>}
        {item.state === 'proposed' && candidateHash && <div className="skill-improvement-actions">
            <label>Evaluation Agent
                <select value={evaluator} onChange={event => setEvaluator(event.target.value)} disabled={busy}>
                    <option value="">Choose a different enabled Agent</option>
                    {agents.map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
                </select>
            </label>
            <label>Evaluation suite<select value={suiteId} disabled={busy} onChange={event=>setSuiteId(event.target.value)}>
                <option value="">Choose exact suite</option>{suites.map(value=><option key={value.suite_id} value={value.suite_id}>{value.suite_id}</option>)}
            </select></label>
            {suite&&<details><summary>Suite rubric and exact digest</summary><code>{suite.sha256}</code>
                {suite.cases.map(value=><p key={value.id}>{value.scenario} · expected: {outcomeNames[value.expected]??value.expected}</p>)}
            </details>}
            <ActionButton permission="manage" disabled={busy || !evaluator || !suite}
                onClick={() => void record(() => api.evaluateSkillImprovement(workspaceId, item.id, evaluator, candidateHash,suite))}>
                Prepare comparisons
            </ActionButton>
        </div>}
        {candidateHash && <details className="skill-fingerprints">
            <summary>Revision fingerprints</summary>
            <p>Candidate SHA-256 <code>{candidateHash}</code></p>
            {reviewHash && <p>Review SHA-256 <code>{reviewHash}</code></p>}
        </details>}
        {item.state === 'ready' && !canReview && <p role="alert">
            The review evidence is incomplete or inconsistent. Refresh status before proceeding.
        </p>}
        {evaluation && <>
            <h4>Evaluation comparison</h4>
            {item.state !== 'evaluating' && !evaluation.comparable &&
                <p>The runs are not comparable. Their scores cannot establish improvement.</p>}
            <div className="skill-comparison">
                {(['baseline', 'candidate'] as const).map(side => {
                    const result = evaluation[side];
                    const title = side === 'baseline' ? 'Baseline' : 'Candidate';
                    return <section key={side}>
                        <h4>{title}</h4>
                        <ImprovementRun workspaceId={workspaceId} turn={result.turn} label={title + ' evaluation'} refresh={refresh}/>
                        <strong>{hasCaseScores(evaluation, side)
                            ? `${result.score} of ${evaluation.case_count} ${evaluation.case_count === 1 ? 'case' : 'cases'} passed` : 'Score unavailable'}</strong>
                    </section>;
                })}
            </div>
            <ComparisonEvidence evaluation={evaluation}/>
        </>}
        {item.configuration_change&&<p>Native change <code>{item.configuration_change.change_id}</code> · {item.configuration_change.state}. <a href={workspacePath(workspaceId,'settings')}>Review in configuration repository</a>. Staging did not activate this Skill.</p>}
        {canReview && item.suite_pinned && !item.configuration_change &&
            <StageConfigurationChange key={reviewHash} workspaceId={workspaceId} item={item} refresh={refresh}/>}
        {canReview && reviewHash && !item.suite_pinned && !item.configuration_change && <div className="skill-improvement-actions">
            <label><input type="checkbox" checked={approvedHash === reviewHash} disabled={busy}
                onChange={event => setApprovedHash(event.target.checked ? reviewHash : '')}/>
                {' '}Share these instructions with the Workspace and activate this version
            </label>
            <ActionButton permission="manage" disabled={busy || approvedHash !== reviewHash}
                onClick={() => void record(() => api.applySkillImprovement(workspaceId, item.id, reviewHash))}>
                Activate Skill revision
            </ActionButton>
        </div>}
        {item.state === 'applied' && <p>Revision recorded. <a href={workspacePath(workspaceId, 'team')}>View Skills and restore an earlier version</a></p>}
    </article>;
}

export default function SkillImprovements({workspaceId, improvementId, navigate}: {
    workspaceId: string; improvementId?: string; navigate: Navigate;
}) {
    const access = useAccess();
    const [list, setList] = useState<SkillImprovementSummary[]>([]);
    const [offset, setOffset] = useState(0);
    const [more, setMore] = useState(false);
    const [error, setError] = useState('');
    useEffect(() => {
        if (!access?.manage || improvementId) return;
        let active = true;
        setError('');
        void api.skillImprovements(workspaceId, offset).then(page => {
            if (active) { setList(page.items); setMore(page.has_more); }
        }).catch(error => { if (active) { setList([]); setError(message(error)); } });
        return () => { active = false; };
    }, [workspaceId, improvementId, offset, access?.manage]);

    if (!access?.manage) return improvementId && access ? <p role="alert">Workspace administrator access is required.</p> : null;
    return <section className="review-inbox skill-improvements" aria-label="Skill improvements">
        <h2>Skill improvements</h2>
        {improvementId ? <>
            <button type="button" onClick={() => navigate(workspacePath(workspaceId, 'reviews'))}>All reviews</button>
            <ImprovementDetail key={improvementId} workspaceId={workspaceId} improvementId={improvementId}/>
        </> : <>
            {error && <p role="alert">{error}</p>}
            {list.length ? <ul>{list.map(item => {
                const path = skillImprovementPath(workspaceId, item.id);
                return <li key={item.id}><a href={path} onClick={event => {
                    if (!event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                        event.preventDefault(); navigate(path);
                    }
                }}>{item.slug} · {item.applied ? 'Activated' : 'Open proposal'}</a></li>;
            })}</ul> : !error && <p>Start an improvement from recorded feedback on a Mission Task.</p>}
            {(offset > 0 || more) && <div className="review-pages">
                <button type="button" disabled={offset === 0} onClick={() => setOffset(value => value - 20)}>Previous</button>
                <button type="button" disabled={!more} onClick={() => setOffset(value => value + 20)}>Next</button>
            </div>}
        </>}
    </section>;
}
