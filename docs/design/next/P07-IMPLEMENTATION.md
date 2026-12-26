# MASTER-P07 · Implementation register

Base `adf2059793aa4759e5912703dbc1a2c76ca8790a` on develop. Owner requested early P07 work on 22 December. This changes scheduling only. The original 171 dispositions, provider boundaries and design signoff remain separate.

## 00 · Reference decision and observed issues

The three owner captures show a dark, wide Local workspace. The directory runs name and category together when description is absent. Assistant leaves its narrow form against the left of a wide panel. On Home two failed reads look like loose text, with identical retry controls. The Assistant HTTP 500 needs separate local diagnosis. Resource counts and review totals have different owners. Never replace a failed read by a made-up zero.

Use [Work](blueprints/work-desktop.svg), [narrow Work](blueprints/work-mobile.svg), [Assistant](blueprints/assistant-desktop.svg) and [review](blueprints/review-desktop.svg) at the base revision. Choose the list-first, quiet surface treatment, a readable central request column, visible scope and a single mint action. Use slate rather than green for dark neutral surfaces and reserve amber for attention. Keep the existing mark and seven destinations. The [owner approved this direction as the baseline](P07-REFERENCE.md) on 26 December 2026. Preserve the earlier compositions for comparison.

## Route and action boundary

App owns the directory, identity and navigation. WorkspaceView dispatches routes and keeps the Assistant draft. WorkspaceDashboard reads its sections independently. ConversationsPanel owns save and recovery. WorkInbox owns filters and return. ReviewInbox owns exact decisions. The screen links below bind the remaining surfaces to their [route and authority definitions](SCREEN_CONTRACTS.md). Trace the current authenticated workspace through Access, existing client operations and the same resource version before any mutation. A route or a Project link confers no permission. Never turn a display label into a capability.

For every row use the linked journey with its actual actor, state, populated fixture and return destination. Restrict changes to presentation around the named readers and commands. Other files in the original card remain review boundaries. Test keyboard and narrow return, missing access, changed identity, lost connectivity and an uncertain write independently. No retry of a mutation. Keep the review target, QA, cost and external effect separate. New memory features remain unavailable.

| Card | Assigned surface | Screen | Journey | Source prerequisites |
|---|---|---|---|---|
| DSN-00-01 | Reconcile the execution baseline and concrete design defects | S01, S02, S06, S32 | J01, J16 | Base |
| DSN-00-02 | Freeze route, screen and journey coverage | S01, S02, S30, S32 | J01, J16 | DSN-00-01 |
| DSN-00-03 | Prepare and record a concrete visual direction decision | S03, S04, S06, S09 | J01, J03, J05 | DSN-00-01, DSN-00-02 |
| DSN-00-04 | Freeze UI data, action and capability contracts | S05, S07, S09, S30, S32 | J03, J04, J05, J15 | DSN-00-02 |
| DSN-01-01 | Migrate semantic token roles with compatibility aliases | S02, S31 | J16 | DSN-00-03 |
| DSN-01-02 | Apply typography, spacing and responsive geometry | S02, S31 | J01, J16 | DSN-01-01 |
| DSN-01-03 | Unify icon, identity and brand asset usage | S02, S13, S29, S31 | J01, J06 | DSN-00-03, DSN-01-01 |
| DSN-01-04 | Define theme, motion and density preferences | S02, S31 | J16 | DSN-01-01, DSN-01-02 |
| DSN-01-05 | Apply shared product copy and state vocabulary | S05, S09, S19, S32 | J03, J04, J11 | DSN-00-04, DSN-01-01 |
| DSN-02-01 | Complete button, field and form anatomy | S31, S32 | J01, J11 | DSN-01-02, DSN-01-05 |
| DSN-02-02 | Complete loading, empty, stale and error sections | S31, S32 | J04, J15 | DSN-01-05, DSN-02-01 |
| DSN-02-03 | Complete dialogs, drawers and disclosure behavior | S07, S09, S31 | J05, J16 | DSN-02-01, DSN-00-02 |
| DSN-02-04 | Complete collection, toolbar and row patterns | S06, S12, S15, S31 | J05, J07, J16 | DSN-02-01, DSN-02-02 |
| DSN-02-05 | Complete inspector, metadata and timeline patterns | S07, S08, S14, S31 | J03, J04 | DSN-02-02, DSN-02-03 |
| DSN-02-06 | Complete request composer and scoped source picker | S03, S04, S05, S31 | J02, J03, J07 | DSN-02-01, DSN-02-02, DSN-00-04 |
| DSN-02-07 | Complete result, evidence and exact-review patterns | S09, S22, S23, S31 | J05, J10, J14 | DSN-02-03, DSN-02-05, DSN-01-05 |
| DSN-02-08 | Complete graphs and advanced-data alternatives | S08, S16, S22, S31 | J03, J08, J14 | DSN-02-04, DSN-02-05 |
| DSN-03-01 | Migrate the desktop shell and workspace identity | S02 | J01, J16 | DSN-02-01, DSN-02-03, DSN-00-02 |
| DSN-03-02 | Migrate compact and narrow navigation | S02 | J16 | DSN-03-01 |
| DSN-03-03 | Migrate workspace directory and first-use setup | S01, S03, S25 | J01, J02 | DSN-03-01, DSN-02-02 |
| DSN-03-04 | Preserve session, role and scoped navigation recovery | S02, S26, S32 | J12, J16 | DSN-03-01, DSN-02-02, DSN-00-04 |
| DSN-03-05 | Unify command entry and global versus local search | S02, S06, S15 | J07, J16 | DSN-03-01, DSN-02-04 |
| DSN-04-01 | Migrate Home first-outcome composition | S03 | J01, J02 | DSN-03-03, DSN-02-06 |
| DSN-04-02 | Migrate returning Home and attention hierarchy | S03 | J03, J05, J15 | DSN-04-01, DSN-02-05 |
| DSN-04-03 | Migrate Assistant request and proposal flow | S04 | J02, J03 | DSN-04-01, DSN-02-06, DSN-00-04 |
| DSN-04-04 | Migrate conversations and native Run inspection | S05 | J03, J04, J11 | DSN-04-03, DSN-02-05, DSN-02-07 |
| DSN-04-05 | Migrate context, attachments and compaction review | S04, S05 | J02, J07, J08 | DSN-04-03, DSN-00-04 |
| DSN-05-01 | Migrate the Work list and compact toolbar | S06 | J05, J16 | DSN-03-05, DSN-02-04 |
| DSN-05-02 | Migrate the Work board and view continuity | S06, S07 | J04, J16 | DSN-05-01, DSN-02-04 |
| DSN-05-03 | Migrate Task detail, input and recovery actions | S07 | J01, J04, J10 | DSN-05-01, DSN-02-05, DSN-02-07 |
| DSN-05-04 | Migrate Mission outcome, plan and dependency views | S08 | J03, J04, J05 | DSN-05-03, DSN-02-08 |
| DSN-05-05 | Migrate document, evidence and exact review | S09 | J03, J05, J10 | DSN-05-04, DSN-02-07 |
| DSN-05-06 | Migrate Inbox decision triage and return | S12 | J05, J09, J16 | DSN-05-05, DSN-02-04 |
| DSN-05-07 | Migrate Project and Goal work context | S10, S11 | J01, J03, J09 | DSN-05-04, DSN-03-01 |
| DSN-06-01 | Migrate Team roster and role discovery | S13 | J06 | DSN-03-01, DSN-02-04 |
| DSN-06-02 | Migrate Agent creation and template setup | S13, S14 | J06, J11 | DSN-06-01, DSN-02-01 |
| DSN-06-03 | Migrate Agent Studio configuration and test-session view | S14 | J06, J11, J13 | DSN-06-02, DSN-04-04 |
| DSN-06-04 | Migrate Skill library and authoring flow | S17 | J06, J14 | DSN-06-01, DSN-02-07 |
| DSN-06-05 | Migrate Skill improvement review and provenance | S17, S23 | J06, J14 | DSN-06-04, DSN-02-07 |
| DSN-07-01 | Migrate Knowledge discovery and source reading | S15 | J07, J16 | DSN-03-05, DSN-02-04 |
| DSN-07-02 | Migrate import, revision and export lifecycle | S15, S27 | J07 | DSN-07-01, DSN-02-02 |
| DSN-07-03 | Migrate current Memory controls and Studio | S16 | J08 | DSN-07-01, DSN-02-08 |
| DSN-07-04 | Specify capability-gated future Memory and context presentation | S16, S30 | J08, J02 | DSN-07-03, DSN-04-05 |
| DSN-08-01 | Migrate reviewed Routine builder | S11 | J09 | DSN-05-07, DSN-02-01, DSN-02-07 |
| DSN-08-02 | Migrate occurrence, attention and publication history | S11, S12, S09 | J09, J05 | DSN-08-01, DSN-05-06 |
| DSN-08-03 | Migrate Workbench job inspection and output | S28 | J10, J15 | DSN-05-05, DSN-02-05 |
| DSN-08-04 | Migrate code proposals, diffs and QA review | S28, S09 | J10, J05 | DSN-08-03, DSN-02-07 |
| DSN-09-01 | Migrate purpose-based Settings navigation | S18 | J11, J12, J13, J15 | DSN-03-01, DSN-02-03, DSN-00-02 |
| DSN-09-02 | Migrate model connection, capability and assignment setup | S19 | J02, J06, J11 | DSN-09-01, DSN-06-03 |
| DSN-09-03 | Migrate spend, capacity and unknown-request recovery | S19, S24 | J11, J15 | DSN-09-02, DSN-04-04 |
| DSN-09-04 | Migrate members, invitations, identity and service grants | S20, S26 | J12, J13 | DSN-09-01, DSN-03-04 |
| DSN-09-05 | Migrate workspace lifecycle and sensitive transfer settings | S25, S27 | J01, J12, J15 | DSN-09-01, DSN-02-07 |
| DSN-10-01 | Migrate Tools, MCP and Protocol Studio | S21 | J13 | DSN-09-01, DSN-09-04, DSN-02-05 |
| DSN-10-02 | Migrate native configuration history and dependency views | S22 | J14 | DSN-09-01, DSN-02-07, DSN-02-08 |
| DSN-10-03 | Migrate change review, release and rollback presentation | S22 | J14, J05 | DSN-10-02, DSN-05-05 |
| DSN-10-04 | Migrate evaluation, Arena and improvement decisions | S23 | J14 | DSN-10-03, DSN-06-05 |
| DSN-10-05 | Migrate Operations diagnostics and recovery entry | S24 | J15, J11 | DSN-09-03, DSN-10-01, DSN-02-05 |
| DSN-10-06 | Connect advanced evidence and capability discovery | S21, S22, S23, S24, S30 | J13, J14, J15, J16 | DSN-10-01, DSN-10-03, DSN-10-04, DSN-10-05 |
| DSN-11-01 | Resolve integrated authorization, draft and recovery defects | S26, S30, S32 | J02, J04, J12, J16 | DSN-05-06, DSN-06-05, DSN-07-04, DSN-08-04, DSN-09-05, DSN-10-06 |
| DSN-11-02 | Resolve responsive and accessible journey defects | S01, S02, S06, S09, S31, S32 | J01, J05, J16 | DSN-11-01 |
| DSN-11-03 | Resolve visual inconsistency and retire superseded styles | S03, S04, S06, S09, S31 | J01, J03, J05 | DSN-11-01 |
| DSN-11-04 | Resolve measured frontend responsiveness and loading defects | S02, S04, S06, S24, S32 | J02, J15, J16 | DSN-11-01 |
| DSN-11-05 | Align documentation, brand surfaces and onboarding guidance | S29, S01, S03 | J01 | DSN-11-02, DSN-11-03 |
| DSN-11-06 | Record migration closure, reversible rollout and remaining scope | S29, S30, S32 | J03, J05, J15 | DSN-11-02, DSN-11-03, DSN-11-04, DSN-11-05 |

## DSN-07-04 · Future memory boundary

Current Memory Studio shows only the existing authorized proposals, relationships and duplicates. Keep future recall, cross-project export and automatic injection absent until a scoped capability response authorizes that exact operation. Unknown, unsupported and revoked states must never render a preview. On revocation clear selections, abort requests and discard late results. If a capability is introduced, show the selected source revision, destination and removal action before explicit confirmation. A summary is derived context, never the source of record. Validate using J09 and the Memory program before enabling any new producer.

## Interface walkthrough

Open a workspace by its name. The second line identifies the type. The current workspace and selected area stay in the shell. Use Appearance for system, dark or light colors and optional compact desktop rows. A review needing attention can precede the request box. The review queue and task list load separately. A section retry refreshes reads and cannot send a model request.

[Directory](p07/directory-dark-1366.png) · [Home on mobile](p07/home-dark-320x900.png) · [Assistant](p07/assistant-dark-1366.png) · [Assistant on mobile](p07/assistant-light-390.png)

![Home with a pending decision and two active projects](p07/home-dark-1366x768.png)

Draft on Home and continue in Assistant. Saving a request is distinct from approving a priced model response. Choose a manual Task for offline work. Use Work to switch List and Board views or narrow the current collection. Search workspace covers other records. A recorded outcome is not proof of QA. Open the decision in Inbox and inspect its revision, source and authority before approval.

[Work on mobile](p07/work-dark-390x900.png) · [Inbox](p07/reviews-light-1366.png)

![Work queue showing actual fixture owners and recorded states](p07/work-light-1366x768.png)

## Candidate and limitations

Application source `a69072027759a2873f8beea9c901958f6c94743a` has tree `0636cd0b88a34175c89857646cb01c891fc6ed3d`. Local commit aa7184c has the same tree. The subsequent commit adds documentation and evidence only. The [ledger](design-progress.json) records the source contribution for each card. Existing domain controls and authorization remain authoritative. Source integration means a change or an existing path carried into the new design. It does not mean every journey or criterion has passed. All twelve DSN gates remain separate. Final visual signoff remains open.

- Node 24.24.0, Chromium 138.0.7204.0, Playwright 1.62.0, synthetic Local fixtures. Web tests passed 147/147 and the production build succeeded. The WorkspaceView bundle went from 314.66 kB on the earlier shell pass to 78.87 kB after route splitting. This measures a chunk, not end-to-end speed. Check cold navigation on a supported laptop.
- [Workspace recovery](p07/recovery.json) passed 160/160 across both themes. [Accessibility checks](p07/axe.json) cover 32 axe views and five keyboard journeys at each of two widths. Three views have unresolved automated color contrast checks. Examine Knowledge labels and headings plus Mission graph nodes and Task links manually. Screen-reader use, true browser zoom and owner review are separate.
- A separate [geometry probe](p07/geometry.py) rendered 17 read-only destinations in both themes at 320, 390, 1366 and 1853 CSS pixels. The initial incomplete fixture blocked three destinations per profile on missing native-run, routines or configuration reads. The repeat supplied the missing read responses from the repository accessibility fixture. These observations cannot establish backend health. The initial Knowledge build also caught a duplicate direction attribute, removed before the final build.
- Validation handoff: run the existing [design checks](ACCESSIBILITY_AND_VALIDATION.md) against the merged tree in gate order. Start with populated Work, Assistant and Inbox. Exercise a changed target, revoked role, denied attachment, uncertain write, restored draft, narrow navigation and return to paged results. Record direct deep links separately. Keep the 500 diagnosis and live gates independent. Do not use any of the screenshots as proof of provider execution.
- Roll back via a reviewed revert of the integration merge on develop. No schema or capability migration is required. The optional local density preference is inert on older builds. Preserve independent evidence and repeat normal navigation checks after a revert.

## Local diagnostic assignment for the 500

Preserve the current Test workspace. Record running image IDs, API/Web revisions and migration heads. Reproduce Home and Assistant through normal navigation. Correlate each failed read with a sanitized route, timestamp, request ID and first relevant server traceback frame. Compare same-scope direct API and proxy behavior. Inspect schema compatibility, scoped role grants, record shape and response validation. Never export secrets or user content. Do not assume the previous schema check caused the error.

Reproduce on a disposable fixture, add a failing regression and fix the smallest confirmed cause on a separate branch from develop. Keep the original data and volumes. No replay of writes, resets, paid calls or reservation changes. Verify empty and populated data, authorized and denied roles, cross-workspace isolation and UI recovery. Retain the failure and report SHA, tree, test results and any remaining blockers in a PR to develop. Leave production and main alone.

### Work status follow-up

Visual inspection found an extra status marker above the existing row label. [The follow-up](https://github.com/EA-Agentic/company/commit/aa4a6fe0c6ddd58d79d0905cdcef0d88a4701f85) keeps lane dots in Board headings, retains the native list marker and aligns actions to the end of the toolbar. The two Work captures above use this revision. The other six and the earlier matrix belong to the preceding application tree. The production build and 147 Web tests passed again. Direct computed-style checks on populated rows confirmed a single marker and no page overflow at 320, 390, 1366 and 1440 pixels. Recheck all screens on the merged build for design acceptance.
