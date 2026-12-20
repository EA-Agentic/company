import test from 'node:test';
import assert from 'node:assert/strict';
import { adoptTargetRevision, changedConfigurationCount, exactConfigurationReference, previewMatchesBranch } from '../src/configurationDraft.ts';

const workspace = 'workspace';
const ref = (id, version, kind='agent') => ({
    schema_version: 1, workspace_id: workspace, resource_kind: kind, resource_id: id,
    revision_id: id + '-' + version, revision_number: version, content_sha256: String(version).repeat(64),
});
const base = ref('one', 1);
const source = ref('one', 2);
const target = ref('one', 3);
const other = ref('other', 1, 'evaluation_suite');
const branch = {name:'draft',generation:2,head_commit_id:'head',protected:false};
const path = 'agents/one.json';
const commit = {id:'head',tree:{workspace_id:workspace,entries:[{path,revision:source}]}};
const preview = {source:branch,target:{name:'review',generation:2,head_commit_id:'target'},conflicts:[{path,base,source,target}]};

test('exact reference copy drops fields outside the immutable reference contract', () => {
    assert.deepEqual(exactConfigurationReference({...source,definition:{secret:'never copy'}}),source);
});

test('unsaved draft comparison is independent of order and includes digest/scope', () => {
    assert.equal(changedConfigurationCount([source,other],[other,source]),0);
    assert.equal(changedConfigurationCount([target,other],[other,source]),1);
    assert.equal(changedConfigurationCount([source],[other,source]),1);
    assert.equal(changedConfigurationCount([{...source,workspace_id:'foreign'}],[source]),1);
});

test('stage target exact revision without changing unrelated draft or publication state', () => {
    const draft=[source,other];
    assert.deepEqual(adoptTargetRevision(draft,commit,branch,preview,'review',path,workspace),[other,target]);
    assert.deepEqual(draft,[source,other]);
    const removal={...preview,conflicts:[{path,base,source,target:null}]};
    assert.deepEqual(adoptTargetRevision(draft,commit,branch,removal,'review',path,workspace),[other]);
});

test('stage target addition when the source removed the resource', () => {
    const deletion={...preview,conflicts:[{path,base,source:null,target}]};
    const absent={...commit,tree:{...commit.tree,entries:[]}};
    assert.deepEqual(adoptTargetRevision([other],absent,branch,deletion,'review',path,workspace),[other,target]);
});

test('reject stale, protected, foreign, or different-resource previews', () => {
    assert.equal(previewMatchesBranch(preview,branch,'review'),true);
    assert.equal(previewMatchesBranch(preview,branch,'main'),false);
    for(const changed of [{...branch,generation:3},{...branch,protected:true},{...branch,head_commit_id:'new'}]) {
        assert.throws(()=>adoptTargetRevision([source],commit,changed,preview,'review',path,workspace));
    }
    for(const wrong of [{...target,workspace_id:'foreign'},{...target,resource_id:'other'}]) {
        assert.throws(()=>adoptTargetRevision([source],commit,branch,{...preview,conflicts:[{path,base,source,target:wrong}]},'review',path,workspace));
    }
    assert.throws(()=>adoptTargetRevision([source],{...commit,tree:{...commit.tree,entries:[{path,revision:base}]}},branch,preview,'review',path,workspace));
});
