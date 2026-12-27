# P07 independent interaction improvements

Baseline `e47ca8b9dce12821cb1418a3c027dc76de37652a`. Tested source `b6f3a62d41ac13601443182f4a4d7c5449e77b09`, tree `78818f340b6282bdaf5d8ce0066436c02e2b1bf5`. These changes address shared issues found across the ten phases. The gate order and all acceptance states remain unchanged.

| Phase | Change | Check still needed in the full journey |
| --- | --- | --- |
| G02 | Text areas describe how many characters are missing after trimming. Loading and stale actions use the section name when available. | Verify announcements, disabled reasons and stale recovery with assistive technology. |
| G03 | Switcher results announce counts and isolate workspace names. The command menu ignores composing keys. | Check a system IME and workspace changes with restricted access. |
| G04 | Home identifies the loading section. Assistant constraints, memory text and reference queries follow the input direction. | Carry a mixed-language draft and attachment across Back and permission changes. |
| G05 | Task relationship search ignores composing Enter. Progress and goal reviews show minimum length guidance. | Recheck keyboard search, stale revisions and duplicate prevention. |
| G06 | Agent fields and Skill writing follow the first strong character. Skill IDs retain technical direction. | Check authoring and revision comparison with actual reviewer roles. |
| G07 | Editing Memory search invalidates old results, pending reads and previews. Clear returns focus to search. | Check changed access during preview and source expiry against isolated services. |
| G08 | Routine and patch reviews explain length requirements. File paths and generated narrative use separate direction rules. | Check long outputs, narrow diffs and explicit consent. |
| G09 | Workspace rename explains its minimum. Model names follow input direction and model IDs and digests stay left to right. | Verify reauthentication and restricted administration with disposable data. |
| G10 | Suite review, stop reason and evaluation review have distinct draft lifetimes keyed by action and exact target. Version control notes get guidance. | Exercise stale receipts, independent review and server rejection paths. |
| G11 | Browser CI exercises composition, focus, delayed search, revision comparisons and draft isolation. | Retain rollout restrictions until integrated evidence and owner review. |

## Local evidence

- Web build passed. 149 Web tests passed with no skips.
- Chromium 138.0.7204.0 with synthetic reads, 320 × 740, 390 × 844 and 1366 × 768 in both themes. [78 navigation focus measurements](navigation.json) passed. Composing ArrowDown, Enter and Escape stayed with the field. Synthetic events cannot establish actual OS input behavior.
- [Six Memory and Skills journeys](memory-skills.json) passed including delayed search invalidation, preview clearing, focus return, mixed-language text and accessible guidance. All service mutations were intercepted.
- Isolated evaluation panel with synthetic reads. On the baseline the stop reason contained the evaluation draft. On the candidate it was empty. Selecting a different suite cleared the suite draft and preserved the unrelated run draft. A new receipt cleared the run draft. An unmet gate kept acceptance disabled.
- A separate 320 CSS pixel spot check of 16 routes in both themes found no document width overflow with line height 1.5, letter spacing 0.12em, word spacing 0.16em and paragraph margin 2em. This does not establish zoom, visible clipping or complete keyboard coverage.

## Codex Local follow-up

Use a clean checkout of integrated develop. Record the actual SHA and tree. Install locked dependencies and repository Playwright Chromium. Serve the production Web build on loopback port 5173. Run from the repository root with evidence outside the checkout.

```sh
set -eu
out=$(mktemp -d)
npm --prefix apps/web test
python scripts/smoke_navigation_contrast.py --report "$out/navigation.json"
python scripts/smoke_m3_memory_skills.py --base-url http://127.0.0.1:5173 --output "$out/memory-skills"
python scripts/smoke_evaluation_drafts.py
```

Continue the [ordered validation handoff](../../../design/next/CODEX_HANDOFF.md) from the first unmet prerequisite. Include the checks in the last column. Record pass, failure, blocked and unrun separately for the exact build. Preserve original data, credentials, volumes and the unsettled reservation. Use only disposable fixtures and avoid provider calls. Commit sanitized evidence to a separate develop PR. Preserve human review requirements.

## Short drawer follow-up

Source `52eddc3ae71a653e17cddf3a0222cd07056ef518`, tree `cd328837f0cc5c83ab1ad9542cccb2ea70049aed`. The [local finding in PR 291](https://github.com/EA-Agentic/company/pull/291) reproduced in both themes at 390 × 440. Two outlines per theme extended five CSS pixels past the bottom edge. The mobile drawer now reserves eight CSS pixels of scroll padding.

The production build passed. The navigation smoke check now covers Tab and Shift+Tab at 390 × 440, 320 × 225 and 683 × 384, plus Escape and trigger focus. [All 16 geometry samples](drawer.json) passed with 224 target measurements on Chromium 138.0.7204.0. The comparison used the [local geometry probe](https://github.com/EA-Agentic/company/blob/163a0c7c4082e1964f8cce9aa50c8d65ebb5d7ea/docs/acceptance/design-next/e47ca8b/navigation_geometry.py) with its 12 non-extension cases and four additional short viewports at 100%. For Codex Local, rerun the original extension-based real 200% and 400% zoom cases on the integrated revision and report them separately. Browser zoom remains unverified on this change.
