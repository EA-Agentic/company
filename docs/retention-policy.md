# Native retention and audit durability policy

No installation-wide expiration period is inferred from data age. Operators define retention under their organization's requirements.

| Record | Current lifecycle | Physical removal |
|---|---|---|
| Managed artifacts | Owner-scoped preview, reversible private text archive and separate revocation tombstones | Not enabled by this policy |
| Knowledge, Skills, configuration and release revisions | Existing immutable provenance and scoped access rules | Never removed by this policy |
| Model Runs, reservations and effects | Keep charge/evidence history; unresolved effects retain authority and reserved capacity | Never removed by this policy |
| Security audit | Authoritative DB and optional redacted bounded export | No automatic deletion |
| Backup and external copies | Separate private operator retention and recovery policy | Independent lifecycle; revocation does not erase backups |

The admin-only GET `/api/workspaces/{workspace_id}/operations/retention-preview?older_than_days=90` returns count and bytes for artifacts belonging to the current principal in that Workspace. The age is an explicit selection, not an expiration policy (1–3650 days). The default response contains no artifact IDs and confirms zero reclaimable bytes. A preview is not permission to delete or export any artifact. The existing per-artifact authorization still governs revoke/download.

To prepare an explicit private archive, an administrator can supply repeated `artifact_id` query parameters for up to 16 distinct already-known artifacts on the same endpoint. The service rechecks current owner, Workspace, age, artifact integrity and document origin for every selection; no entries from another owner are returned, even when shared in the Workspace. The response includes an exact manifest digest and the ordinary scoped download references but does not contain content or grant future access. The operator retrieves each file only through its normal reauthorized download route, verifies its size and SHA-256, and manages the resulting external copy under a separately reviewed retention policy. A revoked artifact, stale origin or inaccessible document cannot be included.

## Archive or restore one unused private upload

In Settings, open Operations and recovery, then Archive or restore a private text upload. Enter the exact artifact UUID and the minimum age in days. Preserve that UUID for recovery. Review the filename, size, digest and generation before confirming. Archiving disables ordinary downloads and keeps the bytes. To restore private access, enter the same UUID, obtain a new review and confirm the restore. The age threshold only limits archiving. A revoked file cannot be restored through this feature.

Only a current Workspace administrator who also owns the private text/plain upload may act. The service rejects retained references from knowledge, imports, work reports, documents, routines, work discussions, Workbench, attachments, contract records, model calls, model references and configuration releases. Even a possible match in serialized metadata can block a change. Resolve uncertain cases by inspecting the owning domain. Never delete rows manually.

GET `/api/workspaces/{workspace_id}/operations/retention/{artifact_id}?older_than_days=90` returns the exact review. POST to the same path with a new UUID `request_id`, the displayed `confirm_action`, the same `older_than_days` and the digest as `expected_review_sha256`. Current authority, artifact integrity and references are rechecked under the Workspace and artifact locks. Replaying an identical request reports its original event and current status. A stale decision cannot overwrite a later generation. Retain receipts and content together in backups. The API may insert and read these events but cannot update or delete them. Downgrade refuses to discard retained history. There is no bulk cleanup, physical purge, backup expiration or external deletion.

## Audit delivery

Use the current Workspace-admin audit export with `redacted: true` for the optional local sink (maximum 500 events and 512 KiB canonical envelope). Keep the exact export privately, and run `python3 scripts/store_audit_export.py --source /private/export.json --destination /private/audit-spool --workspace-id <workspace-uuid>` with a pre-existing owner-only spool directory. The tool verifies scope and SHA-256, writes a private digest-named file atomically and accepts exact repeat delivery. An integrity digest is not a signature. The DB remains authoritative if the sink fails. A truncated page has older matching events. Version 2 redacted exports bind the requested `after` value and the returned `next_cursor` to the canonical digest and the ordered page. Persist the verified page before requesting another export with the same workspace and action using `next_cursor` as `after`. A terminal page has no continuation. Historical version 1 pages remain verifiable and storable but do not authorize a recovered cursor.

The operator may recover the exact checkpoint from a durable version 2 page using
`python3 scripts/store_audit_export.py --resume-digest <stored-sha256> --destination /private/audit-spool --workspace-id <workspace-uuid>`.
This verifies the digest, private permissions and workspace again. The sink reports the filter and next cursor only after atomic publication and flushing; the source page remains available to retry if the spool is unavailable or locked. A crashed writer may leave a private staging file but cannot leave a published page permanently tied to that staging file. The digest does not prove provider delivery or authenticate an untrusted export. No remote delivery or automatic retention deletion is enabled.

### Verify an offline copy

Save just the reviewed `archive.manifest` object as `manifest.json` in a private directory. Preserve the separately reviewed `archive.manifest_sha256`. Download each approved item through its current authorized route into the same directory using its canonical artifact UUID as the filename. Use mode 0600 for files. Run `python3 scripts/verify_retention_archive.py --directory /private/archive --workspace-id <workspace-uuid> --expected-sha256 <reviewed-digest>`. The tool reads only listed UUIDs, checks byte counts and SHA-256 and reports aggregate totals. It ignores unrelated directory contents and never visits download links. The offline result cannot establish current permission, backup recovery, or authority to purge.
