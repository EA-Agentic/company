# Assistant short thread verification

Follow up [the original report](../../acceptance/design-next/8244a4b/assistant-short-viewport.md) from PR #298. The previous Save request bounds were y=554–594 in a 390 by 440 viewport. Keep that receipt unchanged.

## Codex Local assignment

Fetch origin/develop and create a clean isolated worktree. Record commit, tree, dependency locks and browser version. Keep local work and existing previews intact. Build the production Web assets from the locked dependencies and serve them on an unused loopback port. Verify the served HTML and entry assets against the build. Use fresh synthetic fixtures and a new evidence directory.

1. Run the Web suite and the hosted browser checks from .github/workflows/ci.yml, including the following command with the actual preview URL, Chromium executable and output directory.

```sh
PYTHONPATH=apps/api:apps/api/tests:scripts python scripts/smoke_workspace_assistant_browser.py --base-url "$PREVIEW" --chrome "$CHROME" --evidence-dir "$OUT/assistant"
```

2. Check both themes on an existing conversation after reload. Focus the follow-up field, resize from 390 by 900 to 390 by 440, add and remove a PNG, then restore height. Verify the whole textarea and Save request are visible, the button center receives pointer input, the draft survives, the transcript scrolls and attachment controls remain reachable. Record settled screenshots, viewport, visual viewport offsets, panel and control bounds, scroll positions and hit tests. Repeat at 320 by 440, 390 by 360, landscape, desktop and real 200% and 400% zoom. With a software keyboard or very short viewport prioritize the focused control and verify keyboard access to the rest.
3. Exercise keyboard navigation, Back, activity panel, file removal, retry, read-only and revoked access. Recheck DSN-03-05 with real Orca and document what was actually announced. Run the 160 recovery and 78 navigation contrast checks. Separate simulated and real device evidence. Do not mark human or visual acceptance without participants.
4. Save sanitized results with tested SHA and tree in a new docs/acceptance/design-next directory. Open an evidence PR against develop, monitor CI and report URLs, exact failures, skips and remaining gate blockers. Keep original database, volumes, credentials, historical evidence and USD 0.019815 reservation intact. No paid calls, production deployment, main promotion or sandbox relaxation.
