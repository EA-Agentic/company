# DSN-11-02 verification after PR #300

[Source finding and prior geometry](../../acceptance/design-next/cfffa4c/assistant-findings.md)

The previous thread effect sampled the form once. It could observe a missing or detached form when permissions changed or a saved conversation finished loading. The form ref now drives observer teardown and registration. The synthetic browser journey retains the first post-attachment assertion and then requires a replacement editor after permission refresh.

## Codex Local

Fetch the latest merged develop into a clean worktree. Record commit and tree, build locked Web assets and verify served bytes on an isolated loopback port. Preserve previous receipts. Use new output paths for every run.

1. Follow [the original verification assignment](P07-ASSISTANT-RETEST.md) and run the unchanged diagnostic commands from the source finding on the new build. Repeat each theme with a fresh browser, first with only 390x440 and then the full matrix. Record all failures including intermittent ones.
2. Check both the normal reload and same-identity permission refresh. Verify no protected form while access is absent. Confirm the current form is observed after remount. Attach, remove and reattach a PNG without refocusing or resizing to make the button visible. Check settled textarea and submit bounds, pointer hit tests, transcript scroll, Back, draft identity and unchanged write count.
3. Include 320x440 and 844x390. At 390x360, 390x225 and true zoom prioritize focus and keyboard reachability. Report software keyboard, IME and human sessions as untested unless performed.
4. Save sanitized results on a new evidence PR against develop. Keep DSN-11-02 pending independent revalidation. No paid calls, original database or volume changes, credential changes, reservation settlement, sandbox changes, main promotion or production deployment.
