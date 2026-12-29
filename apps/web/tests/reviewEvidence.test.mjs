import test from 'node:test';
import assert from 'node:assert/strict';
import { matchedScores, matchesCompaction } from '../src/reviewEvidence.ts';

test('legacy comparison requires exactly the same two scored cases and distinct turns', () => {
    const side = id => ({turn:{id,run_id:id,state:'completed'}, score:2,
        outcomes:{first:'yes',second:'no'}, checks:{first:true,second:true}});
    const example = {scenarios:{first:'One',second:'Two'}, case_count:2,
        expected:{first:'yes',second:'no'}, baseline:side('base'), candidate:side('next')};
    assert.equal(matchedScores(example),true);
    for(const mutate of [
        item=>item.scenarios.first=' ',
        item=>delete item.baseline.checks.first,
        item=>item.candidate.outcomes.third='yes',
        item=>item.expected.extra='yes',
        item=>item.baseline.turn.id='next',
        item=>item.candidate.turn.run_id='base',
        item=>item.baseline.turn.run_id=null,
        item=>item.candidate.turn.run_id=null,
        item=>item.candidate.outcomes.first=' ',
        item=>item.baseline.score=0,
        item=>item.candidate.turn.state='queued',
    ]){
        const copy=structuredClone(example);
        mutate(copy);
        assert.equal(matchedScores(copy),false);
    }
});

test('manual excerpt preview preserves cutoff, scope, source and selection size', () => {
    const source={execution_authority:false,source_sha256:'source',first_recent_sequence:4,items:[{},{}]};
    const preview={source_sha256:'source',first_recent_sequence:4,older_item_count:2,
        selected_excerpt_count:1,execution_authority:false,canonical_history_changed:false,
        model_summary_generated:false};
    assert.equal(matchesCompaction(preview,source,4,false,1),true);
    for(const change of [{source_sha256:'other'},{first_recent_sequence:3},{older_item_count:3},
        {selected_excerpt_count:0},{execution_authority:true},{canonical_history_changed:true}]){
        assert.equal(matchesCompaction({...preview,...change},source,4,false,1),false);
    }
});

test('native summary preview rejects a substituted producer even with the same response', () => {
    const receipt={run_id:'r',turn_id:'t',message_id:'m',context_sha256:'ctx',response_sha256:'result',
        call_manifest_sha256:'manifest',input_tokens:21,output_tokens:8,input_selection_sha256:null};
    const source={execution_authority:false,source_sha256:'s',first_recent_sequence:5,items:[{}],native_summary:receipt};
    const preview={source_sha256:'s',first_recent_sequence:5,older_item_count:1,selected_excerpt_count:0,
        execution_authority:false,canonical_history_changed:false,model_summary_generated:true,
        producer:{receipt}};
    assert.equal(matchesCompaction(preview,source,5,true,0),true);
    for(const count of [-1, null, 2.5, undefined]){
        const bad={...receipt,input_tokens:count};
        assert.equal(matchesCompaction({...preview,producer:{receipt:bad}},
            {...source,native_summary:bad},5,true,0),false);
    }
    for(const field of Object.keys(receipt)){
        const changed=structuredClone(preview);
        changed.producer.receipt[field]='other';
        assert.equal(matchesCompaction(changed,source,5,true,0),false);
    }
});
