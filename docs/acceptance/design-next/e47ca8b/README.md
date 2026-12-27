# MASTER-P07 local navigation focus verification

The tested merged `develop` commit is `e47ca8b9dce12821cb1418a3c027dc76de37652a`, tree `349557a145fd62063d40b6f5e420f540623ceb77`. It includes the [PR 290 focus fix](https://github.com/EA-Agentic/company/pull/290). The prior [before/after record](../2e0ff01/README.md) is retained. The approved visual direction remains scoped to the [frozen reference](../../../design/next/P07-REFERENCE.md).

The build uses the locked dependencies and passed 149 Web tests. The production HTML and both entry files served from loopback port 5173 matched the local build byte for byte. API health and the existing disposable empty and populated Workspace reads passed. The preview switch replaced only the preceding verification process. The original Local API, database, volumes and outstanding USD 0.019815 reservation were preserved. No provider calls, production deployment or main promotion occurred. [Build and counts](results.json)

## Contrast and keyboard results

- The repository navigation probe passed all 78 outlines at 320 × 740, 390 × 844 and 1366 × 768 with system appearance and reduced motion. The minimum ratio was **12.8153:1 in light mode** and **13.8819:1 in dark mode**. This repeats the merged result independently. [Contrast measurements](navigation-contrast.json)
- The separate drawer geometry probe exercised fourteen controls per case with real Tab traversal. The standard narrow profiles, forced colors and text-spacing overrides passed in both themes. Forced-colors outlines were translucent, so the final check composited the computed outline over the drawer surface before measuring contrast. The first run rejected that valid CSS serialization and did not provide a forced-colors result. The final run distinguishes that probe limitation from product behavior. [Geometry and initial attempt](geometry.json)
- Escape closed the drawer and returned focus to its opening button. The drawer and page stayed within their horizontal bounds in the tested cases. The 200% and 400% runs used real Chromium tab zoom with device pixel ratio and viewport scale checks.

## Remaining defect in the scrollable drawer

In a 390 × 440 viewport, open **Workspace navigation** on Home and Tab through to **Knowledge**. The browser scrolls the focused link into view, and the bottom segment of its focus ring is clipped by the drawer. Both themes reproduce this. **All workspaces** shows the same issue. At real 200% and 400% zoom, three focus rings per theme clip in the corresponding short effective drawer. All sampled interior points of the controls were visible. The demonstrated defect is the clipped indicator at the viewport edge.

The candidate probe waits two frames for focus and scroll geometry to settle. It checks the full outline rectangle against the drawable area in `apps/web/src/shell/WorkspaceShell.css` and measures the visible control separately. A source follow-up should preserve the full ring when keyboard focus auto-scrolls the drawer. Recheck both ends of the scroll range and preserve Escape, focus return and high contrast. [Short drawer](captures/clipped-scroll-light-390.png) · [Real zoom](captures/clipped-zoom-400-dark-320.png)

## Acceptance boundary

DSN-G01 remains **PARTIAL**. The drawer checks extend Q17 evidence while capturing an unresolved focus issue. Q16 still requires an observed assistive-technology session, and Q18 still requires representative participant evidence. Orca 42.0 was available. The installed Firefox Snap could not start because its required capability was absent. No screen-reader or participant session was recorded. No card, gate or canonical acceptance state changed.

## Reproduction

Build the exact source above and serve it on loopback against an existing disposable role-scoped fixture. The Python scripts live in the source checkout or evidence worktree as indicated. Set `EVIDENCE` to the absolute path of this directory in the evidence worktree. Put output in a private directory outside the clean source checkout.

```sh
export PYTHONPATH=apps/api:apps/api/tests:scripts
npm --prefix apps/web ci --no-audit --no-fund
npm --prefix apps/web test
VITE_AGENTIC_COMPANY_REVISION=$(git rev-parse HEAD) npm --prefix apps/web run build
python scripts/smoke_navigation_contrast.py --report "$OUT/navigation-contrast.json"
python "$EVIDENCE/navigation_geometry.py" --output "$OUT/geometry"
python scripts/smoke_workspace_recovery_browser.py --output "$OUT/recovery" --chrome /usr/bin/google-chrome
```

The geometry command returns nonzero when an indicator clips. Its receipt retains all independent test cases. [Capture hashes](captures.json)
