# Operations and recovery

## Find a failed or stalled service

Use `make local-status` or `make server-status` on the corresponding installation. Use `make server-logs SERVICE=api` for the server API, or set `SERVICE` to the affected worker. `make local-smoke` verifies the browser origin and its API path. `make server-smoke` checks the server HTTP and anonymous access boundaries.

In a Workspace, open **Settings → Access, audit and operations**. Compare the queued count, oldest work, running work, unknown outcomes and observation time. Capture the exact installation revision with `make server-report`. Store the report privately.

For an unknown model outcome, open **Run details** and check the provider-side record before dispatching again. A workspace administrator can follow **Review unresolved model requests** and reconcile usage against the provider receipt. Preserve the original outcome and record what was observed. [Model connection guide](MODEL_CONNECTIONS.md#request-and-inspect-one-reply)

In OIDC mode, **Workspace members** identifies your effective role and describes the role selected in the form. After updating a member, check the new role and corresponding audit entry. In **Security audit**, select **Filter by action** to query the recorded history for this workspace, or use **Load older events** to continue from the displayed page. **Search loaded events** searches fetched events by details such as actor, affected member and request ID.

**Export audit JSON** includes up to the 500 most recent events for the selected action. For a truncated page, select **Export older events** to download the next page for the same action. API and offline sink clients can send the last item ID as `after` on the next export, preserving the workspace and action. The file records the workspace, applied action, request ID and truncation status. Each page is a separate observation of the live audit table. The action filter applies to the export. Search text applies to the on-screen results. Each export is recorded in the workspace audit history. Keep exports private.

In OIDC mode, open **Account → Manage sessions** to see active browser sessions for your own account. Select **Revoke session** and confirm to sign out another browser on its next request. Use **Account → Sign out** for this browser. A start time can be unavailable for sessions created before this feature. Revocation ends an application session. If the identity provider still has an active sign-in, that browser may be able to sign in again through the provider.

## Back up and restore a server installation

Create a backup to a new private directory on the deployment host.

```sh
make server-backup BACKUP=/path/to/new/private-backup
make server-validate-backup BACKUP=/path/to/new/private-backup
```

The backup quiesces running and restarting application writers while it captures PostgreSQL and workspace files. Unpause or stop paused application services before taking a backup. Preserve its manifest with both archives. Store server configuration, credentials, and encryption keys separately with appropriate access. Test recovery on an isolated installation using the backed-up source and images, a fresh Compose project and empty volumes.

```sh
make server-restore ENV_FILE=.local/recovery.env BACKUP=/path/to/new/private-backup CONFIRM=RESTORE_EMPTY
```

Restore leaves application services stopped and revokes saved browser sessions. Review the restored configuration and credentials, apply the matching DB role grants when enabled, then run the follow-up health and access checks before opening the destination. Verify a sample of Workspace data and stored artifacts.

## Upgrade and roll back

Schedule a maintenance window and keep a validated backup. Use a clean checkout of the reviewed revision with a matching `AGENTIC_COMPANY_RELEASE`.

```sh
make server-doctor
make server-upgrade CONFIRM=UPGRADE_PRIVATE_SERVER
make server-smoke
```

If upgrade fails, the tool leaves application writers stopped and reports the backup location. Recover into an empty Compose project with the prior matching source, images, and backup. Review the recovered state before changing the browser destination.

For an incident, record the first observed time, version, affected scope and sanitized evidence. Use synthetic data in a public issue. The repository's **Security** tab describes how to submit a private report.


## M8 production operations contracts

See [M8 development status](plan/M8_IMPLEMENTATION_STATUS.md) and [Codex validation handoff](plan/CODEX_M8_HANDOFF.md). These are source-stage controls, not evidence that a production installation passed.

### Native admission and observations

The current hard limit is 64 outstanding model reservations per Workspace, serialized under its budget lock. Unknown outcomes retain the reservation and slot. The existing monetary/project limits and exact replay rules still apply. The model worker visits Workspaces in cyclic key order and preserves FIFO within a Workspace; this is a single-worker selection policy, not cluster-wide fairness. It does not impose a new hard limit on every non-model job or storage resource.

The scoped operations endpoint adds quota counts. The Run trace endpoint is `GET /api/workspaces/{workspace_id}/conversations/{conversation_id}/turns/{turn_id}/run/trace` with optional `run_id` for the authorized attempt lineage. It returns bounded state events, timings and exact model/tool receipt metadata without content bodies. Opt in to redacted route-template/status/latency/request-ID logs by setting `AGENTIC_COMPANY_HTTP_TELEMETRY_ENABLED=true` on the API process. No external collector is needed for DB-backed inspection. A send fence alone is not a provider receipt. Worker inventory is versioned; missing/stale observation and inconsistent reservations are distinct alerts. The operator runtime report validates missing and invalid active reservations, terminal outstanding reservations, and outstanding USD/Codex credit sums against both Workspace and Project counters. These read-only aggregate checks expose no scope identifiers. Unknown outcomes with a valid reserved balance stay visible without automatically releasing or charging that balance. A reservation status of PASS does not authenticate provider billing.

### Restore integrity and authority

After a restore, keep writers stopped. Use the matching application source and a read-only PostgreSQL credential from private configuration; mount the matching provider master key and current reviewed Skill trust policy. Run `python -m agentic_company.restore_integrity --expected-db-revision 0137_signed_skill_packages` in the configured API environment. The command uses a bounded repeatable-read inspection and outputs counts only. Missing scope constraints, invalid refs/releases/artifacts, wrong credential envelopes, current signature policy mismatch, retained sessions, enabled restored service grants or managed identity leases block the report. Resolve historical authority with the reviewed current IdP/DB policy and documented revocation procedure before starting any writer. This command never deletes records, activates a channel or claims live identity acceptance; even PASS requires independent current identity review. Roll back by validated backup restore to a matching isolated revision, not forced destructive downgrade.

### Scoped database and OIDC credentials

The opt-in Local database-role overlay expects its own disposable volume or an already migrated database. Local startup runs Alembic as the database owner before provisioning checkpoints and role grants. The restricted API starts with schema bootstrap disabled. With running application services, startup verifies the database is already at the candidate schema head. Stop the Local stack with `python3 scripts/deploy.py local down --env <env-file>` before applying a pending revision. Use a separate Compose project and volume to rehearse roles alongside an existing metadata-bootstrapped Local installation. An existing unversioned volume requires a separate data-preserving migration procedure.

### Local schema drift after a build change

The default Local profile creates missing PostgreSQL tables from application metadata. It cannot add columns to tables already on disk. A successful API health response on an older image can coexist with failing workspace reads. Newer API startup checks existing tables for missing columns before metadata bootstrap and reports the affected column names.

Preserve the existing installation and record the running image identities, recorded Alembic heads and process role. Compare the database schema with the packaged application using schema names and column definitions. For clean testing, use a separate Local project, database volume and loopback ports. Apply Alembic to the new database and provision the restricted roles before starting the API. Confirm that Home, Work and Assistant can read both empty and populated workspaces. This path was rehearsed on a disposable migrated fixture. [Verification and commands](acceptance/local-test-schema-drift.md).

Recovering existing workspace data is a separate maintenance operation. Keep a protected backup and validate restoration to an isolated copy. Establish the installed schema and migration lineage on that copy before choosing a data-preserving migration. An absent Alembic record and a mixed set of table versions require review of columns, constraints and data transformations before any stamp or upgrade.


Schedule downtime; keep the validated encrypted backup and old private secret versions separately. Stop application writers first. Inventory the selected Compose overlays and the exact installed role mapping, keeping the migration owner credential separate from all runtime roles. For a database role rotation, stage a fresh private operator directory with all thirteen 0600 files. Change only the intended credential. Never edit mounted files in place. Coordinate the new password on PostgreSQL with the corresponding owner-only role URL file (preserve expected role/host/database, encode URL credentials correctly). Never copy the migration owner URL into a worker file. Validate the complete private file set using the existing doctor/role configuration checks. Point the private environment at the new directory and prepare verified runtime copies with `server permissions` as described in [OPS-04](plan/OPS04_RECHECK.md). Recreate all services consuming the replaced directory with their new bind mounts after the maintenance operation; a restart alone may retain an old file inode. Verify actual scoped identities and denied cross-role writes before reopening. If a partial write or role mismatch occurs, keep writers stopped, restore matching old password and private file set, revalidate, then recreate; do not broaden privileges.

Rotate OIDC separately: coordinate an authorized IdP client-secret replacement, then use the existing `make server-set-secret SECRET=oidc_client_secret` interactive private-file path for the selected environment. Recreate the API with the updated file, verify current issuer/client/audience, browser login/logout and session revocation with a disposable account, and retire old recovery material only after successful rehearsal. If the IdP rejects the replacement, restore the matching authorized old secret or approved new version and keep access closed until the identity check succeeds. Never place secrets in shell arguments, public logs or Git.

### Execution isolation inventory

Keep preflight, actual execution, and independent signed QA receipts separate. The existing functional QA sandbox and Workbench runner define the allowed mounts, network restrictions, process/runtime and output limits; do not grant the host Docker socket to a model worker. Preflight reports only local Docker daemon capacity; for remote daemon storage inspect on the actual host, not from local paths. Never clean resources automatically based on preflight. Denial, kill/timeout cleanup and exact revision-bound QA receipt tests require real disposable containers and Codex evidence.

See [retention and audit policy](retention-policy.md), [signed Skill packages](SIGNED_SKILL_PACKAGES.md), and [provider credential lifecycle](MODEL_CONNECTIONS.md#credential-replacement-and-revocation).

## Integrated candidate operations

The [upgrade and recovery packet](UPGRADE_RELEASE_PACKET.md) identifies the required exact-source, image, schema, role, credential, backup and recovery evidence. Keep real deployment and promotion under separate owner authorization. The [final Codex handoff](plan/CODEX_FINAL_HANDOFF.md) assigns remaining implementation and isolated validation work.

The CI rehearsal starts two generated loopback server stacks with restricted PostgreSQL roles. For the same rehearsal on a local Docker host, use a clean checkout and a private report path.

```sh
python3.12 scripts/smoke_private_server.py --confirm DISPOSABLE_LOCAL --isolated-roles --capacity \
  --report .local/private-server-recovery.json
```

The receipt records exact source and image identities, backup and restored artifact hashes, recovery timing and bounded capacity measurements. Test secrets and backups remain in the private rehearsal directory. Live identity, TLS and model checks require their configured targets.

### Restored authority review (source change, validation pending)

The supported server restore path leaves writers stopped, revokes transient restored identities, disables restored service grants and creates a private per-project review marker. A partial restore remains blocked. Before starting any application writer, verify the restored source, schema, artifacts and provider envelope integrity offline; reconcile current IdP/manual membership, service permissions, queued work, unknown effects, routine consent and credentials. Disable automatic routine admission. Only after actual review, run `python3 scripts/deploy.py server restore-review --confirm REVIEW_RESTORED_<printed-marker-sha256>` using the exact restored release and Compose project. The acknowledgement does not certify live authority or release readiness. Do not bypass this fence via direct Compose commands or marker editing. See [Codex validation](plan/CODEX_PR108_HANDOFF.md).


## Diagnosing a blocked schema check

For a disposable Server rehearsal, inspect the private runtime-source.json or runtime-restored.json written at the failing stage. Record only the schema_probe outcome, deadline_seconds, elapsed_ms when attempted and exit_code when present. TIMEOUT means the Compose invocation exceeded the existing 15-second deadline. NONZERO_EXIT covers both Compose and application failures and alone cannot establish schema drift. OS_ERROR and CHECK_ERROR identify host or check failures. NOT_RUN means the local context guard prevented invocation. A failed check still blocks recovery.

Keep the first receipt before any independent read-only probe. Record source SHA, tree and image identity separately. Keep the checkout clean throughout a full isolated rerun following [OPS-04](plan/OPS04_RECHECK.md). A later successful probe cannot replace that run or establish what caused the [earlier local stop](acceptance/post-272-d37498b.md). Never publish raw command output or private paths.
