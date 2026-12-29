# DSN-11-02 session and focus follow-up

[PR #305 findings](../../acceptance/design-next/a4ab417/assistant-findings.md) · [Second build](../../acceptance/design-next/fa1f071/README.md)

Permission rechecks compare the authenticated session even for viewers and empty drafts. A failed check withdraws the mounted workspace through retries. A successful same-editor check can restore the previous textarea selection when focus has not moved elsewhere. No new storage or automatic submission is involved.

## Codex Local assignment

Fetch latest merged develop in a separate clean worktree. Record commit, tree and served asset hashes. Build the locked frontend and use fresh isolated Local and secured two-account fixtures. Follow [the previous retest](P07-DRAFT-REFRESH.md) with the probes from PR #305.

1. Repeat the 22 authority cases with both themes. Switch editors in the same tab with and without a draft, then switch to a viewer. On mismatch verify absence of the prior transcript, title, private history, draft, files and command dialog in the DOM and accessibility tree. Verify the old conversation read remains denied. Check failed and delayed retries, session expiry, sign-in and an explicit reload as the new user. Confirm that only freshly authorized data appears.
2. Repeat all 28 profiles. Enter multiline text, set a selection, attach a PNG and refresh permissions with the textarea focused. Before Tab, scroll, resize or refocus, check selection, exact text and bytes, button bounds and center hit testing after image decode. Confirm the old form is detached and the current one observed. Repeat while focus moves to another control. Never steal focus from that control.
3. Include 320x440, 390x440, 844x390, 390x360, 390x225, desktop and native 200% and 400% zoom. Verify transcript scrolling, attachment removal, Tab order, Home and Back, no writes and real Orca in both themes. Record first attempts, load timeouts and isolated repeats separately. Keep physical keyboard, IME and human acceptance separate.
4. Save sanitized results on an evidence PR against develop and monitor CI. Leave DSN-11-02 pending independent checks. Preserve the original database, volumes, credentials, historical evidence and USD 0.019815 reservation. No paid calls, sandbox relaxation, main promotion or production deployment.
