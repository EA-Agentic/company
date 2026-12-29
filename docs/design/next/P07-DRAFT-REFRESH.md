# DSN-11-02 same-editor retest

Baseline [PR #302 findings](../../acceptance/design-next/cca3945/assistant-findings.md). Permission refresh still invalidates outstanding API reads. The in-memory Assistant draft has a separate session lifetime. A replacement editor may recover the same thread draft only after access and session checks. No browser storage or automatic submission is added.

## Codex Local assignment

Fetch the merged develop into an isolated worktree. Record commit, tree, versions and lockfiles. Build and verify the served entry assets on a fresh isolated loopback preview. Preserve old captures. Use synthetic data, new evidence directories and disposable credentials only.

1. Run the Web tests, production Assistant smoke and the retained probes linked above. Run both themes in clean browsers with the 390x440 focused repeat, full CSS matrix, real 200% and 400% zoom and current Local API. Recheck all 28 previously failing scenarios. Keep first-run outcomes and report any intermittent failures.
2. Enter a multiline draft and attach a PNG. Refresh access with the same identity and editing role. Verify that the old editor disappears, the replacement retains the exact text and attachment, and the original form is no longer observed. Verify pointer hit testing, Tab, removal, reattachment, transcript scrolling, Home and Back. Confirm zero submissions, uploads or model calls during refresh.
3. Exercise editor to viewer to editor, expired sessions, changed identity, Workspace and thread switching, archived scope, unavailable session endpoint, capability 403 and repeated refreshes with delayed responses. No draft may transfer to another user or workspace. Old responses must not restore prior authority. Check managed and Local sessions separately. Verify a pending save never retries automatically.
4. Run recovery, contrast and Orca checks. Record actual announcements separately from participant approval. Keep DSN-11-02 open until independently verified. Save sanitized receipts in a new evidence PR against develop and monitor CI.

Preserve the original database, volumes, credentials, historical evidence and USD 0.019815 reservation. No paid calls, main promotion, production deployment or sandbox changes.
