# P0 publication and product readiness — 2026-12-16

The owner requests completion of Repository Health, Branding and Product Readiness, explicitly excluding OSS contribution execution. No external applications, spending, provider contact, license changes, production deployment, release or main promotion are authorized by this source checkpoint. This is a coordination/readiness view of existing programs, **not additional counted cards or acceptance**. The master P00 execution assignment and exact-candidate Codex review remain authoritative.

Inspected develop [b20741919581](https://github.com/EA-Agentic/company/commit/b207419195811dc0871a9f05f49e8ba86ac37a39), with unchanged canonical ledgers. [PR #220](https://github.com/EA-Agentic/company/pull/220) merged after its hosted CI and Documentation passed. Source audit corrected obsolete public statements about native classified MCP read, invitation scope and operations; no runtime behavior or history changed.

## Follow-up on 2026-12-20

[GATE-01](../acceptance/gate-01.md) passed on the reviewed integration tree. All twelve direct prerequisites have recorded acceptance. The 71 outstanding cards include 60 in progress, 8 explicitly unstarted and three without ledger entries (E-GATE-02 through E-GATE-04). The planner treats those three as unstarted for scheduling.

The [eight published architecture revisions](ecosystem/INTEGRATION_RECORD.md#architecture-publication-verified-on-2026-12-19) supersede earlier publication references. PR #218 closed. [Draft #117 comparison](https://github.com/EA-Agentic/company/compare/7618e4e565f1768dae7504115897793375c7948c...ecc7d517fae08892eb20c6d812348a8fea236da0) shows eight draft-only and 535 develop-only commits. Review its test fixture and evidence independently before disposition. Issues #114 and #145 remain open.

[Company #243](https://github.com/EA-Agentic/company/pull/243) published the main guide and two walkthrough diagrams after CI and Documentation passed. See the [eight roadmap publications](ecosystem/INTEGRATION_RECORD.md#roadmap-publication-on-2026-12-19). Earlier blockers below describe the December 16 checkpoint.

## Repository health

- Canonical identity and seven public companion publications verified in [publication receipt](ecosystem/BRANDING_PUBLICATION_20261215.json). PR #220 records their commits; exact source readback, not visual acceptance.
- Main PR [#218](https://github.com/EA-Agentic/company/pull/218) changes only README. The final [CI](https://github.com/EA-Agentic/company/actions/runs/49637554710) ran on named GitHub-hosted Ubuntu 24.04 runners: three failures, not a missing self-hosted runner. API: 85 failed, 970 passed, 177 skipped; 69 failures were legacy-task fixture schema/column cases, 12 process-role policy assertions, four schema-table mismatch cases. Web: extensionless `./pendingReads` import. Browser: `.ux-sheet-swatches > div` counted 30 vs expected 13. Documentation and Local installation passed. Develop already has a suffix-correct import and explicit pre-contract Task fixture mapping; do not copy today's full files blindly into old source. The [diagnosis](https://github.com/EA-Agentic/company/pull/218#issuecomment-7749166861) is the verification handoff. No merge or CI weakening until an approved maintenance/release disposition.
- Historical draft [#117](https://github.com/EA-Agentic/company/pull/117) has unique source commits: compare recorded head `ecc7d517fae08892eb20c6d812348a8fea236da0` to current develop, eight draft-only commits and 498 develop-only at inspection. It includes test fixtures and receipts; do not merge stale evidence or delete the branch until Codex confirms preservation/reconciliation.
- [Issue #145](https://github.com/EA-Agentic/company/issues/145): contradiction-source fixes including [PR #161](https://github.com/EA-Agentic/company/pull/161) are integrated; exact independent follow-up remains open even though A-04 has recorded acceptance. [Issue #114](https://github.com/EA-Agentic/company/issues/114): source already contains responsive filter and short-viewport fixes; broader owner-led design work is explicitly not accepted. Do not close either issue solely because CI is green.

### Verified merged branch cleanup set

These refs are ancestors of their preserved targets (GitHub compare), so they contain no unique commits. Deletion requires owner/CLI permission not exposed by the current connector; verify expected head and ancestry again just before deleting. Keep `main`, `develop`, #218 and #117 untouched. Do not delete other historical aliases in bulk.

| Repository | Branch | Verified branch head → target |
| --- | --- | --- |
| company | `docs/brand-public-portfolio-20261215` | `2702eacf4190` → `b20741919581` |
| company | `docs/branding-publication-receipts-20261215` | `00a8c81f69d3` → `b20741919581` |
| company | `docs/fund-readiness-evidence-20261215` | `4e845965c31f` → `b20741919581` |
| .github | `docs/provider-neutral-branding-20261215` | `1b1254f0c65a` → `37c0f97229d2` |
| platform | `docs/provider-neutral-branding-20261215` | `0c6ed34c9355` → `8141be84dd17` |
| company-bootstrap | `docs/provider-neutral-branding-20261215` | `58280e42960d` → `6ff11c90ee06` |
| gateway | `docs/provider-neutral-branding-20261215` | `24d7d9de4a34` → `2fc063877ea4` |
| security-fabric | `docs/provider-neutral-branding-20261215` | `4fdf0301144f` → `afd29437e63c` |
| context-engine | `docs/provider-neutral-branding-20261215` | `cc0b7c5a5511` → `8eecc7da7d07` |
| model-engine | `docs/provider-neutral-branding-20261215` | `1c02322fd2ec` → `ae5d4191a695` |

## Branding at the original inspection

BRAND-01/02/03/04/08 source deliverables and seven companion publications exist (see [branding record](ecosystem/branding/README.md)). Current Company develop source has the public README, existing real historical hero, and the atlas. The claim registry now links the exact narrow native MCP read and SDK evidence. Independent review of pinned references, owner approval of wording/identity, rendering on desktop/mobile and in both themes, and social-preview configuration remain separate. Main README is blocked by its legacy checks. BRAND-05 stays deferred, BRAND-06 genuine-only/optional, BRAND-07/09/10 paused.

## Product readiness (canonical P00)

<img src="../assets/core-acceptance.svg" width="100%" alt="100 — Accepted — Each has a recorded acceptance decision. 60 — In progress — These still need an acceptance decision. 11 — Without a recorded start — 8 unstarted and 3 without entries." />

The two canonical task maps, [core](progress.json) and [program](program-progress.json), were read together with [program mapping](program.json). The additional start records verification work. **100/171 accepted (58.5%) · 160/171 started or accepted (93.6%) · 71 not yet accepted.** Source-bearing starts are 154/154 under the existing definition; this is not proof of implementation completion.

| Milestone | Started or accepted | Accepted | Remaining |
| --- | ---: | ---: | ---: |
| M0 | 14/14 | 14/14 (100.0%) | 0 |
| M1 | 11/11 | 11/11 (100.0%) | 0 |
| M2 | 36/36 | 35/36 (97.2%) | 1 |
| M3 | 18/19 | 17/19 (89.5%) | 2 |
| [M4](../acceptance/m4-results.md) | 14/15 | 12/15 (80.0%) | 3 |
| M5 | 17/18 | 6/18 (33.3%) | 12 |
| M6 | 17/18 | 0/18 (0.0%) | 18 |
| M7 | 11/12 | 1/12 (8.3%) | 11 |
| M8 | 20/23 | 4/23 (17.4%) | 19 |
| M9 | 2/5 | 0/5 (0.0%) | 5 |

### Original P0 status

This table is a dependency readback from the original backlog, not a new task list. Independent gates require exact evidence. P00 contains other priorities and 54 ecosystem plus 17 assurance cards; their dependency closure is still required. Start the dependency-ready rows and re-evaluate after each accepted card. Use existing file/lock scopes and the [master execution assignment](master/CODEX_HANDOFF.md); Codex owns test-source changes, executed gates and integration evidence. No unapproved paid calls, private credentials or production effects.

| Task | Existing deliverable | Unaccepted prerequisite IDs | Existing gates |
| --- | --- | --- | --- |
| GATE-01 | Verify usability of current native capabilities | [Accepted](../acceptance/gate-01.md) | plan, api-unit, api-scope, web, browser |
| GATE-02 | Verify native request output review and recovery | [Live delivery and review](../acceptance/gate-02.md) | plan, api-unit, api-scope, postgres, docker, web, browser, live-model |
| UX-08 | Recompose native Assistant conversation surface | [Accepted](../acceptance/ux-08.md) | web, browser |
| UX-10 | Explain native run progress and recovery | [Accepted](../acceptance/ux-10.md) | web, browser, api-unit |
| UX-11 | Simplify Work filters and preserve shared list-board state | [Accepted](../acceptance/ux-11.md) | web, browser |
| UX-12 | Improve task inspector and return context | [Accepted](../acceptance/ux-12.md) | web, browser |
| UX-14 | Recompose Mission around outcome and actual evidence | [Accepted](../acceptance/m2-delivery.md) | web, browser |
| UX-15 | Render real immutable deliverables as primary review surface | [Accepted](../acceptance/m2-delivery.md) | web, browser, api-unit, api-scope |
| UX-16 | Build precise Inbox review workbench | [Accepted](../acceptance/m2-delivery.md) | web, browser, api-unit, api-scope |
| GATE-03 | Verify the coherent daily collaborative workspace | `GATE-02`, `UX-22` | plan, api-unit, api-scope, postgres, web, browser |
| UX-18 | Create native Agent Studio on existing scoped route | [Accepted](../acceptance/m3-studio.md) | web, browser, api-unit |
| UX-22 | Verify coherent native journey and visual acceptance | [Verification in progress](../acceptance/m3-studio.md) | web, browser, api-unit, api-scope, postgres, docker, live-model, docs, plan |
| GATE-04 | Verify bounded repeatability and additional native capabilities | `GATE-03`, `CTX-02`, `CTX-04`, `CAP-03` | plan, api-unit, api-scope, postgres, docker, web, browser, live-model, docs |
| GATE-05 | Verify a dependable supported private installation | `GATE-04`, `QA-06`, `QA-07`, `QA-08`, `OPS-01`, `OPS-02`, `OPS-03`, `OPS-04`, `OPS-05`, `OPS-06`, `OPS-07`, `OPS-08`, `OPS-09`, `OPS-10`, `REL-01`, `REL-02` | plan, api-scope, postgres, docker, browser, live-model, docs |
| OPS-01 | Verify all native model calls use the existing reservation ledger | Ready for scoped verification/source review | api-unit, postgres, live-model |
| OPS-02 | Rehearse provider credential replacement and revocation | Ready for scoped verification/source review | api-unit, api-scope, postgres, live-model, docs |
| OPS-03 | Add a reviewed master-key rotation and recovery procedure | `OPS-02` | api-unit, postgres, docker, docs |
| OPS-04 | Document and rehearse scoped DB and OIDC secret rotation | Ready for scoped verification/source review | api-unit, postgres, docker, docs |
| OPS-08 | Verify native execution sandbox and independent QA boundaries | `QA-07` | api-unit, api-scope, docker |
| QA-06 | Strengthen migration invariants and supported-version upgrade checks | Ready for scoped verification/source review | api-unit, api-scope, postgres, docker, docs |
| QA-07 | Extend native crash and unknown-effect recovery tests | Ready for scoped verification/source review | api-unit, postgres, docker |
| REL-01 | Execute real native model compatibility and user acceptance | `GATE-02`, `OPS-01` | live-model, browser, api-scope, docs |
| REL-02 | Verify candidate provenance dependency scans and licensing | `QA-06` | api-unit, docker, docs |
| GATE-06 | Verify the full declared release evidence packet | `GATE-05`, `REL-03`, `REL-04` | plan, docs |
| REL-03 | Publish the documented scope and tested upgrade packet | `GATE-05` | docs, plan |
| REL-04 | Assemble and verify the integrated release candidate | `GATE-01`, `GATE-02`, `GATE-03`, `GATE-04`, `GATE-05`, `REL-03` | plan, docs, api-unit, api-scope, postgres, docker, web, browser, live-model |

### Next verification packets

1. Keep the [M1 checks](../acceptance/gate-01.md) green as M2 changes Assistant and Work.
2. Complete the [GATE-02 integrated model check](../acceptance/gate-02.md). Keep issue #114 open for owner review.
3. Review OPS-01/02/04, QA-06/07 on disposable SQLite and restricted PostgreSQL/service environments as their cards require. Use exact current source; legacy fixture schemas must not rely on newer models. Verify reservation coverage, rotation/failure, supported migrations and scoped recovery without touching live secrets. Compare the main failures only in an explicitly authorized old-branch maintenance packet.
4. Work through actual dependency graph for M2–M9, including assurance, GitOps, protocol, memory/evaluation, release and operator requirements. [Candidate inspector](../acceptance/release-candidate.md) is authoritative for integrated qualification. Preserve all prior evidence; no extra acceptance based on a general CI pass.
5. The public readiness source, catalog and read guide now reflect implemented bounded capabilities with historical scoped evidence. Do not claim production readiness, full compatibility, release or support award.

No OSS contribution action or provider application performed. No historical percentages or canonical task states changed.
