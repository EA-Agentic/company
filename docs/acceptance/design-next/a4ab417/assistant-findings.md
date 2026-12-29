# Assistant findings on a4ab417

## High severity: previous private transcript remains rendered after an identity change

1. Use the secured disposable fixture with two independently authorized synthetic editors. Open the first editor's saved Assistant thread, then type a multiline draft and insert a PNG.
2. In that same tab, replace the fixture session with the second editor's test session and trigger the application permissions-refresh event.
3. Observe that the real session endpoint returns the second identity and the UI displays “Session changed. Reload the workspace to continue.” The unsent draft and attachment disappear.
4. The first identity's saved transcript remains visible in both themes. Check that the corresponding conversation read under the second identity returns HTTP 404. Open the second editor's own thread and verify its composer is empty.

Expected outcome is that the previous identity's transcript and other private view state cease rendering when the identity check detects the change. The observed failure is in retained browser state. The API rejected the same read. This fixture uses synthetic saved messages and disposable sessions.

In [Access.tsx](https://github.com/EA-Agentic/company/blob/a4ab417242b499eabc389e2257cefcdacad7601e/apps/web/src/Access.tsx#L36), `readAccess` rejects the changed identity with a generic error. The refresh catch discards drafts and sets the denied flag only for an API 403 or 404. The view still renders children for an ordinary unmanaged session when access is empty. [ConversationsPanel.tsx](https://github.com/EA-Agentic/company/blob/a4ab417242b499eabc389e2257cefcdacad7601e/apps/web/src/ConversationsPanel.tsx#L57) retains the selected conversation and loaded messages. The route-scoped clearing in `loadTargetConversation` is not triggered by this failed same-route identity recheck. The corrective boundary is to withdraw mounted private view state when the session is known to have changed and restore content only for a newly confirmed identity. Preserve the existing same-editor draft recovery and server-side authorization.

[Light evidence](screenshots/identity-stale-transcript-light.png) · [Dark evidence](screenshots/identity-stale-transcript-dark.png) · [Authority cases](receipts/secured-authority.json)

## Medium severity: Save leaves the pointer viewport after same-editor remount

Enter a multiline draft and PNG at 390 by 440 on the real Local preview. With the textarea focused, refresh access under the same identity and editing role. Wait for the replacement form and decoded PNG. Before pressing any key or scrolling, the Save button no longer has a pointer hit target. The form lost its active textarea on remount. Keyboard focus can reach Save, at which point the panel scrolls and the button becomes hittable.

| 390 by 440 light, repeat 1 | Save top and bottom (CSS px) | Pointer hits Save |
| --- | --- | --- |
| Focused with PNG before refresh | 386.47–426.47 | Yes |
| Restored draft after refresh | 549.47–589.47 | No |
| Save reached with Tab | 386.47–426.47 | Yes |

All 28 resolved profiles retained their drafts and exact PNG bytes. The pointer center missed the button immediately after restoration in 24 of those profiles. This finding is separate from the original clipping on initial attachment insertion, which passed the retained probes. The narrow fitting code in [ConversationsPanel.tsx](https://github.com/EA-Agentic/company/blob/a4ab417242b499eabc389e2257cefcdacad7601e/apps/web/src/ConversationsPanel.tsx#L424) only scrolls for a focused control inside the current composer. Use managed focus/scroll restoration after confirmed same-identity remount, and preserve keyboard and assistive-technology focus semantics. Recheck pointer availability before performing manual keyboard recovery.

[Light with PNG before refresh](screenshots/390x440-light.png) · [Light after refresh](screenshots/390x440-light-restored.png) · [Dark after refresh](screenshots/390x440-dark-restored.png) · [Measured profiles](receipts/draft-refresh-first.json) · [Isolated reruns](receipts/draft-refresh-retries.json)
