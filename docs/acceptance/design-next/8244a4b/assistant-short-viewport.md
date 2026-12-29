# Assistant short viewport finding

**Scope:** existing Assistant conversation, synthetic Local operator, Chrome at 390 by 440 CSS pixels. This is separate from the DSN-03-05 command fix.

The independent Assistant browser smoke passed its three desktop journey groups. Its narrow-thread check failed after reloading the recorded thread, filling the follow-up draft and reducing the viewport to 390 by 440. The Save request button should stay within the viewport. The browser reported zero intersection. The part of the smoke that attaches the image follows this assertion and was unrun.

The same assertions failed on both the latest `8244a4b` and the preceding `1a9bf9f` build. On each, the button occupied (y=554) to (594), the conversation panel occupied (y=183) to (603) and page scroll remained at zero. The focused-composer diagnostic confirmed that the active textarea was inside the composer. The panel still reserved 420 pixels through `--assistant-thread-room`, even though the available space below the panel top was about 249 pixels. Explicitly refocusing the textarea and resizing again left the button in the same position.

Follow the viewport sizing and reveal path in `apps/web/src/ConversationsPanel.tsx` and `apps/web/src/AssistantDesk.css`. At this height the panel's minimum room extends beyond the visible viewport, and its reveal path does not bring the submit control into view. Preserve access to the focused text area, transcript and attachment controls when correcting it. The compared builds contain the same Assistant source.

[Latest capture](screenshots/assistant-current-390x440.png) · [Prior capture](screenshots/assistant-prior-390x440.png) · [Geometry and exact builds](assistant-short-viewport.json) · [Instrumented probe](fixtures/assistant_diagnostic.py)

Reproduce the original assertion from a clean checkout with:

```sh
PYTHONPATH=apps/api:apps/api/tests:scripts python scripts/smoke_workspace_assistant_browser.py \
  --base-url http://127.0.0.1:5191 --chrome /usr/bin/google-chrome --evidence-dir "$OUT/assistant"
```
