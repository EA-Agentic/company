# GATE-02 exact-source verification

> Historical evidence from [PR #265](https://github.com/EA-Agentic/company/pull/265) at `54f23c54e3a18b6fc78f319bbf7f73850752b777`. The source SHA in each receipt identifies what was tested. Current authorization and acceptance are tracked in [GATE-02](../../gate-02.md).

- Candidate [`292d2a9e9eac27ce7a69250bceacc2bb8d990290`](https://github.com/EA-Agentic/company/commit/292d2a9e9eac27ce7a69250bceacc2bb8d990290), tree `52f89e5d4d872fb35581719379b1ef74c4c79064`. The clean worktree is a descendant of the required baseline and contains #259, #261, #262, #263 and #264.
- All [28 direct prerequisites](prerequisites.json) retain qualifying evidence on accepted ancestor commits. The canonical validators put M2 at **35 of 36 (97.2%)**, M3 at **17 of 19 (89.5%)** and the program at **88 of 171 (51.5%)**.
- The [case index and gate matrix](results.json) separates the scoped gate counts, full suites, supplemental executions and controlled fault receipts. CI from [the identical source](https://github.com/EA-Agentic/company/actions/runs/50507982092) passed all six CI jobs. The Docker and model-readiness steps have distinct evidence contexts.

## Scoped gate results

| Gate | Verdict | Pass | Fail | Skipped | Blocked | Not run |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| plan | PASS | 52 | 0 | 0 | 0 | 0 |
| api-unit | PASS | 17 | 0 | 0 | 0 | 0 |
| api-scope | PASS | 9 | 0 | 0 | 0 | 0 |
| postgres | PASS | 109 | 0 | 0 | 0 | 0 |
| docker | PASS | 20 | 0 | 0 | 0 | 0 |
| web | PASS | 144 | 0 | 0 | 0 | 0 |
| browser | PASS | 255 | 0 | 0 | 0 | 0 |
| live-model | BLOCKED | 0 | 0 | 0 | 6 | 0 |

## Plan, SQLite and API

Run from the clean pinned checkout with the repository API test dependencies.

```bash
export PYTHONPATH=apps/api:apps/api/tests:scripts
python scripts/implementation_plan.py render
git diff --exit-code
python scripts/implementation_plan.py validate
python scripts/program_plan.py validate
python scripts/program_plan.py status
python scripts/check_public_language.py
make check
python -m pytest -q scripts/tests/test_implementation_plan.py scripts/tests/test_program_plan.py
```

The plan suite passed 45 tests and seven subtests. The audit checked each direct prerequisite against the current catalog, its progress evidence and Git ancestry. The [unit invocation](unit-invocation.json) and [scope invocation](scope-invocation.json) use `scripts.pytest_evidence.run_pytest` with the exact selectors listed, a checkout root and a 900-second invocation timeout. The first 120-second attempts expired during concurrent local jobs and produced no case receipts. The reruns preserve the assertions and produced the recorded case results. The unit selection includes the three SQLite process exits. The scope selection covers exact coverage, native delivery, rework, revoked source, changed review state and unknown outcome. The broad local scope selection is listed by exact case ID in the results.

The same-commit [hosted full API suite](https://github.com/EA-Agentic/company/actions/runs/50507982092/job/155845712346) passed 1,386 cases and skipped 185 environment-specific cases. The configuration history extension passed two more. The scripts suite passed 320, skipped the Docker-dependent role copy once and passed 101 subtests. The role copy ran separately with Docker enabled. We stopped the duplicate local broad API invocation after confirming the complete hosted result. Its partial passes, skip and unexecuted cases remain in the index.

## Restricted PostgreSQL and recovery

```bash
export PYTHONPATH=apps/api:apps/api/tests:scripts
python scripts/ci_postgres_roles.py --report postgres-roles.json
runner=docs/acceptance/assets/contract-input-20261207/rehearse_postgres.py
python "$runner" postgres-faults.xml apps/api/tests/test_native_recovery_faults.py
python "$runner" postgres-history.xml docs/acceptance/assets/config-history-gate/test_gate.py
python "$runner" postgres-waves.xml \
  apps/api/tests/test_contract_drift.py apps/api/tests/test_contract_execution_cap.py \
  apps/api/tests/test_contract_source_acceptance.py apps/api/tests/test_mission_contract_clarification.py \
  apps/api/tests/test_task_packet_handoff.py apps/api/tests/test_task_native_wave.py \
  apps/api/tests/test_native_dependent_wave.py apps/api/tests/test_reviewed_dispatch_wave.py \
  apps/api/tests/test_document_review_races.py
python docs/acceptance/assets/gate-02-292d2a9/rehearse_0107.py migration.json
```

The [role receipt](postgres-roles.json) records 27 restricted-role cases and two exact approval cases on PostgreSQL. The same approval pair passed on SQLite. The waves and history selections ran on separate migrated clusters. The guarded migration rehearsal verifies all four original durable tables reject downgrade while populated, with exact composite keys, history indexes and Task contract pins. It also checks the empty and populated round trips and migrates to current head. Only the API retains the original four tables' business writes. The first supplemental SQLite probe used reflection that did not decode an Alembic composite key. The rerun verified the ordered columns through SQLite's native foreign-key catalog.

The process exits ran alone on a fresh PostgreSQL 17 queue with the restricted API and model worker logins. They were repeated on SQLite with a deterministic transport.

| Fault boundary | Durable Run | Fixture sends | Fixture spend | Reservation |
| --- | --- | ---: | ---: | --- |
| Claim before submission | Cancelled | 0 | 0 µUSD | Settled |
| Result before commit | Unknown | 1 | 0 µUSD | Retained |
| Commit before return | Completed | 1 | 7 µUSD | Settled |

Recovery ran twice per case. The tests fence replay, prevent duplicate provider sends and preserve the original recorded result and charge.

## Isolated Docker and production web

- [Clean installation](https://github.com/EA-Agentic/company/actions/runs/50507982092/job/155845712573) executed `make local-init`, `make local-doctor`, `make local-up`, `make local-smoke`, two idempotent demo seed repeats, restricted-role secret-copy testing and cleanup.
- The separate [private-server rehearsal](https://github.com/EA-Agentic/company/actions/runs/50507982092/job/155845712606) executed `python scripts/smoke_private_server.py --confirm DISPOSABLE_CI --isolated-roles --capacity --report private-server-recovery.json`. Its [13-check artifact](server-recovery.json) records interrupted-effect recovery, bounded concurrency, database restore, session invalidation, immutable bytes and matching source and restored image IDs.
- The offline Workbench used `docker build --target terminal -f docker/workbench/Dockerfile` with the Python image pinned in `apps/api/Dockerfile`. `M2_WORKBENCH_TEST_IMAGE=<actual built image ID> python -m pytest -q apps/api/tests/test_workbench_jobs.py -k offline_transfer` passed. The local role-copy suite passed with `AGENTIC_COMPANY_TEST_DOCKER=1 python -m pytest -q scripts/tests/test_local_db_role_secrets.py`.
- `npm --prefix apps/web ci --no-audit --no-fund`, `npm --prefix apps/web test` and `npm --prefix apps/web run build` passed. The 142 web cases and TypeScript/Vite build used locked dependencies.
- For browser tests, the production build was served on a free loopback port with Vite preview. Playwright 1.62 used full Chromium 151.0.7922.34 in both themes. Browser recovery scenarios used deterministic or intercepted provider data.

## Browser contexts

```bash
export CHROME_EXECUTABLE=<Playwright installed full Chromium>
python scripts/smoke_workspace_recovery_browser.py --base-url <loopback-preview> --output browser-recovery --chrome "$CHROME_EXECUTABLE"
python scripts/smoke_m2_forms.py --base-url <loopback-preview> --output browser-forms --chrome "$CHROME_EXECUTABLE"
python scripts/smoke_mission_delivery_browser.py --dist apps/web/dist --output browser-delivery --chrome "$CHROME_EXECUTABLE"
python scripts/smoke_m2_decisions_browser.py --base-url <loopback-preview> --output browser-decisions --chrome "$CHROME_EXECUTABLE"
python docs/acceptance/assets/m2-f8df078a/normal_forms.py browser-seeded-forms "$CHROME_EXECUTABLE"
python scripts/smoke_workspace_journeys_browser.py --output browser-journeys --port <unused-loopback-port> --chrome "$CHROME_EXECUTABLE"
LOCAL_JOURNEY_EVIDENCE_DIR=<isolated-directory> python -m pytest -q docs/acceptance/assets/manual-task-recovery/test_browser.py
CONFIG_JOURNEY_CAPTURE_DIR=<isolated-directory> python docs/acceptance/assets/config-journeys/browser.py
```

The real Local API journey records one authorized fixture mutation per intended action. The existing HTTP 409 scenario retains the draft and returns focus to Refresh actions in all six settings. [320 px light](assistant-320-light-focus.png) · [320 px dark](assistant-320-dark-focus.png). The [Chromium tab zoom receipt](browser-zoom.json) measures native 200% zoom in light and dark on Home and Assistant through the extension API. The browser cases also cover real synthetic form writes, stored sessions, exact intercepted document bytes, stale/revoked access and signed synthetic viewer denial. These browser receipts contain no actual paid request or human decision.

## First live plan attempt after gateway upgrade

The refreshed catalog advertised 50 models. The lowest priced eligible exact model match was GPT-4o mini. Its USD 0.15 input and USD 0.60 output rates per million tokens matched the [published model rate](https://developers.openai.com/api/docs/models/gpt-4o-mini) and the operator's dashboard row. The profile used provider-reported limits. The selected Researcher issued one native plan request, with a USD 0.019815 maximum reservation and a 1,024-token output bound.

The resulting [app-side receipt](live-plan-attempt-01.json) records an invalid provider response, an unknown Run, a blocked Mission, one retained call fence and an HTTP 409 on a new readiness quote. No confirmed token counts or actual charges were returned. The native reservation was not released. The failed observation remains separate from the 14 passing controlled planning and transport checks. An authoritative gateway usage record is needed for reconciliation before the next model request. No final document or human decision exists.

## Authorized provider follow-up

[PR #265's initial verification commit](https://github.com/EA-Agentic/company/commit/fb55a1d3fb944795c534b3ed646cbe8874c8cd71) finished all six [GitHub CI jobs](https://github.com/EA-Agentic/company/actions/runs/50581803201). This pricing follow-up adds evidence only.

After the initial preflight, the operator provided an authorized compatible gateway credential. The native connection stored it encrypted and its read-only discovery returned HTTP 200 with 35 model IDs, advertised context/output limits and tool metadata. The catalog declared no rates. A separate read of the gateway's documented pricing route returned HTTP 401 both without authentication and with the supplied connection bearer. That credential does not establish access to pricing or execute a model. [Redacted pricing preflight](provider-pricing-preflight.json) · [Gateway pricing route contract](https://github.com/decolua/9router/blob/master/src/app/api/pricing/route.js).

The six live acceptance checks remain blocked. Selecting a lowest-cost model and confirming a native reservation require authoritative USD input/output prices for the provider routes eligible under this connection. The Mission is still a draft, both Agent model bindings are unset, and no provider submission, token usage, settlement or human decision occurred. USD 1.00 remains authorized. This follow-up supersedes the earlier missing-credential readiness observation below.

## Live readiness and next decision

The operator authorized the existing Local Test workspace, the synthetic scenario and an aggregate USD 1.00 cap. Native setup created enabled Researcher and Writer agents and a USD 1.00 budget on that installation. Readiness stayed blocked at model binding. No relevant authorized model credential was available through the installation's connection records or configured secret references. The client also received HTTP 403 from one unauthenticated OpenRouter catalog read. This leaves authenticated access unverified.

The existing Test instance uses an older API and Local single-operator identity. Its chat-model worker was restarting and encrypted connection storage was disabled. The [exact-candidate isolated runtime](local-runtime.json) passed HTTP smoke with encrypted credential storage and the native workers. A draft Mission and two synthetic source revisions were saved and read back by hash. Both Agent plan quotes remain blocked before dispatch. The [separate OIDC rehearsal](oidc-readiness.json) kept the same candidate and Test data. A real pinned Keycloak issuer authenticated the initiating operator and confirmed a different principal with reviewer membership. The designated human has yet to sign in or make a decision. A deterministic review or a Local badge cannot supply that evidence.

The [six blocked checks](live-preflight.json) include dynamic selection and quote, initial Mission dispatch, immutable Work delivery, genuine change request, corrected revision and exact human acceptance. Recorded provider submits, input tokens, output tokens and spend are all zero. USD 1.00 remains authorized. There is no live output revision or review receipt.

Use a dedicated OpenAI-compatible test connection with encrypted secret storage and a provider-side cap no greater than the remaining USD authorization. Discover the enabled profiles through the configured connection. Verify documented context, output and price bounds before attaching the cheapest compatible exact profile to each Agent. With the verified distinct identities in place, confirm each native plan and run reservation against the aggregate allowance. Never retry a submission whose outcome is unknown. Use the exact source pins and artifact digest for the live run and the two genuine decisions.
