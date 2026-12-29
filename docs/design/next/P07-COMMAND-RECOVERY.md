# DSN-03-05 command denial recovery

[Finding on 1a9bf9f](../../acceptance/design-next/66c1b53/followup-20261229/README.md) · [Evidence PR #295](https://github.com/EA-Agentic/company/pull/295)

Capability refresh cleared the alert emitted by the selection check. Separate pending check cancellation from alert reset. The alert belongs to the current workspace and dialog session. Editing the query or retrying clears it. Permission checks and server authority stay unchanged.

## Codex Local verification

Use a clean worktree at the latest merged develop. Record SHA and tree. Build the web app and verify the isolated preview assets. Run the workspace recovery browser suite. Repeat the original command fixture with synthetic data in both themes and with Orca.

1. Open the menu with Ctrl+K and search for Create a task as an editor.
2. Switch the fixture to viewer without notifying the client. Press Enter.
3. Wait for refreshed results. Check that the task option disappears, navigation and writes never occur, focus stays in search and the denial remains visible. Record actual speech for the alert and result count.
4. Edit the query, close with Escape and reopen. Check focus return, alert reset and viewer filtering. Repeat with pointer selection and check that switching workspaces never carries an old error.
5. Attach sanitized evidence and the exact build identity in a PR to develop. Keep the prior failure on record until independently retested. Report remaining human checks separately.

Preserve original data, credentials, volumes, historical evidence and the USD 0.019815 reservation. No paid calls, production deployment or main promotion.
