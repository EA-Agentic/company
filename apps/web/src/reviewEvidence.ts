import type { CompactionPreview, CompactionSource, SkillImprovement } from './api';

type Evaluation = NonNullable<SkillImprovement['evaluation']>;

export function recordedCheck(evaluation: Evaluation, side: 'baseline' | 'candidate', id: string) {
    const result = evaluation[side];
    const scenario = evaluation.scenarios[id];
    if (!id.trim() || typeof scenario !== 'string' || !scenario.trim() ||
        result.turn.state !== 'completed' || !result.turn.run_id || !result.turn.id) return null;
    const expected = evaluation.expected?.[id];
    const actual = result.outcomes?.[id];
    const check = result.checks?.[id];
    if (typeof expected !== 'string' || !expected.trim() || typeof actual !== 'string' || !actual.trim() || typeof check !== 'boolean' || check !== (expected === actual)) return null;
    return check;
}

export function hasCaseScores(evaluation: Evaluation, side: 'baseline' | 'candidate') {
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

export function matchedScores(evaluation:Evaluation) {
    const {baseline, candidate} = evaluation;
    return !!baseline.turn.id && !!candidate.turn.id && baseline.turn.id !== candidate.turn.id &&
        !!baseline.turn.run_id && !!candidate.turn.run_id && baseline.turn.run_id !== candidate.turn.run_id &&
        hasCaseScores(evaluation, 'baseline') && hasCaseScores(evaluation, 'candidate');
}

export function matchesCompaction(next:CompactionPreview, source:CompactionSource|null,
                                  cutoff:number|undefined, useSummary:boolean, count:number){
    const summary=source?.native_summary;
    const receipt=next.producer?.receipt;
    return !!source && source.execution_authority===false && !!source.source_sha256 && next.execution_authority===false && next.canonical_history_changed===false &&
      next.source_sha256===source.source_sha256 && next.first_recent_sequence===source.first_recent_sequence &&
      next.first_recent_sequence===cutoff &&
      next.older_item_count===source.items.length && next.selected_excerpt_count===(useSummary?0:count) &&
      next.model_summary_generated===useSummary &&
      (!useSummary || (!!summary && !!receipt && !!summary.run_id && !!summary.turn_id && !!summary.message_id &&
        !!summary.context_sha256 && !!summary.response_sha256 && !!summary.call_manifest_sha256 &&
        receipt.run_id===summary.run_id &&
        receipt.turn_id===summary.turn_id && receipt.message_id===summary.message_id &&
        receipt.context_sha256===summary.context_sha256 && receipt.response_sha256===summary.response_sha256 &&
        receipt.call_manifest_sha256===summary.call_manifest_sha256 &&
        Number.isSafeInteger(summary.input_tokens) && summary.input_tokens>=0 &&
        Number.isSafeInteger(summary.output_tokens) && summary.output_tokens>=0 &&
        receipt.input_tokens===summary.input_tokens && receipt.output_tokens===summary.output_tokens &&
        receipt.input_selection_sha256===summary.input_selection_sha256));
}
