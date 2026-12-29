# Assistant short thread attachment retest

Candidate `cfffa4ce7a0a1e76d666ffaadc4290c829040ace`, source tree `5e34c4f94f0123a948c5bc4372671ed3cba14112`. Chrome 158.0.8127.88 served production assets from the frozen build. Data, draft text and PNG were synthetic. No provider request was made.

## Reproduction on the normal thread

1. Open a saved Assistant conversation and reload. Focus the follow-up textarea, enter two lines and resize the viewport from 390 by 900 to 390 by 440.
2. With no file attached, the textarea remains focused. Save request is fully visible and its center receives pointer input in both themes.
3. Attach a PNG with the composer file input and wait for its removal button to render. The focused textarea is still fully visible. Save request moves entirely below the visible panel and viewport. This occurred in both themes on a separate clean repeat limited to 390 by 440.
4. Tab to Save request. The browser brings its entire hit target into view. Remove the attachment, restore the original height and verify the two draft lines are still present. The transcript scrolls independently.

| State at 390 by 440 | Save request top to bottom, CSS px | Center receives pointer input |
| --- | --- | --- |
| Prior candidate before attaching, both runs | 554–594 | No |
| Current candidate before attaching, both themes | 386.28–426.28 | Yes |
| Current candidate after attaching, isolated repeat, both themes | 491.47–531.47 | No |
| Current candidate after keyboard focus, both themes | 383.47–423.47 | Yes |

Panel scroll remained 110 CSS pixels through attachment insertion. The independently scrollable transcript measured a 64-pixel viewport, 737-pixel scroll height and moved from 0 to 673 without a draft change. The previous smoke stopped before adding a PNG, so the first source revision with the attachment failure is undetermined. The full repeated viewport sequence passed the dark 390 by 440 case after earlier scrolling, showing that viewport/scroll history can affect the result. Treat this as a reproducible attachment-and-layout defect affecting both themes.

[Historical capture](../8244a4b/screenshots/assistant-current-390x440.png) · [Light before attachment](screenshots/390x440-light-before-attachment.png) · [Dark before attachment](screenshots/390x440-dark-before-attachment.png) · [Light with attachment](screenshots/390x440-light.png) · [Dark with attachment](screenshots/390x440-dark.png) · [Geometry](receipts/assistant-390x440-repeat.json)

## Scope and next correction

The repository smoke ran unchanged. The three desktop groups passed. The first light narrow run stopped at `scripts/smoke_workspace_assistant_browser.py:231` with intersection ratio 0 after image insertion. The subsequent original assertions and dark smoke run were unrun. The supplemental production-asset probe reached both dark and light thread groups and kept the clipping failure.

The profile matrix had 9 passes and 3 failures. The failures were light 320 by 440, light 390 by 440 and light 844 by 390 landscape. Narrow 390 by 360 and 390 by 225 prioritize retaining focus and sequential keyboard visibility. True Chrome 200% and 400% runs passed their keyboard and short-view assertions in both themes. They used native X11 Ctrl+Plus, Chrome's sandbox, device pixel ratios 2 and 4 and visual viewport scale 1. The physical mobile keyboard and IME were outside this fixture.

In the source follow-up, inspect the `fit` layout effect in `apps/web/src/ConversationsPanel.tsx:423` and scroll ownership in `apps/web/src/AssistantDesk.css:346`. Recompute available composer/footer space on attachment-row changes, then verify both button hit testing and full textarea visibility at settled 390 by 440. Retain the current focused-control behavior at extreme zoom, transcript scrolling, keyboard recovery and draft identity. The measured panel scroll did not update on the failing transition. This also reproduced with the sandbox enabled in a separate instrumented browser. The failing run's current composer was never registered with the thread ResizeObserver and neither its callback counter nor the panel's changed on PNG insertion. In the passing run, the current composer had been registered, its counter rose from 2 to 3, and panel scroll rose from 110 to 215. The effect queries the composer only when the observer is installed. Recheck which composer is mounted after the existing conversation loads, and attach observation to the live form whenever it changes. The specific sequence that installs the observer before the active form exists or replaces it remains unconfirmed. [ResizeObserver receipt](receipts/assistant-resize-observer.json)

```sh
export PYTHONPATH=apps/api:apps/api/tests:scripts
python scripts/smoke_workspace_assistant_browser.py --base-url http://127.0.0.1:5193 \
  --chrome /usr/bin/google-chrome --evidence-dir "$OUT/assistant"
python docs/acceptance/design-next/cfffa4c/fixtures/assistant_matrix.py \
  --base-url http://127.0.0.1:5193 --only 390x440 --output "$OUT/assistant-repeat"
```
