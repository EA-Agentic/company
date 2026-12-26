# P07 baseline and follow-up checks · 26 December 2026

Codex reviewed develop 7603f9892fce731d5a70c640f580194ef1efb82f and [the approved reference](../../../design/next/P07-REFERENCE.md). Follow-up source 44d7e2250eea7bec78ad32c9f21f93dc38bbfdb1 has the same tree 8466ed64702f9b851d9de60bb519a25e46820174 as clean local dbff75acd469c57c5b58e20316f6b00a88c68363. The differences from develop are confined to four presentation files and the design register. These receipts are supplemental.

## DSN-G00 · planning_baseline · PASS

The following decisions cover the planning criteria only. Implementation gates retain their own prerequisites. See [catalog](../../../design/next/design-program.json), [current contracts](../../../design/next/SCREEN_CONTRACTS.md) and [authority](../../../design/next/AUTHORITY.md).

- DSN-00-01 PASS. The historical [audit](../../../design/next/BASELINE_AUDIT.md) retains the original captures and hypotheses. DQ-01 maps to DSN-05-01, DQ-02 to DSN-04-01/02, DQ-03/04/05 to DSN-00-01/03, DQ-06 to DSN-01-01, DQ-07 to DSN-01-05, DQ-08 to DSN-09-01 and DQ-09 to DSN-11-02/03. No edits to #114, #139 or canonical acceptance. The old Home/Assistant failures are observed service defects in the [local report](../../p07-local-integration.md). The unversioned installation still needs separate recovery. In the populated fixture the review count appeared twice and the next title was absent. DSN-04-02 now shows the first authorized title. Faster recognition remains a hypothesis.
- DSN-00-02 PASS. Checked the [navigation map](../../../design/next/INFORMATION_ARCHITECTURE.md) against routes.ts, App.tsx and WorkspaceView.tsx. All eleven tab families resolve under seven destinations. The [journey index](../../../design/next/JOURNEYS.md) binds J01–16 to the screen contracts. Additional cross-cutting mappings follow below. Invalid nested paths stay unavailable. Retain the six Settings hashes, Mission review queries and scoped Work filters, loaded depth, selection, scroll and return focus. Clear private return state on actor, permission or workspace change. A viewer cannot gain edit or admin authority through search or a deep link.
- DSN-00-03 PASS. Q18 binds the owner's explicit baseline decision to the prior populated candidate. The selected hierarchy leads with one current decision, preserves the manual path, keeps one request column, shows the owner and business state in Work, and separates exact advice review from QA. Old blueprints are comparisons. Subsequent captures below have no human signoff.
- DSN-00-04 PASS. Reviewed [action and content rules](../../../design/next/CONTENT_AND_AI_STATES.md) and [packet fields](../../../design/next/templates/work-packet.json) against the catalog and client. Each card names paths, locks and prerequisites. Freeze shared App, WorkspaceView, API, route, token and primitive paths serially. For DSN-04-01/02 lock apps/web/src/WorkspaceDashboard.tsx and WorkspaceDashboard.css. For 03/05 lock ConversationsPanel.tsx and AssistantDesk.css in that directory. Codex verifies each in G04 after G03. WorkspaceDashboard consumes separately authorized review, task and resource reads. Unknown counts stay unknown. ConversationsPanel retains private drafts and attachments across permitted transitions. A save is distinct from a confirmed model run. Unknown submission needs reconciliation. ReviewInbox opens the current target for a version check. Questions cannot substitute for outputs, and candidate selection grants no activation. If the provider receipt is absent, block live execution evidence and continue testing draft recovery.

### Scope resolution

Use the shared state matrix in each screen contract. The following overlays resolve cross-cutting ownership and return paths.

| Screens | Entry, owner and return boundary |
| --- | --- |
| S01–05 | App directory and shell, overview, assistant and private conversations. Return through the same authenticated workspace and retained draft. |
| S06–12 | WorkInbox, ManualTasks, MissionsPanel, ProjectsPanel, GoalsPanel, RoutinePanel and ReviewInbox. Include S10 in J03/10/13 through projects/PROJECT. Return to the initiating scoped list. |
| S13–17 | Team profile/configuration or Knowledge. Preserve pinned revisions. Memory and Skill controls require the supplied profile. No standalone Memory URL. |
| S18–25 | S18 is the Settings hub for J02/11–15. Use ModelConnections, WorkspaceAdministration, McpServers, WorkspaceRegistry, WorkspaceVersionControl and WorkspaceLifecycle under existing access checks. Evaluation and diagnostics remain embedded where supported. Return via the original authorized hash. |
| S26–28 | App session boundary, existing upload/download and task QA owners. Restore only authorized state. A sandbox failure blocks the corresponding browser result. |
| S29–32 | S29 documentation enters J01. S30 applies to J08/13/14 capability disclosures. S31 is the synthetic component route for J16 checks. S32 applies across all returns. No additional public route. |

### Populated reference coverage

| Case | Expected and observed | Remaining runtime check |
| --- | --- | --- |
| Q01 PASS | [Home](fixture-02-overview-dark-1366.png) identifies the workspace and action. [Assistant](fixture-03-assistant-light-390.png) offers manual creation. | First-use comprehension and live setup. |
| Q04 PASS | [Work](fixture-05-tasks-light-390.png) shows scope, task states and three loaded tasks. Recovery checks include filter, pagination and return. | Service-backed deep return after scope changes. |
| Q06 PASS | [Inbox](fixture-16-reviews-light-390.png) shows two advice targets, revision and abbreviated hash with QA limits. | Actual independent reviewer, full exact hash and stale rejection. |
| Q18 PASS | Recorded direction for the approved reference only. | Human assessment of the revised screens. |

### Reproduction and limits

Run python on [baseline.py](baseline.py) from repository root. Exit 0 verified 11 tab families, 106 source basenames, 32 screens, 16 journeys and dependency resolution for 64 cards and 12 gates. This supplements manual contract review.

Web tests and build passed (147 tests). Linux Chromium 138.0.7204.0, Playwright 1.62, synthetic intercepted workspace-recovery-v3 at 100% zoom. [Receipts and image hashes](results.json) include 160 recovery checks and 204 route probes over 17 entries, six widths and both themes. Six [Assistant scenarios](assistant.txt) passed. The initial uncommitted recovery checkout was rejected. Only the clean run counts. Early captures showed loading states, so the recorded sweep waits for network idle. A route probe covers overflow, alerts, script errors and unmatched reads only.

DSN-G01 PARTIAL. [Appearance samples](appearance.json) cover 24 combinations of three pages, two widths, both densities and both themes with reduced motion. Fields are route, width, theme, density, overflow, font size, color and transition duration. On Assistant the mixed-language draft survived appending an example and regained focus after the animation frame. The first synchronous focus probe ran too early. These samples do not certify every contrast pair or density consumer. Q16 still needs real assistive technology, Q17 needs full zoom/reflow coverage, Q18 needs the applicable participant evidence. G02–11 remain dependent. No external actions, human sessions or live calls occurred.

Serve the build on loopback with Vite preview. Use fresh output directories outside Git and set PYTHONPATH to scripts. For [routes.py](routes.py) supply an output directory containing an empty JSON object in preview-workspaces.json. The reference environment used /tmp/chromium. Substitute an installed Chromium path in temporary copies as necessary.

```sh
(cd apps/web && npm test && npm run build)
export PYTHONPATH=scripts
python scripts/smoke_workspace_recovery_browser.py --chrome /tmp/chromium --output "$OUT/recovery"
python scripts/smoke_workspace_assistant_browser.py --chrome /tmp/chromium --evidence-dir "$OUT/assistant"
python docs/acceptance/design-next/44d7e22/routes.py "$OUT"
# Use port 5185 for this last check, 5173 for the others.
python docs/acceptance/design-next/44d7e22/appearance.py
```
