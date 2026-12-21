# Independent verification after the 9Router correction

[PR 270](https://github.com/EA-Agentic/company/pull/270) merged to develop at `3733d0833648c659f397f970d8286fd7ddff1000`. Its [CI](https://github.com/EA-Agentic/company/actions/runs/50809057642) passed six jobs after retrying a dependency installation failure. The original upstream cause remains unverified. Only explicitly listed worker connections may consume bounded SSE. No live calls, ledger settlements, production changes or gate closures were made here.

[Follow-up source](https://github.com/EA-Agentic/company/commit/cc3e79b143a60e126d846c8808055ae31b6c3b93) has tree `8689f5787aed7328e77fe262955d0fbd74999f1e`. This report follows the source changes. Retest the integrated tree under the [combined Local assignment](../plan/CODEX_M5_M8_INTEGRATED_HANDOFF.md). Counts remain 100/171 accepted. The new `python scripts/program_plan.py pending --json` view includes all 71 outstanding cards. At this checkpoint 14 of the 17 dependency-ready cards belong to M5 through M8. Work below covers those 14 at different depths.

| Cards | Change and observed boundary | Remaining verification or source |
| --- | --- | --- |
| M5 E-VER-06 and E-UX-01 | In Settings, an editor on an unprotected branch loads additional resources and selects a read tool. Its scope, timeout, credential requirement, parameters and digest can be inspected before staging. The server computes the digest from the same definition. Selection clears on branch, access and session change. | J14/S22 owner review, denied roles and permission refresh, other resource histories including administrator-controlled model and MCP definitions. No secret or live grant is published. |
| M6 E-INT-03 | ACP validates native identifiers and checks the task from session creation on status and proposal receipts. A mismatch cannot be shown as the original task. | Actual IDE, patch and QA workflow with native authority. The adapter cannot cancel an already submitted native operation. |
| M6 E-INT-04 | AG-UI rejects out-of-range PostgreSQL integer cursors before binding, rechecks deadline and disconnection after reads, tests duplicate headers and exact terminal replay. | Independent client reconnect and multi-process membership revocation under load. |
| M7 CTX-02 | Reviewed extract exposes the producer profile, exact cutoff, full and derived transcript digests and per-excerpt offsets and hashes. Historical stored formats and model input remain unchanged. | Real scoped producer verification. No model-generated summary is implied. |
| M7 CTX-04 | Incident review adds four required synthetic cases using an immutable rubric, exact suite hash, typed answers and the existing comparison and independent promotion path. | Matched real evaluator runs, held-out quality and independent review. |
| M8 OPS-01 and OPS-02 | Detect invalid budget ceilings across scopes and currencies. New in-flight replacement and disable tests confirm that timeout preserves the reservation and replay cannot send again. | Packaged credential turnover, concurrent admissions and real usage reconciliation. |
| M8 OPS-04 | Reject missing and extra runtime role files before helper mount. | Disposable OIDC and database rotation, overlap, rollback and subsequent revocation rehearsal. |
| M8 OPS-05 and QA-07 | Private traces expose the first dispatch event and measured wait since admission. All three synthetic process crashes check the same trace without equating the send fence with a provider response. | Restricted PostgreSQL process interruptions and correlation across other worker families. |
| M8 OPS-09 | [Offline archive validation](../retention-policy.md#verify-an-offline-copy) checks separately pinned manifest, workspace, canonical IDs, file privacy, individual hashes and totals. | Owner-authorized recovery and reference-safe cleanup. No physical purge or remote transfer. |
| M8 QA-06 | Validate Run event version uniqueness, scope cursor index and required non-null columns on PostgreSQL. Fresh migration test inspects the same structure. | Previous-version populated upgrade and restricted PostgreSQL negative checks. |
| M8 QA-08 | Reject partial HTTP samples, inconsistent durable counts, nonfinite values and unordered percentiles before issuing a capacity receipt. Record test driver CPU count. | Supported-host measurements, useful queue outcomes, recovery targets and operator acceptance. |

## Development checks

[Selected API and script output](assets/post-270/selected.txt) covers 157 passes, two environment skips and three passing subtests. The migration assertions added during this run were separately rerun and passed. Five private-server receipt tests passed separately. The production web build and 147 Web tests passed. [Six browser runs](assets/post-270/results.json) used a disposable local API and compiled React client in Chromium, 320/390/1280 px, light and dark. They exercised keyboard schema inspection, narrow reflow, deselection, exact conflict staging and fresh review. The first local Chromium launcher was missing its binary. The working run used an isolated Chromium executable. Browser checks are independent of the Docker sandbox gate.

Reproduction from the repository root using Bash and an isolated environment:

```bash
python -m pytest -q -rs apps/api/tests/test_{m5_config_completion,m6_interoperability,conversation_compaction,skill_improvements,operational_reservations,provider_egress,mission_plan_model,chat_dispatch,native_recovery_faults,model_connections,model_unknown_close,migrations}.py scripts/tests/test_{agentic_acp,verify_retention_archive,program_plan,local_db_role_secrets}.py
python -m pytest -q scripts/tests/test_smoke_private_server.py
npm --prefix apps/web test
npm --prefix apps/web run build
PYTHONPATH=apps/api:scripts:apps/api/tests AGENTIC_COMPANY_DB_BOOTSTRAP=true CHROME_EXECUTABLE=/path/to/chromium CONFIG_CONFLICT_CAPTURE_DIR=/private/captures python scripts/smoke_configuration_conflict.py
```

Use separate disposable databases for PostgreSQL-only tests. The Docker role-copy integration requires a working Docker host and the documented Local installation. Record all remaining source gaps separately from failures and unavailable services.
