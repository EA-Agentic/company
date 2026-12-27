# P07 keyboard focus in workspace navigation

The mobile drawer used the page focus color on the permanently dark navigation background. The general focus rule had higher specificity than the drawer override. Both navigation containers now share the sidebar override in the token stylesheet.

- Baseline `6cada3b0b8737dcd3695f165b34b068100ca9990` with the candidate probe. [28 of 78 outlines below 3 to 1](before.json), all 14 mobile controls in light mode at both widths. The measured ratio was 2.287.
- Source `2e0ff01296b0740f8135874de17a1dc675607211`, tree `6952f3c0ec443c1e91c69161c85c34abe2baea4c`. [78 of 78 outlines above threshold](after.json). The minimum was 12.8153 in light mode and 13.8819 in dark mode. Web build and 149 Web tests passed.
- Chromium 138.0.7204.0, reduced motion, synthetic workspace reads, system appearance, 320 × 740, 390 × 844 and 1366 × 768. Keyboard Tab traversal checked computed focus visibility, a solid outline at least 2 CSS pixels wide, positive offset and contrast against the navigation container. The unit tests also cover the selected navigation color. The probe does not measure clipping, occlusion or every adjacent pixel.

## Codex Local follow-up

Use a clean checkout of the merged develop revision. Record the SHA and tree. Install locked Web dependencies, build and serve the preview on loopback port 5173. With the repository browser dependencies installed, run the following from the root and keep the output outside the checkout during testing.

```sh
npm --prefix apps/web test
python scripts/smoke_navigation_contrast.py --report /tmp/navigation-contrast.json
```

Continue [G01 in the design handoff](../../../design/next/CODEX_HANDOFF.md). Check focus clipping while scrolling the drawer, Escape and focus return, forced colors, zoom and text spacing. Record actual screen reader sessions and participant feedback separately. Keep unobserved checks open. Use disposable fixtures, preserve the original database and outstanding reservation, and make no provider calls. Commit sanitized receipts in a separate PR targeting develop.

This is partial Q17 evidence. G01 still requires Q16, remaining Q17 and Q18. No card or gate acceptance changed.
