# Previous identity and workspace labels remain in the shell after account replacement

**Card DSN-03-04.** Reproduced on the secured two-account fixture at 1366 by 768 in both themes. The affected data are shell labels. Previous Assistant conversation content was absent from the DOM and accessibility tree throughout the observed mismatch and retry states.

1. Open a saved Assistant thread under synthetic Editor A. Editor A belongs to the primary workspace and an additional workspace. Synthetic Editor B can access the primary workspace only.
2. Replace the disposable session in the same tab with Editor B, then trigger the application's permission recheck. The real session endpoint confirms Editor B and the UI displays “Session changed. Reload the workspace to continue.”
3. Inspect the sidebar and open the Workspace switcher. The old account display name is still visible. The switcher still offers the workspace available only to Editor A. The fixture verifies the stale workspace name is present in Chromium's accessibility tree.
4. A capabilities read for the stale workspace under Editor B returns HTTP 403. Reload the tab and open the switcher again. It shows the new identity and no longer offers the previous account's workspace.

**Expected.** Once the frontend knows the session identity changed, identity-bound shell labels and workspace results are withdrawn until the app has a directory loaded for the confirmed account.

**Observed cause.** [AccessProvider](https://github.com/EA-Agentic/company/blob/0b4333715cc234333c60bad79b79b5a2456aa718/apps/web/src/Access.tsx#L38) detects the mismatch and [withdraws its own children](https://github.com/EA-Agentic/company/blob/0b4333715cc234333c60bad79b79b5a2456aa718/apps/web/src/Access.tsx#L128). The outer [App shell](https://github.com/EA-Agentic/company/blob/0b4333715cc234333c60bad79b79b5a2456aa718/apps/web/src/App.tsx#L207) renders `WorkspaceSwitcher` and the previous account display name from its existing `auth` and `workspaces` state outside that provider. A full reload initializes those values from the new session. The source correction belongs at that identity boundary. Preserve the existing backend 403/404 decisions and the same-account Task recovery contract.

[Light](screenshots/identity-shell-light.png) · [Dark](screenshots/identity-shell-dark.png) · [Sanitized receipt](receipts/shell-scope.json)
