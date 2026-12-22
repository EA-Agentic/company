# Integrated verification and development handoff

[Verified source](https://github.com/EA-Agentic/company/commit/5a0db1a477f03314ec2af9d6b3bc575bf1bb14c3) `5a0db1a477f03314ec2af9d6b3bc575bf1bb14c3`, tree `f1d151957b29659f6407f33653ec4c0d9a29d909`, fetched from `origin/develop` and checked out in a clean dedicated worktree. [PR 270](https://github.com/EA-Agentic/company/pull/270) and [PR 271](https://github.com/EA-Agentic/company/pull/271) are ancestors. Test data, credentials and deployments were isolated. Coverage, acceptance and operational readiness are separate results.

[Machine-readable queue](assets/integrated-5a0db1a/queue.json) records every outstanding card, gate and direct unsatisfied prerequisite from `program_plan.py pending --json`. Seventeen of 71 cards are dependency-ready. All 17 are already in progress. The [full 171-card matrix](assets/integrated-5a0db1a/cards.json) also references historical acceptance. The remaining 54 await recorded dependencies. M9 has no qualifying card. [Results](assets/integrated-5a0db1a/results.json) records exact commands and observed counts. Selected cases overlap wider suites, so the figures cannot be added as independent test totals.

## Acceptance snapshot

| Milestone | Accepted | Source bearing started |
| --- | ---: | ---: |
| M0 | 14/14 (100.0%) | 13/13 |
| M1 | 11/11 (100.0%) | 10/10 |
| M2 | 35/36 (97.2%) | 35/35 |
| M3 | 17/19 (89.5%) | 17/17 |
| M4 | 12/15 (80.0%) | 13/13 |
| M5 | 6/18 (33.3%) | 16/16 |
| M6 | 0/18 (0.0%) | 17/17 |
| M7 | 1/12 (8.3%) | 11/11 |
| M8 | 4/23 (17.4%) | 20/20 |
| M9 | 0/5 (0.0%) | 2/2 |
| **Total** | **100/171 (58.5%)** | **154/154** |

## GATE-02 and the provider response contract

The original mismatch is evidenced by [issue 269](https://github.com/EA-Agentic/company/issues/269) and [PR 265](https://github.com/EA-Agentic/company/pull/265). The scoped synthetic run confirms that the native non-streaming POST uses `stream: false` and rejects SSE by default. Compatible opt-in SSE is accepted for the exact configured connection. Terminal shape, complete usage, default JSON, malformed/truncated/duplicate events, identity, unknown usage and ambiguity are tested. The restricted PostgreSQL rehearsal uses one empty migrated database for each process-exit fixture group. Three process-exit scenarios preserve the call/settlement fence and prevent a second send.

[Read-only historical ledger](assets/integrated-5a0db1a/historical-ledger.csv) correlates the two published run digests with the original disposable database in a read-only repeatable-read SQL transaction.

- Attempt 1 is `unknown`, version 4, with one persisted send fence and a settled 19,815 microunit conservative accounting amount. Provider usage remains unknown.
- Attempt 2 is `unknown`, version 3, with one persisted send fence and 19,815 USD microunits reserved. Actual amount and token receipts are absent. Workspace counters show 19,815 reserved and 19,815 spent. A persisted `started` fence is consistent with the unknown Run state.
- No provider send, reconciliation, settlement, budget change or reservation closure was made. Zero new calls is an action count. Historical provider usage and bill remain unknown. The second run needs its own authoritative receipt or explicit conservative closure approval. A distinct paid attempt requires an authorized workspace, dynamic connection/model/rate/capacity checks, a reservation-aware cap and explicit owner approval. Exact human revision review is still required.

The GATE-02 offline evidence is scoped to the selected fixtures and services below.

| Gate | Current evidence |
| --- | --- |
| Plan | PASS, all five commands and 28 direct prerequisites verified |
| API unit | PASS in 144 local cases, six environment-gated skips rerun separately |
| API scope | PASS in scoped admission, current authority, replay, stale review and cross-scope fixture selections |
| PostgreSQL | PASS in restricted planner/continuation, role and process-exit selections |
| Docker | PASS for the clean Local stack and isolated terminal transfer |
| Web | PASS, 147 tests and production build |
| Browser | PASS for the retried recovery matrix, exact synthetic delivery and native API fixtures. Live reviewer scenario is blocked. |
| Live model | BLOCKED, owner permission and cap required before a distinct paid call. Actual usage, settlement and independent exact-hash acceptance are outstanding. |

## Observed tests and environments

| Package | Outcome and boundary |
| --- | --- |
| Plan | Five requested commands returned zero. Canonical totals unchanged. All 28 direct GATE-02 prerequisites are accepted. |
| Hosted baseline | [Six CI jobs](https://github.com/EA-Agentic/company/actions/runs/50876770819) succeeded on the exact develop push. Complete hosted API and scripts, restricted database roles, clean Local, React browser and private recovery jobs were green. Hosted documentation build succeeded and Pages deployment was skipped. Job-level success does not certify optional skipped test bodies. |
| Scoped API | GATE-02 144 passed and six environment skips. The six were rerun as one planner and one continuation case under restricted roles, and four advisory cases on separately migrated fixture databases. Focused transport 47 passed, eight deselected. Independent M5–M8 selection 70 passed and three subtests passed. |
| Full local suites | The local API duplicate was stopped after the hosted exact-source job was confirmed to reduce workstation load. Its terminal summary reported 92 passes and five skips when stopped. Its JUnit receipt also includes two results drained during shutdown. The full scripts run reported 344 passed, one failure, two skips and 101 passing subtests. The failed Local API startup case passed on isolated retry. The Docker role-copy and PostgreSQL rotation selections cover the two script skips. |
| PostgreSQL | 27 process-role cases and two approval controls on PostgreSQL, with two additional SQLite approval controls. Separate rehearsals reported three native process exits, 66 exact M2 wave/contract/review checks, 12 M3 identity/discussion checks, 19 routine/operation checks, 13 recovery cases, one two-file reviewed publication case and two exact configuration history cases. Ten migration checks verified populated upgrade/refusal and exact restricted-role function grants. The separately marked scope database ran 11 populated cases. |
| Mixed fixture run | An exploratory broad restricted-role invocation reported 30 passes, nine failures and 11 setup errors. The latter cases took their hardcoded SQLite path while the PostgreSQL harness deliberately set DB bootstrap false, so they had no `workspaces` table. The same intended scoped fixtures passed in the 70-case independent SQLite suite. Preserve the mixed invocation as an invalid environment combination. No restricted PostgreSQL pass is inferred from those SQLite checks. |
| Docker and Workbench | Clean Local install, HTTP smoke, idempotent synthetic seeding and all five role-copy checks passed. Offline Workbench ran two terminal transfer and two outline/export checks using actual isolated image IDs. CAP-03 Docker capture remains blocked by the namespace preflight. |
| Web and accessibility | Production build and 147 Web tests passed. UX-22 reported 22 passing catalog cases, including keyboard, permission failure and native-entry checks. The suite records its own intercepted mutation mode. Native Studio, membership, persisted work and config fixtures ran separately. Live model and human visual fields are NOT_RUN. |
| Browser retries | Production recovery route matrix passed all 160 checks on the unchanged retry. The first attempt's 98 passes, one failure and 61 not-run checks are retained. Native Protocol Studio failed startup in the first direct attempts. An instrumented retry and a quiet, unmodified retry passed all three Protocol Studio views. These results isolate the observed timeouts to fixture startup or load. No source correction is established by those timeouts. |
| M5–M7 browser and protocols | Six scoped config conflict, private Registry, six evaluation and six Memory Studio views passed within their fixture boundaries. The official MCP SDK 1.26.0 independently passed loopback service and virtual gateway reads plus grant revocation. External client conformance and provider-backed quality remain open. |
| Identity | Restricted identity/discussion and signed API/browser fixture checks passed. Managed Keycloak fixture startup timed out on the pinned image. A separate pull of the same image returned HTTP 403 before the synthetic realm could start. Exact-source brokered login, lease expiry and signed logout were not observed in this pass. |
| Documentation | Public-language, syntax/whitespace, strict MkDocs and review-bundle build succeeded. |

The [mobile conflict](assets/integrated-5a0db1a/configuration-conflict-320-dark.png), [Studio](assets/integrated-5a0db1a/studio-team-390-dark.png) and [Protocol Studio](assets/integrated-5a0db1a/protocol-studio-390-dark.png) screenshots use synthetic fixtures. [Commands](assets/integrated-5a0db1a/commands.txt), [production image identities](assets/integrated-5a0db1a/quickstart-images.json) and [screenshot hashes](assets/integrated-5a0db1a/screenshot-sha256.json) distinguish these from an independent visual sign-off.

## Initial check failures retained for follow-up

- The first focused command included a nonexistent test filename and failed during selection. The corrected selection uses `test_document_review_races.py`. The corrected command executed its selected cases.
- The full local scripts run encountered a startup timeout in `scripts/smoke_workspace_journeys_browser.py` (`LocalAPI.start`) while running `test_keyless_task_and_native_worker_reply_survive_real_api_restart`. Expected disposable health within 30 seconds. The scoped retry and hosted result are recorded separately.
- The first local browser matrix failed at `390x900/dark/home` in `scripts/smoke_workspace_recovery_browser.py` (`run`). The exact home heading did not become visible within the assertion deadline. Keep the candidate fixed and repeat with a quiet host before attributing it to application source.
- The Docker CAP-03 host check denied `CLONE_NEWUSER` with errno 1 in the pinned base image under the documented no-network, read-only, dropped capabilities, no-new-privileges and seccomp profile. The slow browser package build was stopped after this check. Chromium isolation was kept enabled and the signed Docker capture was not executed. A-12 remains dependency-blocked, even if an earlier fixture displayed a synthetic snapshot.

The first Local private-server rehearsal reached identity-fenced restore acknowledgement. Its target startup then correctly refused the checkout after evidence had been staged. The clean detached retry reused the same SHA/tree and verified API/Web image digests. It reached the source restart and queue watch cases, then terminated with exit 143 before a final receipt. The exact-source hosted private-server job completed. Local restoration remains partial. [Capacity and CLI receipt](assets/integrated-5a0db1a/private-server-boundaries.json).

## Confirmed production defect for ChatGPT

**OPS-04, high severity.** A non-root host operator with Docker access loses
normal Server CLI access after role-secret provisioning. The provisioner
[`fix_secret_permissions`](https://github.com/EA-Agentic/company/blob/5a0db1a477f03314ec2af9d6b3bc575bf1bb14c3/apps/api/agentic_company/deploy_check.py#L53)
assigns the bind-mounted role URLs to container UID/GID 10001 and mode 0600.
A fresh [`Deployment.__init__`](https://github.com/EA-Agentic/company/blob/5a0db1a477f03314ec2af9d6b3bc575bf1bb14c3/scripts/deploy.py#L215)
opens those same URLs as the host operator through
[`validated_role_urls`](https://github.com/EA-Agentic/company/blob/5a0db1a477f03314ec2af9d6b3bc575bf1bb14c3/apps/api/agentic_company/db_role_config.py#L35).

1. On a disposable Docker host, install the exact candidate as a non-root operator
   whose UID differs from 10001. Enable the existing Server DB role overlay.
2. Confirm the application and restricted workers start. From a new process as
   that operator, run `python scripts/deploy.py server config --env-file <private-fixture.env>`.
   Repeat using `status` and `stop`, with the same environment.
3. Expected: configuration validation, status and orderly stop are usable by the
   installing operator while runtime secret files stay private.
   Actual: all three exit 1 with `Each DB role URL must be a private regular file`.
   The files are regular and mode 0600. A read-only descriptor open returned
   EACCES (13). The Docker stop used for disposable cleanup did not change
   permissions or credentials.
4. Suggested correction: keep an operator-owned validated source directory and
   mount a separate UID 10001 runtime copy, following the private Local role
   pattern. Classify read-only and lifecycle operations by their actual credential
   needs. Add a regression that starts a fresh operator process after provisioning
   and covers config, status, stop, restart and recovery. Retain owner-only
   permissions and exact role validation.

[Sanitized reproduction](assets/integrated-5a0db1a/failures.txt) · [Machine receipt](assets/integrated-5a0db1a/private-server-boundaries.json).

The final manual Task recovery retry passed **22** cases. M4 Routine, native
output and two-file publication browser rechecks passed **six** views each.
The completed Local source load sample handled 16 parallel clients, resulting
in 25 durable tasks and 25 creation events after replay and distinct admissions.
This bounded sample does not satisfy the separate supported-host capacity gate.

## Remaining development and verification

The scoped source gaps below are reproducible against the supported routes or source contracts. They describe missing product scope, with synthetic observations identified separately in the results and earlier [source inventory](m5-m8-independent.md).

| Card and priority | Affected entry point and reproduction | Expected and observed | Recommended correction |
| --- | --- | --- | --- |
| CTX-02, high | `apps/api/agentic_company/conversation_compaction.py`, `register_compaction_routes` and `_derive`. Make a long saved turn and enter the compaction preview/confirm flow. | Exact scoped model-admitted summary and recent tail required. Current routes use user-reviewed excerpts and immutable selection with provenance. | Add a bounded native producer with exact cutoff, fence, current scope and usage. Retain the extractive and historical formats. |
| E-VER-06, high | `apps/api/agentic_company/config_resource_adapters.py`, `extended_refs` and `resolve_extended_ref`. Inspect additional resources and try to bind an admin model/MCP definition. | Authored immutable version coverage for model and catalog is required. Those types lack a safe reference contract and fail closed as unsupported. | Add owner-scoped, redacted immutable publication contracts. Keep effective grants and secrets outside branch content. |
| E-UX-01, medium | `apps/web/src/WorkspaceVersionControl.tsx` and Settings Configuration repository. Open a branch, inspect a tool contract, then navigate history for other resource families. | The settings review and conflict staging work for implemented kinds. Wider resource/history and independent J14/S22 review remain open. | Connect the supported history and diff surfaces to each newly versioned family. Keep permission refresh and exact branch CAS. |
| E-INT-03, high | `scripts/agentic_acp.py`, `Adapter` and `native_view`. Use a synthetic ACP request bound to a Workspace, Agent and Task and inspect the proposed patch receipt. | Exact scoped proposal is available. Full IDE-to-reviewed patch/QA workflow and post-submit cancellation are unverified or unsupported. | Bind a supported IDE to native approval, patch application, QA and cancellation state. Preserve receipt identity and private-field exclusion. |
| E-INT-04, medium | `apps/api/agentic_company/m6_ag_ui.py` (route mapping in `apps/api/tests/test_m6_interoperability.py::test_ag_ui_committed_events_reconnect_exact_cursor_and_revoke`). Replay an exact cursor then revoke current scope. | Implemented one native read stream with scoped cursor, reconnect and revocation. General external-client lifecycle and packaged multi-process revocation are still unqualified. | Add independent client conformance and concurrent backing-process proof within the documented authority. |
| OPS-05, medium | `apps/api/agentic_company/run_inspection.py`, `inspect_trace`. Kill a synthetic worker after claim and inspect the Run. | Admission, dispatch timing and local model fence are traceable. Cross-worker and protocol/release correlations need broader evidence. | Propagate bounded correlation across the remaining receipt families and demonstrate exporter outage does not change execution. |
| OPS-09, high | `apps/api/agentic_company/retention_policy.py`, `retention_preview` and `archive_manifest`. Preview/export active, revoked and cross-owner fixture records. | Bounded safe read-only export exists. Reference-safe cleanup and durable owner-reviewed archive recovery remain unqualified. | Add reviewed reference-aware retention transitions and compensating recovery while retaining historical and backup guarantees. |

M5 also needs whole-resource history, protected review rules, reviewed merge metadata and supported activation/rollback scope. M6 needs independent MCP, A2A, ACP, AG-UI, A2UI and OpenAPI/CloudEvents conformance plus current authority in real clients. M7 needs matched evaluator evidence for the exact suite and independent promotion, semantic memory and safe canary coverage. M8 needs scoped rotation/revocation and reconciliation with actual service evidence, end-to-end concurrency and recovery with accepted capacity thresholds, and remaining retention/trace work. M9 waits for the prerequisites in the queue. No production release or main promotion is authorized by this record.
