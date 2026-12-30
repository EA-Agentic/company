import test from 'node:test';
import assert from 'node:assert/strict';
import {activationSummary, matchesActivation, matchesRelease} from '../src/configurationDraft.ts';

const after={schema_version:1,workspace_id:'w',resource_kind:'skill',resource_id:'editor',
  revision_number:2,revision_id:'two',content_sha256:'two-sha'};
const before={...after,revision_id:'one',revision_number:1,content_sha256:'one-sha'};
const tree={schema_version:1,workspace_id:'w',entries:[{path:'skills/editor.json',revision:after}],dependency_lock:[]};
const summary={id:'r',manifest_sha256:'hash',tag:'candidate',commit_id:'commit'};
const release={...summary,manifest:{tree,commit_id:'commit'},runtime_activated:false};

test('release inspection matches the selected immutable candidate and workspace',()=>{
  assert.ok(matchesRelease(release,summary,'w'));
  for(const delta of [{id:'old'},{tag:'other'},{commit_id:'different'},{manifest_sha256:'stale'}])
    assert.equal(matchesRelease(release,{...summary,...delta},'w'),false);
  assert.equal(matchesRelease(release,summary,'other'),false);
});

test('activation must cover the exact skill set and generations',()=>{
  const step={slug:'editor',before,after,generation:2};
  const preview={workspace_id:'w',release_id:'r',manifest_sha256:'hash',generation:0,previous_release_id:null,skills:[step]};
  const check=delta=>matchesActivation({preview_sha256:'p',preview:{...preview,...delta}},release,'w');
  assert.ok(check({}));
  for(const delta of [{skills:[]},{skills:[step,step]},{generation:1},{release_id:'other'},
      {skills:[{...step,after:before}]},{skills:[{...step,before:{...before,workspace_id:'other'}}]}])
    assert.equal(check(delta),false);
});

test('distinguish restoration from reapplying a changed pointer and a no-op',()=>{
  const step={slug:'editor',before,after,generation:4};
  const preview={workspace_id:'w',release_id:'r',manifest_sha256:'hash',generation:3,previous_release_id:'old',skills:[step]};
  const result={preview_sha256:'p',preview,last_applied_generation:1};
  assert.ok(matchesActivation(result,release,'w'));
  assert.equal(activationSummary(result).intent,'Restore');
  for(const last of [0,3,4,1.5])
    assert.equal(matchesActivation({...result,last_applied_generation:last},release,'w'),false);
  preview.previous_release_id='r';
  result.last_applied_generation=3;
  assert.equal(activationSummary(result).intent,'Reapply');
  step.before=after;
  assert.equal(activationSummary(result).noop,true);
});
