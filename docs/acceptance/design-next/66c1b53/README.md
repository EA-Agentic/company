# MASTER-P07 integrated candidate verification

The frozen candidate is `66c1b5379ce03d9cf7447fa1032f40b01511e416`, tree `a4bf1575e7de935e2d0c13f352839ddb3754d420`. The branch history contains the integrated commits from [#291](https://github.com/EA-Agentic/company/pull/291), [#292](https://github.com/EA-Agentic/company/pull/292) and [#293](https://github.com/EA-Agentic/company/pull/293). The frozen browser and PostgreSQL measurements below refer to that source. Develop subsequently advanced through [#294](https://github.com/EA-Agentic/company/pull/294). Any separate verification of #294 has its own source and tree.

The production React build ran against disposable PostgreSQL restricted roles at `0150_retention_events`. HTTP HTML and both entry assets matched content hashes on disk. The populated fixture had two Tasks and one Assistant thread. The empty fixture had zero of each. The archived fixture rendered Home and Assistant in both themes and rejected the targeted write with HTTP 409. [Build and readback receipt](identity.json)

- [Home preview](http://localhost:5173/workspaces/e0b870d0-a86a-4809-ba26-75fdf640d48e/overview)
- [Assistant preview](http://localhost:5173/workspaces/e0b870d0-a86a-4809-ba26-75fdf640d48e/assistant)
- [Empty preview](http://localhost:5173/workspaces/850fda45-1a50-4ad9-9f2d-e593c2e5ddb1/overview)

## Drawer measurements

| Measurement | Historical e47ca8b | Integrated 66c1b53 |
| --- | ---: | ---: |
| Profiles passing | 10/16 | 16/16 |
| Clipped focus outlines | 16/224 | 0/224 |
| Outlines below contrast threshold | 0/224 | 0/224 |
| Escape and focus return | 16/16 | 16/16 |
| Clipped outlines at actual 200% zoom, across both themes | 6 | 0 |
| Clipped outlines at actual 400% zoom, across both themes | 6 | 0 |

Current Chrome `158.0.8127.88` was driven with keyboard shortcuts on an isolated Xvfb display. The browser reported the expected 2× and 4× device scale with visual viewport scale of 1. Home, Assistant and Work passed all 12 actual-zoom cases in both themes. The navigation contrast probe measured 78 of 78 passing outlines. The geometry probe covers keyboard direction, Escape, focus return, forced colors and text spacing for the stated profiles.

[Before and after counts](drawer-comparison.json) · [Per-control geometry](drawer-geometry.json) · [Navigation contrast](navigation-contrast.json) · [Home, Work and Assistant zoom](actual-zoom.json)

## Executed suites

| Selection | Observed outcome |
| --- | --- |
| Frozen Web suite and production build | 149 passed, no skips. Build passed. |
| Focused Assistant, intake and offline Workbench API suite on SQLite | 16 passed, no skips. |
| Restricted PostgreSQL roles, migration, concurrency and recovery | 66 passed, no skips. |
| Repository script suite | 356 passed, 101 subtests passed, two environment-gated skips. Both skipped cases passed independently with the required Docker and empty PostgreSQL fixtures. |
| Deterministic Local API browser journeys | 21 passed after two earlier setup failures. |
| Recovery browser journeys after the exact fixture correction | 157 passed, one failed and two unrun. Eight directed Mission and Work probes passed separately. |
| Settled route matrix | 241 passed after correcting the broad failure-text match and recovering the isolated preview binding. |
| Scoped Home and Assistant coverage | 22 passed. Four separate live-service archived reads passed. |
| Exact private Memory consolidation | Six passed through the real disposable SQLite service after the readiness repeat. |
| Native Studio configured and unbound scenarios | Six passed with deterministic transport and explicit readiness waits. Earlier browser timeouts remain recorded. |
| #293 focused interactions | Nine passed and one failed. |
| Automated accessibility | 16 views at each of 390 and 1440 px, no axe violations, three incomplete axe evaluations and ten automated keyboard journeys. |

The subsequent develop build `1a9bf9f797a9b67be0ff63ca61d6a6fd7051de93` passed 152 Web tests, 25 preview checks and 21 SQLite browser journeys including the updated history controls. Its HTML and entry assets were verified separately on loopback 5189. [Descendant receipt](develop-followup.json) · [Latest Home preview](http://localhost:5189/workspaces/e0b870d0-a86a-4809-ba26-75fdf640d48e/overview)

## Scope and status

- [64 card and 12 gate dispositions](dispositions.json) list the actual criterion text, tested scope and outstanding prerequisites.
- [32 screen contracts](screens.json) and [16 journey contracts](journeys.json) distinguish scoped coverage from unrun subflows.
- [Commands, counts and execution limits](checks.json) separate successful cases, failed assertions, skipped suites and retry results.
- [Failures and corrective handoff](failures.md) preserve observed defects and fixture or infrastructure findings.
- [Image hashes](screenshots.json) bind current screen captures to the frozen candidate.

The G00 baseline remains accepted. G01 is partial. G02–G11 have independently verified subsets and remain blocked by gate dependencies. Formal progress remains four of 64 cards (6.25%) and one of 12 gates (8.33%). The separate 171-card program remains at 100 accepted (58.5%). These browser runs record no owner visual acceptance, no real assistive-technology session and no representative participant findings.

## Home and Assistant

The real restricted API matrix passed 36 combinations of populated or empty Home, Work and Assistant across three widths and two themes. A separate injected Home read failure verified that a failed read is distinguishable from an empty list and can recover through keyboard retry. Intercepted journeys exercised Home-to-Assistant text, an image and a Project, uncertain submission handling and return navigation. All four 390 px focus measurements in the handoff receipt found all nine sampled outline points visible. Mixed-direction content and 101 / 100 / 1 / 0 remaining-character thresholds were checked in both themes. No HTTP provider request was made.

- [Desktop Home](screenshots/service-populated-overview-light-1366.png) · [Mobile Home](screenshots/service-populated-overview-dark-390.png)
- [Desktop Assistant](screenshots/service-populated-assistant-light-1366.png) · [Mobile handoff with image](screenshots/followup-handoff-dark-390x844-draft.png)
- [Mobile Work](screenshots/service-populated-tasks-dark-390.png) · [Mobile empty Home](screenshots/service-empty-overview-light-390.png)
- [Drawer at 200%](screenshots/drawer-zoom-200-light-683.png) · [Drawer at 400%](screenshots/drawer-zoom-400-dark-320.png)

[Full render matrix](matrix.json) · [Previous matrix results and diagnosis](matrix-history.json) · [Home and Assistant evidence](home-assistant.json) · [#293 focused interaction checks](interactions.json)

## Reproduction

From a clean checkout of the frozen source, apply the disposable role and preview setup from [P07 Integrated](../../../design/next/P07-INTEGRATED.md). Use Node `24.21.0`, Python `3.12.14` and Playwright `1.62.0`. Use a private temporary output directory and a loopback-only preview. Enable no external model connection.

```sh
export PYTHONPATH=apps/api:apps/api/tests:scripts
npm --prefix apps/web ci
npm --prefix apps/web test
VITE_AGENTIC_COMPANY_REVISION="$(git rev-parse HEAD)" npm --prefix apps/web run build
python docs/acceptance/design-next/44d7e22/baseline.py
python scripts/smoke_navigation_contrast.py --chrome /usr/bin/google-chrome --report "$OUT/navigation-contrast.json"
python scripts/smoke_workspace_journeys_browser.py --chrome /usr/bin/google-chrome --port 5552 --output "$OUT/integration"
python scripts/smoke_evaluation_drafts.py --chrome /usr/bin/google-chrome
```

The [interaction fixture](fixtures/interaction_checks.py) and [native zoom fixture](fixtures/native_zoom.py) supplement the repository commands. The native zoom probe uses the installed Chrome, Xvfb and XDoTool. The PostgreSQL selection covered 65 bootstrap and restricted-role cases, plus one explicit non-bootstrap concurrency test exercising 24 requests, scope enforcement, restart and persistence. The fixture PostgreSQL container image ID was `sha256:fa7e2700e906190f900a3c9d47e87f9032cfa38b60d9ac25129a357f85c2da8c`.

The original Local service and data, provider credentials and the USD 0.019815 reservation remained outside the test boundary. No production deployment or main promotion occurred.
