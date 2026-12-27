# Home and Assistant follow-up · 27 December 2026

[Findings from PR 287](../8f757af/README.md) at develop c2beea311f07bcfbf5b09f69590a71e38f1a9dce. Codex used synthetic intercepted reads on Linux with Playwright 1.62 and Chromium 138.0.7204.0 at 100% zoom. [Measurements and hashes](results.json) identify the browser assets and the tested tree. No API, permission, model, database or palette changes.

## P07-F01 · PASS on the scoped keyboard path

Home → two-line draft → choose Project → attach PNG → continue → Review agents via Enter → Back. The old check allowed one visible point. Replayed the [original fixture](../8f757af/fixtures/home_assistant.py) with the installed browser path and required all nine sampled points. At 390 × 844, both themes exposed 6/9 points at y=92 before the correction. Scroll margin alone and nearest scrolling left the top hidden. The new draft handler measures the tabs and outline after focus and centers only an obscured field. Both themes now expose 9/9 at y=359. The 1366 × 768, 320 × 740 and 390 × 440 cases retained 9/9. Across the 22 scoped checks, 20 passed before and 22 after. The initial local regression helper needed a missing Playwright import. Only the corrected helper counts for the ring check.

The [recovery suite](https://github.com/EA-Agentic/company/blob/4b9181e2995d7426e2d32ca5f1052bf7160fb7a7/scripts/smoke_workspace_recovery_browser.py) now exercises 390 × 844 during the existing handoff in both themes. It checks all points, the full vertical ring against the sticky tabs and viewport, and draft, Project and attachment continuity. The focused run passed both themes. The original geometry replay and Web build used local 54e2eeab37c51802131059982d73dde28393e277. Only the test import changed for local 4b73b196962252e3186c18086e73f2bcacc83ac0, identical in tree to GitHub 4b9181e2995d7426e2d32ca5f1052bf7160fb7a7. Web tests passed 147/147. Six separate Assistant browser scenarios passed.

## P07-F02 · PASS on the scoped example path

An empty draft takes the example. With existing text, the visible status explains which example was skipped and how to use it. The field retains focus and content. Editing resets the help. The regression checks this with Enter before transferring the draft.

| Theme | Home status | Assistant focus |
| --- | --- | --- |
| Light | [Home](home-light.png) | [Assistant](assistant-light.png) |
| Dark | [Home](home-dark.png) | [Assistant](assistant-dark.png) |

## P07-F03 · PASS for documented color pairs

Updated six dark and two light entries in DESIGN.md. Run python docs/acceptance/design-next/4b9181e/check_palette.py from the repository root. All 28 declared entries matched ui/tokens.css. This comparison does not certify contrast.

## Codex Local continuation

Use the latest clean develop containing this receipt. Follow [P07-LOCAL](../../../design/next/P07-LOCAL.md) and preserve the original database and previous receipts. Build once from the lockfile. Verify the served HTML and entry assets against that build. Run the palette check, Web tests, workspace recovery and Assistant browser suites on disposable fixtures. Recheck F01 and F02 using keyboard, both themes, true zoom, the original project and image path and a short viewport. Capture the full outline and status, including reset and Back. Check access loss and uncertain writes without replay.

Resume G01 Q16–18 with real assistive technology and participant evidence where available. Continue independent checks in catalog order. Specifically cover DSN-06-05 on the supported evaluation profile with candidate identity, evidence, missing or skipped cases, private feedback and separate staging, review and activation boundaries. Record unavailable profiles as blocked. Return one PR against develop with exact build, all dispositions and evidence. No paid calls, settlements, original data migration, production operations or invented human approvals. G00 remains the only accepted gate.
