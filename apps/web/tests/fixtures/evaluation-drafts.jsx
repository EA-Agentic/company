import { createRoot } from 'react-dom/client';
import { AccessProvider } from '../../src/Access';
import { api } from '../../src/api';
import NativeEvaluationPanel from '../../src/NativeEvaluationPanel';

const checks = { duration_ms: 10, cases: [] };
const change = { id: 'change', state: 'open', version: 1, candidate_tree_sha256: 'candidate' };
const suites = ['approved', 'pending', 'another'].map((id, index) => ({
    id, name: id, version: 1, definition_sha256: id, available_for_preview: index === 0,
    review: index === 0 ? { decision: 'accepted' } : null,
    definition: { mode: 'structural', cohort_percent: 100 },
}));
let receipt = 0;
let reads = 0;
api.capabilities = async () => ({ mode: 'local', role: 'reviewer', review: true });
api.evaluationSuites = async () => ({ items: suites, next_cursor: null });
// Return a mismatched candidate on the third read, then recover.
api.changeEvaluation = async () => {
    const read = ++reads;
    if (read === 5) throw Error('Fixture refresh unavailable.');
    return {
        evaluation: {
            id: 'run', change_id: change.id, receipt_sha256: 'receipt-' + receipt++,
            receipt: {
                candidate_tree_sha256: read === 3 ? 'superseded' : change.candidate_tree_sha256,
                comparison: {
                    results: { baseline: checks, candidate: checks }, gate_passed: false,
                    required_blockers: ['fixture'], regressions: [], failed_checks: [],
                    selection: { excluded_optional: [] }, impact: { affected_paths: [], edges: [] },
                },
            },
        },
    };
};
createRoot(document.getElementById('root')).render(
    <AccessProvider workspaceId="test">
        <NativeEvaluationPanel workspaceId="test" change={change} archived={false}/>
    </AccessProvider>
);
