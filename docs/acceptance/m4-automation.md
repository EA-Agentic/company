# M4 automation and Workbench verification

Use [the backlog](../plan/tasks-P4.md) for the full acceptance criteria. These contracts describe the bounded profiles implemented here. GATE-04 requires GATE-03 and its other dependencies. No release, live model run or real external write is authorized by this document.

## Routine author and reviewer

In Goals, create a workspace-visible routine, choose the schedule, time zone and cost limit, preview the slots, then save. Inspect the revision and hash before a separate permitted reviewer activates it. Scheduled model use requires a distinct reviewed profile and operator enablement. Missing authorization, current model binding or budget stops admission. A new revision cannot replace an already queued version. Pause or archive from the selected routine.

| Card | Contract | Verification in apps/api/tests |
| --- | --- | --- |
| AUTO-01 | Strict visibility consent, version and generation checks, independent review and retained prior definition | test_routine_version_contract.py and test_m4_routine_boundaries.py |
| AUTO-02 | Skip missing wall times, choose the earliest repeated time, bound catch-up and deduplicate concurrent schedulers | test_m4_routine_boundaries.py and test_goal_schedules.py |
| AUTO-03 | Signed event intent only. Reject changed payload for one event ID, repeated authentication headers, expired uploads and a changed source binding | test_m4_routine_boundaries.py |
| AUTO-04 | Preview, revise, inspect, activate, pause and follow actual occurrence history. Keep a request ID for an unchanged retry | test_routine_occurrence_history.py and scripts/smoke_m4_routines.py |
| AUTO-05 | Presentation preferences and exact cue acknowledgement preserve new decisions and mandatory items | test_routine_attention.py and scripts/smoke_m4_routines.py |
| AUTO-06 | One slot and output, fresh authority, real process exits, no automatic resend for unknown results, preserved reservation | test_m4_recovery.py and scripts/smoke_m4_output.py |

The event route accepts only the configured source, event ID and kind. It bounds bodies to 8192 bytes and checks a five-minute timestamp window before and after the upload. A signed event never confers permission to spend. The recovery tests use a deterministic model adapter and a fixed clock. Local operator decisions in automated tests do not represent a human verdict.

## Mission changes

**CAP-01** selects existing files in a single checkout, binds the whole ordered snapshot and rejects partial, oversized, binary, out-of-scope or execution-claiming model results. Review each diff and the complete digest. The single-file flow is retained.

**CAP-02** publishes an isolated candidate containing the selected files only. The executor checks the current claim, checkout, original content and reviewed postimages. It publishes the verified directory by rename. After interruption it can inspect an existing complete candidate. A partial write cannot change original files or become a finished delivery. QA binds every file to the manifest and reports byte integrity. Functional QA and application to the source repository require separate decisions.

Run test_m4_manifest.py for scope, crash, integrity, lease, publication and static QA cases. Run test_patch_proposals.py for backward compatibility. The restricted PostgreSQL proof uses separate API, snapshot, patch-model, executor and QA roles. The browser test is scripts/smoke_m4_manifest.py.

## Fixed Workbench jobs

Open Run inspection on an eligible private, unscoped conversation. Select an administrator-approved workspace artifact and profile. Check the source hash, delivery revision or observation, image ID and transfer scope before recording the job. Download the bundle, verify its digest independently and run scripts/workbench_job_runner.py on the operator host. Import the signed result. The application rechecks access and the exact source on retrieval. Jobs never imply that the runner is online.

Build approved images from docker/workbench/Dockerfile with a reviewed base digest. Configure the signing public key and immutable image IDs on the service. Keep the signing private key on the operator host, outside the container. Run isolated renderers without network, with a read-only root, fixed non-root UID, bounded output, process, memory and time limits. Refuse mismatched images, paths, signatures and unverified controls.

- **CAP-03 and A-12** link a granted HTTPS read to independently approved HTML bytes in the same Run. Both URL lists and grants must remain current. The renderer processes sanitized static HTML offline. Redirects, scripts and arbitrary interactions are excluded. Check target, time, source hash, image, viewport and screenshot hash before handing off a generation-bound link. Newer reads invalidate stale elements and links. The screenshot does not establish functional success. See test_m4_browser_snapshot.py. A Docker host that denies Chromium sandbox namespaces blocks acceptance. Never disable browser isolation.
- **CAP-04** uses the export target and AGENTIC_COMPANY_WORKBENCH_EXPORT_IMAGE_ID. Install reportlab==4.4.10 on the operator host as well. The v2 profile binds the workspace Markdown delivery to the same Run, document revision and source-reference digest. It renders headings, lists, simple tables and literal code. PDF embeds Vera, supports its Latin repertoire and rejects unsupported characters. DOCX stores deterministic XML parts. No links or images are fetched. Regenerate a grant after a profile change. See test_m4_exports.py.
- **TOOL-03** uses the outline target and AGENTIC_COMPANY_WORKBENCH_OUTLINE_IMAGE_ID. The fixed document.outline argument extracts up to 512 headings outside triple-backtick fences from bounded UTF-8 input. Source text cannot supply command arguments. The runner and API compare exact content, line numbers and hash. See test_workbench_jobs.py.

## Networked tools

**TOOL-04** admits an administrator-classified, argument-free read under the exact Agent grant, server version, schema and catalog hash. Discovery annotations cannot authorize invocation. The stateless JSON protocol rejects session creation. An operator-approved isolated session, if configured, cannot silently replace the selected transport. Reject revoked grants, control characters, empty or oversized results and ambiguous responses. See test_mcp_registry.py and test_mcp_read_invocation.py.

**TOOL-05** uses draft.summary.set only for the reviewed Staging target. The compatible label payload field holds the summary value. The effect kind, target, payload and expected revision are part of approval. A separate summary credential and receipt namespace prevent mixing label and summary writes. A conditional PUT is followed by receipt and current-version reads. Unknown outcomes allow verification only. The test_external_operations.py service handles loopback HTTPS, disconnect, process death, conflict, unavailable credentials, stale targets and reviewer scope. No external provider is contacted.

## Reproduction boundaries

Run the named pytest files under apps/api/tests with development dependencies installed. Use the CI restricted-role rehearsals for actual database isolation. Keep the automated browser and signed fixture receipts distinct from hosted Docker execution. A passing fixture cannot establish an unavailable service gate. This change uses existing records and requires no schema migration.
