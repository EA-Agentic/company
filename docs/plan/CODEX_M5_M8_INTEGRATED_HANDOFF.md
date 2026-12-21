# Codex Local — integrated remaining Core verification

## Assignment and authority

Repository: [EA-Agentic/company](https://github.com/EA-Agentic/company). Integration target: `develop`. This replaces fragmented test requests with one acceptance run, with checkpoint commits and explicit blockers. Preserve the current application's native identities, permissions, model-call ledger, source pins, exact review and effect boundaries. Read `AGENTS.md`, the [program roadmap](PROGRAM_ROADMAP.md), [program catalog](program.json), [core catalog](backlog.json), [master handoff](master/CODEX_HANDOFF.md) and latest acceptance records. Use the actual fetched integrated tree, never the older SHA merely because it appears in a report.

The existing [GATE-02 evidence PR #265](https://github.com/EA-Agentic/company/pull/265) is independently owned. Do not lose or overwrite its prior attempts. Do not promote main, deploy production, use production data, publish external packages, exercise real third-party writes, reset shared history, or change live credentials. Use disposable environments and existing authorized Local secret storage. Spend only within a confirmed workspace, provider, rate, human reviewer and remaining approved cap. No secret, raw provider body, live private task, access token or installation-specific endpoint belongs in public evidence.

## 1. Pin source and schedule actual dependencies

Fetch `origin/develop` and active acceptance PRs. Record the full checkout SHA and tree before testing. Compare existing evidence and source changes. A passed old test or green synthetic merge is not a pass against a different candidate. Use a short-lived evidence branch from the integrated candidate. Follow the ordinary PR/CI process.

```bash
git fetch origin develop
git status --short
git rev-parse HEAD HEAD^{tree}
python3 scripts/program_plan.py validate
python3 scripts/program_plan.py status
python3 scripts/program_plan.py coverage
python3 scripts/implementation_plan.py validate
```

Run `python3 scripts/program_plan.py pending --json` before testing and after each accepted batch. Include cards already in progress. Only rows with empty `blocked_by` have all dependencies accepted. The later wave numbers show a possible order after new evidence. They never grant acceptance. Continue independent checks even when a live gate is blocked. Distinguish GATE-02/03/04 from E-GATE-02/03/04.

Read the [post-270 checkpoint](../acceptance/post-270-independent.md). Confirm that the candidate contains [PR #270](https://github.com/EA-Agentic/company/pull/270) and the independent follow-up. Never use a mixed tree for final acceptance.

## 2. Resolve GATE-02 without duplicating an unknown paid request

[Local GATE-02 handoff](GATE_02_LOCAL_CODEX.md), [previous evidence](https://github.com/EA-Agentic/company/blob/7964cbd54027d4b42e535e85845a55332661fb8c/docs/acceptance/assets/gate-02-292d2a9/live-plan-attempt-01.json).

[Issue 269](https://github.com/EA-Agentic/company/issues/269) supersedes the original reservation instructions. Read [attempt two](https://github.com/EA-Agentic/company/blob/54f23c54e3a18b6fc78f319bbf7f73850752b777/docs/acceptance/assets/gate-02-c531232/live-plan-attempt-02.json) and the [synthetic contract verification](../acceptance/gate-02-269-provider-contract.md).

1. Preserve both call fences. The first unknown attempt on 292d2a9 was conservatively closed with operator authorization. Never settle it twice. The second attempt on c531232 returned HTTP 200 with 2,139 bytes of SSE despite an explicit non-streaming request. Its reported 19,815 USD microunits remain reserved. Check the live ledger for subsequent changes. Never assume zero usage or duplicate a send.
2. Start offline. Reproduce default JSON success, unlisted SSE rejection, opted-in complete SSE with exact usage, missing or malformed usage, model or call identity mismatch, truncated and duplicate events, timeout and restart. Run the affected API selection, PostgreSQL and recovery cases in the verification record. Verify one request and correct settlement or retention through Mission. Return synthetic evidence for owner approval before any live call.
3. Prefer a verified JSON route. For an approved connection requiring SSE, use [the worker configuration](../MODEL_CONNECTIONS.md#opt-in-to-sse-responses-for-one-connection) with only its authorized connection UUID. Recreate the isolated chat-model-worker to pick up the environment. Keep other connections on JSON. A successful synthetic result cannot explain the gateway's internal behavior.
4. Match the second attempt by its own timestamp, call, provider request identity and authoritative usage. Never use the first attempt's timestamp. Without a matching receipt or separate explicit conservative closure approval, keep the second reservation unchanged. Wait for explicit owner authorization of the distinct live attempt and remaining ceiling after reconciliation. Continue offline work during this wait.

- Model selection stays dynamic. Use current authorized configured connection, discovered model ID, pinned role bindings, compatible text/capacity profile, confirmed price revision and remaining reservation-aware ceiling. The historical ID is a correlation key, not a hardcoded production default. If another authorized profile is chosen, requote and record it.
- Reconcile the previous unknown outcome using the existing sanctioned reconciliation workflow with operator-observed evidence, or leave it unresolved. Account for all previous charges and outstanding reserves in the total cap. Only after the approvals above, run the exact live plan, document delivery, independent authorized reviewer request-changes, corrected revision, stale review rejection and independent acceptance of its exact document hash. Record requests, observed token counts and settlements without credentials or raw provider bodies. No independent reviewer means human acceptance is BLOCKED.
- Re-run all offline GATE-02 requirements against the new integrated candidate: plan, API, scoped API, restricted PostgreSQL, isolated Docker, Web, Browser; recheck 409 focus, manual task, Task recovery and no duplicate unknown effect. Keep earlier fail/blocked receipts. Complete the gate only when all required live and offline checks qualify on one source tree.

## 3. M3 and M4 acceptance

- UX-22: run native daily journeys and mobile/desktop both-theme browser/accessibility verification in [M3 records](../acceptance/m3-studio.md), with actual authorized synthetic workspace identities and any required live model evidence. Obtain independent human visual review when the canonical card requires it. Then run GATE-03 only after GATE-02 and UX-22 are done.
- CAP-03: follow the [isolated Docker Chromium handoff](../acceptance/m4-results.md#docker-evidence-and-handoff) on an authorized supported Linux host. Keep unprivileged user namespace checks, no-new-privileges, seccomp and isolation. Do not disable Chromium sandbox. Verify exact signed snapshot and denied/approved egress paths. If unsupported, record BLOCKED while continuing independent work.
- A-12: after CAP-03, verify the normal Run-to-signed-snapshot handoff, generation and digest on 320/390/1366 px, light/dark, keyboard and stale generation cases.
- Complete CTX-02 and CTX-04 from M7 early. GATE-04 requires GATE-03, CAP-03, CTX-02, CTX-04 and every other graph prerequisite. Recheck routine occurrence authorization, pause/recovery, reviewed publication, offline Workbench, scoped external capabilities and any actual model call requirements.

## 4. M5–M8 verification packages (independent work first)

Use the canonical card title/scope/acceptance/gates, existing [M5](CODEX_M5_HANDOFF.md), [M6](CODEX_M6_HANDOFF.md), [M7](CODEX_M7_HANDOFF.md), [M8](CODEX_M8_HANDOFF.md) handoffs and current source changes. Historical handoffs contain older source checkpoints; retarget all commands/cases to the current checked-out tree.

| Package | Required cases |
| --- | --- |
| CTX-02, CTX-04 | Reviewed excerpt/summary and current native producer/pin verification; cutoff/recent tail, Project access, revocation, strict exact suite identities, case completeness, incomparable/failed results and explicit activation. Real model-derived proof only where required and authorized. |
| M5 E-VER-06/07/08 | Every supported immutable resource kind and exact dependency graph; current scoped visibility, deleted/forgotten/revoked references, protected branch CAS, divergent same-path conflicts, import and ancestry validation, no private/admin-only resource exposure. Report any catalog kind without safe source coverage as unfinished. |
| M5 E-MR-01/02, E-REL-01/02 | Exact merge candidate, contributor and reviewer separation, revoked reviewer, moving branches, stale approval, replay/release notes, manifest integrity, protected activation and rollback; live grants, credentials and historical runs must not mutate on config history merge. Test each supported activation family and report unimplemented families. |
| M5 E-UX-01/02 | Real Settings repository and Agent/Skill contextual History/Diff, initialized and denied states, unsaved draft, exact conflict base/source/target, stage target only, commit branch CAS, new review, dependency inspection, release and rollback. Recheck permission and session invalidation, stale/failure states, keyboard, 320/390/1280 px in both themes. |
| M6 E-REG-01/02/03, E-MCP-01..04 | Private registry discovery, archive integrity/trust/quarantine, dependency-safe install/upgrade, authorized scoped read and staged effect, real protocol SDK and isolated loopback transports, finite time/size and stricter JSON, session lifecycle, revocation, no cross-scope or downstream credential leak. Real remote effects require separate explicit authorization. |
| M5 E-GIT-01/02 | Deterministic reference export/import, real offline Git SHA-1/SHA-256 proof, stale CAS, wrong workspace or conflict denial, preserved source digest, reviewed merge. Test portable content only to the explicitly supported boundary. E-GATE-02 also requires GATE-02. |
| M6 E-INT-01..06, E-OPT-01/02, A-13/14 | Native A2A server/client, Agent Card, task/artifact mapping, bounded optional peer delegation, ACP IDE adapter, AG-UI reconnect/authorized stream, A2UI and MCP Apps safe negotiation, OpenAPI and CloudEvents strict parsing/replay, Protocol Studio normal route. Optional standards decision records are not unapproved integrations or payments. E-GATE-03 is the separate ecosystem conformance gate. |
| M7 E-CI-01..05, E-UX-03, A-15/16 | Exact versioned evaluation suite and matched baseline/candidate, impact closure, required security checks, NOT_RUN external proof cannot pass, reviewed canary/stop and rollback, private authored proposal -> exact reviewed activation, Memory Studio graph/visibility/delete review, Arena matched quality/cost/latency only from actual authorized runs. Safe replay rechecks current exact scope. E-GATE-04 depends on E-GATE-02 and the evaluated release/portability chain. |
| M8 QA-06..08, OPS-01..10 | Fresh/populated migrations and role constraints, crash/unknown effect recovery, native dispatch and reservation accounting, synthetic key/credential/DB/OIDC rotation and revocation, scope/quotas/fairness, sandbox/independent QA, trace/metrics, retention and redacted audit export durability, actual supported-host measurements. Never mutate real secrets or purge live data. |
| M8 E-OPS-01..03, REL-01/02 | Protocol/registry/release trace correlation, restored config/ref/artifact integrity with current access/secret policy, signed package verification/trust/rotation and reviewed optional distribution, actual authorized model compatibility and exact candidate provenance/dependency/licensing, no fake attestation. |

Build and execute the normal suites. The exact focused case names in the source/test reports can be run before the broad regression. Use the repository fixtures, not a production database.

```bash
export PYTHONPATH=apps/api:apps/api/tests:scripts
python -m pip install -e './apps/api[dev]'
python -m pytest -q apps/api/tests
python -m pytest -q scripts/tests
npm --prefix apps/web ci --no-audit --no-fund
npm --prefix apps/web test
npm --prefix apps/web run build
python scripts/check_public_language.py
python scripts/program_plan.py validate
python scripts/implementation_plan.py validate
make check
```

For PostgreSQL process roles, use `python scripts/ci_postgres_roles.py --report <disposable-report>` and the existing rehearsal `python docs/acceptance/assets/contract-input-20261207/rehearse_postgres.py <junit-output> <exact-relevant-test-files>`. Select applicable role-specific tests; a skipped SQLite-only case does not establish restricted PostgreSQL proof. For Docker, clean Local installation, backup/recovery, private server, production React browser and docs, follow the current `.github/workflows/ci.yml` and documentation workflow commands on the isolated candidate. Record actual image and package identities. Run [configuration browser journey](../acceptance/CONFIGURATION_JOURNEYS.md) and the additional `scripts/smoke_configuration_conflict.py` with `CHROME_EXECUTABLE` and disposable `CONFIG_CONFLICT_CAPTURE_DIR`; capture and inspect not just render. Supply actual host conditions for capacity. Do not use a mock or green optional-skipped job for a required real service gate.

### Current integrated source and repeatable browser checks

Read the [source checkpoint and card boundaries](../acceptance/m5-m8-independent.md) before assigning acceptance. The checkpoint lists unfinished source requirements separately from external evidence. Implement or request a reviewed source fix for those requirements rather than treating test execution as completion. Re-run the existing tests, then these tracked native browser scenarios after a production web build and an isolated API setup (substitute the actual installed Chromium executable and disposable capture paths):

```bash
export PYTHONPATH=apps/api:scripts:apps/api/tests
export AGENTIC_COMPANY_DB_BOOTSTRAP=true
export CHROME_EXECUTABLE=/path/to/chromium
export CONFIG_CONFLICT_CAPTURE_DIR=/tmp/config-conflict
mkdir -p "$CONFIG_CONFLICT_CAPTURE_DIR"
python scripts/smoke_configuration_conflict.py
python scripts/smoke_m6_registry_browser.py --chrome "$CHROME_EXECUTABLE"
python scripts/smoke_m6_protocol_studio.py --chrome "$CHROME_EXECUTABLE" --screenshots /tmp/protocol-studio
python scripts/smoke_m7_evaluation.py --chrome "$CHROME_EXECUTABLE" --output /tmp/evaluation
python scripts/smoke_m7_memory.py --chrome "$CHROME_EXECUTABLE" --output /tmp/memory-review
```

Include the new native M5, M6, M7 and M8 API/script regressions in the full selection. For the PostgreSQL key rotation fixture set `AGENTIC_COMPANY_TEST_ROTATION_DB_URL` only to a fresh, migrated, disposable PostgreSQL database with no workspaces and follow the test's explicit safeguards. Never aim it at the application's live database.

## 5. Finish gates and hand back one evidence PR

Once prerequisites are accepted, close GATE-05 on the supported private installation with measured recovery/capacity, live model and scoped service evidence. If all canonical prerequisites are satisfied, execute applicable M9 candidate, upgrade, documentation and integrated evidence (REL-03, REL-04, GATE-06, E-GATE-05, A-17). No publication/promotion or production access is requested.

Record per-card PASS, FAIL, SKIP, BLOCKED or NOT_RUN; selected actual case IDs, exact source SHA/tree and test commit/tree, source paths, environment/process roles, test counts, output digests, screenshots, receipts and reviewer authority. Keep prior evidence and add new typed receipts according to `docs/plan/evidence-schema.json` and both plan validators. Gate-specific evidence classes must match actual execution. An unavailable prerequisite remains in progress or not started; report the precise blocker and continue unrelated work.

Update `docs/plan/progress.json` for core cards, `docs/plan/program-progress.json` for additional cards, generated plan views and master checkpoint; run both validators and language checks. Do not weaken acceptance or reassign dependencies to inflate percentages. Open one reviewed evidence PR targeting develop, linking any separately necessary source-fix PRs and exact CI. No main promotion. Return a compact table per M with development/source gaps separate from acceptance, exact remaining blockers, each gate and all measured counts, exact integrated SHA/tree, evidence links and PR status. If a provider call is possible only with a new authorization, ask for that item and continue all independent offline checks.
