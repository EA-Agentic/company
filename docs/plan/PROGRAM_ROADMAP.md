# Unified product roadmap

[Current M0–M5 development batch and integrated verification](M5-INTEGRATED-RETEST.md)

[MASTER-P07 early interface migration](../design/next/P07-IMPLEMENTATION.md) · 64 source entries, 12 separate gates. No change to canonical acceptance.

[Integrated d37498b verification and remaining dependency queue](../acceptance/post-272-d37498b.md). Canonical acceptance is 100/171 (58.5%), with every development-bearing card started. [Earlier 5a0db1a evidence](../acceptance/integrated-5a0db1a.md) remains available.

[Independent M5–M8 changes after d37498b and targeted retest](POST_277_INDEPENDENT.md)

[Post-270 independent development and retest](../acceptance/post-270-independent.md) · [Local acceptance instructions](CODEX_M5_M8_INTEGRATED_HANDOFF.md)

[20 December M5–M8 source checkpoint](../acceptance/m5-m8-independent.md) · [Integrated Local verification assignment](CODEX_M5_M8_INTEGRATED_HANDOFF.md). Source extends the earlier records below. Canonical acceptance is unchanged.

[20 December verification checkpoint](master/FINAL_COMPLETION_REPORT.md) · M1 accepted · [M2 has 35 of 36 accepted](../acceptance/m2-delivery.md) · [M4 has 12 of 15 accepted](../acceptance/m4-results.md) · 100 of 171 accepted.

The [development closure matrix](FINAL_DEVELOPMENT_COMPLETION_REPORT.md) maps the 171 canonical cards to implementation evidence and open checks.

**Product promise:** delegate an outcome and receive the requested result, with a traceable contract, controlled execution, objective evidence and an exact review. A fluent completion report is not completion.

This is the program-level execution index, not a rewrite of the original backlog. It combines the [100 core cards](TASKS.md), [54 ecosystem cards](ECOSYSTEM_EXTENSION.md) and 17 [execution-assurance cards](EXECUTION_ASSURANCE.md). Each ID occurs in one milestone. The original task specs, evidence and dependency graph remain authoritative; [program.json](program.json) is the mapping and additional assurance specification. New cards use [program-progress.json](program-progress.json), with typed evidence before any completion claim. The previous P0-P6 and E0-E5 views remain useful source-level indexes, not additional work to count twice.

![Target program roadmap, M0 through M9](../assets/program-roadmap.svg)

## Product design program — planned 2026-12-07

The owner identifies UI/UX clarity and professional brand presentation as a top product priority and requests a complete redesign plan after expressing dissatisfaction with the previous overall result. The [supplemental product design program](../design/next/README.md) defines 12 phases, 64 source-development cards and 12 separate Codex gates, with 32 screen contracts, 16 journeys, 24 component contracts, proposed tokens, four visual blueprints and updated repository design skills. All future entries are planned / NOT_RUN. The [source mapping](../design/next/BASELINE_AUDIT.md#canonical-program-mapping) preserves the original 171-card denominator, existing acceptance, historical FND-05 records and open #114 follow-up. This plan is not a production redesign, a new milestone or an activation of the paused Memory program. Read [the detailed roadmap](../design/next/ROADMAP.md) before future assignments.

## AI funding and OSS support

The [FUND program](funding/README.md) tracks credits, grants, sponsorship, upstream contribution and application readiness for EA Agentic. Its [eight-phase roadmap](funding/ROADMAP.md) and [progress ledger](funding/funding-progress.json) have a separate denominator and evidence contract. The 171 canonical cards, historical snapshots and acceptance decisions remain intact. External applications, provider contact, billing activation and claims require owner approval.

## Current P0 readiness

The [2026-12-16 P0 publication and product readiness checkpoint](PRODUCT_READINESS_P0.md) records the current canonical-ledger counts, dependency-ready work, repository health and brand acceptance boundaries. This view does not change existing task states or phase denominators.

## Milestones

### Planned Native Memory expansion

The [Native Memory program](memory/README.md), requested on 2026-12-07, adds a detailed future work breakdown for comprehensive native memory: 14 phases, 80 development cards and 14 separate Codex gates. Its [catalog](memory/memory-program.json), [ledger](memory/memory-progress.json), [architecture/contracts](memory/IMPLEMENTATION_CONTRACTS.md) and [agent execution guide](memory/AGENT_EXECUTION_GUIDE.md) make subsequent bounded assignments concrete. All entries start planned / NOT_RUN. The [mapping to existing cards](memory/BASELINE_AND_MAPPING.md) preserves M0–M9, the 171-card denominator and all original evidence; overlapping requirements are not counted twice. No implementation or new acceptance is supplied by the plan. The owner paused its activation on 2026-12-07; continue the original M0–M9 program first.

| Milestone | Target outcome | Exit evidence |
| --- | --- | --- |
| M0 - Foundation | Source, contracts, accepted design, evidence and authority. | Original GATE-00, E-GATE-00 and the constitution/assurance foundation. |
| M1 - Workspace UX | Faithful Home, Assistant, Work and readiness. | Original GATE-01. |
| M2 - Verified Execution | Contract-bound native execution, task waves, evidence, recovery and delivery. | Original GATE-02 and assurance checks for requirements, review and recovery. |
| M3 - Team & Identity | Team, Agent Studio, knowledge, collaboration and Keycloak access. | Original GATE-03 and scoped real-IdP evidence. |
| M4 - Automation | Reviewed routines, triggers, tools and isolated Workbench. | Original GATE-04 and visual verification. |
| M5 - Workspace GitOps | Immutable revisions, branches, reviews, dependency locks and releases. | E-GATE-01, E-GATE-02 and portable config bridge. |
| M6 - Protocols & Ecosystem | Native registries, MCP, A2A, ACP and safe interaction adapters. | E-GATE-03, scoped MCP Apps and Protocol Studio. Optional standards require a decision, not automatic implementation. |
| M7 - Evaluation & Memory | Versioned evaluations, simulation, memory, knowledge and controlled improvement. | E-GATE-04 and scoped Arena/Memory evidence. |
| M8 - Production Readiness | Isolation, identity, quota, security, telemetry, restore and release provenance. | Original GATE-05 and extension operations checks. |
| M9 - Release & Adoption | Integrated exact candidate, tested upgrade, docs and full acceptance. | Original GATE-06, E-GATE-05 and A-17. |

Milestones describe product outcomes and reporting groups, not a serial scheduling dependency. Run a card only when its explicit dependencies are done and a coordinator has assigned its paths/locks and acceptance checks. For example, Keycloak acceptance and isolated evaluation environments require some M8 service work early; the M4 exit needs the M7 skill-evaluation slice. Do not move those dependencies merely to make a chart look sequential. Keep the early native research-to-reviewed-document scenario ahead of broad ecosystem integrations.

M2 Mission completion uses the current approved requirement, criterion, Task and signed or independently reviewed evidence. [A-08 checks](../acceptance/assets/criterion-evidence-boundary/README.md).

## Historical source checkpoint — 2026-12-02

For current counts, use the execution snapshot in this document.

Observed at develop code checkpoint `a51dd48d1fe371361c3c6c5078c96f36bdf9cab4` (2026-12-02), checked against program.json and both progress ledgers. These are count-based accepted-card percentages, not elapsed time or product readiness. M0/M1 coding and contract-documentation deliverables are 100% implemented and merged into develop through [PR #34](https://github.com/ehsanasadi72/agentic-company/pull/34). Sixteen M0/M1 cards remain in progress pending acceptance evidence. M2 has five in-progress cards (TOOL-01, CTX-01, DEL-01, RUN-02 and RUN-03); M3 has two in-progress cards (ORG-04 and ORG-05, [PR #39](https://github.com/ehsanasadi72/agentic-company/pull/39)), bringing the total to 23 in progress; 140 are neither accepted nor in progress. TOOL-01 is integrated into the private native read runtime; RUN-02/RUN-03 code covers this slice without claiming broader delegated authority. CTX-01 now records per-call provenance for native chat, planning and consultation model sends and exposes authorized private Run context ([PR #40](https://github.com/ehsanasadi72/agentic-company/pull/40)); the scoped Task consultation context read is implemented; acceptance remains pending. PR #48 corrects UX-07 private-draft session invalidation, and PR #50 preserves the SQLite model-outcome view during migration 0104; both remain in progress pending Codex evidence. The P0-priority subset contains 52 cards: 8 done, 12 in progress and 32 not started. This is a priority slice of the 171-card program, not a second denominator. Acceptance evidence is pending. See [M2 implementation status](M2_IMPLEMENTATION_STATUS.md). GATE-00 and GATE-01 remain unaccepted pending Codex-owned API, scope, PostgreSQL, browser and visual evidence. See [M0/M1 implementation status](IMPLEMENTATION_STATUS.md) for the separate code-completion ledger. See [integration](INTEGRATION.md) for branch policy and the [capability inventory](../FEATURES.md) for current versus target scope.

| Milestone | Area | Cards | Done | In progress | Completion |
| --- | --- | ---: | ---: | ---: | ---: |
| M0 | Foundation | 14 | 5 | 8 | 35.7% |
| M1 | Workspace UX | 11 | 2 | 8 | 18.2% |
| M2 | Verified Execution | 36 | 1 | 5 | 2.8% |
| M3 | Team & Identity | 19 | 0 | 2 | 0.0% |
| M4 | Automation | 15 | 0 | 0 | 0.0% |
| M5 | Workspace GitOps | 18 | 0 | 0 | 0.0% |
| M6 | Protocols & Ecosystem | 18 | 0 | 0 | 0.0% |
| M7 | Evaluation & Memory | 12 | 0 | 0 | 0.0% |
| M8 | Production Readiness | 23 | 0 | 0 | 0.0% |
| M9 | Release & Adoption | 5 | 0 | 0 | 0.0% |
| Total | Program | 171 | 8 | 23 | 4.7% |

Recompute rather than editing this dated snapshot:

```bash
python3 scripts/program_plan.py validate
python3 scripts/program_plan.py status
python3 scripts/program_plan.py next --limit 8
python3 scripts/implementation_plan.py validate
```

The program validator checks coverage, unique IDs, cross-catalog dependency integrity and new typed progress records. The existing native validator continues to own full core-card checks. Ready means dependency-ready for coordinator review, not a reservation or permission to execute. The extension cards need exact file ownership, detailed gates and reviewed implementation briefs before assignment; the program-level gates are minimums, not protocol or production acceptance on their own. No new card is accepted from a documentation change alone. Neither diagram nor fixture can establish live operation.

## Delivery sequence

- Preserve the historical FND-05 reference/acceptance and current native Run/readiness contracts. The owner-requested new product design program defines future presentation through concrete shared references and bounded screen migrations; its visual acceptance remains separate.
- Start the assurance contract freeze and the original dependency-ready native cards. Use one reviewed mission contract, two native specialists, pinned sources, an immutable Markdown output, interruption and exact revision review as the first vertical result.
- Add native configuration history, reviewed changes, atomic releases and scoped activation. Keep live grants, credentials, cost, work history and irreversible effects outside rollback.
- Expose selected native capabilities via MCP/A2A/ACP and the other reviewed adapters. Keycloak is an optional supported identity provider, not a replacement for native authorization. Protocols and model endpoints do not own the native work state.
- Complete simulation/evaluation, security, actual service recovery, supported live model and final user acceptance. Preserve evidence and changelog after each accepted change.

## Scope and language

All repository-authored code, comments, documentation, examples, diagrams, image text, default prompts, UI labels, test descriptions and commit messages are English. User-authored content at runtime may use its own language; do not corrupt it. No generated screenshot or conceptual image is product acceptance evidence. The visual assets in this guide are editable target diagrams, not current product screenshots.

Read [execution assurance](EXECUTION_ASSURANCE.md), [target architecture](ARCHITECTURE.md), [Workspace Version Control](WORKSPACE_VERSION_CONTROL.md), [interoperability](INTEROPERABILITY.md), [Keycloak identity](KEYCLOAK_IDENTITY.md), [validation](VALIDATION.md) and [handoff](HANDOFF.md) before assigning work.


## Ledger-derived execution snapshot — 2026-12-02

## Codex integration pass — 2026-12-06

[PR #96](https://github.com/ehsanasadi72/agentic-company/pull/96) fixes shared installation, Assistant admission, Run settlement and browser navigation. The [integration record](../acceptance/m9-integration-evidence.md) identifies tested source revisions and disposable environments. QA-02 passed its scoped acceptance gates on the review branch.

## Execution snapshot — 2026-12-14

Snapshot of the canonical ledgers at `d0b4ae762ea574c090a5a1e2eab9636fd3971329`. **Done** means accepted evidence. *Development coverage is the share of accepted or in-progress cards; it is not the percentage of finished implementation.*

| Milestone | Total | Done | In progress | Not started | Untracked | Development coverage* | Accepted |
|---|---:|---:|---:|---:|---:|---:|---:|
| M0 — Foundation | 14 | 14 | 0 | 0 | 0 | 100.0% | 100.0% |
| M1 — Workspace UX | 11 | 6 | 4 | 1 | 0 | 90.9% | 54.5% |
| M2 — Verified Execution | 36 | 18 | 17 | 1 | 0 | 97.2% | 50.0% |
| M3 — Team & Identity | 19 | 8 | 9 | 2 | 0 | 89.5% | 42.1% |
| M4 — Automation | 15 | 0 | 13 | 2 | 0 | 86.7% | 0.0% |
| M5 — Workspace GitOps | 18 | 6 | 11 | 0 | 1 | 94.4% | 33.3% |
| M6 — Protocols & Ecosystem | 18 | 0 | 17 | 0 | 1 | 94.4% | 0.0% |
| M7 — Evaluation & Memory | 12 | 0 | 11 | 0 | 1 | 91.7% | 0.0% |
| M8 — Production Readiness | 23 | 4 | 16 | 3 | 0 | 87.0% | 17.4% |
| M9 — Release & Adoption | 5 | 0 | 2 | 3 | 0 | 40.0% | 0.0% |
| **Total** | 171 | 56 | 100 | 12 | 3 | 91.2% | 32.7% |

[Managed session and delivery revocation](../acceptance/MANAGED_REVOCATION.md) records E-IDN-03. [Configuration history and current access](../acceptance/CONFIGURATION_HISTORY_GATE.md) records E-GATE-01.

Accepted additions include A-04, E-FND-04, E-GATE-00, E-VER-04, DEL-06 and UX-03. The [configuration journey and Run provenance evidence](../acceptance/CONFIGURATION_JOURNEYS.md) records the verified states, exact source and database roles.

- Source follow-up after the latest acceptance: PR #155 addresses the known unavailable-output document eligibility and exclusive-format contradiction; PR #156 adds the strict prompt-versioned native text delivery path. [Task text contract](NATIVE_TASK_TEXT_DELIVERY_20261213.md). The optional [reviewed release requirement](TASK_RELEASE_BINDING_20261213.md) matches live Task admission to exact validation-release dependencies, not runtime activation. All these source changes await independent verification; no additional acceptance is asserted.

- [Corrected continuation and acceptance rerun](../acceptance/continuation-rerun-20261213.md): UX-02 and ORG-01 accepted. A-04 and RUN-06 retain reproduced production gaps.
- [Native Task continuation and compact regression results](../acceptance/task-continuation-20261207.md): migration and restricted role checks pass, as do the original compact browser selectors. Integrated API validation of PRs #148 and #149 is blocked by #150. Acceptance remains 42/171.
- [Compact Assistant and contract validation](../acceptance/compact-thread-20261207.md): both original mobile regressions pass. UX-02, A-04 and ORG-01 have independently reproduced open defects. Acceptance remains 42/171. Subsequent source-only corrections for #114 and #145–147 are tracked in the [Codex follow-up](CODEX_COMPACT_CONTRACT_ROLE_FOLLOWUP_20261207.md); validation remains open.

- DEL-03, RUN-04 and RUN-05 accepted and merged through [PR #136](https://github.com/ehsanasadi72/agentic-company/pull/136). [PR #138](https://github.com/ehsanasadi72/agentic-company/pull/138) integrates the Workspace-first source-lock correction for A-03 (#137); [PR #139](https://github.com/ehsanasadi72/agentic-company/pull/139) integrates the UX-02 zoom/reflow correction (#114). A-03 passed exact-source validation. UX-02 remains open; the targeted narrow-heading and compact Assistant source correction has a [Codex handoff](CODEX_UX02_COMPACT_THREAD_HANDOFF_20261207.md) for exact-candidate verification. [Validation results](../acceptance/source-lock-reflow-20261207.md). RUN-06 has a bounded text-only same-attempt continuation source candidate; acceptance remains open. See [development contract and validation assignment](RUN06_TASK_CHECKPOINT_CONTINUATION.md). [Validation and per-check results](../acceptance/contract-input-20261207.md).
- Accepted completion on the candidate: **52/171 (30.4%)**. Development coverage: **156/171 (91.2%)**.
- Accepted A-11, KNW-03 and E-VER-05 after bounded harness, federated Work search and atomic Agent/Skill ref checks on both database engines. [Dependency-ready evidence](../acceptance/dependency-ready-20261206.md).
- Accepted RUN-07, E-IDN-02 and E-VER-03. Both databases passed the three-scope quota matrix, native Task rework and authority checks, and scoped model, identity and revision validation. [Integrated checkpoint](../acceptance/final-integrated-20261206.md).
- Accepted KNW-02, RUN-02 and RUN-03. Verified bounded import, exact reviewed admission, delegated leaf authority, ordered native read receipts, and accounting on both database engines. RUN-04 and RUN-05 have since been accepted in PR #136; RUN-06 remains open. [Lifecycle evidence](../acceptance/native-lifecycle-20261206.md).
- Accepted GATE-00, A-02, KNW-01, E-IDN-01, E-VER-01 and E-VER-02 in the scoped validation pass. [Native gates and parallel acceptance](../acceptance/native-gates-20261206.md).
- Parallel validation accepted E-FND-02, E-FND-03, CTX-01, TOOL-01, ORG-02 and ORG-04. The PR #111 regressions passed on SQLite and PostgreSQL. FND-05 accepted the current Work layout after the owner approved the comparison and the required checks passed. [UI/UX refinement issue #114](https://github.com/ehsanasadi72/agentic-company/issues/114) retains mobile and broader design follow-up. RUN-06 retains its predecessor gates. [Exact acceptance and owner handoff](../acceptance/parallel-20261206.md).
- [PR #107](https://github.com/ehsanasadi72/agentic-company/pull/107) adds exact ordered native tool proposal/result provenance and paused-parent continuation authority checks. No change to accepted counts; prior CI evidence remains historical. Current work ownership: [parallel Codex assignment](CODEX_PARALLEL_20261206.md).
- M9: **2/5** cards started (40.0% canonical source coverage; 2/2 source-bearing release cards). [PR #95](https://github.com/ehsanasadi72/agentic-company/pull/95) adds exact-candidate inspection, user/upgrade/release contracts and the [final Codex handoff](CODEX_FINAL_HANDOFF.md). Three final evidence gates and remaining M2–M8 implementation gaps are open. See [M9 status](M9_IMPLEMENTATION_STATUS.md). No release, build or acceptance is claimed.
- M8: **20/23** cards started or accepted (87.0% canonical coverage). [PR #94](https://github.com/ehsanasadi72/agentic-company/pull/94) integrated production operations foundations and additive migration 0137. QA-02 through QA-05 are accepted on the candidate. QA-07 and QA-08 have scoped evidence and remain in progress. See [server recovery](../acceptance/m8-private-recovery.md), [native authorization](../acceptance/m8-native-scope.md), [Keycloak identity](../acceptance/IDENTITY.md), [Run interruption](../acceptance/m8-native-recovery.md), [local capacity](../acceptance/CAPACITY.md) and [M8 status](M8_IMPLEMENTATION_STATUS.md).
- M0/M1 have scoped acceptance for A-01, E-FND-01 and API-02. The core foundation gate is accepted. The integrated Workspace and ecosystem foundation gates remain open. [Foundation contracts](../acceptance/m0-foundation-contracts.md) · [Work summaries](../acceptance/m1-work-summary.md).
- M2: **35/36** cards started or accepted (97.2%). DEL-01 passed both scoped acceptance gates. Automatic model invocation, typed delegation and the integrated native delivery journey remain open. [Work-output acceptance](../acceptance/m2-work-outputs.md) · [M2 implementation status](M2_IMPLEMENTATION_STATUS.md).
- [PR #113](https://github.com/ehsanasadi72/agentic-company/pull/113) adds a bounded, explicitly confirmed Local advisory ready-wave endpoint and claim fences (DEL-04/A-07). Native execution, typed/OIDC waves and acceptance remain open. [Codex handoff](CODEX_M2_READY_WAVE_HANDOFF_20261206.md).
- M3: **17/19** cards started. [PR #58](https://github.com/ehsanasadi72/agentic-company/pull/58) adds independent Knowledge result pagination to Work search, reusing the existing bounded ranking with live exact-citation and scope revalidation; PR #57 adds exact document navigation. Privileged managed roles, active directory refresh, queued/workload revocation, actual credential issuance and remaining UX remain open.
- M4: **13/15** cards started (86.7% canonical; 13/13 implementation-bearing cards, excluding GATE-04 and AUTO-06 verification). [PR #65](https://github.com/ehsanasadi72/agentic-company/pull/65) adds occurrence, attention, Workbench, MCP and multi-file source work. [PR #66](https://github.com/ehsanasadi72/agentic-company/pull/66) adds a second reviewed conditional Staging draft field operation. [PR #91](https://github.com/ehsanasadi72/agentic-company/pull/91) adds exact owner-confirmed native occurrence admission, live pre-send checks and UI. [PR #92](https://github.com/ehsanasadi72/agentic-company/pull/92) adds opt-in bounded automatic schedule admission with immutable explicit provider-spend consent. Independent output publication, real provider/worker evidence and wider routine profiles remain open.
- M5: **16/18** cards started (88.9% canonical; 16/16 implementation-bearing cards, excluding E-GATE-01/02). [PR #64](https://github.com/ehsanasadi72/agentic-company/pull/64) adds release candidates, provenance and portable reference manifests. [PR #67](https://github.com/ehsanasadi72/agentic-company/pull/67) adds a dedicated offline local Git bridge, verified object proof, native preview and unprotected-branch import. Runtime activation, cross-workspace content portability, wider resource coverage and acceptance remain incomplete.
- M6: **17/18** cards started (94.4% canonical; no accepted cards). [PR #69](https://github.com/ehsanasadi72/agentic-company/pull/69) transfers exact bounded registry metadata, dependency lock/upgrade preview and inert native Skill archive primitives. Native authorized discovery, quarantine persistence, reviewed installation, and protocol adapters remain open. See [M6 implementation status](https://github.com/ehsanasadi72/agentic-company/blob/develop/docs/plan/M6_IMPLEMENTATION_STATUS.md) for all 18 cards and Codex handoff.
- M6 A2A/ACP/UI: PRs [#79](https://github.com/ehsanasadi72/agentic-company/pull/79), [#80](https://github.com/ehsanasadi72/agentic-company/pull/80), and [#81](https://github.com/ehsanasadi72/agentic-company/pull/81) add scoped A2A status/peer quarantine, exact native ACP proposal bridge, A2UI and MCP Apps review surfaces. All 15 implementation-bearing M6 cards now have substantive partial source; both optional protocol assessments are documented. E-GATE-03 is unaccepted; remaining development and Codex checks are listed in [M6 status](https://github.com/ehsanasadi72/agentic-company/blob/develop/docs/plan/M6_IMPLEMENTATION_STATUS.md).
- M6 follow-up: [PR #82](https://github.com/ehsanasadi72/agentic-company/pull/82) adds immutable OpenAPI native read-grant provenance, transactional CloudEvents operator-pull outbox and routine release registry metadata. No new acceptance; automatic remote delivery and broader remaining M6 integration are not claimed.
- M6: [PR #86](https://github.com/ehsanasadi72/agentic-company/pull/86) adds scoped MCP OAuth resource discovery and database-backed hashed App sessions; broader runtime integration and conformance remain open. Counts unchanged.
- M7: **11/12** cards started (91.7% canonical; no accepted cards). [PR #89](https://github.com/ehsanasadi72/agentic-company/pull/89) adds exact evaluated Skill improvement staging, native change provenance and independent review/activation fences. [PR #88](https://github.com/ehsanasadi72/agentic-company/pull/88) adds immutable per-turn reviewed extractive compaction integrated into native admission, dispatch and context inspection. [PR #87](https://github.com/ehsanasadi72/agentic-company/pull/87) adds exact versioned visual and writing/research Skill evaluation suites and matched native Run comparison. [PR #84](https://github.com/ehsanasadi72/agentic-company/pull/84) adds source-bound private memory proposals, exact owner accept/edit/reject, native memory provenance revalidation, visible relationships, timeline and diff. [PR #83](https://github.com/ehsanasadi72/agentic-company/pull/83) adds versioned native candidate evaluation, dependency impact, isolated synthetic comparison and shadow cohort, independent gate and configuration review UI. Real model/functional/runtime evidence remains open. See [M7 implementation status](https://github.com/ehsanasadi72/agentic-company/blob/develop/docs/plan/M7_IMPLEMENTATION_STATUS.md).
- M6 registry integration: [PR #71](https://github.com/ehsanasadi72/agentic-company/pull/71) adds exact reviewed private release metadata and preview-bound native candidate installation; no activation or new acceptance. Counts unchanged.
- M6 Agent Skills portability: explicit conservative named-directory ZIP profile, strict frontmatter parsing, raw provenance, independently reviewed pending advisory import and deterministic export (0136). Broader compatibility, retention and UI remain open. No new acceptance.
- M6 Skill package integration: [PR #72](https://github.com/ehsanasadi72/agentic-company/pull/72) adds persistent quarantine, exact independent import review and pending native Skill provenance; no script execution, activation or acceptance. Counts unchanged.
- M6 inbound MCP: [PR #73](https://github.com/ehsanasadi72/agentic-company/pull/73) adds exact service-grant tools/resources/prompts and a bounded JSON-only endpoint. No new acceptance.
- M6 outbound MCP: [PR #74](https://github.com/ehsanasadi72/agentic-company/pull/74) adds opt-in isolated same-session catalog/read lifecycle without retry or fallback. No new acceptance.
- Development integration: [PR #55](https://github.com/ehsanasadi72/agentic-company/pull/55), [PR #56](https://github.com/ehsanasadi72/agentic-company/pull/56) and [PR #57](https://github.com/ehsanasadi72/agentic-company/pull/57) target develop; neither M2 nor M3 is declared code-complete or release-ready. See [M2 implementation status](https://github.com/ehsanasadi72/agentic-company/blob/develop/docs/plan/M2_IMPLEMENTATION_STATUS.md), [M3 implementation status](https://github.com/ehsanasadi72/agentic-company/blob/develop/docs/plan/M3_IMPLEMENTATION_STATUS.md) and their Codex handoffs. Tests, builds, deployment and acceptance remain Codex-owned.



### M0–M9 development-only coverage (separate from canonical coverage)

This retains the existing source-start reporting convention and extends the same explicit classification across all ten milestones. Source-bearing cards include technical contracts and optional-protocol decisions. The following 17 execution/acceptance-only cards are excluded from this supplemental denominator: `GATE-00`, `GATE-01`, `GATE-02`, `GATE-03`, `UX-22`, `GATE-04`, `AUTO-06`, `E-GATE-01`, `E-GATE-02`, `E-GATE-03`, `E-GATE-04`, `GATE-05`, `REL-01`, `REL-02`, `GATE-06`, `E-GATE-05`, `A-17`. E-GATE-00 remains included as a source contract. REL-01 and REL-02 require actual provider/user and candidate verification; their prepared tooling is not proof of those checks. All 171 cards remain in the canonical program, with all dependencies and evidence requirements unchanged.

Current ledger snapshot at `6da9c3e1fcc9a6804e3a03b36e1c58b1f261712d`:

| Milestone | Source cards started/accepted | Development-only coverage | All canonical cards started/accepted | Accepted |
|---|---:|---:|---:|---:|
| M0 — Foundation | 13/13 | 100.0% | 14/14 (100.0%) | 12/14 |
| M1 — Workspace UX | 10/10 | 100.0% | 10/11 (90.9%) | 3/11 |
| M2 — Verified Execution | 35/35 | 100.0% | 35/36 (97.2%) | 4/36 |
| M3 — Team & Identity | 17/17 | 100.0% | 17/19 (89.5%) | 4/19 |
| M4 — Automation | 13/13 | 100.0% | 13/15 (86.7%) | 0/15 |
| M5 — Workspace GitOps | 16/16 | 100.0% | 16/18 (88.9%) | 2/18 |
| M6 — Protocols & Ecosystem | 17/17 | 100.0% | 17/18 (94.4%) | 0/18 |
| M7 — Evaluation & Memory | 11/11 | 100.0% | 11/12 (91.7%) | 0/12 |
| M8 — Production Readiness | 20/20 | 100.0% | 20/23 (87.0%) | 4/23 |
| M9 — Release & Adoption | 2/2 | 100.0% | 2/5 (40.0%) | 0/5 |
| **Total** | **154/154** | **100.0%** | **155/171 (90.6%)** | **29/171** |

No source-bearing card is unstarted in the recorded ledgers. This is not a new improvement in the canonical counts and is not an estimate of finished implementation. The user-requested 98% development-source coverage threshold can now be checked independently for every milestone using the read-only reporting command:

```sh
python3 scripts/program_plan.py coverage --min-source-coverage 98
python3 scripts/program_plan.py coverage --json
```

Actual remaining product gaps continue to be tracked in the individual milestone implementation status records and source audit. Codex owns test/acceptance gates; none are closed or treated as passed by this metric. The source owner inspected ledger data without running the reporting command, validators or tests.

2026-12-06 source follow-up: [PR #108](https://github.com/ehsanasadi72/agentic-company/pull/108) adds bounded routine publication/withdrawal, historical configuration and memory provenance, signed archive metadata and restore authority fencing. See [all-milestone source audit](SOURCE_COMPLETION_AUDIT_20261206.md) and [Codex validation handoff](CODEX_PR108_HANDOFF.md). All canonical counts are unchanged; new implementation is unverified.

2026-12-06 source follow-up: [PR #109](https://github.com/ehsanasadi72/agentic-company/pull/109) extends M2 with explicit exact settled native response attachment to a current assigned Task attempt, immutable reviewed-document delegation returns, and the corresponding Task review/Relations UI. Migration 0139 adds API-only receipt history. See [M2 implementation status](M2_IMPLEMENTATION_STATUS.md) and [Codex validation handoff](CODEX_PR109_HANDOFF.md). Canonical counts are unchanged; no autonomous Task dispatch, automatic model-context injection, functional QA, release or new acceptance is claimed.



The [development closure matrix](FINAL_DEVELOPMENT_COMPLETION_REPORT.md)
tracks the 171 original cards, their dependencies, source checkpoints and
acceptance requirements during integrated development review.
