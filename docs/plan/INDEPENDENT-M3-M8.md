# M3 through M8 independent follow-up

Base 66c1b5379ce03d9cf7447fa1032f40b01511e416 on develop, after P07 #293. This packet reserves the paths below. Acceptance stays with the original ledgers. Keep the parallel P07 preview and original data intact.

- M3 UX-22. TeamStructureExplorer.tsx and its list/map navigation. Check filter, page, selection and fallback.
- M4 CAP-03 and A-12. scripts/smoke_m4_handoff.py, the snapshot probe and CI evidence capture. Require precise observed generation and digest correspondence. Never change sandbox settings.
- M5 E-VER-06 and E-UX-01. WorkspaceVersionControl.tsx and the shared contract history selector. Validate immutable publication scope and compare revisions.
- M6 E-INT-03 and E-INT-04. scripts/agentic_acp.py, m6_ag_ui.py and isolated peer checks. No new remote write authority.
- M7 CTX-02 and CTX-04. ConversationCompaction.tsx and SkillImprovements.tsx. Validate source and receipt identity and matched cases.
- M8. RunHistory.tsx, scoped operations and retention readers, offline verification and operational evidence. No schema writes, credential rotation, external calls or automated purges.

## Card dependency snapshot

The last column names unaccepted direct prerequisites on the base. Ready means the dependency ledger allows independent work. It does not imply a runnable human or infrastructure check.

| Phase | Open card | Dependencies |
| --- | --- | --- |
| M3 | GATE-03 | GATE-02, UX-22 |
| M3 | UX-22 | Ready |
| M4 | GATE-04 | GATE-03, CTX-02, CTX-04, CAP-03 |
| M4 | CAP-03 | Ready |
| M4 | A-12 | CAP-03 |
| M5 | E-VER-06 | Ready |
| M5 | E-VER-07 | CTX-04 |
| M5 | E-VER-08 | E-VER-06, E-VER-07 |
| M5 | E-MR-01 | E-VER-08 |
| M5 | E-MR-02 | E-MR-01 |
| M5 | E-REL-01 | E-MR-01 |
| M5 | E-REL-02 | E-REL-01, E-MR-02 |
| M5 | E-UX-01 | Ready |
| M5 | E-UX-02 | E-UX-01, E-MR-01, E-REL-02 |
| M5 | E-GATE-02 | E-UX-02, E-REL-02, GATE-02 |
| M5 | E-GIT-01 | E-REL-01, E-REG-02 |
| M5 | E-GIT-02 | E-GIT-01, E-MR-01 |
| M6 | E-REG-01 | E-REL-01 |
| M6 | E-REG-02 | E-REG-01 |
| M6 | E-REG-03 | E-REG-01, E-REG-02, E-VER-06 |
| M6 | E-MCP-01 | E-VER-06 |
| M6 | E-MCP-02 | E-MCP-01 |
| M6 | E-MCP-03 | E-MCP-02, E-REG-03 |
| M6 | E-MCP-04 | E-MCP-03 |
| M6 | E-INT-01 | E-REG-01 |
| M6 | E-INT-02 | E-INT-01, E-MCP-01 |
| M6 | E-INT-03 | Ready |
| M6 | E-INT-04 | Ready |
| M6 | E-INT-05 | E-INT-04 |
| M6 | E-INT-06 | E-REG-03 |
| M6 | E-GATE-03 | E-REG-03, E-MCP-04, E-INT-02, E-INT-03, E-INT-04, E-INT-05, E-INT-06 |
| M6 | E-OPT-01 | E-INT-02 |
| M6 | E-OPT-02 | E-MCP-04 |
| M6 | A-13 | E-MCP-02, E-INT-05 |
| M6 | A-14 | E-MCP-03, E-INT-02, E-INT-03, E-INT-04 |
| M7 | CTX-02 | Ready |
| M7 | CTX-04 | Ready |
| M7 | E-CI-01 | E-MR-01, CTX-04 |
| M7 | E-CI-02 | E-CI-01, E-REG-03 |
| M7 | E-CI-03 | E-REL-02, E-CI-01, OPS-08 |
| M7 | E-CI-04 | E-CI-03, OPS-01 |
| M7 | E-CI-05 | E-CI-02, E-MR-02, CTX-04 |
| M7 | E-UX-03 | E-UX-02, E-CI-01 |
| M7 | E-GATE-04 | E-GATE-02, E-CI-04, E-CI-05, E-GIT-02, E-UX-03 |
| M7 | A-15 | E-VER-07 |
| M7 | A-16 | E-CI-01, E-CI-03, CTX-04 |
| M8 | GATE-05 | GATE-04, QA-06, QA-07, QA-08, OPS-01, OPS-02, OPS-03, OPS-04, OPS-05, OPS-06, OPS-07, OPS-08, OPS-09, OPS-10, REL-01, REL-02 |
| M8 | OPS-01 | Ready |
| M8 | OPS-02 | Ready |
| M8 | OPS-03 | OPS-02 |
| M8 | OPS-04 | Ready |
| M8 | OPS-08 | QA-07 |
| M8 | QA-06 | Ready |
| M8 | QA-07 | Ready |
| M8 | REL-01 | GATE-02, OPS-01 |
| M8 | REL-02 | QA-06 |
| M8 | OPS-05 | Ready |
| M8 | OPS-06 | OPS-05 |
| M8 | OPS-07 | OPS-01 |
| M8 | OPS-09 | Ready |
| M8 | OPS-10 | OPS-06 |
| M8 | QA-08 | Ready |
| M8 | E-OPS-01 | E-GATE-03, OPS-05, OPS-10 |
| M8 | E-OPS-02 | E-REL-02, QA-06 |
| M8 | E-OPS-03 | E-REG-03, E-GIT-01, REL-02 |

## Implementation record

- [M3 UX-22: keep Team selection on the visible page and expose the actual map fallback](https://github.com/EA-Agentic/company/commit/b8758a7f063cc5d431b55e4b805803bfd77976a7)
- [M4 CAP-03: retain sandbox outcomes and verify the exact downloaded capture across handoffs](https://github.com/EA-Agentic/company/commit/fb56b6e211dcc16f8e00dbb192d6f294c5e414a8)
- [M5 E-VER-06 E-UX-01: page private sources by kind and verify exact publication identities](https://github.com/EA-Agentic/company/commit/9f8fe401e99ecf9c7fdf31faad5a2a8ca7c91ed0)
- [M6 E-INT-03/04: watch an exact ACP proposal and replay AG-UI across independent processes](https://github.com/EA-Agentic/company/commit/81920e1a99b3fe088c0e0b856db2e256587558b6)
- [M7 CTX-02/04: bind compaction to exact source receipts and reject mismatched evaluation cases](https://github.com/EA-Agentic/company/commit/5214fcb339804f01297ecc5bfdb6d40edbf62258)
- [M8 OPS-01/05 and QA-06/07: detect invalid reservation units, check lineage keys and exercise recovery cursors](https://github.com/EA-Agentic/company/commit/688cf71d862086cbf26c9e08b516bf96a6329021)
- [M8 OPS-02/04/09 and QA-08: verify retention chains and restored credential boundaries and reject invalid timing samples](https://github.com/EA-Agentic/company/commit/c0ad50ee7525f84c3459882429512869808c4bbf)

All 16 ready cards received scoped work in this batch. The remaining 49 have at least one open direct prerequisite. The dependency table records the baseline, not a promotion or a claim that full implementation or verification is complete. There is no new runtime service, database migration or production activation.

### Behavior and limits

- M3. The list selects the page holding a map-selected Agent. Filters and page changes clear obsolete inspector selections. The 80-node map limit now exposes the list as active. UX-22 still needs observed human journeys and authorized model evidence.
- M4. CI preserves the exact image and source identity, a denial record or a synthetic isolated screenshot and receipt. The keyboard handoff compares generation, invocation, target, time, redirect chain and digests, then hashes the bytes downloaded from the reviewed link. UI screenshot hashes are separate. A denied user namespace still blocks CAP-03. A capture does not establish functional QA.
- M5. Private source discovery pages models and MCP catalogs separately, 32 per kind. For GET contract-candidates use source_kind and the matching after value in continuations. A missing cursor row requires a reload. Publication verifies workspace, kind, resource, version, revision and digest. The immutable timeline rejects repeated entries. Review wider resource types and release activation separately.
- M6. In an initialized human ACP session use `watch <patch UUID>` for up to six sequential status reads, with a one-second pause between queued observations. It reports changed delivery and evidence state without sending a proposal, echoing the diff or claiming completion. Session cancellation ends observation after any in-flight read. Use the existing separately authorized queued cancellation command for remote cancellation. AG-UI now has a second independent process exercising replay, terminal EOF and revoked access. Packaged multi-host and external IDE evidence is pending.
- M7. Confirmation must match the reviewed selection, source, transcript, cutoff, producer and derived text. A stale read withdraws the preceding preview. Comparison actions require matching case sets and distinct turns. Live matched model quality and independent promotion remain open.
- M8. Invalid reservation amounts are counted even when both sides agree. The Run inspector supports backward event paging with strict cursors. PostgreSQL verification covers parent Run and profile connection scope plus request uniqueness. Recovery tests include per-event replay after process exit. Archive and restore decisions verify every preceding receipt in streamed batches, including idempotent repeats. The disposable recovery rehearsal checks old sessions, denied editors and stale credential versions, with finite duration and positive throughput checks. Actual credentials, old installations, provider reconciliation and supported-host capacity remain separate.

## Codex Local verification assignment

After integration, fetch develop into a clean, separate worktree. Record the exact SHA, tree, versions and isolated fixture identities. Do not disturb the concurrent P07 preview. Use fresh disposable databases and volumes. No live calls, credential changes on real services, production writes, external effects, paid usage, main promotion or settlement of the existing USD 0.019815 reservation. Never weaken browser isolation. Keep all earlier evidence immutable.

1. UX-22. Exercise both themes at 320, 390 and desktop widths. Use a roster over 12 profiles, a map over 80 nodes, a filtered list, selection, Back and keyboard navigation. Capture the selected profile, membership, reported result and permission-loss state. Record human checks only when actually observed.
2. CAP-03. Follow docs/acceptance/m4-results.md on an approved disposable Docker host. Run the signed snapshot and the production browser handoff with empty output directories. Verify the downloaded bytes, all six keyboard views and the CI artifact. Keep host denial, synthetic rendering and user review distinct.
3. E-VER-06 and E-UX-01. Run test_config_publications.py and the configuration browser journey. Check over 64 sources per kind, equal timestamps, mixed kinds, missing cursor, stale versions, role downgrade and historical comparison. No source name or credentials may enter public history.
4. E-INT-03 and E-INT-04. Run scripts/tests/test_agentic_acp.py, test_acp_delivery.py and test_ag_ui_network.py. Exercise watch against synthetic pending, changed, canceled and completed proposals. Verify one cursor on two processes, replay under revocation and no repeated effects. Separate real peer evidence from the fixtures.
5. CTX-02 and CTX-04. Run test_conversation_compaction.py and test_skill_improvements.py. Check manual excerpts and native summaries, changed cutoff, mismatched receipt, refresh failure, missing or surplus cases, duplicate turns, legacy results and forbidden promotion. Observe unchanged canonical history and no unintended dispatch.
6. M8. Run the operational reservation, telemetry, retention, recovery fault, native migration and private server smoke tests. Use the CI restricted PostgreSQL profiles and the disposable capacity rehearsal. Confirm previous event paging, no double dispatch or settlement, stale sessions and credentials denied, missing scope constraints blocked, earlier corrupted archive receipts rejected and no unapproved deletion. Retain host metadata and measured timings.
7. Follow the project plan validators. Submit one sanitized evidence PR against develop with exact receipts, source tree, scope, commands, pass/fail/blocked/skipped counts and remaining acceptance dependencies. Never move a gate based only on this packet or green CI.

## Follow-up verification

- [M4 A-12: read the actual browser response and use the generation-pinned download URL](https://github.com/EA-Agentic/company/commit/0c61e1504d4c15f514ae03d03a3ff27f73a0f052)
- [M7: test matched evaluation and compaction evidence using the production predicates](https://github.com/EA-Agentic/company/commit/b31d68e5ea4cfac006306ec07c8bf6c07e593ddd)

The isolated Node 24 run of `node --test tests/reviewEvidence.test.mjs` passed three cases with zero skips on the production predicates from b31d68e5ea4cfac006306ec07c8bf6c07e593ddd. This checks the matched case sets, the manual source cutoff and the native summary producer. It does not cover browser interaction, a live model or human review.

[PR #294 and hosted check results](https://github.com/EA-Agentic/company/pull/294/checks) provide the integrated status. Use the final tested head and its merge tree for follow-up, not earlier superseded attempts.

## Integration review findings

The [initial build](https://github.com/EA-Agentic/company/actions/runs/52072742201) found a missing import after extracting the Skill comparison checks. The [next build](https://github.com/EA-Agentic/company/actions/runs/52072892743) compiled and passed 152 Web tests. Its synthetic Run history response omitted both replay and reproduction flags returned by the real reader. The browser test now checks the negative case before populating those fields, then checks two pages in both directions. No access check was relaxed. ResourceHistory.tsx now clears stale selection and content on denied or inconsistent pages, mismatched Skill pointers or wrong comparison versions.

- [M7: import the shared per-side score predicate in the comparison details](https://github.com/EA-Agentic/company/commit/a418eaf4fdb878662b88e5ef36869d25ecbdefe1)
- [OPS-05: exercise incomplete history rejection and forward/backward cursor navigation on the API envelope](https://github.com/EA-Agentic/company/commit/66f610199733af3692bc212bf9f2c522c949829f)
- [E-UX-01 and OPS-05: withdraw inconsistent history and isolate recording controls](https://github.com/EA-Agentic/company/commit/0458b31e0e82a6f7a47116b0fba4d3efbaaa50a6)

A separate offline ACP check observed a queued proposal become ready after two synthetic status reads. The projected messages excluded the private diff. External IDE verification remains pending.

## Second source review after #296

Base 8244a4bc309079d0211333a942536676613c3185. The dependency table above still applies. Scope is limited to the following independent paths. There is no acceptance change.

| Phase and card | Source change or existing coverage | Independent verification still needed |
| --- | --- | --- |
| M3 UX-22 | TeamStructureExplorer commits list fallback when refreshed data exceeds 80 nodes and clears departed selections. | Grow and shrink a filtered roster while inspecting page two. Verify Back and keyboard behavior. Human and live evidence remains open. |
| M4 CAP-03 | CI checks PNG bytes against the signed job view, untrusted status and QA boundary before writing checksums including identity. | Run on an approved host, verify a modified image fails. A blocked namespace is still a blocker. |
| M5 E-VER-06, E-UX-01 | WorkspaceVersionControl shares source validation across initial and continued reads. | Exercise mixed kinds, duplicate IDs, wrong workspace, bad cursor and changed permissions. |
| M6 E-INT-03 | ACP watch pins preimage and replacement once available. | Recheck cancellation and changed content on a disposable peer. |
| M6 E-INT-04 | Existing separate-process AG-UI replay covers revocation, terminal EOF and cursor scope. No protocol change here. | Real multi-host peer evidence remains pending. |
| M7 CTX-02, CTX-04 | Compaction checks nonempty review identity and producer token totals. Scoring requires two distinct recorded runs and nonblank outcomes. | Test mismatched usage, absent run IDs, stale preview and real matched evaluations when authorized. |
| M8 OPS-01, OPS-05, QA-07 | Existing reservation drift and process-exit coverage retained. Run history checks terminal recorded state and read-only flags. | Replay interrupted attempts and incomplete history. Keep pending funds untouched. |
| M8 OPS-02, QA-06 | Retention history rejects invalid integer types. Migration inspection filters foreign schema references and reflected unvalidated constraints. | Verify corrupted history and legacy schema on disposable copies only. |
| M8 OPS-04, OPS-09, QA-08 | Recovery checks fingerprint format, known workspace artifact bytes and raw capacity timings. | Rehearse restore with disposable credentials and compare independent capacity runs. |

Codex Local should run the verification assignment above on the exact merged tree and include these cases. Report skipped checks and externally blocked evidence per card. Do not run paid evaluations, promote main or modify the original database, volumes, credentials or USD 0.019815 reservation. Keep GATE-02 and design acceptance separate.

## Integrated Codex verification on cfffa4c

The [independent acceptance packet](../acceptance/design-next/cfffa4c/README.md) records the exact source and tree, 16 dependency-ready cards and 49 dependency-blocked cards. Local namespace denial keeps the signed CAP-03 capture open. Scoped checks on the other 15 cards have observed evidence; the canonical 171-card ledger did not change.

## Independent follow-up after #303

Base a4ab417242b499eabc389e2257cefcdacad7601e. This pass retains the [65 dispositions](../acceptance/design-next/cfffa4c/independent-m3-m8.json) and the [design evidence](../acceptance/design-next/cca3945/README.md). Historical captures belong to their recorded builds. Source changes do not promote gates.

| Scope | New checks and Local assignment |
| --- | --- |
| M3 UX-22 | Inject foreign Team and Agent rows into the roster fixture. Verify search, totals, map and inspector only show the current workspace. |
| M4 CAP-03 | On an approved isolated host retain downloaded PNGs separately from UI captures. Compare the receipt digest for all six downloads. Leave blocked if the sandbox is unavailable. |
| M5 E-VER-06 and E-UX-01 | Change current Agent version between pages. Verify withdrawal on mixed pointers, malformed references and duplicate active revisions. |
| M6 E-INT-03 and E-INT-04 | Exercise stale task versions and changed file paths under ACP watch. Verify AG-UI framing, cursor types and revoked replay across processes. Independent IDE and multi-host evidence remains open. |
| M7 CTX-02 and CTX-04 | Reject invalid summary token counts and blank scenarios. Confirm incomplete comparisons have no passing badges. Live quality and independent promotion remain open. |
| M8 OPS-04 and QA-08 | Use disposable backup and capacity fixtures. Match the retained pre-backup sample against the restored report and reject invalid replay timings. OPS-01, OPS-02, OPS-05, OPS-09, QA-06 and QA-07 retain the earlier verification assignments. |
| P07 DSN-02-08, DSN-05-04 | Check both directions of the prerequisite list with keyboard, zoom, missing references and a foreign owner. No inferred completion. |
| DSN-05-02 | Jump between board columns in both themes. Verify keyboard focus and the exact filtered task set. Return to List. |
| DSN-05-05 and DSN-05-06 | Replace review evidence at the same route. Return focus to the queue summary. Check document review order, decision, version and digest mismatches. Do not retry an uncertain decision automatically. |
| DSN-06-05 and DSN-11-06 | Check incomplete evaluation labels and run python scripts/p07_status.py. Compare pending IDs to the ledger. Record user review separately. |

Codex Local should fetch merged develop in a separate worktree, record commit and tree, run the earlier verification assignment and [draft revalidation](../design/next/P07-DRAFT-REFRESH.md), and cover the table above. Save sanitized results for the tested tree on an evidence PR. Keep original data, credentials, volumes, the USD 0.019815 reservation and historical evidence intact. No paid calls, production deployment, main promotion or sandbox changes. Roll back by reverting the scoped integration commit on a branch off develop and running CI again. No schema or data migration is included.

## Integrated Codex verification on a4ab417

The [current verification packet](../acceptance/design-next/a4ab417/README.md) records 16 dependency-ready and 49 dependency-blocked cards. Restricted PostgreSQL roles and the two isolated capacity runs passed locally. The [frozen candidate's hosted checks](../acceptance/design-next/a4ab417/receipts/baseline-hosted.json) separately retain the registry failure before PostgreSQL testing and the sandbox blocker for CAP-03. Canonical card acceptance is unchanged.


## Independent follow-up to #306

Base `0b4333715cc234333c60bad79b79b5a2456aa718`. The following paths extend the existing work areas. No new grants, schema changes, deployment or acceptance decisions. The original 16 eligible and 49 dependent card counts are unchanged. Keep the 65-card inventory and earlier verification assignments above.

| Scope | Implementation and independent verification |
| --- | --- |
| M3 UX-22 | TeamStructureExplorer filters unresolved reporting endpoints and places keyboard focus on the first profile after pagination. Check filtered page transitions and missing managers in both views. Participant evidence remains required. |
| M4 CAP-03 | WorkbenchJobsPanel drops pending file selection on list replacement and checks job, grant and Run identity. Select a signed file, reload the list and verify it cannot be submitted without reselecting it. Use the approved sandbox only. |
| M5 E-VER-06, E-UX-01 | ResourceHistory checks schema, version and current pointer consistency through inspection, dependency lookup and comparison. Include legacy gaps and a stale page. |
| M6 E-INT-03, E-INT-04 | agentic_acp.py binds path and version across status and watch requests. m6_ag_ui.py checks progression from the resumed event. Test stale observations and independent peer reconnects. No native writes are needed. |
| M7 CTX-02, CTX-04 | reviewEvidence rejects impossible excerpt counts, mixed producers, missing selection provenance and blank comparison identities. Check valid manual and native previews. Do not spend provider funds. |
| M8 QA-06, OPS-05, QA-08 | migration_check excludes partial indexes from full-scope requirements. RunHistory checks predecessor links, event order and final state. The private server rehearsal rejects duplicate inventory before and after restore. Test on disposable data only. Keep OPS-01, OPS-02, OPS-04, OPS-09 and QA-07 checks from the preceding packet. |
| P07 DSN-02-08, DSN-05-04 to 06, DSN-11-06 | TaskDependencyMap links a selection to its stage. ReviewInbox checks pagination and return context. MissionDocuments checks returned feedback. Verify focus at 320px and high zoom, receipt replacement and refresh without repeat submission. scripts/p07_status.py groups the historical ledger by gate and rejects substituted IDs. |

### Codex Local

Fetch the merged develop commit in a clean worktree. Record source and tree, build and verify isolated served assets, then execute the table and [session retest](../design/next/P07-SESSION-RETEST.md). Recheck the remaining independent cases with the original acceptance criteria. Report first attempts separately from retries. Preserve exact blockers for real participants, external peers, sandbox and provider evidence. Attach sanitized evidence and per-card dispositions to a PR against develop. Preserve the original database, volumes, credentials, historical evidence and USD 0.019815 reservation. No paid calls, sandbox relaxation, main promotion or production deployment. Revert this integration on a new branch if necessary.

## Integrated Codex session retest on 0b43337

The [retest packet](../acceptance/design-next/0b43337/README.md) records independent browser checks for roster scope, configuration sources and exact history plus scoped API, protocol and restricted PostgreSQL results. The 16 ready and 49 dependency-blocked dispositions are still separate from acceptance. Assistant content now withdraws after an account switch. The remaining shell identity defect is recorded under DSN-03-04 with exact source and screenshot evidence.
