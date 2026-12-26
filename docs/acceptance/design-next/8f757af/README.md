# MASTER-P07 integrated acceptance · 26 December 2026

The clean candidate is `8f757af27c34a3c0ec078dc682358e84681d0851`, tree `5b20b29aa203652c96c696b1d25fb80073810fc1`. Its initial HTML and both entry assets were fetched over loopback and compared byte for byte with the production build. [Build identity](runtime.json)

The frozen visual baseline is `ab7220da3353e022f21704135a96cd2318265545`, tree `aecf17fcedd7e82eb0686366ec881d3b0b50d6c0`. The retrieved baseline bundle reproduced the recorded HTML SHA-256 `612bdac2b739f838fba50fd0a1d12cc05945f89bc6e8a99d749116afbfc7cee8`. The owner approved this direction. The later Home and Assistant screenshots have no final owner acceptance. [Reference decision](../../../design/next/P07-REFERENCE.md)

## Local deployment and protected data

Port 5173 serves the pinned new production build and restricted PostgreSQL fixtures at head `0150_retention_events`. Open **P07 Preview Workshop** or **P07 Empty Preview** in the [local directory](http://localhost:5173/). The only replaced process on that port was the previous verification preview, confirmed by its recorded PID, working directory, arguments and build identity. The original Local API, old retained Web container, database, volumes, credentials and USD 0.019815 reservation stayed in place. The former unversioned schema was inspected only through the previously retained schema-only PostgreSQL copy. Its data upgrade remains open. No schema stamp, provider HTTP call, settlement, production action or main promotion occurred.

## Source and gate review

DSN-G00 passes the planning scope. The baseline validator checked 11 tab families, 106 source basenames, 48 screen/journey contracts and 76 work items. The three historical reference images match their recorded digests, the reference evidence is an ancestor, and the original program ledgers and PR #285 evidence are unchanged. Q01/Q04/Q06 describe scoped planning and reference coverage. Q18 records the supplied direction decision. The formerly accepted four planning cards remain accepted. [Prior planning review](../44d7e22/README.md)

DSN-G01 is partial. Actual viewport, zoom, font fallback, keyboard, contrast and focus results are available. Q16 is missing an assistive-technology participant session. Orca 42.0 is installed, but the available Firefox Snap failed its capability check. No real screen-reader result was recorded. Q17 still needs the applicable full interaction/contrast matrix, and P07-F01 remains open. Q18 is missing formative participant evidence. The direction decision does not supply that evidence.

DSN-G02 through DSN-G11 were evaluated in dependency order. Their prerequisites remain blocked. Independent runtime checks continued. The [full card and gate register](dispositions.json) shows all 64 exact criteria sets, 12 gate outcomes, blocker IDs and separately scoped checks. Official acceptance remains **4/64 source cards (6.25%)**, **1/12 gates (8.33%)** and **5/76 design entries (6.58%)**. The current dispositions are 4 planning passes, 58 partial, 1 failed and 1 not run. The design ledger records source integration for 64/64 cards. The separate canonical program remains **100/171 accepted (58.5%)**.

## Findings to hand back to production development

### P07-F01 · Assistant draft focus is partially obscured at 390 × 844

**Reproduction:** In either theme, open Home on the populated synthetic fixture. Enter two lines of text, select a Project, attach the synthetic PNG and continue to Assistant. Activate **Review agents** by keyboard. Wait for the focused composer and inspect the resulting scroll position.

**Expected:** The example is appended, the draft and context remain intact, and the complete focused composer and its indicator are visible where practical under the P07 focus contract.

**Observed:** Add and return work. The candidate's composer starts at y=92 CSS pixels and the sticky header's section navigation covers its top edge. Three of nine interior hit-test points belong to the navigation rather than the field. The identical reference probe starts at y=366 and exposes all nine points in both themes. The 320 × 740 and 390 × 440 synthetic cases expose all nine samples on this candidate. This is a partial focus obstruction and a regression against the approved reference. It does not demonstrate total focus obstruction under WCAG 2.4.11.

**Source paths:** `apps/web/src/ConversationsPanel.tsx` requests focus in `appendContext`. The new draft tools geometry is in `apps/web/src/AssistantDesk.css`. The observed occluding layer is `.app-section-nav` in `apps/web/src/style.css`. The source owner should keep the active field and its outline below the sticky navigation when an example restores focus, preserving the short-height behavior and draft continuity. [Candidate](screenshots/followup-handoff-light-390x844-draft.png) · [Approved reference](screenshots/reference-followup-handoff-light-390x844-draft.png) · [Exact geometry](home-assistant.json)

### P07-F02 · Home examples silently do nothing once a draft has text

**Reproduction:** Populate Home's request field and press **Plan a project** by keyboard. Repeat with an empty field.

**Expected:** A user activating an enabled example receives a meaningful result or a clear explanation that the existing draft has been preserved. The action must never discard user text or start work.

**Observed:** The empty field receives an example and focus. A populated field retains focus and text with no insertion or status message. Both the reference and candidate behave this way. In `apps/web/src/WorkspaceDashboard.tsx` the example handler only writes into an empty draft. Preserve the existing text and make the occupied-draft action's result clear. [Comparison](continuity.json)

### P07-F03 · The design guide's current-palette table differs from the shipped palette

`DESIGN.md` describes its frontmatter as the current token set. The dark page/surface values there are `#101714` and `#17211d`. The deployed values in `apps/web/src/ui/tokens.css` are `#14191d` and `#1c2428`. The browser measurements use the computed palette. The design owner should reconcile the guide to the approved shipped token definitions without changing the visual baseline.

The original unversioned PostgreSQL upgrade remains a separate operational blocker. Its missing-column rejection and the exact restricted-role concurrent reads were rechecked. The known-version upgrade was already recorded in PR #285, and the current application has no API or migration changes since that receipt. The record contains no load or migration of original customer rows. [Historical recovery](../../p07-local-integration.md)

## Browser and service evidence

- The lockfile build and 147 Web tests passed. The [settled matrix](matrix.json) passed 241 viewport cases across both themes, six viewport profiles, intercepted fixtures and restricted PostgreSQL views. The [previously fixed Home/Assistant errors](home-assistant.json) did not recur on the migrated service. That file also records 22 scoped follow-up cases and their additional focus geometry.
- The [zoom receipt](actual-zoom.json) covers all 12 actual 200% and 400% Chromium tab samples of Home, Work and Assistant. Width, scale, applied theme and full physical screenshot dimensions are recorded. The [visual measurements](visual-foundations.json) cover 40 passing samples and eight graph views with the target absent. Lowest measured text and focus ratio was 6.00:1. Font requests were blocked to exercise fallback. The [flat-background contrast check](contrast-probe.json) measured 24 passing pairs and four unavailable narrow graph pairs. Neither probe covers every interactive state or non-text pair.
- Axe ran on 32 views at 390 and 1440 widths with ten keyboard journeys. The retained per-profile reports list incomplete areas as well as violations. No universal WCAG claim follows. [390 px](axe-390.json) · [1440 px](axe-1440.json)
- The repository recovery smoke passed all 160 cases. The Assistant smoke passed its six case groups, including the 390 × 440 viewport, attachment and controlled uncertain-write cases. The normal-entry integration suite passed 21 cases against a disposable SQLite API with a native worker and an in-process deterministic response. That fixture made no provider HTTP request. The controlled HTTP error and stale access checks used separate fixtures. [Commands and check results](checks.json)
- The focused SQLite selection passed 68 tests, including the offline Workbench fixture. The isolated restricted PostgreSQL selections passed 65 cases on the first invocation. The concurrent case requires `AGENTIC_COMPANY_DB_BOOTSTRAP=false` and passed when run with its required mode. It exercised 24 concurrent reads, current authorization and API restart persistence. The original schema-only clone still fails before any bootstrap writes.
- Browser performance samples represent only local cached-disabled fixtures, without field Web Vitals. Work first-row placement at 390 px was 463.8 CSS pixels in both themes and both bundles with exactly one visible search input. This is a scoped #114 comparison and leaves the broader refinement issue intact. [Local performance](performance.json) · [Work comparison](continuity.json)

### Checks still outside the executed scope

Real provider quote/cost, externally authorized identity, actual independent review, participant comprehension, final visual signoff, and unsupported or paused capability scenarios remain open where required. No local or CI result substitutes for those profiles. Native Memory remains paused. CAP-03 requires approved isolated Chromium capability. The local browser above is the UI verification profile.

## Settled captures

The 201 [capture hashes](screenshots.json) bind the current images and named reference comparisons. The [screen inventory](screen-index.json) covers all 32 contract IDs and identifies partial or unsupported substates. Main entry views include [populated Home](screenshots/followup-review-dark-390x844.png), [empty Home](screenshots/service-empty-overview-light-390.png), [Assistant with context and image](screenshots/followup-handoff-dark-390x844-draft.png), [Work](screenshots/service-populated-tasks-dark-390.png), [Mission](screenshots/fixture-07-missions-dark-390.png), [Team](screenshots/fixture-13-team-dark-390.png), [Knowledge](screenshots/fixture-15-knowledge-dark-390.png) and [Settings](screenshots/fixture-17-settings-dark-390.png). Screenshot presence verifies only the depicted rendered state.

Reproduction is documented in [commands.txt](commands.txt). The Git branch contains evidence and test sources. Production changes for P07-F01–F03 remain with ChatGPT.
