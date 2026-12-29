import test from 'node:test';
import assert from 'node:assert/strict';
import {assistantThreadDrafts, discardAssistantDrafts} from '../src/assistantThreadDrafts.ts';
import {invalidatePermissionReads, invalidateReadContext, readContextVersion, coalesceRead} from '../src/pendingReads.ts';

test('permission refresh drops pending reads while retaining only the same draft scope', async () => {
    const draft = assistantThreadDrafts('editor', 'workspace');
    draft.set('thread', {text:'unsent'});
    const version = readContextVersion();
    const first = coalesceRead('/fixture', async () => 'old');
    invalidatePermissionReads();
    assert.notEqual(readContextVersion(), version);
    const second = coalesceRead('/fixture', async () => 'fresh');
    assert.deepEqual(await Promise.all([first,second]), ['old','fresh']);
    assert.equal(assistantThreadDrafts('editor','workspace').get('thread').text, 'unsent');
    assert.equal(assistantThreadDrafts('other','workspace').size, 0);
    assert.equal(draft.size, 0);
    assistantThreadDrafts('other','workspace').set('thread',{text:'private'});
    assert.equal(assistantThreadDrafts('other','next').size, 0);
    assistantThreadDrafts('other','next').set('thread',{text:'private'});
    invalidateReadContext();
    assert.equal(assistantThreadDrafts('other','next').size, 0);
    discardAssistantDrafts();
});
