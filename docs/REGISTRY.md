# Private configuration registry and Skill package interchange

Open **Settings → Native configuration version control → Private registry**
to inspect an existing reviewed release. Only resource metadata and exact
revision identities from current reviewed protected changes enter this
workspace-private catalog. A catalog entry is never execution authority.

## Install a selected resource

First prepare an unprotected native configuration branch. Inspect a release,
select one or more exact resource paths and preview installation. The server
resolves the dependency closure from the immutable release tree, retains
unselected resources already in the branch and runs the normal tree validator.
Incompatible retained dependencies fail closed. Inspect the complete change
list, dependency changes and affected paths (including existing dependents),
then confirm the exact branch generation, head, release and preview hash.

The result is a native branch commit only. Merge review and runtime
activation are separate. A protected branch, stale preview, duplicate selected
path, unknown resource, incompatible scope or changed request identity cannot
install. Existing full-release install clients may omit `resource_paths`
to use the original reviewed whole-tree operation.

Relevant endpoints (within the workspace registry):

- `GET /releases` (current reviewed releases, bounded cursor)
- `GET /releases/{release_id}` (exact private metadata)
- `GET /branches/{name}/install-preview` (pass the release ID and repeat
  `resource_paths` once per selected release path)
- `POST /branches/{name}/install` (pass the same resource paths, exact preview
  hash, expected branch generation and head, unique request ID, confirmation)

## Import a Skill

An administrator chooses the native ZIP or Agent Skills ZIP format explicitly
and quarantines the archive after hashing its raw bytes. The browser does not
execute or extract archive members. An optional detached signer key ID and
signature are checked by current native trust policy. Inspection shows raw
archive hash, local manifest hash, license/provenance, member names and hashes.
No package metadata, including allowed tools, grants authority.

A reviewer supplies the native title, description and advisory scope, previews
the exact mapped instructions and confirms the current revision generation.
OIDC requires a reviewer independent of the uploader. The resulting revision
is pending native evaluation. Asset/script members remain quarantined and
cannot change the runtime. An administrator may separately inspect and export
a selected native Skill revision with explicit license and provenance, in the
chosen format. A generated export contains only the selected advisory content
and integrity metadata, never live credentials or grants.

Scope and state changes invalidate browser previews. After an interrupted
mutation, refresh and inspect saved state before another request. A ZIP
format check is not independent security review of arbitrary instructions;
the private trust policy, native evaluation and explicit activation remain
authoritative.

## Verification and limits

The focused API selection includes native and standard package import,
independent reviewer and exact revision checks, path and archive bounds,
release catalog visibility, selected dependency closure, stale replay and
protected-branch denial. The source supports the bounded native format and
the conservative Agent Skills directory ZIP profile described here. Public
registry publication, upstream executable content, external registry
credential handling and general compatibility are outside this source
checkpoint. Use actual interoperability and supported-host checks for
acceptance, in addition to the repository's API and scope suites.
