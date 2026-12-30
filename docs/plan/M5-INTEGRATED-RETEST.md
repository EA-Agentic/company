# M0 through M5 integrated Codex Local assignment

Run once after the development batch merges. Use the actual merged develop commit and tree. The canonical [roadmap](PROGRAM_ROADMAP.md), [M5 scope](ECOSYSTEM_EXTENSION.md), [independent queue](INDEPENDENT-M3-M8.md) and existing acceptance records remain authoritative. Do not equate source coverage with acceptance.

## Source changes

- M3 UX-22 roster pagination and scoped reporting. Verify keyboard navigation after filters and missing managers.
- M4 CAP-03 and A-12. Verify observation identity in the Workbench panel against the job, Run, source, manifest, signed receipt, PNG and generation. A screenshot cannot attest to functional correctness.
- M5 E-VER-06/07/08. Check model and MCP publications, current references and retired knowledge or memory. Multi-conflict target staging changes the local draft only. Check that unrelated paths survive and stale branches cannot merge.
- E-MR-01/02. In Settings open an exact change and load its discussion. Editors can post up to 100 comments on an open or approved change. A linked Task uses current discussion access. Verify missing, cross-workspace and revoked Project links hide the entire linked comment. Replay an identical request, then change its payload. Check independent review and release publisher separation including contract authors. Comments have no approval, merge or model authority.
- E-REL-01/02 and E-UX-01/02. Check immutable release details, pagination beyond 64 releases with tied timestamps, revoked publication, stale channel generation and replacement of runtime preview or receipt. Exercise rollback on isolated advisory Skills only. Verify historical Run pins remain unchanged.
- E-GIT-01/02. Export a manifest, use the existing offline Git bridge, then preview the resulting object proof in Settings. Verify source commit, path and manifest. Exercise an unprotected branch, invalid proof, changed head, protected target and conflicting import. No network push or implicit deployment.
- E-GATE-02. Record the complete commit, change, independent decision, release and rollback chain on the same candidate. Retain unmet dependencies. Never infer a human decision from Local confirmation.

## Execution

1. Preserve existing work. Fetch origin/develop in a new clean worktree. Record commit, tree, environment, tool versions and lockfile hashes. Record the exact source before adding evidence.
2. Use synthetic data only. Rehearse Alembic 0150 to 0151, restricted-role provisioning, empty downgrade, non-empty refusal and restore in disposable SQLite and PostgreSQL. Reapply the API grants for the new table after upgrade. Verify API SELECT and INSERT only and no worker access. Never downgrade a populated system.
3. Run the full repository CI equivalents including API, scripts, frontend tests and build, browser journeys, isolated install, PostgreSQL roles, recovery and documentation. Verify preview assets against the build. Follow [M5 cases](CODEX_M5_HANDOFF.md) on the current tree. Include M0–M2 regression paths and M3/M4 cases above. Record exact attempts, skips and infrastructure failures. Do not weaken Chromium sandbox controls.
4. Include the [Assistant session retest](../design/next/P07-SESSION-RETEST.md) in this same pass. Check keyboard, real zoom, both themes, narrow screens and Orca. Record participant and external-provider evidence separately.
5. Produce one consolidated report with M0–M5 card dispositions, P07 observations, reproducible defects, URLs and logs. Commit sanitized evidence to an evidence-only branch and open a PR against develop. Monitor CI. Do not merge evidence, promote main or deploy.

Keep the original database, volumes, credentials, historical evidence and USD 0.019815 reservation intact. No paid calls, live external effects, production work, or changes to original data. Keep GATE-02 and CAP-03 blocked without the required evidence.

## Scope boundaries

This batch does not add a general policy editor, a production activation mechanism or grant restoration. The current supported runtime is explicitly isolated and limited to compatible advisory Skills. Unsupported kinds, private sources and admin-only policy definitions must remain unavailable. Broader runtime coverage, owner rules and human acceptance must be tracked separately. Revert application changes through a reviewed branch. Preserve any recorded comments and the additive storage until a separately reviewed migration is available.

## DSN-03-04 follow-up after #309

Keep the [0b43337 observations](../acceptance/design-next/0b43337/shell-identity-finding.md) as historical evidence. Repeat the two-account case on the final integrated tree. Do not copy the old probe's expectation of visible stale labels. On shared access, viewer change and 403 or 404 for the original workspace, check that the old account name, workspace names, command menu, project shortcuts and transcript are absent in the DOM and accessibility tree after the identity mismatch. Check the browser title. Try a failed retry, an overlapping retry, return to the original account and reload explicitly as the new account. Only a fresh directory may reappear. Verify the prior workspace still returns 403 to the new account.

Separately exercise expired-session recovery. Keep the dialog visible and the underlying workspace out of view when reauthentication returns another account. Returning as the original account must preserve the unsaved Task and uncertain request identity. Run the existing 22 manual scenarios and the 28 Assistant profiles. Record both themes, keyboard and Orca. Keep human decisions and sandbox limitations explicit. Include these results in the single integrated report.

## M5 operator restrictions and runtime restoration

Optional server setting `AGENTIC_COMPANY_CONFIG_APPROVALS` is a JSON object keyed by canonical Workspace UUID. Omit the variable to retain existing authorization. Configure identical values on every API process outside the configuration repository and roll out consistently before enabling writes. Never include credentials. Example with synthetic principal IDs:

```json
{"12345678-1234-4123-8123-123456789abc":{"skill/*":["reviewer-a","reviewer-b"],"skill/editor":["reviewer-b"],"publish":["publisher-c"],"sandbox":["admin-d"],"staging":["admin-e"],"activate":["admin-e"]}}
```

Resource keys use the native resource kind and exact resource ID or a whole-kind wildcard. Use the actual authenticated principal IDs. Matching rules intersect across changed paths, including deletions. A single independent reviewer must satisfy all applicable lists. Split changes with no common reviewer. Existing role, contributor, project and evaluation rules remain in force. Local confirmation cannot satisfy configured owner rules. Malformed configuration blocks policy checks. Absent keys impose no additional restrictions.

The publisher list is checked at publication and again when a release is selected or activated. Removing a publisher may prevent future rollback to their release. Selection and activation lists limit the respective operations. These restrictions do not grant roles, change existing Runs or revoke active pointers. Restore the last reviewed server setting to undo a policy configuration change.

In a disposable secured workspace test accepted, denied and removed owners, changed rules between review and merge, publisher removal before activation, unauthorized channel selection and restoration with the latest allowed release. Check current Skill digests, prior applied generation, repeated no-op and independent pointer drift. Preview again after a concurrent pointer update. Verify no partial activation and unchanged historical Run pins. Browser inspection is still required. Keep production and original credentials untouched.
