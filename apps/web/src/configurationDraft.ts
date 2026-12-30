import type { ConfigRelease, ConfigReleaseSummary, RuntimeActivationPreview, ConfigBranch, ConfigCommit, ConfigPreview, ResourceRevisionRef } from './api';

export function exactConfigurationReference(ref: ResourceRevisionRef): ResourceRevisionRef {
  const { schema_version, workspace_id, resource_kind, resource_id, revision_id, revision_number, content_sha256 } = ref;
  return { schema_version, workspace_id, resource_kind, resource_id, revision_id, revision_number, content_sha256 };
}

function key(ref: ResourceRevisionRef) {
  return JSON.stringify([ref.resource_kind, ref.resource_id]);
}

function equalReference(left?: ResourceRevisionRef, right?: ResourceRevisionRef) {
  if (!left || !right) return left === right;
  return left.workspace_id === right.workspace_id && left.resource_kind === right.resource_kind
    && left.resource_id === right.resource_id && left.revision_id === right.revision_id
    && left.revision_number === right.revision_number && left.content_sha256 === right.content_sha256
    && left.schema_version === right.schema_version;
}

export function changedConfigurationCount(draft: ResourceRevisionRef[], recorded: ResourceRevisionRef[]) {
  const a = new Map(draft.map(ref => [key(ref), ref]));
  const b = new Map(recorded.map(ref => [key(ref), ref]));
  return [...new Set([...a.keys(), ...b.keys()])].filter(id => !equalReference(a.get(id), b.get(id))).length;
}

export function previewMatchesBranch(preview: ConfigPreview, branch: ConfigBranch, target: string) {
  return preview.source.name === branch.name && preview.source.generation === branch.generation
    && preview.source.head_commit_id === branch.head_commit_id && preview.target.name === target;
}

/**
 * Stage the target revision in the source draft. It is still an ordinary
 * source-branch commit and must be re-previewed and independently reviewed.
 */
export function adoptTargetRevision(
  draft: ResourceRevisionRef[], commit: ConfigCommit, branch: ConfigBranch,
  preview: ConfigPreview, target: string, conflictPath: string, workspaceId: string,
) {
  if (branch.protected || commit.id !== branch.head_commit_id || commit.tree.workspace_id !== workspaceId
      || !previewMatchesBranch(preview, branch, target)) {
    throw Error('Conflict preview changed. Refresh the branch and preview again.');
  }
  const conflict = preview.conflicts.find(item => item.path === conflictPath);
  if (!conflict || conflict.unavailable) throw Error('Conflict unavailable.');
  const anchor = conflict.source ?? conflict.target ?? conflict.base;
  if (!anchor || [conflict.base, conflict.source, conflict.target].some(ref => ref &&
      (ref.workspace_id !== workspaceId || key(ref) !== key(anchor)))) {
    throw Error('Conflict resource scope changed.');
  }
  const storedSource = commit.tree.entries.find(item => item.path === conflictPath)?.revision;
  if (!equalReference(storedSource, conflict.source ?? undefined)) {
    throw Error('Conflict source no longer matches the recorded tree.');
  }
  const next = draft.filter(ref => key(ref) !== key(anchor));
  return conflict.target ? [...next, exactConfigurationReference(conflict.target)] : next;
}


export function matchesRelease(release:ConfigRelease, summary:ConfigReleaseSummary, workspace:string) {
  const tree=release.manifest.tree;
  return release.runtime_activated===false && release.id===summary.id && release.tag===summary.tag &&
    release.manifest_sha256===summary.manifest_sha256 && release.manifest.commit_id===summary.commit_id &&
    tree.workspace_id===workspace && tree.schema_version===1 &&
    new Set(tree.entries.map(item=>item.path)).size===tree.entries.length &&
    tree.entries.every(item=>item.revision.workspace_id===workspace && item.revision.schema_version===1) &&
    tree.dependency_lock.every(edge=>edge.skill_revision.workspace_id===workspace) &&
    (tree.resource_dependencies??[]).every(edge=>edge.revision.workspace_id===workspace);
}

export function matchesActivation(result:RuntimeActivationPreview, release:ConfigRelease, workspace:string) {
  const p=result.preview;
  const skills=release.manifest.tree.entries.map(item=>item.revision).filter(ref=>ref.resource_kind==='skill');
  const last=result.last_applied_generation;
  return (last==null || (Number.isSafeInteger(last) && last>0 && last<=p.generation &&
      (last===p.generation)===(p.previous_release_id===release.id))) &&
    !!result.preview_sha256 && p.workspace_id===workspace && p.release_id===release.id &&
    p.manifest_sha256===release.manifest_sha256 && Number.isSafeInteger(p.generation) && p.generation>=0 &&
    (p.generation===0?p.previous_release_id===null:!!p.previous_release_id) &&
    p.skills.length>0 && p.skills.length===skills.length && new Set(p.skills.map(step=>step.slug)).size===skills.length &&
    p.skills.every(step=>Number.isSafeInteger(step.generation) && step.generation>=0 &&
      step.before.workspace_id===workspace && step.before.resource_kind==='skill' && step.before.resource_id===step.slug &&
      !!step.after && equalReference(step.after,skills.find(ref=>ref.resource_id===step.slug)));
}


export function activationSummary(result:RuntimeActivationPreview) {
  const {preview:p,last_applied_generation:last}=result;
  const changed=p.skills.filter(step=>!equalReference(step.before,step.after)).length;
  const same=p.previous_release_id===p.release_id;
  const intent=same?(changed?'Reapply':'Already active'):last?'Restore':'Activate';
  return {intent,changed,unchanged:p.skills.length-changed,noop:same&&changed===0};
}
