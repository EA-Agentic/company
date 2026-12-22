# M3 workspace and Agent Studio verification

[Integrated d37498b verification](post-272-d37498b.md) includes the pinned managed Keycloak pass and UX-22 automated recheck. Live model and independent usability evidence remain open.

[Integrated 5a0db1a verification](integrated-5a0db1a.md) includes UX-22, native Studio/membership and restricted PostgreSQL. Live model, the pinned Keycloak fixture and independent usability review remain open.

[PR #263](https://github.com/EA-Agentic/company/pull/263) adds five accepted cards to the [first twelve](m3-workspace.md). The tested checkout was [787fb476](https://github.com/EA-Agentic/company/commit/787fb476865ba6ef28392e3d2be674c6dfe540ed), tree `1e37e601827cc30a2d3828a24cbb8d669bc71fde`. The [hosted checks](https://github.com/EA-Agentic/company/actions/runs/50504426985) and the local receipts below describe this source. Later UX-22 changes require separate verification.

| Card | Verified behavior | Narrow view |
| --- | --- | --- |
| UX-18 | Scoped Studio drafts, revision and permission changes | [Draft](assets/m3-787fb476/draft-320-dark.png) |
| UX-20 | Private memory defaults, confirmation and skill comparison | [Memory](assets/m3-787fb476/memory-320-light.png) · [Skills](assets/m3-787fb476/skills-320-dark.png) |
| UX-21 | Settings navigation, access and operational recovery | [Operations](assets/m3-787fb476/operations-320-dark.png) |
| ORG-05 | Role changes, revocation, invitations and stale membership handling | [People](assets/m3-787fb476/people-320-light.png) |
| ORG-06 | Explicit test consent, current quote, one execution and settled result | [Test result](assets/m3-787fb476/native-320-dark.png) |

The production web build and [142 web tests](assets/m3-787fb476/web.txt) passed. The [API selections](assets/m3-787fb476/tests.json) passed 62 cases across the five cards. Browser coverage includes 24 Studio scenarios and six each for memory and skills, settings, membership and native tests. Shared native cases count once. The [ledger](../plan/progress.json) binds individual commands, views and evidence to the tested checkout.

Membership used disposable accounts and synthetic signed identity data. The [native Studio run](assets/m3-787fb476/native.json) used a real API, SQLite and ChatModelWorker with deterministic provider responses. It verified a missing model denial and checked that inspecting an existing result did not repeat the call. No external model or paid request was used.

Clients starting an Agent test must pass `expected_test_quote_sha256` from the current readiness response alongside the quoted revisions. Refresh readiness after a stale quote and ask the operator to confirm again. Ordinary conversations do not require this test field.

## UX-22 remains in progress

Run `python scripts/ux22_local.py --chrome /path/to/chromium` from a checkout with API, browser and web dependencies installed. The command builds the web app, creates a disposable team, and runs the Local regression suite, performance checks and visual capture. Review the report under `.local/ux-audit/ux22/`. The gallery contains 13 views at four widths in both themes. Captures alone do not measure usability.

Check browser Back with a selected Agent, the collapsed architecture section, workspace search, the unlink controls and the routine heading hierarchy. Retain the keyboard, permission, error, source revocation and no-write assertions when updating fixtures.

Before acceptance, bind the required release checks to one candidate. Record actual model, tool, worker and restart outcomes separately from intercepted fixtures. Observe representative users identifying the next action, completing a task and explaining the result. Record visual feedback separately. No human outcome or live approval has been inferred. GATE-03 still requires both UX-22 and [GATE-02](gate-02.md).

### Local accessibility review

The [UX-22 source](https://github.com/EA-Agentic/company/commit/fb44d22e3e6ba7a25c830677f7756372c32f9059) corrects the accessible names of project unlink and workspace search buttons and the heading levels for Routines. Browser Back now reopens the architecture section for a selected entity. The earlier desktop audit flagged workspace search until the final label change.

The corrected build passed the 32 catalog cases and ten keyboard journeys. Axe reported zero violations across 32 views at 390 and 1440 pixels. It could not resolve contrast for 11 elements in five views. A separate spot check compared computed text colors to the most common rendered background pixel with text fill hidden at those selectors in both themes. The lowest observed ratio was 5.70 to 1. This sampling does not establish contrast over every background pixel or replace human visual review. The synthetic review gallery is under `.local/ux-audit/ux1-35/index.html`.
