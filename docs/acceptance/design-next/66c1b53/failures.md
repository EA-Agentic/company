# MASTER-P07 follow-up findings

The result classifications are scoped to `66c1b5379ce03d9cf7447fa1032f40b01511e416`. The app uses synthetic data throughout. Failures and unrun conditions are retained separately in [checks](checks.json).

## G03 command denial disappears after a capability refresh

This is a user-facing feedback defect. No unauthorized navigation occurred. Select an initially available command that requires authority, let the capability request remain pending, then return a newly denied capability. Wait for the permissions refresh. The command disappears and Escape still closes the menu and restores focus. The specific explanation should remain visible while the menu and query are current. The settled dialog falls through to the generic empty-results message instead.

`apps/web/src/ui/CommandMenu.tsx` sets the denial in `choose()` then dispatches the permissions refresh. `apps/web/src/Access.tsx` replaces the access snapshot. The command menu effect keyed on `access` clears the denial while the dialog is still open. Keep the error associated with the current workspace, search and selection across that refresh. Continue invalidating outstanding selections and rechecking authorization.

- [Browser assertion and receipt](interactions.json)
- [Settled mobile capture](screenshots/interaction-commands.png)
- [Fixture reproduction](fixtures/interaction_checks.py)

## Fixture and environment limits

- The original matrix matched the hidden text “5000 characters left” with its broad `500` regex. A separate diagnostic identified that match and found zero HTTP 5xx responses on four repeated reads. The corrected probe still checks exact failure text and separately counts real HTTP 5xx responses. The initial 23 false failure observations remain in [matrix history](matrix-history.json).
- The original recovery runner rejected `GET /api/workspaces/{workspace}/work-inbox?owner=agent&include_summary=true` after returning from Team. The isolated retry allows this exact GET, filters the fixture by the existing agent-owner field and retains all browser assertions and origin restrictions. [Recovery retry fixture](fixtures/recovery_fixture.py)
- The original Overview helper expected “Create a task manually” on empty Home. The shipped button is “Create a task”. Its replacement coverage is in the real service journey and intercepted recovery, with the original helper exit retained.
- The standalone responsive helper lacks a Mission document-list fixture. The primary browser matrix and native zoom receipts provide scoped replacement evidence. The original helper exit remains.
- Early Native Studio runs reached the profile but timed out waiting for the configured quote or the expected unconfigured blocker. The successful repeat waited explicitly for preparation readiness and recorded the sanitized route sequence. Six configured and unbound profiles reached the original assertions with deterministic in-process responses and no provider HTTP requests. The earlier visibility timeouts remain recorded. [Native Studio repeat](studio-readiness.json)
- The first full Memory helper failed when the retained revision heading had not appeared after keyboard confirmation. The fixture retry waits for the confirmation control to be enabled and captures the exact consolidation response. All six profiles passed on the frozen source, with one successful HTTP 200 response per current confirmation, stale confirmation rejected and the retired record unavailable. [Memory repeat](memory-readiness.json)
- The first Local SQLite journey startup timed out while reading the Node version, and the next attempt did not start its disposable API in time. Later dispositions are shown separately in [the check receipt](checks.json).
- Bundled Chromium and the extension download were unavailable. Real Chrome zoom was recovered with native keyboard input on an isolated Xvfb display. The CSS viewport and exact 2× and 4× device scale readings were verified without pinch zoom or CSS scaling.
- The lab run flagged the 80-node graph against a 200 ms threshold. The trace observed 232 ms under local load. [Performance receipt](performance.json)
- No genuine assistive-technology session, owner acceptance, representative participant session or real IME composition was observed. Keyboard automation, axe and synthetic composition events provide partial coverage.

No production code was changed here. The original database and existing reservation were outside the fixture boundary.

## Recovery repeat and preview reactivation

- The adjusted recovery runner reached 157 passes. At 320 by 900 in light mode, Mission results showed the workspace section error boundary once after the archived Work scenario. No unexpected fixture request or uncaught page error was recorded. The recovery suite stopped at that assertion and left two cases unrun. Two directed repeats of the same Mission selector at 320 px passed from clean pages. Two 390 px directed reads passed as well. This intermittent full-journey observation remains open pending an exact repeat with browser error-boundary instrumentation. [Narrow Mission and Work probes](topline.json)
- When resuming the paused preview, Docker assigned the existing verification container a new loopback port. The stale disposable connection returned HTTP 500 on the workspace directory. The server traceback ended in TCP connection refusal to the former port. Rebinding the private fixture configuration to Docker's actual mapping restored the same workspace data and the exact build. The injected Home failure and recovery then passed. This is separate from the original Local workspace defects. [Disconnected attempt](matrix-disconnected.json)
- The repeated performance probe measured 136 ms on graph-80 and 32 ms on roster-500. Both were within the same local targets. The first graph measurement remains in its original receipt. These lab measurements do not supply field Core Web Vitals. [Performance repeat](performance-retry.json)

## First hosted attempt

The first evidence head `ce9a10d64c2675dc016eb0646ac19d17a9cab353` passed the Documentation, Web and Clean Local installation jobs. Its PostgreSQL job stopped before the tests because the registry rejected both attempts to fetch the pinned image with `toomanyrequests: Data limit exceeded`. The restricted local PostgreSQL selection is separate evidence. [Hosted PostgreSQL log](https://github.com/EA-Agentic/company/actions/runs/52078630172/job/161029820096)
