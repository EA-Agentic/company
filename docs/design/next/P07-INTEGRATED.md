# P07 integrated follow-up

Integration base c70a722512b11d0213ff6eeee3dab141a6149088 includes the evidence from #291 and source from #292. Preserve the approved direction in P07-REFERENCE.md. The six clipped profiles on e47ca8b are historical findings. Short viewports on #292 do not establish real zoom success.

## Work packet

In order, reserve these files under apps/web/src for this follow-up. Keep routes, API payloads, workspace permissions and native actions unchanged. See SCREEN_CONTRACTS.md and JOURNEYS.md.

| Gate | File | Expected behavior |
| --- | --- | --- |
| G02 | ui/GuidedTextarea.tsx | Communicate the trimmed minimum without announcing every keystroke. |
| G03 | ui/CommandMenu.tsx | Keep keyboard focus on search, cancel superseded selections and describe results. |
| G04 | ui/RequestComposer.tsx, WorkspaceDashboard.tsx, ConversationsPanel.tsx | Explain remaining input capacity on long drafts without disturbing short drafts or attachments. |
| G05 | ManualTaskRelationshipsPanel.tsx | Prevent selecting previous search results after editing the query. |
| G06 | SkillBuilderPanel.tsx | Explain the Skill ID format and guard invalid proposals. |
| G07 | MemoryPanel.tsx | Identify the preview in progress and discard superseded reads. |
| G08 | PatchProposalPanel.tsx | Require fresh consent after instruction edits and freeze the submitted request. |
| G09 | ModelProfiles.tsx | Avoid whitespace-only registrations and invalid trimmed names. |
| G10 | NativeEvaluationPanel.tsx | Invalidate stale candidate state and explain blocked acceptance. |
| G11 | This packet and integrated verification instructions | Verify the combined source, distinguish source review from observed acceptance and preserve all evidence. |

The scope also includes the isolated evaluation fixture and its browser probe for G11 regression coverage. No formal acceptance changes.

## Codex Local assignment for the integrated build

Continue EA-Agentic/company MASTER-P07 without intermediate stops. Read AGENTS.md, DESIGN.md, this file, P07-LOCAL.md, P07-REFERENCE.md, CODEX_HANDOFF.md, design-program.json, design-progress.json and ACCESSIBILITY_AND_VALIDATION.md under docs/design/next where applicable. Read the evidence directories e47ca8b and b6f3a62 under docs/acceptance/design-next. Keep earlier observations immutable.

1. Fetch origin/develop in a separate clean worktree. Verify that #291, #292 and #293 are integrated using GitHub merge commits and git merge-base --is-ancestor. Record exact source SHA, tree, toolchain and hashes. If #293 is still open, verify its exact head separately and label it pre-merge. Do not mix results across revisions. Preserve all unrelated changes.
2. Follow the repository setup with disposable PostgreSQL restricted roles and populated, empty, archived and access-limited fixtures. Build the lockfile installation with VITE_AGENTIC_COMPANY_REVISION set to the source SHA. Check port ownership first. Serve on loopback 5173 if available, verify API health and compare served HTML and both entry asset hashes to disk. Report actual preview URLs for Home, Assistant and the empty workspace. Preserve original Local data, volumes, credentials, historical evidence and the unsettled USD 0.019815 reservation. No provider calls, paid usage, settlement, live missions, external writes outside the evidence PR, main promotion, production operations, destructive changes, schema stamping or sandbox weakening.
3. Run the existing Web, API, script, isolated role, recovery and browser suites using the pinned CI commands. Include service journeys, Memory/Skills, forms and evaluation drafts. Keep skips and infrastructure failures separate. With a matching isolated preview and dependencies, set OUT to a private temporary directory, CHROME to the actual Chrome executable and BASE_URL to the loopback origin. From the source root run each command independently and save exit codes and sanitized logs.

```bash
export PYTHONPATH=apps/api:apps/api/tests:scripts
python scripts/smoke_navigation_contrast.py --chrome "$CHROME" --report "$OUT/navigation-contrast.json"
python docs/acceptance/design-next/e47ca8b/navigation_geometry.py --chrome "$CHROME" --base-url "$BASE_URL" --output "$OUT/geometry"
python scripts/smoke_evaluation_drafts.py --chrome "$CHROME"
python scripts/smoke_m3_memory_skills.py --base-url "$BASE_URL" --output "$OUT/memory-skills"
python scripts/smoke_workspace_recovery_browser.py --output "$OUT/recovery" --chrome "$CHROME"
```

4. Revalidate G00 and continue G01. Compare the original 78 contrast outlines and 224 geometry measurements across 16 profiles with #291. Check 390 × 440, Tab and Shift+Tab, Escape, trigger return, forced colors, text spacing and real browser zoom at 200% and 400% in both themes. Record actual measured zoom factors and every clipped edge. A short viewport is insufficient. Verify Q16 with a real screen reader and Q18 with actual consenting participants only if available. Report missing evidence, keep G01 partial where required and continue independent work.
5. Apply the full catalog and P07-LOCAL.md criteria in order, including all 32 screens and 16 journeys. Supplement them with these regression cases.

- G02. Test trimmed spaces, minimum minus one, minimum and deletion. Check label stability, descriptions, threshold announcements and repeated focus with assistive technology.
- G03. Type during delayed capability checks. Verify that an obsolete result cannot navigate. Check revoked access, project scope, keyboard arrows, Tab, Enter, Escape, Back, workspace switching and real IME composition.
- G04. Carry Persian and English text, a project and image from Home to Assistant. Verify the last 101, 100, 1 and 0 characters, draft preservation, examples, Review agents, sticky navigation, Back, denied reads and uncertain submission. Never replay ambiguous writes.
- G05. Delay task search and pagination, edit or clear the query, then return an old response. Check disabled stale options, retry and unchanged saved prerequisites. Recheck Work filters, Mission and review scope.
- G06. Check invalid initial digits, mixed case, hyphens and 3/64 character boundaries. Compare revision evidence and authority under distinct roles.
- G07. Delay a hit open and reference preview, switch hits and edit the query. Verify stale responses, revoked sources and expired revisions cannot replace current content. Test list reads independently.
- G08. Use offline intercepts only. Edit each instruction, worktree and path after consent. Confirm fresh consent, locked controls while pending, readable long diffs and no duplicate request. Check Routines separately.
- G09. Test blank IDs, space-padded names, disabled connections and retry identity without contacting a provider. Check reauthentication and restricted administration.
- G10. Exercise independent suite, stop and evaluation drafts. Change candidate identity, fail a refresh, retry with a new receipt and verify no stale review actions survive. Check blocked acceptance and allowed change requests.
- G11. Run Q01–Q18, both themes, all required widths including 320, 390 and desktop, motion and density profiles. Capture settled screenshots, keyboard paths, console errors and role boundaries. Confirm the preview still serves the tested assets.

6. Record all 64 card and 12 gate dispositions with dependency, expected/observed results, evidence type, command, exit, hashes and unresolved defects. Keep synthetic, service, live, human and independent acceptance separate. Do not fabricate approval, change the 171-card ledger or overwrite historical captures. Commit new sanitized evidence and accurate design progress on a dedicated branch from develop, open a PR against develop and monitor CI. Return one report with source and tree, preview URLs, test counts and skips, before/after clipping measurements, screenshot links, gate percentages, pending human decisions and PR/CI links.
