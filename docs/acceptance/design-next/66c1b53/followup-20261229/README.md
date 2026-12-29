# MASTER-P07 follow-up on current develop

Verified develop `1a9bf9f797a9b67be0ff63ca61d6a6fd7051de93`, tree `6c4b45f62b332baf6889ebb8fd5c483af995fe44`. The served document and each compiled entry asset matched the existing clean build byte for byte. The earlier PostgreSQL container was absent, so the follow-up used a fresh disposable SQLite bootstrap and a new pair of synthetic workspaces. This leaves the previous restricted PostgreSQL evidence scoped to its original run. [Build identity](identity.json)

## Accessibility

A private Xvfb display ran Chrome `158.0.8127.88` with its sandbox enabled, Orca `42.0`, AT-SPI and a Speech Dispatcher dummy module. Native X11 keyboard events drove the app at 390 by 740 CSS pixels. The first screen reader setup had no usable speech output for the page controls. The isolated Speech Dispatcher retry produced speech records for the drawer trigger, the close control, the command search and the result count. The browser focus assertions verified Tab, Shift+Tab, Escape and focus return. The dark run also selected the Assistant command and reached the draft composer by keyboard. Across both profiles, all 14 focus assertions passed and Orca produced 202 speech records. The captured speech records are actual Orca output. Audio intelligibility, user comprehension and participant acceptance require separate evidence.

[Assistive technology receipts](assistive-technology.json) · [Light Home capture](screenshots/orca-mobile-home.png) · [Dark Assistant capture](screenshots/orca-mobile-assistant.png) · [Probe launcher](fixtures/run_orca_probe.sh)

## Recovery and command feedback

- The exact 320 by 900 recovery sequence was repeated in both themes against the clean current build. All 32 selectors passed, including the archived Work return followed by Mission results. The earlier intermittent failure remains in its original receipt. It was not reproduced in this repeat. [Narrow recovery receipt](recovery.json)
- The current command menu still removes the unavailable command and denies navigation when a fresh capability check revokes it. The specific explanation disappears during the permissions refresh. The screenshot records the settled empty-results message while the dialog is still open, before Escape. The state transition remains in `apps/web/src/ui/CommandMenu.tsx` and `apps/web/src/Access.tsx`. Keep the denial associated with the current dialog selection across the refresh and clear it when the query, workspace or dialog changes. [Command receipt](command.json) · [Settled denial capture](screenshots/command-denial-before-escape.png)

## Hosted retry

On the earlier evidence head `c0a47f9160315255bdd594d4c2fe05ba5bbcd021`, the previously blocked isolated installation was rerun on December 29 and passed. All six CI jobs on that head now pass. [Third CI attempt](https://github.com/EA-Agentic/company/actions/runs/52079464628/attempts/3) · [Clean Local installation](https://github.com/EA-Agentic/company/actions/runs/52079464628/job/162348677775)

The formal ledger remains at four accepted source cards and one accepted gate. Q16 is partial because these assistive-technology runs cover a narrow workspace path. Broader Q17 work and Q18 participant sessions are pending. The app ran on synthetic data and made zero provider HTTP calls.
