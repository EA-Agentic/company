# Assistant attachment recovery and editor refresh

Tested develop source `cca3945a33118b62e3af71c7802b64f2497463b0`, tree `1b1415dff21045ca4483c588c865dbbf07224d89`. The Local preview served production assets through loopback port 5198. Each measured draft, conversation and PNG came from a disposable fixture.

## Scoped correction verified

Open an existing Assistant thread, reload it, focus a two-line follow-up and resize from 390 by 900 to 390 by 440. Attach a PNG, remove it and attach the same PNG again. The settled button center receives pointer input without a corrective resize or refocus. The textarea is fully visible at the standard profile and the draft survives both attachment cycles. The textarea retains focus after the initial insertion. Clicking the removal control moves focus normally. Sequential Tab restores visible, hit-testable focus to Save request.

The original PR #300 failure at 390 by 440 moved Save request to y=491.47–531.47 after attachment. On the new build, the focused case keeps it around y=386.47–426.47. The original smoke retained its post-PNG viewport assertions, and the merged smoke also executed the remount assertions at 390 by 440, 320 by 440 and 844 by 390 in both themes. [Historical failure](../cfffa4c/assistant-findings.md) · [Light correction](screenshots/390x440-light.png) · [Dark correction](screenshots/390x440-dark.png) · [Historical probes repeated](receipts/retained-diagnostics.json)

The additional probe covered fresh browser processes, both themes, all six CSS profiles and actual Chrome zoom at 200% and 400%. It associated the observer with the thread panel and tracked active registrations, disconnects and delivered callbacks on the current form. It verified that the detached old form had zero active registrations. The replacement form registered before insertion, and both insertion and removal delivered callbacks. Both attachment cycles used normal controls at the same viewport. Very short and zoomed profiles prioritized focused control visibility and keyboard access. The transcript remained independently scrollable where it overflowed. [Live registration and geometry by profile](receipts/mounted-matrix.json)

## Same-authority refresh still clears the unsent draft

After an unsent follow-up is entered, trigger permission refresh for the same authenticated identity and Workspace while the API continues returning editing authority. The old editor disconnects and the replacement editor loads with an empty value. No save request, artifact upload or provider operation is sent.

This reproduced in both themes on the new build and on the earlier `cfffa4c` build. The uninstrumented synthetic-operator test and the real Local API test independently reproduced the loss. Traveling through Home and then Back within the same document retained the draft. Actual viewer downgrade removed the protected form and cleared the draft as expected. The loss is therefore specific to the permission-refresh path observed with editing authority restored. [Current Local API](receipts/spa-draft-5198.json) · [Earlier Local API](receipts/spa-draft-5193.json) · [Synthetic operator](receipts/intercepted-draft-5198.json)

The read cache invalidates its generation on `agentic_company:permissions-refresh` in `apps/web/src/api.ts:897`. In `apps/web/src/assistantThreadDrafts.ts:14`, that generation participates in the draft map key and a key change clears the map. The layout effect in `apps/web/src/ConversationsPanel.tsx:120` resets the form when that draft map changes. Follow-up should verify identity, Workspace and restored edit authority before restoring the permitted draft, while retaining the existing cache invalidation and clearing behavior on denial, identity change or Workspace change. Keep DSN-11-02 open for this failure and the outstanding integrated accessibility checks.

## Reproduce

Run from the frozen source against the isolated production build. Use a new directory for each run. The two Local API ports use synthetic fixtures and the reproduction rejects every non-read request.

```sh
export PYTHONPATH=apps/api:apps/api/tests:scripts
python scripts/smoke_workspace_assistant_browser.py \
  --base-url http://127.0.0.1:5198 --chrome /usr/bin/google-chrome --evidence-dir "$OUT/assistant"
python docs/acceptance/design-next/cfffa4c/fixtures/assistant_matrix.py \
  --base-url http://127.0.0.1:5198 --only 390x440 --output "$OUT/original-focused"
python docs/acceptance/design-next/cfffa4c/fixtures/assistant_observer.py \
  --base-url http://127.0.0.1:5198 --only 390x440 --output "$OUT/original-observer"
python docs/acceptance/design-next/cfffa4c/fixtures/assistant_matrix.py \
  --base-url http://127.0.0.1:5198 --output "$OUT/original-matrix"
python docs/acceptance/design-next/cca3945/fixtures/mounted_composer.py \
  --base-url http://127.0.0.1:5198 --theme light --output "$OUT/mounted-light"
xvfb-run -a -s '-screen 0 1600x1000x24' \
  python docs/acceptance/design-next/cca3945/fixtures/mounted_composer.py \
  --base-url http://127.0.0.1:5198 --theme dark --native-zoom --output "$OUT/mounted-zoom-dark"
python docs/acceptance/design-next/cca3945/fixtures/actual_draft.py \
  --port 5198 --output "$OUT/actual-draft.json"
```

The mounted probe continues after reporting the lost draft and fills a fresh draft for the replacement-form checks. Its aggregate exit is nonzero for the original draft loss. Real zoom is driven by Chromium's native X11 shortcuts. The physical-device software keyboard, IME and human participant sessions were outside these fixtures.
