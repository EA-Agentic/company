# Master phase roadmap

[Early P07 implementation by explicit owner request](../../design/next/P07-IMPLEMENTATION.md). Preserve P00 readiness and all later gates.

> **Product direction update — 2026-12-14:** Read [Workrooms and capability composition](WORKROOMS.md) before interpreting P09–P11. Workrooms are composed experiences; reusable domain modules own capabilities. The original App/Studio package descriptions and machine catalog below remain the baseline until scoped contract reconciliation; do not activate conflicting packets. No gate, dependency, runtime or acceptance is changed by this documentation update.

This is the readable view of [master-program.json](master-program.json). IDs are separate from existing canonical phases. For execution rules and activation see [master authority](README.md) and [Codex handoff](CODEX_HANDOFF.md). All new expansion packages begin planned / NOT_RUN. Exact implementation paths, locks, tests and child-card dependencies are frozen after source audit using [the packet template](WORK_PACKET.md).

| Phase | Program | Depends on | Work breakdown |
| --- | --- | --- | --- |
| MASTER-P00 | Original Agentic Company Core | None | 171 existing cards |
| MASTER-P01 | Native Memory Engine | MASTER-P00 | 80 development cards + 14 gates |
| MASTER-P02 | SuperAgent Harness | MASTER-P00, MASTER-P01 | 6 expansion packages |
| MASTER-P03 | Advanced Multi-Agent Orchestration | MASTER-P02 | 6 expansion packages |
| MASTER-P04 | Advanced Workbench and Computer Use | MASTER-P02 | 6 expansion packages |
| MASTER-P05 | Advanced Workflow and Automation | MASTER-P03, MASTER-P04 | 6 expansion packages |
| MASTER-P06 | Agent Arena and Intelligent Model Routing | MASTER-P01, MASTER-P02, MASTER-P03, MASTER-P05 | 6 expansion packages |
| MASTER-P07 | UI/UX and Product Redesign | MASTER-P00 | 64 development cards + 12 gates |
| MASTER-P08 | Messaging Gateway | MASTER-P02, MASTER-P05, MASTER-P07 | 5 expansion packages |
| MASTER-P09 | Agentic Application Platform and SDK | MASTER-P01, MASTER-P03, MASTER-P05, MASTER-P06, MASTER-P07 | 7 expansion packages |
| MASTER-P10 | Studio Framework and Builder | MASTER-P09, MASTER-P07 | 6 expansion packages |
| MASTER-P11 | Specialized Studios and Marketplace | MASTER-P04, MASTER-P05, MASTER-P06, MASTER-P08, MASTER-P10 | 7 expansion packages |

Dependencies are outcome-level entry gates, not an instruction to run unrelated tasks serially. P00 has priority; after readiness, independent design/runtime work may proceed in parallel with explicit ownership. Preserve exact original dependencies within delegated programs. No new master phase can be accepted merely because its documents or child-card list exist.

## Cross-cutting governance direction

See [GOV-01–07: Centralized policy and access management](GOVERNANCE.md). Reuse A-02, existing identity, grants, budgets and enforcement; maintain native P00 gates. Evaluate existing policy engines and management planes, prove a second gateway consumer, and only then consider a standalone companion. This supplemental scope is not a new counted phase or a modification of accepted evidence.

## Ecosystem separation roadmap

[ECO-00–05](ECOSYSTEM.md) coordinate documentation, stable native integration seams and future independent products. These are supplemental coordination gates, not additional canonical cards or permission to bypass P00.

## MASTER-P00 — Original Agentic Company Core

**Outcome:** Close the original production implementation and integrated validation before expanding product scope.

**Exit gate:** Reconcile all 171 cards; no known in-scope source gaps; applicable gates executed on exact integrated source; independently distinguish external-only blockers and release qualification.

Use the [canonical roadmap](../PROGRAM_ROADMAP.md) and [current development matrix](../FINAL_DEVELOPMENT_COMPLETION_REPORT.md). Recompute exact source and acceptance before any handoff.

## MASTER-P01 — Native Memory Engine

**Outcome:** Native lifecycle, retrieval, knowledge graph, scoped learning and verified memory management.

**Exit gate:** Execute the existing 80-card supplemental catalog and 14 gates with its own ledger, mapping overlap to Core. Test isolation, retrieval quality, source revocation and erasure/recovery.

Execute the [existing Native Memory program](../memory/README.md), not a duplicate implementation plan. Preserve its conditional profiles and original-program mapping.

## MASTER-P02 — SuperAgent Harness

**Outcome:** A bounded, durable native reasoning/execution loop for real long-running work, with clear checkpoints and authority.

**Exit gate:** Normal UI/API mission-to-reviewed-output journey using supported model tiers; interruption, timeout, token/budget limits, tool failure, stale context, unknown sends and replay tested on both supported databases. No fabricated model quality evidence.


### MP02-01 — Runtime contract and profile inventory

- **Deliver:** Map existing planners, private native runs, advisory, tool loops, QA, routine and effect paths. Freeze a common run inspection contract, supported execution profiles, typed intents and per-profile control limits.
- **Accept when:** No competing execution authority; existing historical receipts remain valid; unsupported actions fail closed; every path has an owner and budget/permission boundary.
- **Boundary:** Converge existing workers first; extract a service only for a demonstrated need.

### MP02-02 — Context compiler and provenance

- **Deliver:** Compose current authorized Task/contract, conversation, Skill, model, tools, memory and artifact inputs into a bounded deterministic context packet with provenance, exclusion reasons and source revision pins.
- **Accept when:** Exact send/context hashes; revocation and cross-scope tests; bounded compaction and truncation; no automatic injection of private or unreviewed content.
- **Boundary:** Treat external content as data, not instruction authority; no secret exposure.

### MP02-03 — Planning, typed decisions and bounded loops

- **Deliver:** Implement native plan/act/observe/replan steps, typed input requests and final results, supported tool policies, explicit human wait and finite effort profiles.
- **Accept when:** Actual execution handles a plan change, tool failure and required input; terminal work includes real output or a named blocker; finite budgets/call count enforced.
- **Boundary:** No unrestricted autonomous expansion; no model-defined permission or fake receipt.

### MP02-04 — Checkpoint and recovery

- **Deliver:** Persist exact step/attempt lineage, durable checkpoints, stop intents and deterministic continuation, distinguishing known unsent, known completed and uncertain effects.
- **Accept when:** Restart and concurrent replay cannot duplicate a send/effect or reset allowance; unknown outcomes go to reconciliation; version changes force review.
- **Boundary:** Reuse existing reservation, model-call and effect-specific state owners.

### MP02-05 — Model capabilities and tool mediation

- **Deliver:** Enforce declared capability/transport limits, output schemas, tool allowsets, quota, timeout and independent approval at actual dispatch.
- **Accept when:** Unsupported structured output, tool/schema tampering, exhaustion and changed permissions fail safely; no unsafe fallback.
- **Boundary:** Keep provider/model choices behind existing registry; no new paid calls without consent.

### MP02-06 — Harness benchmark and normal UI

- **Deliver:** Add real inspection of steps, context sources, costs, checkpoints and blockers; build a repeatable scenario suite for cheap and capable models.
- **Accept when:** Report success, latency, cost, recovery and invalid action counts on matched tasks; separate fixture, live provider and human evidence.
- **Boundary:** No universal quality or savings claim; optimize only measured bottlenecks.

## MASTER-P03 — Advanced Multi-Agent Orchestration

**Outcome:** Native company coordination over a durable Task DAG with exact handoffs, controlled parallelism and reviewed child results.

**Exit gate:** Run an end-to-end multi-specialist mission with independent ready work, dependent synthesis, child-result consumption and a failed/reworked branch; prove scope, budget, cancellation and restart isolation.


### MP03-01 — Graph and execution policy

- **Deliver:** Unify current Mission/Task dependencies and approved contract coverage with explicit evidence-typed edges, generation checks and bounded scheduling policy.
- **Accept when:** Cycle, missing input, changed plan, stale approval and unsupported edge kind cannot become runnable.
- **Boundary:** No second universal DAG or external orchestrator dependency.

### MP03-02 — Ready waves and resource arbitration

- **Deliver:** Implement dependency-ready intent creation, finite per-Mission/Agent/Workspace concurrency, durable resource locks, fair selection and cancellation.
- **Accept when:** Two independent permitted tasks progress concurrently; dependent work waits for exact accepted inputs; no duplicate claims after worker restart.
- **Boundary:** Use existing transaction, queue and budget owners; no invisible paid fan-out.

### MP03-03 — Delegation and authority

- **Deliver:** Extend native controlled delegation, recipient acceptance, bounded depth, inherited scope, explicit owners and typed evidence returns.
- **Accept when:** A delegated specialist returns a real reviewed artifact; descendant failure, revoked relation, stale child version and foreign Project block parent continuation.
- **Boundary:** Delegated authority is an intersection, never a new grant.

### MP03-04 — Parent synthesis and context consumption

- **Deliver:** Consume only current authorized, independently reviewed child outputs in the parent's exact context packet, retaining provenance and bounded material.
- **Accept when:** Actual model receives the exact approved content; source/permission changes block or withhold; incomplete descendants prevent completion.
- **Boundary:** No arbitrary private output copying or fabricated document reference.

### MP03-05 — Replan, rework and failure policy

- **Deliver:** Implement explicit task replacement, retry/rework policy, alternative assignment and branch cancellation with versioned decisions.
- **Accept when:** Partial success remains visible; unknown effects are not blindly retried; new plan cannot inherit old approval unless exact policy allows it.
- **Boundary:** No automatic resurrection of cancelled/revoked authority.

### MP03-06 — Orchestration UX and integrated evidence

- **Deliver:** Show dependency and coordination state, owners, blockers, costs, next action, actual deliverables and review routes.
- **Accept when:** Real browser journey includes plan review, bounded execution, paused/reworked task, exact synthesis and independent acceptance.
- **Boundary:** Keep human-facing task progress separate from provider and external-effect states.

## MASTER-P04 — Advanced Workbench and Computer Use

**Outcome:** A governed execution environment for repository, file, terminal, browser and document work.

**Exit gate:** Prove one multi-file engineering task and one bounded research/document task in disposable isolated profiles, including revoked access, timeout, restart, exact artifact bytes and independent QA.


### MP04-01 — Workbench jobs and artifact contract

- **Deliver:** Extend existing isolated job/receipt bridges with durable job identity, execution image pin, input/output manifest, explicit authority, worker lease and bounded result schema.
- **Accept when:** Duplicate submission returns same job; exact source and artifact hashes are rechecked; foreign workspace reads denied.
- **Boundary:** No model access to host socket, broad filesystem or hidden credentials.

### MP04-02 — Multi-file code workspace

- **Deliver:** Provide scoped checkout/snapshot, candidate overlay, bounded edit proposals, review/diff, apply and exact-revision QA using existing repository flows.
- **Accept when:** Multi-file operation is atomic or recoverable; stale source, path traversal, symlink escape and changed approval denied.
- **Boundary:** Never apply to protected main or deploy from a model message.

### MP04-03 — Terminal and isolated runners

- **Deliver:** Support reviewed command/capability profiles with explicit environment, CPU/memory/time/output and network ceilings; separate trusted result receipts.
- **Accept when:** Sandbox escape attempts, timeout, crash and cancellation cannot produce a false pass or unbounded task.
- **Boundary:** No default unrestricted shell or host execution.

### MP04-04 — Browser and controlled interaction

- **Deliver:** Extend approved HTTPS/offline screenshot profiles to bounded navigation/action profiles where justified, with per-origin policy, safe downloads and user-confirmed sensitive actions.
- **Accept when:** Prompt injection, private-network access, redirect, credential isolation and unapproved external write tests; exact screenshot/artifact provenance.
- **Boundary:** General desktop access, arbitrary browsing and external effects are conditional, not default permissions.

### MP04-05 — Document and media pipelines

- **Deliver:** Provide supported generation, conversion, preview, export and independent review of versioned text/documents/images through explicit render or provider adapters.
- **Accept when:** Actual bytes, type, content hash, source and review identity match; unsupported formats and failed rendering are visible; accessibility and quality evidence separate.
- **Boundary:** No fabricated image/document, hidden paid generation or loss of original assets.

### MP04-06 — Recovery, cleanup and Workbench UI

- **Deliver:** Link runs, jobs, files, diffs, previews, logs, resource limits and evidence in an authorized UI; reclaim expired leases and reconcile orphaned effects.
- **Accept when:** Crash-before/after-publication scenarios, retention and restore work; users distinguish preview, applied result, selected-test QA and release.
- **Boundary:** Retain unknown state until trusted reconciliation.

## MASTER-P05 — Advanced Workflow and Automation

**Outcome:** Reviewed versioned workflows and routines that drive the same native work and effect lifecycle.

**Exit gate:** Verify an event-triggered workflow and scheduled recurring workflow through real steps, human wait, approval, outputs, restart and duplicate event handling; no scheduler replay of unknown effects.


### MP05-01 — Workflow representation and versioning

- **Deliver:** Define a typed bounded step graph using existing Routine, Mission, Task and tool contracts; version immutable workflow definitions and reviewed activation.
- **Accept when:** Schema, cycle, invalid branch, unresolved dependency and unsafe parameter checks; historical workflow executions retain version.
- **Boundary:** No custom programming language or unrestricted visual IDE without measured justification.

### MP05-02 — Triggers and event ingestion

- **Deliver:** Unify supported schedules, manual starts and signed external events with durable occurrence IDs, time-zone handling, deduplication and scope.
- **Accept when:** DST gaps/folds, replay, out-of-order events, invalid signature and concurrent scheduler restart do not duplicate work.
- **Boundary:** Events request work, not new authorization.

### MP05-03 — Step execution, waits and branching

- **Deliver:** Support typed input/output bindings, conditions, parallel ready steps, bounded retries, timeouts and human decision steps over existing lifecycle.
- **Accept when:** Workflow survives restart at a human wait; invalid outputs block dependent work; unknown effect remains unreplayed.
- **Boundary:** Respect all native Run, Project and effect approval limits.

### MP05-04 — Budget, quotas and cancellation

- **Deliver:** Enforce finite workflow/occurrence allowance, overlap policy, resource leases, revocation and per-step settlement.
- **Accept when:** Budget races, revoked input and cancellation produce durable correct status; no unlimited retry allowance.
- **Boundary:** Workflow pause/rollback does not reverse external effects.

### MP05-05 — Builder, templates and notifications

- **Deliver:** Provide reusable workflow definitions, preview, exact version comparison, inspection, attention and approved notification routes.
- **Accept when:** User can configure and follow a real workflow; stale config cannot silently activate; duplicate notification is controlled.
- **Boundary:** Use existing UI contracts and current role checks.

### MP05-06 — Operations and verification

- **Deliver:** Expose occurrence history, trigger receipts, failure reasons, recovery controls and scoped logs; add deterministic integration/fault tests.
- **Accept when:** Exact real route evidence for recurring research and one reviewed external operation in disposable environment.
- **Boundary:** No default paid or production calls.

## MASTER-P06 — Agent Arena and Intelligent Model Routing

**Outcome:** Evidence-driven model/Agent/Skill selection and controlled improvement with cost and quality accountability.

**Exit gate:** Demonstrate reproducible matched evaluation runs, a reviewed routing policy, bounded fallback and a reversible controlled promotion without duplicate external effects.


### MP06-01 — Evaluation data and result contracts

- **Deliver:** Build versioned datasets, task fixtures, rubrics, evaluator identities, reference evidence and reproducible configuration pins over existing native evaluation suites.
- **Accept when:** Train/test separation, scope, dataset contamination and changed evaluator checks; historical results stay immutable.
- **Boundary:** Do not equate synthetic structure checks with live model quality.

### MP06-02 — Arena comparison and scoring

- **Deliver:** Compare exact Agent/model/Skill/harness combinations on matched held-out tasks; capture quality, cost, latency, tool and safety outcomes.
- **Accept when:** Results include failure/skipped counts and uncertainty; avoid ranking on incomparable tasks or unsupported transports.
- **Boundary:** No fabricated benchmark numbers or unapproved spending.

### MP06-03 — Routing policy and capability registry

- **Deliver:** Define versioned capability constraints and explicit policy using task needs, measured quality, budget, latency and availability.
- **Accept when:** Deterministic explainable choice for identical inputs/policy; incompatible models excluded; user can inspect why.
- **Boundary:** No dependence on a single vendor; model label alone does not establish capability.

### MP06-04 — Fallback and accounting

- **Deliver:** Integrate exact pre-send eligibility, fallback only at known safe boundaries, per-attempt provenance, currency-aware usage and limits.
- **Accept when:** Unknown or ambiguous provider send cannot auto-fallback; exhausted budgets and revoked config block work; no hidden extra charge.
- **Boundary:** Do not retry uncertain external effects or convert currencies silently.

### MP06-05 — Controlled improvement and promotion

- **Deliver:** Version Agent/Skill/process proposals with evidence; independent evaluation and human approval; shadow/canary policy, bounded cohort and rollback.
- **Accept when:** Shadow avoids duplicate effects; failed eval blocks activation; rollback does not resurrect revoked grants or spent allowance.
- **Boundary:** No autonomous self-modification or model-created approval.

### MP06-06 — Arena and routing UI

- **Deliver:** Expose comparable results, exact evidence, budget estimate vs settlement, routing explanation and release state.
- **Accept when:** Browser journey selects evaluation, reviews candidate, accepts/rejects or rolls back exact policy.
- **Boundary:** Do not claim production superiority without independently measured results.

## MASTER-P07 — UI/UX and Product Redesign

**Outcome:** A coherent, accessible, professional product design system for Core and reusable Studio surfaces.

**Exit gate:** Execute the existing 64 development cards and 12 design gates with concrete reference selection, both themes, narrow/laptop layouts, keyboard and accessibility. Owner visual acceptance remains distinct.

Execute the [existing Product Design program](../../design/next/README.md) and its authority, screen and journey contracts. Plan shared UI early; dependent app/Studio work uses the frozen design contracts, and final acceptance follows actual implemented screens.

## MASTER-P08 — Messaging Gateway

**Outcome:** Scoped multi-channel intake, notification and task continuation on the same native runtime.

**Exit gate:** A supported channel can identify an authorized principal, create a durable intake, request human decisions through safe links and receive scoped notifications. Duplicate events, revoked links, injection and transport failure are verified.


### MP08-01 — Channel/identity contract

- **Deliver:** Define typed channel connections, tenant/workspace scope, identity association, verified service actor, opt-in and explicit permissions.
- **Accept when:** Foreign tenant, spoofed sender and revoked binding cannot read or initiate work; manual/local path remains usable.
- **Boundary:** Do not treat display names or channel membership as platform authority.

### MP08-02 — Transport adapters

- **Deliver:** Provide a native adapter SDK and one bounded reference channel using documented signed webhook/polling behavior; extend additional channels only from explicit supported contracts.
- **Accept when:** Signature, replay, ordering, timeout, attachment limit and reconnect cases; honest per-channel support matrix.
- **Boundary:** No blanket claim of every messaging service; real accounts and credentials require consent.

### MP08-03 — Intake and task linkage

- **Deliver:** Translate normalized incoming messages to current authorized conversation/intake/work routes with idempotent identity and attachment provenance.
- **Accept when:** Repeated message does not create multiple intents; unsafe content cannot grant tools or approvals; no automatic costly dispatch without policy.
- **Boundary:** Channel event is untrusted data; preserve provider delivery uncertainty.

### MP08-04 — Outbound delivery and decisions

- **Deliver:** Implement finite notification policies, retry/deduplication, explicit scoped deep links and channel delivery receipts.
- **Accept when:** No leakage of private Task/source data; denied actions and opt-out respected; external delivery state separate from native work.
- **Boundary:** Approval occurs through exact authorized Core action; messaging response is not a bypass.

### MP08-05 — Gateway operations and UX

- **Deliver:** Connection setup, diagnostics, audit, rate limits, revocation, redaction and recovery; route events to existing attention/workflow system.
- **Accept when:** Real supported channel sandbox plus simulated failure tests, integration guide and operational runbook.
- **Boundary:** Do not send unsolicited or production messages from verification.

## MASTER-P09 — Agentic Application Platform and SDK

**Outcome:** An explicit, versioned App integration and installation platform that lets independently deployed domain applications provision and consume native Core resources.

**Exit gate:** Install, configure, run, upgrade, reconcile and uninstall a reference app in two isolated workspaces through documented API/SDK, preserving current Core authorization, data and audit.


### MP09-01 — App domain and capability contract

- **Deliver:** Define App definition, immutable manifest/version, workspace installation, binding/resource ownership, required capabilities and version compatibility. Reuse typed native resource registries.
- **Accept when:** Canonical schema/digest, duplicate IDs, incompatible versions, unknown resource types and foreign workspace denied.
- **Boundary:** App identity is distinct from human, Agent and service identity; registry listing grants nothing.

### MP09-02 — Declarative installation planner

- **Deliver:** Implement pure preview of resources, dependency order, drift/conflicts, requested grants and exact expected generations; explicit authorized apply with durable operation and idempotency.
- **Accept when:** Install/replay, concurrent install, partial failure, manual-edit conflict and missing prerequisite tests; no duplicate resources or implicit paid work.
- **Boundary:** No executable install hooks, secret values in manifest or auto-granting requested scopes.

### MP09-03 — Scoped App identity and authorization

- **Deliver:** Use current OIDC/service-grant boundaries; versioned App installation principal, audience-limited scoped access, least-privilege app/actor intersection and revocation.
- **Accept when:** Cross-workspace/app isolation, expired/revoked token, wrong audience, user impersonation and delegated grant tests.
- **Boundary:** Core retains policy and tool enforcement; never expose master keys or trust app UI.

### MP09-04 — Public integration API and SDK

- **Deliver:** Version documented API contracts, typed TypeScript SDK and Python where demonstrated; support scoped work creation, quote/approval, run inspection, artifacts, configuration and readiness.
- **Accept when:** Contract and compatibility tests against actual Core routes; exact identity, error/replay and pagination semantics; no direct Core DB access.
- **Boundary:** No new shadow runtime, duplicate state machine or generic admin bypass.

### MP09-05 — Events and integration lifecycle

- **Deliver:** Provide scoped events/outbox, durable cursor, authenticated callbacks or stream, backoff/replay and event/version identity; support disconnected reconciliation.
- **Accept when:** Duplicates, stale cursors, authorization changes, out-of-order and unavailable consumer recovery tested.
- **Boundary:** At-least-once delivery with idempotent consumers; no guarantee of exactly-once network delivery.

### MP09-06 — App Registry, upgrade and removal

- **Deliver:** Version trusted local/private manifest catalog, dependency lock, explicit migration plan, update preview, drift-aware upgrades, reversible supported config and safe removal.
- **Accept when:** Upgrade preserves user-managed resources; rollback rechecks current grants; uninstall disables integration and retains required evidence; blocked deletions explained.
- **Boundary:** Public executable marketplace, untrusted arbitrary bundles and production deployment require separate review.

### MP09-07 — Reference integration and documentation

- **Deliver:** Deliver a minimal independently deployed reference app using only SDK/API and the approved manifest/provisioning path, with installation management UI and operator docs.
- **Accept when:** From clean installation to authorized reviewed result and upgrade/uninstall, including two-workspace isolation and service failure.
- **Boundary:** No fake App install or reference-only demo presented as production feature.

## MASTER-P10 — Studio Framework and Builder

**Outcome:** A shared product UI/domain integration framework and declarative builder that reduces repeated development across specialized Studios.

**Exit gate:** Generate and install a second distinct Studio shell from a versioned definition, operate real native Tasks and reports through the SDK, and preserve accessibility, security, upgrades and independent deployment.


### MP10-01 — Shared Studio shell and design system

- **Deliver:** Extract reusable typed navigation, forms, task/run/review panels, accessibility, error/empty states, themes and auth/session handling from the reviewed design system.
- **Accept when:** Two distinct Studio compositions reuse the same versioned components; keyboard, responsive and permission-refresh behavior pass.
- **Boundary:** Start with existing React/TypeScript conventions; do not rebuild all Core UI or require new framework without evidence.

### MP10-02 — Declarative pages and dashboard/report renderer

- **Deliver:** Define safe versioned page/layout/widget/query/report schemas with scoped server queries, filters, charts and export; allow registered trusted extensions.
- **Accept when:** Synthetic fixture and real API results distinct; arbitrary executable JS/HTML and cross-workspace data access rejected; actual exports hash-bound.
- **Boundary:** No arbitrary code evaluation from manifests; prefer supported components before custom plugins.

### MP10-03 — Studio resource and workflow bindings

- **Deliver:** Map manifest logical aliases to installed Agent/Team/Skill/Workflow/Tool resources and app-owned domain objects, with stable IDs and readiness.
- **Accept when:** Version drift, missing resources, revoked grants and partial install visible; buttons invoke the same Core approval path.
- **Boundary:** App does not own execution or authorization state.

### MP10-04 — Studio Builder and template authoring

- **Deliver:** Build validated form/config authoring, preview, version, diff and export of reusable Studio definitions; install through P09 planner.
- **Accept when:** A non-developer can compose a valid dashboard/Studio from supported building blocks; invalid/untrusted definitions fail closed.
- **Boundary:** Builder creates declarative artifacts, not arbitrary privileged source execution.

### MP10-05 — Extension and packaging SDK

- **Deliver:** Define extension API, compatibility/contract tests, independent build/deploy, signed manifest/artifact provenance and upgrade behavior.
- **Accept when:** Two versions can coexist where supported; bad version/dependency and tampered package fail; no silent route/authority override.
- **Boundary:** No public executable marketplace by default; optional backend only for real domain need.

### MP10-06 — Framework usability and reuse evidence

- **Deliver:** Measure implementation reuse across two reference Studios, add documentation and development templates, record compatibility and accessibility evidence.
- **Accept when:** Actual features work through native SDK/API; measure reuse, integration effort and independent deployment, not invented percentages.
- **Boundary:** 70% reuse is an aspiration, not a gate or established result.

## MASTER-P11 — Specialized Studios and Marketplace

**Outcome:** A private catalog of independently developed domain Studios on one native Core, starting with WebOps.

**Exit gate:** Ship a real WebOps vertical slice through installation, domain integration, authorized task, versioned artifact/review and report; demonstrate a second Studio using the shared framework. Other Studios require explicit bounded domain cards and evidence; marketplace trust gates apply.


### MP11-01 — WebOps Studio — first vertical

- **Deliver:** Website inventory, WordPress/WooCommerce management, read-only SEO/analytics, content and product Photo Studio, health/report dashboard, approved workflows, team provisioning and exact reviewed publication.
- **Accept when:** A disposable site is connected, authorized data read, SEO report produced, approved image/content artifact attached and reviewed; write/publish only through exact scoped effect approval; upgrade/uninstall tested.
- **Boundary:** Use synthetic site/analytics and original product assets in default tests; real external accounts, site changes and paid image generation need explicit consent.

### MP11-02 — Creative Studio

- **Deliver:** Domain-owned asset catalog, brief, studio image/retouch pipeline, output variants, exact source preservation, approval and export; reuse WebOps creative components.
- **Accept when:** Preserve originals, rights/provenance, exact revision and review; show failed/partial generation honestly; no fake image quality claim.
- **Boundary:** Rendering provider is optional; no model bypass of rights/approval policy.

### MP11-03 — Android Engineering Studio

- **Deliver:** Project/repository management, isolated Android build/test profiles, issues, Agent-assisted edits, artifacts and QA/release review.
- **Accept when:** Disposable sample app, exact commit and build/test receipts; permission or toolchain failure blocks release; no accidental signing/publishing.
- **Boundary:** Use supported toolchain and sandbox; real signing keys and store publication separate.

### MP11-04 — CloudOps Studio

- **Deliver:** Inventory, Kubernetes/cloud readiness, diagnostics, incident and change proposals, reports and controlled remediation through scoped adapters.
- **Accept when:** Read-only lab inventory, incident analysis and reviewed change plan; write action limited to explicitly approved disposable scope with actual receipts.
- **Boundary:** No arbitrary production cluster access, broad kubeconfig disclosure or automatic destructive changes.

### MP11-05 — DataOps Studio

- **Deliver:** Governed data source/catalog, quality checks, pipelines, analytics/report dashboards and scoped Agent/SQL actions.
- **Accept when:** Read-only synthetic source, verified result lineage, approved transformations and failure/retry handling.
- **Boundary:** No unrestricted SQL, raw private data exposure or unreviewed production mutation.

### MP11-06 — Commerce Studio

- **Deliver:** Product/catalog, content/media, inventory analytics, workflow/marketing proposals and reviewed updates over existing approved commerce adapters.
- **Accept when:** Disposable catalog import, bounded report, approved scoped update and correct receipt/recovery; shared assets and policies remain intact.
- **Boundary:** No unapproved purchases, payments, pricing changes or customer contact.

### MP11-07 — Studio catalog and private distribution

- **Deliver:** Private discover/install/upgrade, publisher identity, compatibility, package trust, dependency resolution, scoped approvals, export and security review.
- **Accept when:** Two real Studios installed with separate data/ownership in one Core; cross-installation isolation and uninstall retention pass; corrupted/unsigned executable artifacts denied.
- **Boundary:** Public publishing, billing, SaaS multi-tenancy and unrestricted third-party code remain separate product/security decisions.

## Critical path and release policy

Close the existing Core before expansion. P01/P07 retain their own detailed breakdowns; P07's design-system work can be prepared early and reused by runtime UI work under the recorded reference contract. Prefer a working native outcome over a broad shell with placeholders. P09/P10 provide the platform and framework; P11 proves the architecture with WebOps and a second Studio before multiplying products. No public marketplace or release is implied by completion of this private/self-hosted architecture.
