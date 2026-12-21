# GATE-02 — Native request, output review and recovery

**In progress.** [Individual prerequisite evidence](m2-delivery.md) covers the other 35 M2 cards. The final gate requires a separate integrated decision.

## Confirmed response format mismatch on the new live attempt

The operator approved recording the original USD 0.019815 reservation as the conservative maximum in the disposable ledger. The original Run and provider outcome remain unknown. After redeploying the API, workers and web build from `c531232`, a new explicitly authorized plan used a distinct request key and the same USD 0.019815 quote under the original USD 1.00 ceiling.

The native worker requested `stream: false` and `Accept: application/json`. The configured gateway returned HTTP 200 and a `text/event-stream` response with 2,139 bytes. JSON decoding rejected it. The new Run has one call fence, no settled usage, and a USD 0.019815 outstanding reservation. The gateway dashboard showed no matching Usage Details for the new window. The [sanitized exact-source receipt](assets/gate-02-c531232/live-plan-attempt-02.json) separates the conservative ledger amount from provider billing. [Issue #269](https://github.com/EA-Agentic/company/issues/269) tracks the confirmed mismatch and retest. Four downstream live checks remain blocked and M2 remains 35 of 36 (97.2%).

## Follow-up on develop c531232

[PR #268](https://github.com/EA-Agentic/company/pull/268) integrated bounded provider-response diagnostics. The transport now records HTTP status, a fixed media class, response length and a parser reason for invalid JSON. It still keeps the model outcome unknown and prevents a resend. The new diagnostics do not identify the original response retrospectively. See the [validation and engineering handoff](assets/gate-02-c531232/README.md) and [exact case results](assets/gate-02-c531232/follow-up.json).

The original isolated database still records one started call, an unknown Run, a blocked Mission and a USD 0.019815 reservation. A subsequent authorized session found no matching receipt in the retained router Usage details. The current model catalog and structured rejection for intentionally malformed JSON were verified. No additional inference was sent. GATE-02 remains in progress and M2 remains at 35 of 36 (97.2%).

## First live attempt after the gateway update

The operator supplied the pricing screen and reported a gateway upgrade to 0.6.3. The refreshed catalog advertised 50 models. Both test Agents were bound to GPT-4o mini using the operator-provided rates cross-checked against the model's published input and output rates. The exact-source candidate admitted the native plan with a USD 0.019815 maximum reservation. [App-side live attempt receipt](assets/gate-02-292d2a9/live-plan-attempt-01.json).

The single submitted Run became unknown with `RESPONSE_INVALID`. The Mission became blocked with `PLAN_MODEL_OUTCOME_UNKNOWN`, and readiness rejected a new quote with HTTP 409. The reservation remains held. Actual provider usage and actual charges are unknown. No delivery or human review occurred. This supersedes the earlier missing-price observation below. The original live evidence remains bound to its source candidate. See the latest follow-up above for checks on newer develop.

## Integrated verification on 292d2a9

The [exact-source evidence](assets/gate-02-292d2a9/README.md) records all 28 direct prerequisites, seven passing offline gates, 255 browser checks including two native Chromium 200% zoom cases, and three isolated PostgreSQL worker exits. The latest candidate includes the integrated focus fix and M3 changes. Historical evidence below remains bound to its original tested sources.

The owner authorized the synthetic Mission up to USD 1.00. Researcher, Writer and the spending policy were set on the designated Local workspace. The exact candidate's isolated deployment has encrypted credential storage, a draft Mission, two synthetic source pins and distinct OIDC operator and reviewer memberships. The authorized connection then returned 35 models with capacity metadata. Its pricing route rejected the supplied bearer, so no rates or bounded model quote could be verified. Six live checks are blocked on price and model selection, live delivery, and the genuine independent decisions. [Provider follow-up](assets/gate-02-292d2a9/provider-pricing-preflight.json). No provider calls, tokens, cost or human decisions have been recorded. M2 remains 35 of 36 (97.2%).

## Integrated browser follow-up on 93b90ea

[PR #261](https://github.com/EA-Agentic/company/pull/261) integrated the original evidence with [PR #259](https://github.com/EA-Agentic/company/pull/259). The application already restores focus after the React commit. The alternative implementation in #260 was closed without merging. The unchanged keyboard assertion passed for all six viewport and theme combinations after a simulated 409. See [320 px light](assets/gate-02-93b90ea/320-light.png), [320 px dark](assets/gate-02-93b90ea/320-dark.png) and the [sanitized local receipt](assets/gate-02-93b90ea/browser.json).

The clean checkout was `93b90ea2e712d00551e5a06bd5cc123afcaef3d5`, tree `c3d623bfba0db4f758bdfc35d773d894197e7cba`. One pass of the [eight browser selections](assets/gate-02-eaf7385/README.md#production-web-and-browser) yielded 253 passes and two launch failures. The count includes six Assistant recovery profiles separately from the 21 seeded checks. The previous report counted repeated attempts. The manual suite passed 20 of 22 locally. Both extension-based zoom cases requested the missing Playwright Chromium channel before their assertions. Use the hosted manual Task step with full Chromium for these two cases. Keep that checkout identity separate.

The local build used npm, Chromium 141 and loopback-only Python static serving with SPA fallback. The seeded Local journey used a loopback proxy to its disposable API in place of Vite preview. The provider was deterministic. No real model calls or human decisions occurred. No old ledger receipt has been replaced. [Local Codex instructions](../plan/GATE_02_LOCAL_CODEX.md) cover the outstanding integrated run.

## Verification on eaf7385

[Exact candidate evidence](assets/gate-02-eaf7385/README.md) records 28 of 28 direct prerequisites and M2 at 35 of 36 accepted. The tested tree is `97fb10d790fdb3b4508bdd5e859addfc2745ca5e`. Plan, API unit and scope, restricted PostgreSQL, isolated Docker and Web checks passed for their recorded selections. The three dedicated PostgreSQL process exits passed again, preserving unknown reservations and settled results without resending.

The original production React candidate failed two attempts to return keyboard focus to Refresh actions at 320 CSS pixels after a synthetic stale action response. [PR #260](https://github.com/EA-Agentic/company/pull/260) isolates the correction and passed the unmodified browser selection on its own tree. A fresh exact integration check is required after that correction.

Live-model and real independent rework review remain blocked. The disposable workspace preflight found no authorized connection, Agent binding, verified profile price or spending ceiling. No real model requests, tokens, charges or review decisions were recorded. GATE-02 remains in progress.

## Recovery verified on f8df078a

A disposable PostgreSQL 17.12 database with restricted process roles ran all three process-exit cases from `apps/api/tests/test_native_recovery_faults.py`. No case failed or skipped. The [case index](assets/m2-f8df078a/tests.json) includes a separate SQLite run.

| Worker boundary | Observed state | Provider submissions in the fixture |
| --- | --- | ---: |
| Claimed before call | Cancelled | 0 |
| Result received before commit | Unknown, no automatic resend | 1 |
| Committed before worker return | Completed, spend preserved | 1 |

## Remaining integrated decision

Use one exact integration checkout and a disposable workspace. Keep identifiers synthetic. Select only an authorized model profile with a confirmed spending ceiling. Keep credentials outside Git. If the profile or limit is unavailable, record the live selection as unrun.

1. Revalidate the plan and all prerequisite receipts against the candidate. Rerun the required API, scope, restricted PostgreSQL, Docker, web and browser selections on that candidate. Identify actual skipped checks separately.
2. Start a bounded Mission with an explicitly permitted source. Review the plan, contract digest, Task mapping and estimate. Record the approved configuration, provider and model identifiers, pricing revision, context, native Run IDs and usage settlement from the real response.
3. Save the response as immutable output. Open its exact authorized bytes from Work. Record the revision, SHA-256, source visibility and tool receipts. Confirm stale and revoked reads do not disclose the output.
4. Have an independent reviewer request a bounded correction. Verify that the next revision starts without an inherited decision. Reject a stale decision and record the authorized verdict on the intended version.
5. On the same build run the three controlled worker exits above. Never repeat an uncertain live submission to force a result. Confirm that replay cannot duplicate an effect or free an unresolved reservation.
6. Retain redacted receipt digests, actual commands, image IDs, per-gate counts and role context under the [evidence policy](../plan/VALIDATION.md). Record the real model selection separately from every intercepted or deterministic case. Verify both original ledgers before updating GATE-02.

No production deployment, paid test or release is authorized by this checklist.

## Implemented source slice

- Mission contract revisions preserve the original request, approved-plan digest, stable requirement/decision/criterion/check IDs, assumptions, source pins and output contract.
- Contract changes form an explicit parent-revision chain. Drafts cannot replace the approved contract until a reviewer approves the exact digest.
- Mandatory requirement, decision and criterion coverage must map to same-Mission Tasks and stable check IDs under the current approved plan.
- Criterion evidence is append-only and binds an exact contract revision. Reports and available bytes do not become PASS; independently accepted QA and exact document review are distinguished.
- DEL-02 materializes a durable Markdown/text revision from a completed, settled native Run response with exact turn hash and persisted per-call context/tool receipt manifests.
- API-03 records immutable document decisions against an exact revision/hash and uses optimistic review-version fencing. OIDC authors cannot accept their own output.
- Document source context, Project membership, current Mission plan, source owner, Run settlement, tool receipts and artifact bytes are reauthorized on reads and direct content download.

## Required Codex evidence

1. **Migration 0107:** empty and populated SQLite upgrade/downgrade; PostgreSQL upgrade; guarded downgrade with recorded contract, evidence, output and review rows; verify all composite foreign keys, indexes, Task/dispatch contract-pin columns and API-only grants.
2. **Mission contract:** exact original-request preservation; stable IDs; duplicate/unknown ID rejection; stale approved-plan hash; stale parent revision; concurrent revision creation; draft cannot replace approved; approval requires every mandatory requirement/decision/criterion to map to current Tasks and checks; pending Tasks are rebound only before dispatch/attempt; started or dispatched Tasks block a changed contract; Task and advisory-dispatch records carry the exact contract revision/digest.
3. **Criterion evidence:** Task report, artifact, static QA, functional QA receipt/review, settled Run and document-review paths; verify only authoritative accepted evidence produces PASS; stale plan, revoked source, missing/failed/skipped/partial evidence blocks satisfaction.
4. **Document output:** completed/settled Run only; exact response hash; context-manifest integrity; sequential tool receipt ordering; duplicate request idempotency; revision ordering; task/mission binding; size/type/filename limits.
5. **Visibility and revocation:** private versus explicitly shared Workspace output; cross-Workspace and cross-Project denial; removed creator/member, revoked Project executor, changed source/Skill/grant, stale plan and artifact byte tampering suppress content and block direct artifact download.
6. **Document review:** exact revision/hash; author cannot self-approve in OIDC; stale review version and concurrent review conflict; append-only request-changes/reject/accept history; later revision does not rewrite earlier decision.
7. **Work outputs and browser:** document kind appears in scoped pagination; cursor remains bound to actor and full filter scope; detail/review/content routes use current source authority; inspect populated, empty, forbidden, stale and changed-source states.
8. **Run recovery:** retain existing unknown-effect, duplicate-send, interruption and reservation-ledger checks; no repeated ambiguous provider send and no automatic paid live-model calls in CI.

For every check, record exact source SHA/tree, command, environment, executed/pass/fail/skipped/not-run counts and artifact identity. Do not infer acceptance from the migration or a successful merge.

## Ownership boundary

The implementation owner wrote production code and docs only. Codex owns test-source changes, execution, builds, browser/PostgreSQL validation, CI/CD and typed evidence. User acceptance remains a separate human review.

## Codex integration follow-up — 2026-12-05

The [current integration record](m9-integration-evidence.md) covers the scoped browser journey and PostgreSQL role and migration checks. Full native request-to-delivery, independent rework, live model and exact integrated release evidence remain open.
