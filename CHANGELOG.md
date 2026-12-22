# Changelog

## 2026-12-22 — Integrated verification after PR 272

- Record exact d37498b verification for reviewed publication, native summaries, archived upload recovery, managed identity and the restricted Server role overlay. GATE-02 remains offline and canonical acceptance remains 100/171. [Evidence](docs/acceptance/post-272-d37498b.md).

## 2026-12-22 — Private Server role files

- Preserve operator access after restricted-role install. [Existing installation and recovery instructions](docs/plan/OPS04_RECHECK.md).

## 2026-12-22 — Integrated verification

- Record candidate 5a0db1a offline validation, source gaps and both historical reservation states. GATE-02 and CAP-03 remain open. [Evidence](docs/acceptance/integrated-5a0db1a.md).

## 2026-12-19 — Work and Assistant

- Open workspace search from the Work toolbar. Closing Filters discards unapplied changes. An unavailable discussion now leaves the task visible with a message specific to comments.
- Return from an Assistant reply to the unsent draft with Back to message or Escape when the reply itself has focus. Save request has higher contrast in dark mode.

## 2026-12-14 — Mission criterion evidence

- Bind model reports to their originating Task, match functional checks to the reviewed test revision and recheck source access when displaying effective completion. [Verification results](docs/acceptance/assets/criterion-evidence-boundary/README.md).

## 2026-12-14 — Native execution and first-work verification

- Verified exact Task continuation, scoped document review and first-work recovery on the integration branch. The current [171-card review](docs/plan/FINAL_DEVELOPMENT_COMPLETION_REPORT.md) records the source revisions and open gates.
- Rechecked managed identity withdrawal and original configuration pins after migration 0146 on SQLite and restricted PostgreSQL. [Integrated results](docs/acceptance/assets/config-history-gate/integrated-d0b4ae76.json).

## 2026-12-14 — Configuration history integration gate

- Verify exact Agent history, completed native Run pins and withdrawal of managed read access. Retain the cross-service tests in SQLite and restricted PostgreSQL CI. [Gate results](docs/acceptance/CONFIGURATION_HISTORY_GATE.md).

## 2026-12-14 — Managed access revocation

- Verify signed provider logout, lease expiry during an identity-provider outage, stream withdrawal and post-claim authority checks. [Measured results](docs/acceptance/MANAGED_REVOCATION.md).

## 2026-12-14 — Signed-in workspace navigation

- Remove a stale directory switcher after entering a workspace, retain readable workspace identity on narrow screens, and verify direct Task access, navigation history, viewer and archived states. [UX-03 evidence](docs/acceptance/assets/operator-navigation/README.md).

## 2026-12-14 — Configuration review and Run provenance

- Show initialized empty, evaluated and stale candidate states in the configured workspace. Verify history, review, pipeline, release and denied access on desktop and narrow screens.
- Verify exact native Run release and dependency pins after live authority changes. Record the three original-program acceptance decisions with [source-bound evidence](docs/acceptance/CONFIGURATION_JOURNEYS.md).

## 2026-12-14 — Workspace operations and validation

- Rotate native advisory dispatch across workspaces, page MCP catalogs within fixed limits, and surface owner-scoped routine review updates in Goals.
- Bind reviewed conversation excerpts to current Project authority and recheck document origins on consumption. Native text delivery passed on both SQLite and restricted PostgreSQL.
- Enforce the remaining managed access lease in the browser and verify locally supplied attestation bytes for candidate inspection.
- Make the workspace command menu reachable by touch from the mobile navigation drawer. [Navigation receipt](docs/acceptance/assets/operator-navigation/README.md).

## 2026-12-13 — Reviewed release requirement for native Tasks

- Add explicit exact validation-release selection matching in native Task quote/confirmation, immutable Task prompt provenance, original release preservation for checkpoint/input continuation, and Task UI selection/inspection. Current live Agent/Skill, permission and budget fences remain authoritative; no global release activation. [Source contract](docs/plan/TASK_RELEASE_BINDING_20261213.md). Source-only M5 development.

## 2026-12-13 — Typed native Task text delivery (#153)

- Enable an explicit, prompt-versioned inline text final decision for new native text-only Task admissions and their one exact checkpoint child. Keep ordinary referenced finals strict, preserve older prompt framing, persist the exact text/decision/Run origin, require explicit document attachment and independent review, and expose attached documents through the exact Task conversation link. [Source contract](docs/plan/NATIVE_TASK_TEXT_DELIVERY_20261213.md). Source-only; RUN-06 remains open.

## 2026-12-13 — Native output eligibility and exclusive format consistency

- Enforce current native final-output availability at the shared document source snapshot boundary (#154), with exact scoped output resolution and bounded transitive dependency checks. Reject explicitly contradictory mandatory exclusive final-delivery formats before approval (#145). [Codex handoff](docs/plan/CODEX_NATIVE_DELIVERY_CONSISTENCY_20261213.md). Source corrections only; RUN-06 and A-04 remain open.

## 2026-12-13 — Corrected continuation validation

- Accept UX-02 shared primitives and ORG-01 native role setup after browser and database verification. Record the remaining contradictory-contract and typed-final document defects. [Executed validation](docs/acceptance/continuation-rerun-20261213.md).

## 2026-12-07 — Continuation validation

- Verify 0141 upgrade, recovery and access grants, and repeat the compact browser matrix. Record the API startup failure and outstanding native, Mission and role integration checks. [Executed validation](docs/acceptance/task-continuation-20261207.md).

## RUN-06 import-blocker hotfix (#150)

- Restore the indentation of the existing fail-closed checkpoint rejection in `require_task_native_run_current`. The broken integrated candidate was `68f8423416ec81d581cfc3e6ba57b7b7ed39dce5`; Codex recorded the import failure in PR #151. No checkpoint, reservation, authority or execution behavior is intentionally changed beyond restoring the intended conditional rejection. See [rerun instructions](docs/plan/CODEX_RUN06_NATIVE_TASK_CONTINUATION_20261207.md). Source correction only; validation and all open acceptance decisions remain with Codex.

## 2026-12-07 — Compact focus, contract consistency and role setup follow-up

- Address #114 extreme-height Assistant focus obstruction without hiding navigation; reject provably inconsistent mandatory final-delivery cardinalities before Mission approval (#145); use real admission readiness for named model presets (#146); expose scoped unavailable Skill setup warnings in initial team preview (#147). [Codex handoff](docs/plan/CODEX_COMPACT_CONTRACT_ROLE_FOLLOWUP_20261207.md). Source-only candidate; no card acceptance change.

## 2026-12-07 — Bounded native Task checkpoint continuation

- Add an immutable one-child continuation binding and version-pinned Task pause/quote/confirm flow for the existing one-call text-only profile. Require a proved-unsent zero-settled parent, same model and allowance, current Task/contract/source admission, exact checkpoint, atomic reservation and Turn relink. Keep generic Task replay denied; retain historical root and exact child decision/delivery provenance. [Codex handoff](docs/plan/CODEX_RUN06_NATIVE_TASK_CONTINUATION_20261207.md). RUN-06 remains unaccepted; no test/build/deploy by the source owner.

## 2026-12-07 — Compact component and Assistant thread reflow

- Verify both original PR #143 mobile fixes and record remaining focus, contract contradiction, model preset readiness and Skill preview defects. [Executed validation](docs/acceptance/compact-thread-20261207.md).
- Address the two remaining mobile findings in PR #141: preserve natural heading breaks at narrow zoomed widths and restore a viewport-bounded Assistant thread with scrollable overflow, visible privacy context and retained composer controls. [Codex handoff](docs/plan/CODEX_UX02_COMPACT_THREAD_HANDOFF_20261207.md). Source-only correction; UX-02 and #114 remain open. No new acceptance or supplemental program activation.

## 2026-12-07 — Product design and redesign program

- Accept A-03 after independent contract source ordering and native admission tests on both engines. Record two open mobile layout findings and the updated browser evidence. [Acceptance report](docs/acceptance/source-lock-reflow-20261207.md).
- Record the owner's explicit whole-product redesign direction and preserve earlier recovery/FND-05 evidence as historical, scoped records.
- Add `docs/design/next/`: 12 phases, 64 future source-development cards, 12 Codex gates, 32 screen contracts, 16 complete journeys, 24 shared component contracts, proposed semantic tokens, source/visual audit, content/state language, four static composition diagrams, accessibility/usability criteria, machine-readable catalog/ledger and precise agent/Codex handoffs.
- Update the repository journey, UI implementation and UI review skills with progressive reading, bounded work packets, current authority and role-aware validation instructions.
- Reconcile DESIGN, AGENTS, roadmap and design-entry guidance without changing production UI, historical ledgers or the paused Memory implementation.
- No tests, validators, builds, browser execution, migration execution, provider calls, deployments or new acceptance. Original program remains 41/171 accepted at the planning baseline; all new implementation entries are planned / NOT_RUN.

## 2026-12-07 — Core program continuation scope

- Record the owner-directed pause of the supplemental Native Memory program, preserve the original accepted ledger, and link the merged A-03/UX-02 source corrections and [remaining RUN-06 development contract](docs/plan/RUN06_TASK_CHECKPOINT_CONTINUATION.md). Planning for the remaining continuation is not source implementation or acceptance.

## 2026-12-07 — Component sheet zoom reflow

- Remove the shared 320 px minimum body width and make the component sheet and task dependency controls shrink or wrap without hiding overflow. [Codex handoff](docs/plan/CODEX_UX02_REFLOW_HANDOFF_20261207.md). UX-02 remains unaccepted until the exact browser reflow and keyboard gates pass; broader #114 visual refinement remains open.

## 2026-12-07 — Mission contract source lock ordering

- Acquire the native Workspace write fence before Knowledge, artifact and Skill source locks and before final queued import publication; preserve exact authority, expiry, archive-safe revocation and CAS. Correct the lock inversion reported in #137. [Codex handoff](docs/plan/CODEX_CONTRACT_SOURCE_LOCK_HANDOFF_20261207.md). Source correction only; A-03 remains unaccepted pending restricted PostgreSQL verification.

## 2026-12-07 — Contract and Task input validation

- Accept DEL-03 typed dependencies, RUN-04 missing input and RUN-05 stopping. Record the mobile component-sheet overflow at 200% zoom (#114). Verify Task questions and explicit new-attempt confirmation on desktop and mobile. Record restricted PostgreSQL deadlock #137. [Validation report](docs/acceptance/contract-input-20261207.md).

## 2026-12-07 — Comprehensive native memory implementation plan

- Record the [Native Memory program](docs/plan/memory/README.md): 14 phases, 80 development cards and 14 Codex acceptance gates, initially planned / NOT_RUN.
- Document the existing source baseline and a source-backed comparison of Hindsight, Mem0, Zep/Graphiti, Letta, Cognee and GBrain, with edition/version caveats and 32 proposed capability families.
- Specify native authority, source provenance, hybrid retrieval, temporal graphs, bounded reasoning, active/session memory, context/cache contracts, governed learning, sharing, portability, privacy and deletion-safe recovery.
- Add common DTO/operation/error/limit contracts, a dependency catalog/progress ledger, a single-card agent work-packet guide and exact future Codex validation assignments.
- Preserve original M0–M9 cards, acceptance evidence and metrics. Planning only: no production-source, test, build, migration execution, provider call or deployment change; implementation remains for a later assignment.

## 2026-12-06 — Native lifecycle repairs and Knowledge acceptance

- Verify exact first admission, no-call pause/resume, invalid-checkpoint withholding, stale Task attachment, independent reviewed return and covered contract binding on SQLite and restricted PostgreSQL.
- Accept A-11, KNW-03 and E-VER-05. Verify populated migration 0140 downgrade refusal and restricted roles. Record the Task input status issue as #131. [Dependency-ready evidence](docs/acceptance/dependency-ready-20261206.md).
- Accept RUN-07, E-IDN-02 and E-VER-03 after explicit model selection, managed Viewer mapping and scoped revision history checks on both databases. Verify quota concurrency and rework. [Integrated validation record](docs/acceptance/final-integrated-20261206.md).
- Accept RUN-02 and RUN-03 after bounded delegated leaf and continuation checks, scoped tool receipts and every-call accounting. Accept KNW-02 after queue capacity, rollback, worker interruption and source revocation checks. Report missing Mission contract input eligibility in [issue #127](https://github.com/ehsanasadi72/agentic-company/issues/127). [Lifecycle evidence](docs/acceptance/native-lifecycle-20261206.md).

## 2026-12-06 — Native execution and dependency-ready validation

- Add isolated regression coverage for native Run admission, typed decisions, stop and recovery accounting, document attachment and reviewed delegation return. Record confirmed production defects with exact reproduction cases.
- Accept the baseline contract gate, trusted constitution, retrieval benchmark, disposable Keycloak fixture and scoped Agent/Skill revision history. Preserve separate development and acceptance counts.

## 2026-12-06 — Work visual acceptance

- Record the owner's acceptance of the current desktop and mobile Work layout and close FND-05 with the source-bound comparison and integrated browser checks.

## 2026-12-06 — Bounded advisory ready-wave admission (PR #113)

- Atomically queue one or two explicitly confirmed, versioned Local Tasks against the current approved Mission contract and plan; reuse the existing advisory dispatcher and finite slot ceiling.
- Serialize SQLite dispatch claims and deny archived Workspace or changed Project scope before claim. Grant only Project-link metadata to the restricted dispatcher.
- Keep native typed/OIDC execution, automatic successor admission and acceptance open. See [Codex handoff](docs/plan/CODEX_M2_READY_WAVE_HANDOFF_20261206.md).

## 2026-12-06 — Parallel foundation, identity and native Run validation (PR #110)

- Accept the typed configuration and authority contracts, exact native context provenance, scoped Task discussion and OIDC invitations on recorded plan, API and restricted PostgreSQL evidence.
- Keep valid discussion drafts when a linked attachment becomes unavailable. Share the Workspace membership fence with compatible scoped writes, and verify comment revisions, Project revocation and invitation races.
- Validate exact sequential and resumed provider payloads with deterministic responses. Record the SQLite allowance race and paused reduced-allowance readiness defect for the M2 production owner.
- Verify the PR #111 repairs on both storage engines, including concurrent finite allowance, text-only continuation, reduced reservations in both cost units, idempotent resume and fail-closed revoked or unknown parent history. TOOL-01 passes its scoped gates.
- Update the disposable restore rehearsal for the exact-backup review fence and verify revocation of a restored invitation. Refresh the [acceptance record](docs/acceptance/parallel-20261206.md), paired Work screenshots and both ledgers.

## 2026-12-06 — M2 native Task document attachment and reviewed delegation returns (PR #109)

- Bind explicit attachment of exact settled native response bytes to the current assigned Task attempt and source/Project/contract authority; preserve origin-linked history.
- Require current exact independent document review and shared bytes for typed dependencies; bind advisory proof to the delivered Task consultation.
- Add append-only scoped reviewed-document delegation receipts (migration 0139), independent reviewer confirmation, exact lineage, idempotency, stale generation handling, role fences and receipt SHA events.
- Expose exact child document selection, byte inspection, return confirmation and deep links; invalidate stale relation reads after access or scope change. Keep human decisions distinct from worker context and QA/release.
- Update card ownership and Codex validation handoff. No new acceptance, test execution, build, migration execution or deployment claimed.

## 2026-12-06 — M4–M8 source follow-up (PR #108)

- Native exact settled routine output inspection, explicit review consent and withdrawal, independent decision and managed text publication; additive migration 0138 and scoped API-only records.
- Revalidate historical Run Agent/Skill pins and memory source ownership, settlement and private attachment provenance.
- Preserve detached signature metadata in quarantined Skill downloads without granting import or trust authority.
- Fence restored transient authority and supported startup behind exact-backup operator review; strict bounded provider master-key input.
- Reconcile all ten milestones in the source audit and record focused Codex validation. No test/build/deploy or new acceptance claimed.

## 2026-12-06 — M2 exact tool context and continuation (PR #107)

- Bind native bundle tool reads and replay to the exact recorded provider proposal, deterministic call identity and linked completed receipt.
- Preserve prior provider message framing and verify ordered assistant/tool pairs before the next send fence; withhold unverifiable historical context without changing stored digests.
- Fix paused-parent read-only authority revalidation after Turn relink, reject expanded continuation authority and correct trailing not-sent sequence handling.
- Record parallel Codex regression/acceptance and independent Foundation/Identity assignment. Four M2 cards remain in progress; no new migration, tests, build, deployment or acceptance by the development owner.

## Unreleased — Local installation and release validation

- Register the full schema for Alembic, standalone readiness and the read-only integrity audit.
- Install the planner outcome view during Local bootstrap. Migrate opt-in Local role deployments before applying grants and start their API without schema bootstrap.
- Restore assistant draft tests under Node.js 24 and bring validation fixtures and generated task views in line with current contracts.
- Add release-inspector regression coverage and reject evidence that identifies one image as both API and Web.
- Bind Assistant readiness to the saved turn and exercise the real Local journey through an API restart.
- Pin historical migration fixtures to their schema boundary. Record the [isolated integration results](docs/acceptance/m9-integration-evidence.md).
- Add an isolated CI job for the complete PostgreSQL process-role suite with sanitized source, schema and case evidence.
- Exercise native Run recovery across abrupt worker exits and verify persisted replies, reservations and settlement without resending.
- Preserve exact queued Run replays and cancellation before provider dispatch. Scope displayed stop controls to the current editor.
- Preserve the original Assistant follow-up consent across concurrent starts and honor the latest persisted pause or cancel at settlement.
- Block Local schema upgrades while application writers are active and require a clean checkout for exact PostgreSQL CI receipts.
- Fence server migration and recovery while writers are active, refresh the pinned Web builder, and verify restricted-role backup and restore in isolated CI.
- Make Escape close the command palette and return focus to its visible opener. Update the recovery fixture to exercise current navigation, draft, work and Mission states.
- Load Agent readiness on profile expansion and record measured Team and isolated server capacity.
- Declare the browser profile and access-token subject mappings in the disposable Keycloak realm and verify browser and API token handling over trusted HTTPS.
- Keep approved patch and functional QA references tied to current eligible evidence, and serialize research output references consistently in the list and Run detail.
- Recheck Project executor generation and Workspace access before counting private Runs in the Work summary.
- Update the authoritative resource inventory and record reviewed mission evidence and resource ownership contracts.
- Match Run inspection to the worker's first-call text framing and preserve the recorded digest across prompt revisions.
- Rehearse private-server backup and restore with isolated PostgreSQL roles and retain a sanitized CI receipt. Refresh the pinned Node builder and fence maintenance against active application writers.

## M9 — Release preparation and final Codex handoff (PR #95)

- Add a read-only exact-candidate release inspector for Git source/tree, migration ancestry, dependency inputs, canonical ledgers, typed integrated receipts, image/attestation identity, support matrix and scenario coverage.
- Prepare source-aligned user journeys, explicit unsupported boundaries, a data-preserving upgrade/recovery contract, and an integrated candidate record.
- Transfer remaining declared development, tests, builds and isolated validation/evidence work to Codex. REL-03/04 are in progress; GATE-06, E-GATE-05 and A-17 remain unaccepted. No runtime execution, release tag, image publication or deployment.

## M8 — Production readiness source checkpoint (PR #94)

- Extend the native authorization matrix to peer Projects, Run reconnect and revoked artifacts. Keep retained browser snapshots in an isolated synthetic fixture.
- Verify centrally enforced Workspace route denials for each member role. Distinguish Memory read failures from confirmed empty results and discard stale detail after refresh.
- Native reservation and settlement guards, outstanding-reservation quota and fair single-worker selection.
- Shared worker inventory, reservation health, scoped Run trace and optional redacted HTTP logs.
- Private redacted audit export/spool and retention inventory; no physical purge.
- Offline atomic provider master-key rotation, scoped credential maintenance procedures and read-only restored-state inspection.
- Private detached Ed25519 Skill signatures and workspace trust allow-set; additive schema revision 0137 and critical PostgreSQL readiness constraints.
- Fourteen source/runbook cards in progress; nine verification-only cards not started. No tests, builds, migration execution, deployments or new acceptance by the development owner. Remaining development boundaries and Codex ownership documented.

- M6: add explicitly selected Agent Skills named-directory ZIP quarantine, bounded strict frontmatter parsing, raw archive and local manifest pins, reviewed advisory-body mapping, and deterministic standard export (0136). No scripts or metadata grants, automatic activation, or new acceptance.

- M4: add opt-in independently reviewed automatic schedule profile and bounded PostgreSQL API control-plane scheduler; one due slot commits one exact native occurrence and reservation atomically. No missed-slot catch-up, tool expansion or event-driven automatic dispatch. Show actual native settlement and owner-only recorded response digest; no verified delivery claim.

- M4: add explicit reviewed owner-confirmed native routine Run admission with exact full-capacity and active Skill pins, immutable occurrence link, overlap/aggregate limits, current routine-state claim and pre-send fences, and occurrence UI (0135). Legacy review-only definitions do not activate automatically.
- M2/M5/M7: flush native configuration provenance before linking a reserved Run in the same transaction, and revalidate the exact reviewed compacted context in the native link owner rather than rejecting long compacted history as raw context.

- M7: stage exact evaluated Skill improvements through pending native configuration changes with immutable provenance, independent evaluation/review, explicit protected activation fences and a scoped owner UI (PR #89).

- M7: add explicit exact per-turn owner-reviewed extractive compaction (0133), immutable source/constraint selection, unchanged canonical/recent history, native admission/dispatch and context inspection, and response setup review. No automatic model summary or acceptance.

- M7: preserve legacy visual evaluation and add immutable writing/research Skill suite, exact suite pins (0132), matched native Run configuration/bounds and required case comparison, with suite choice and rubric/results in the existing improvement UI. No automatic activation or acceptance.

- M6: add exact path-specific MCP protected-resource metadata and 401 discovery through the web proxy; replace process-local MCP Apps sessions with short-lived hashed database sessions and narrow API-only privileges (0131). No new execution authority or acceptance.

- Record exact M6/M7 merged source checkpoints, current ledgers and ancestry of the 62 retained historical branches. Physical ref deletion remains unsupported by the connector; no acceptance claimed.

- M7: add exact private reply memory proposals and immutable owner decisions (0130), shared native memory creation, live source-reference revalidation, bounded current relationship graph and revision timeline/diff; integrate staged proposals and Memory Studio in Conversation/Knowledge UI. No automatic extraction, retrieval or acceptance claimed.

- M7: introduce immutable reviewed native evaluation suites and candidate receipts (0129), exact dependency impact, isolated structural/synthetic policy comparison, deterministic shadow cohort and stop, independent native merge/release gate and candidate evaluation UI. No external evidence or activation claimed.

- M6: persist reviewed OpenAPI static GET imports and native read-grant provenance; append exact native CloudEvents outbox in occurrence transaction with configured pull consumer and digest-bound operator acknowledgment (0128); extend reviewed release registry to Routine revisions.

- M6: add exact allowlisted A2UI native review and optional MCP Apps reviewer-bound session/resource with sandboxed first-party host; separate native approval and no new execution authority. All M6 implementation-bearing cards now have partial source; acceptance remains open.

- M6: add exact human/Task/contract/checkout-scoped native ACP v1 stdio coding proposal bridge, bounded native diff and QA status; preserve native patch approval and no IDE filesystem/terminal or claimed remote cancellation.

- M6: add release-pinned private A2A status server and explicit peer observation with dedicated distinct-audience service token verification and immutable API-only response quarantine (0127). No work admission, cancellation or claimed conformance.

- M6: add a human-authorized MCP proposal-only adapter for the existing native staging draft-label effect; shared native proposal admission, no approval or execution bypass.

- M6: add admin Protocol Studio source/configuration inventory, catalog change counts and non-executing exact MCP read preview; record conditional optional discovery/workload identity and commerce decisions without enabling new authority.

- M6: add bounded owner-scoped AG-UI state snapshot SSE with live authorization and Run-bound reconnect; add signed structured CloudEvents ingress mapping and restricted OpenAPI exact GET import preview; no execution authority or claimed conformance.

- M6: add a private opt-in virtual MCP native-read gateway with bounded namespaced catalogs, live exact grant filtering, shared strict JSON framing and persistent rate limits; remote aggregation remains open.

## M6 — Explicit outbound MCP session lifecycle

- Add an opt-in one-use JSON session for exact approved endpoints, bounded memory-only session IDs, same-session catalog verification/read and best-effort teardown; preserve stateless behavior, no retry/fallback/credential forwarding. Recheck target on late result. No new acceptance.

## M6 — Exact service-grant MCP read endpoint

- Add a bounded stateless native MCP endpoint for existing OIDC service grants, with exact workspace or Task tool/resource/prompt projections, pinned version and live scope revalidation. No arbitrary execution, human token forwarding, automatic OAuth discovery or new acceptance.

## M6 — Persistent native Skill quarantine

- Add API-only bounded immutable package storage and reviewed native Skill import receipts (migration 0126). Exact archive/manifest/native pins, independent OIDC reviewer and native version fencing produce a pending advisory revision only.
- Export explicitly selected exact native revision bytes; no package scripts execute, no runtime authority or new acceptance is granted.

## M6 — Private native release registry and candidate installation

- Project exact reviewed native Agent, Skill and Blueprint release revisions into a workspace-private catalog; revalidate live release review and native tree integrity.
- Preview dependency impact and install an exact reviewed release only to an unprotected native configuration branch with preview/head CAS and idempotent native commit events. No activation or new acceptance.

## 2026-12-05 — Offline reconciliation and branch audit

- Preserve the exact two historical M6 review documents alongside the two previously merged source blobs; record original bundle tree equivalence and exact remote branch ancestry.
- Keep unrelated WIP, main and acceptance ledgers unchanged. All 47 audited extra refs are already integrated; physical branch deletion is unavailable through the connector. No runtime, test, build or deployment changes.

## 2026-12-04 — M6 registry foundations (PR #69)

- Transfer exact reviewed offline typed registry metadata, deterministic dependency locks and upgrade/impact previews, plus bounded native Skill archive interchange returning inert quarantine data.
- Keep native authorization, persistence, installation, release activation, external protocol integration and acceptance open. No test/build/deploy execution by the development owner.

## 2026-12-03 — Native Workbench job and signed receipt bridge (PR #68)

- Add an immutable scoped job bound to an existing native Run, exact fixed-capability grant, source and image; expose operator bundle and verified receipt/artifact in Run details. The separate runner signs the exact outcome; API/model processes do not receive Docker access. No automatic model tool invocation or acceptance.

## 2026-12-03 — Optional offline configuration Git bridge (PR #67)

- Export to a dedicated local Git ref with compare-and-swap and import a verified commit/tree/blob proof into an unprotected native branch. Explicit review and scope checks remain required; no automatic remote transfer or runtime activation.

## 2026-12-03 — Second reviewed external operation (PR #66)

- Add opt-in conditional draft summary replacement, field-specific credential and receipt verification, through the existing reviewed send/recovery path. No production publishing or actual remote write.

## 2026-12-03 — Bounded Automation capabilities (PR #65)

- Persist scoped, deduplicated schedule/event occurrence intents and personal attention state; keep execution blocked pending native dispatch.
- Add exact-grant operator-classified MCP reads using the existing stateless catalog contract.
- Add deterministic outline, PDF and DOCX Workbench profiles, reviewed public HTML capture and screenshot evidence identity.
- Add bounded multi-file review and atomic private candidate overlay helpers. No live worktree mutation, deployment or new acceptance.

## 2026-12-03 — Reviewed configuration release candidates (PR #64)

- Record actual Agent and selected Skill revisions at private native Run admission; expose owner-scoped provenance without inventing legacy history.
- Resolve exact Routine and custom Blueprint references and dependency locks in native configuration trees.
- Export/import scoped reference-only manifests via preview and branch CAS, and record immutable reviewed release candidates with sandbox/staging selection history. No runtime activation or external Git transport.

## 2026-12-03 — Work and review continuity (PR #63)

- Preserve scoped Work/Attention queue return context, synchronize applied filters and draft, bound page restoration, and improve task cancellation and asynchronous access fences.
- Distinguish Assistant/specialist/private-note mode and saved requests from native output-reference integrity; retain reference composition and improve mobile transcript layout.
- Prevent stale review links from silently authorizing newer records. Secured execution review binds exact ID/control version/evidence hash with approved-plan and CAS checks. No QA or release authority is granted.

## 2026-12-03 — Native resource history (PR #60)

- Introduce immutable Agent profile snapshots, actual current-profile migration baseline and transactional creation/edit/template revision capture (0119).
- Add workspace-scoped typed Agent and existing Skill revision history, exact digest-checked field diff and current Skill resolution with no historical-lock claim.
- Add contextual Agent Detail History and Skill Builder exact comparisons, bounded pages and session/access invalidation.
- Revoke API update/delete on immutable Agent revision records; no worker permissions or runtime activation added. M5 remains incomplete; Codex owns validation and rollout.

## 2026-12-03 — Delegation return lineage (PR #59)

- Bind advisory review and child-return evidence to the exact delivered consultation for the Task.
- Revalidate descendant receipts within the existing bounded delegation lineage; preserve receipt digests.
- Narrow interaction-worker consultation metadata privileges and document the Codex role rollout and acceptance handoff. DEL-05 remains in progress; typed-document delegation is still open.

## 2026-12-03 — Scoped Knowledge pagination (PR #58)

- Page current authorized Knowledge matches independently from Tasks and documents; bind the cursor to workspace, actor, query, category and exact citation, and reject stale or revoked anchors.
- Preserve the existing candidate ceiling, relevance rules and standalone search/model-context limits; no migration or authority change.
- Record branch audit and exact Codex handoff; KNW-03 remains in progress pending acceptance. No test/build/deploy or new acceptance evidence.

## 2026-12-03 — Native document workflow (PR #57)

- Add exact native response selection and inspection, immutable document preview/download, visibility consent and independent revision review/history to Mission and Task screens.
- Scope document candidates before limits; isolate private source metadata and strengthen replay and current write-authority checks.
- Link Work search results to exact document views and correct continuation call and history bindings.
- No new acceptance evidence; M2/M3 implementation remains incomplete.

## 2026-12-03 — M2/M3 bounded execution hardening (PR #56)

- Add versioned bounded advisory Task context packets and migration 0118 with exact handoff/approved plan/contract/Project/prerequisite proof fences.
- Add owner-scoped recorded continuation lineage and attempt events/costs on the Run inspector, with no replay authority.
- Add Fast, Research, Engineering and High-assurance version-1 read harness profiles to explicit native bundle quotes; existing grants, budget and approvals remain authoritative.
- Recheck managed Viewer access at response delivery and body-chunk boundaries; add read-only actual synthetic Agent test result inspection.
- Keep M2/M3 incomplete; update ledger-derived coverage and Codex handoffs. No tests/build/deploy/acceptance performed.

## 2026-12-03 — M2/M3 combined development checkpoint

- Recheck current functional QA proof in Work, criterion and review paths; preserve recorded historical outcomes without reporting current success.
- Bind advisory child delegation to current approved contract, inheritable Project scope, depth and exact return proof; narrow worker metadata grants.
- Add opt-in signed OIDC back-channel logout, provider session bindings and durable anti-resurrection fences (0117); default disabled.
- Combine M2 and M3 source histories without rewriting refs. Refresh README, both roadmaps, both ledgers and Codex handoffs. M2/M3 are not complete; no new tests/build/deploy/acceptance.

## 2026-12-03 — M3 draft identity and discovery checkpoint

- Reviewed managed Viewer mapping and verified-login lease reconciliation (0115), bounded expiry, explicit revocation and Settings controls.
- Separate audience-bound service identities and versioned metadata read grants (0116), grant administration, audit and non-issuing credential-intent revalidation.
- Scope-first Work search, independent cursor pages, discussion authorization guards and import-session fencing.
- 17/19 M3 cards in progress; 0 accepted. Privileged managed roles, full revocation/refresh, native workload broker and remaining UX are open. Draft only; no test/build/deploy/CI or acceptance run.

## Unreleased — M3 development checkpoint

- Add human Task discussion with append-only revisions, exact membership checks and shared-artifact references (0112), with manual and Mission Task UI.
- Add retrieval benchmark v2, version-bound file replacement and bounded import capacity (0113), scoped Work discovery and safer source drafts.
- Add private one-shot Agent Studio test sessions (0114), version/quote checks, team/settings/skill/memory UX improvements.
- Add admin-only, non-authoritative identity mapping preview and optional isolated Keycloak fixture. Authoritative reconciliation, revocation and workload identity remain open.
- Draft PR #55 targets develop; 15/19 M3 cards in progress, zero accepted. No tests/build/deployment/acceptance performed by the implementation owner.

## Unreleased — M0–M2 development integration

- Reconcile native continuation ORM mappings with migration 0110 and the model profile capability default with migration 0111; keep worker model presets read-only and grant only required stop/receipt update columns.
- Preserve approved dependency edges, reject unreviewed additions to contract-bound Tasks and cap active advisory dispatches at two per Mission under the graph lock. Uncertain linked Runs retain their slots.
- Offer native research/writing and engineering/review role presets with explicit outstanding setup, no implicit authority or model enablement.
- Preserve prior development and integrated branch histories. M2 remains incomplete; no product tests, builds, deployments or acceptance runs were performed by the implementation owner.

## Unreleased — M2 offline typed dependencies / delivery proof

- Add approved-plan typed dependency evidence and explicit manual-start/task-board blockers, preserving legacy advisory prerequisites.
- Recheck mission state and approved queued owner/specialist authority without widening worker grants. New typed automatic dispatch remains blocked pending reviewed execution policy.
- Rebind persisted functional-QA evidence to current Task generation, exact artifact/recipe/owner pins and independent review; withhold stale evidence from current delivery and QA detail.
- DEL-03, DEL-04 and DEL-06 remain in progress. Update the roadmap, ledger and Codex handoff; no product tests, builds, deployments or remote Git writes performed.

## Unreleased — M2 RUN-06 / RUN-07

- Add hash-bound native Run continuation checkpoints, immutable parent linkage, provider-call context pins, verified read-receipt restoration, and safe handling of proven-unsent versus unknown provider calls. Resume creates a new paid Run and revalidates model/config/price/capacity/budget, references, attachments, skills and grant authority. Migration 0110 adds continuation and tool-call checkpoint fields.
- Add explicit per-agent model presets (economy, balanced, vision, tool use, structured output), operator-declared profile capability flags, admin mapping APIs and start-flow selection. Pin preset key/version and capability state in Run config snapshots; reject disabled/incompatible models without fallback. Migration 0111 adds capability flags and preset mappings.
- RUN-06 and RUN-07 remain in progress pending Codex SQLite/PostgreSQL, API-unit/API-scope, race, compatibility and browser acceptance evidence. No tests/builds/deployments were run by the implementation owner.


## Unreleased — M2 RUN-04 / RUN-05

- Add typed native chat decisions: strict version-1 final/output-reference and input-required envelopes, immutable hash-bound receipts, exact Run/context origin, scoped Work Output verification, bounded repeat-input handling, API/UI projection, and transcript safety. Migration 0108 adds the native decision receipt table.
- Add safe-boundary Run pause/cancel: durable stop intent, paused state and migration 0109; prevent subsequent model/tool steps after the stop fence, settle only known usage, preserve ambiguous sends as unknown, honor stop intent during worker recovery, and expose pause/cancel controls in the native Run UI.
- RUN-04 and RUN-05 remain in progress pending Codex API-unit/API-scope/PostgreSQL/migration/browser evidence. Task-version linkage for generic chat turns remains explicit null until a real task binding exists. No tests, builds, or deployments were run by the implementation owner.


## Unreleased

- Fix M2 integration compatibility: metadata-only mission models, SQLite batch migration with view preservation, least-privilege dispatcher contract reads and fail-closed document download authorization.

- Pin Mission Task materialization and advisory dispatch to the approved contract revision and digest; reject stale Task/dispatch pins and prevent contract replacement after work has started or been dispatched.

- Add immutable Mission contract revisions and criterion-linked evidence (A-03/A-04/A-05/A-08): preserve the exact original request and approved-plan digest, require mandatory requirement/decision/criterion coverage over same-Mission Tasks, version approved changes, and distinguish reported/available evidence from independently accepted PASS evidence.

- Add durable native document revisions and exact human review (DEL-02/API-03/A-10) with migration 0107, completed/settled Run and per-call context provenance, explicit visibility, source reauthorization on every read, immutable artifact hashes, append-only review history and optimistic review versions. Add the document kind to the scoped Work outputs feed.

- Preserve `mission_plan_model_outcomes` while SQLite rebuilds `model_runs` for migration 0104, and keep the missing platform-root error aligned with the explicit parent allow-set contract.

- Clear private Assistant drafts when the authenticated read/session context is invalidated, while preserving them across same-identity permission refreshes and navigation.

- Fix Company Constitution validation ordering so a reversed parent/child hierarchy reports the hierarchy violation before checking for the platform root. Preserve the mandatory platform allow-set and all fail-closed authority limits.
- Preserve the legacy bounded Work summary label when older summary projections omit `matched_count`; current API responses continue to distinguish scanned rows from matched rows. No workspace-wide total is inferred.

- Expose exact Task consultation Run context through a scoped read endpoint. Reconstruct the current authorized source inputs, compare their digest to the immutable handoff and recorded call, and withhold source metadata when work, authority, Skills or delegated/rework evidence changed. Keep worker lifecycle restrictions unchanged. No provider request, write or raw prompt exposure is added.

- Record immutable per-call context manifests at the existing model-call send fence (migration 0106 after Workspace invitations). Pin canonical payload/message/schema digests, admitted context/configuration pins, ordered scoped tool receipts and token bounds. Capture conversation, planning and consultation calls; expose currently authorized private Run manifests without retaining prompt bodies or credentials. A fence is not proof of provider receipt. Deploy the matching API and model worker after migration.

- Add OIDC Workspace invitations (ORG-04/ORG-05): exact issuer/subject identity, reviewed role, finite expiry, hash-only one-time token storage, serialized grant/consume/revoke transitions, current creator authority and sanitized audit events. Migration 0105 adds API-only invitation storage. Existing Workspace Administration supports create/copy/revoke and state history; a dedicated fragment landing supports explicit authenticated acceptance without outbound mail or persisted browser token storage.

- Add the DEL-01 scoped work-output collection and native Run research output reference. Project existing task reports, code proposals, applied edits, static/functional QA evidence and eligible private research exports with actual source identities, verified byte/receipt hashes, scoped review facts and bounded pagination. Keep legacy document revision IDs nullable and reauthorize existing download/export routes.

- Add an additive CTX-01 context manifest to authorized reference previews and private Run inspection. Reconstruct the initial pinned history, reference, Skill and image metadata, redact unavailable groups, and distinguish declared token bounds from actual provider usage. Later tool-call context remains outside this initial projection.

- Connect TOOL-01/RUN-02/RUN-03 to opt-in private conversation read bundles: exact reviewed readiness/start quote, immutable versioned native policy, additive migration 0104, sequential provider/tool calls, deterministic scoped grant resolution, committed call fences, immutable receipt replay and bounded settlement. Add the primary-plus-additional-grant conversation UI. Legacy single-grant admission stays independently supported. Stop old workers before applying migration 0104 and deploy the matching API and worker together; no write/delegation authority is enabled.

- Apply Project-conversation scope before aggregating actor-private Agent model-run counts in the Work summary, preventing a Project-filtered view from including the same Agent's runs from other Projects.
- Preserve unsent Assistant drafts across same-identity session and permission refreshes while keeping draft state isolated by identity and workspace.
- Close the mobile workspace drawer on workspace changes, keep workspace recents identity-scoped, and exclude archived workspaces from active/recent switcher results.
- Suppress command-menu create actions in archived workspaces and link server-authoritative readiness blockers to known, scoped in-workspace destinations.
- Settle Home's mission-source generation on both success and failure so a failed refresh reaches its explicit error state rather than remaining in loading.
- Require the Company Constitution platform root to declare an explicit action allow-set; child policy layers cannot supply the root authority ceiling.
- Expand the synthetic component sheet to cover all semantic navigation/action/status tokens and empty/ready/access states; correct the documented component-sheet route.

- Normalize accepted policy action, deny and approval sets to immutable frozensets inside the frozen Company Constitution layer, preventing retained mutable set references from changing authority after construction.

- Keep Team profile loading independent from the Agent-owned Work summary request. Slow or unavailable activity data no longer blocks the profile directory; stale summary responses are discarded after a newer refresh or workspace change.

- Harden the Company Constitution evaluator against malformed policy records and recheck live Workspace membership together with Project executor grants at every Project execution boundary. Removing or downgrading an OIDC Workspace member now invalidates an otherwise stale enabled Project executor record; the reserved local-operator exception remains local-only.

- Show server-authoritative `save_task` readiness in the native manual-task form as well as Setup. Keep the readiness snapshot informational and short-lived; the create endpoint remains responsible for rechecking authorization and prerequisites.

- Extend the shared UI button primitive with an explicit pending state (`aria-busy`, disabled interaction and progress cursor); add pending/error examples to the component sheet so the visual language documents these states.

- Extract shared request label/input primitives for Home and Assistant without moving draft ownership. Keep private text, Project context and attachment request IDs in the existing identity/workspace-scoped draft owners; Home now labels an existing draft as Continue in Assistant.

- Consume the same bounded Work summary on Home, Work and Team. Home shows visible-work board counts; Team shows Agent-owned task counts and actor-private conversation run states per profile, without treating an enabled profile as a running Agent. Truncated scans and unavailable private activity remain explicit.

- Add a first-use Home empty-state browser fixture and verify the model-independent manual task destination while preserving a read-only visual test boundary.

- Add a Home partial-source failure browser check: an unavailable review queue is shown as unknown while independent workspace work remains visible, never as a false zero.

- Add a navigable design-system contrast record and repair strict documentation navigation for the visual-acceptance evidence.

- Extend responsive navigation acceptance across the seven primary areas and secondary Projects/Missions/Goals destinations, including desktop direct-route/back navigation and mobile drawer selection/focus behavior.

- Expose the synthetic design-system sheet at `/__design/components` for local visual review; add light/dark token contrast checks, mixed-direction content and 200% zoom coverage to the design-system acceptance matrix.

- Add a workspace-scoped Ctrl/Cmd+K command menu for accessible pages, current-workspace Projects and capability-gated task/mission/Assistant/review actions; include keyboard search, selection, Escape and focus-return coverage in the production browser matrix.

- Set the Home request field's responsive minimum height before paint and remeasure on composer/viewport resize; assert the computed and inline 62px minimum height at 320px.

- Extend the filtered Work summary with actor-owned admitted/running model-run counts, separate waiting decisions, blocked work and unverified QA reports. Private runs from other principals are excluded. Add a PostgreSQL 17 snapshot test for Codex-owned validation, proving the summary uses one repeatable-read snapshot under concurrent task transitions.

- Add a typed v1 company-constitution evaluator that intersects the platform route registry, live workspace role and project executor scope. Denies, scopes, minimum limits and mandatory approvals compose monotonically; unknown routes, schema versions and missing parent allow-sets fail closed. Add unit coverage for precedence and negative cases.

- Add exact M0 extension briefs for authoritative resource ownership, typed version-control contracts, identity/protocol security, version-control design journeys and the extension freeze gate. Freeze mission requirement/criterion/evidence semantics and the v1 company-constitution policy hierarchy without claiming later persistence or protocol features are implemented.

- Fix the Home request composer at 320px so its textarea keeps a full-width row instead of shrinking beneath the primary action; extend the source-bound browser matrix to capture and assert the Work Board separately from List.

- Reconcile the published alpha branch history into develop without changing the release branch; publish distinct alpha and development READMEs; establish develop as the sole integration base; fast-forward legacy feature/design refs after verifying that all their commits are already in the integrated history. Close superseded stacked reviews and keep the original branch ancestry.

- Consolidate the reviewed workspace and native platform branches into develop without rewriting history. Reconcile the remaining design-only ecosystem research and design priorities with the later native-first decisions; retain the historical design reference and current implementation evidence. No program-card acceptance is inferred from integration.

- Refresh the product README and documentation entry points with a capability inventory, source-bound 171-card progress snapshot and current-versus-target architecture. Record branch ancestry, historical CI, the first non-force guidance integration and visual-asset provenance; preserve open acceptance gates and the editable target diagrams.

- Reconcile design-reference attribution and ecosystem links without replacing the production recovery record or claiming that optional integrations ship.

- Begin API-02 with opt-in first-page scoped Work summaries: explicit scan bounds and nullable totals, current business/QA classifications, recorded outcomes and assigned-profile counts without treating them as running agents. Record FND-05 and A-01 as in progress, not accepted.

- Unify the delivery program into M0-M9 without discarding the original task ledger; specify 17 execution-assurance requirements, add an evidence-aware program status and dependency checker, and publish English target architecture and roadmap diagrams. The FND-05 visual checklist is prepared but not accepted.

- Document the proposed workspace GitOps, immutable releases, native registries and protocol gateways, and Keycloak identity roadmap; preserve the original implementation ledger and distinguish planned scope from implemented capabilities.

- Expose scoped, action-specific readiness without starting work or reserving budget; preserve private conversations, current Project authority, active Skill checks and exact mutation preflights.

- Exercise persisted manual work and configured conversations through production React, a disposable Local API and the native worker with deterministic model transport; distinguish these checks from live-provider acceptance.

- Validate implementation receipts against exact source bindings, selected checks and distinct fixture, browser, service, model and human-review evidence.

- Capture the production React recovery journey in an independent CI browser matrix with exact source/fixture provenance, request guards and retained failure evidence.

- Make fixture evaluations use invocation-bound pytest outcome receipts, distinguish skipped and partial work, and run web behavior tests before the candidate production build.

- Add a versioned, owner-private native model Run view with stable event/call references, scoped input hashes, existing budget evidence and role-aware cancellation controls.

- Freeze additive native run, immutable document/review and action-readiness contracts against current services, with explicit route, source-visibility and migration ownership.

- Retire outdated Assistant setup and model quotes on refresh, access changes and failed starts while preserving exact confirmation payloads and saved request identity.
- Record the exact native-foundation execution baseline, branch ancestry and environment-specific evidence without treating skipped or unrun acceptance as complete.
- Map native action, admission, worker and recovery ownership; identify the retained direct planner/patch model paths separately from enforced registry-backed reservations.
- Restore the reference Home hierarchy with a compact request entry, accessible review strip, actual linked work and scoped team/resource context.
- Simplify Work with quick views, optional advanced filters, removable filter chips and clearer loading, continuation and access states while retaining server filtering and queue return context.
- Surface current-plan task advice and recorded work reports in Mission detail, with exact task revision inspection and truthful report semantics.
- Fix the workspace reference as the implementation authority and align the design token documentation with the existing migrated palette.
- Add the native-platform architecture, contracts, 100-card dependency roadmap and validated task-selection tooling; task receipts distinguish implemented work from the remaining roadmap.

## 0.3.0-alpha.1

- Open-source release candidate under the Agentic Company name, with a separate public history and neutral sample data.
- Workspace directory with a guided first workspace, a keyless sample, and optional templates.
- Light, dark and system appearance. Work and Inbox organize tasks, decisions, and blocked work.
- Assistant shows linked work status, model response status and QA evidence from the conversation.
- Workspace Settings surfaces for OIDC member roles, recent security audit events, and model run diagnostics.
- Assistant follow-up task saving, scoped versioned Skills, receipt-based cost settlement, work-queue read state, and citation-checked Markdown export.
- Declared Blueprint manifests preview and import through the existing workspace template flow.
- Workspace MCP registry with operator-approved stateless HTTPS discovery and versioned tool catalogs. Unavailable discovery preserves the most recent successful catalog.
- Docker Compose setup, GitHub-hosted CI for fork contributions, and tag-based OCI build workflow.

- M5: native Agent/Skill configuration repository, immutable commit trees, exact declared Skill locks, branch CAS/history, conflict preview, reviewed merge and Settings workflow ([#61](https://github.com/ehsanasadi72/agentic-company/pull/61)). No live activation or external Git bridge.

- M4: native versioned routine definitions, exact model/capacity/price and budget limits, append-only owner/reviewer lifecycle and IANA-zone schedule preview, contextual Goals builder ([#62](https://github.com/ehsanasadi72/agentic-company/pull/62)). Execution remains disabled until occurrence admission is implemented.


