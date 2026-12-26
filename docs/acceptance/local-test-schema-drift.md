# Local workspace read failures caused by PostgreSQL schema drift

## Existing installation observation

The original Local installation was inspected read-only. Navigation exercised Home, the task list and Assistant. Direct GET requests used the same Local operator scope as the Web proxy. No workspace records, request bodies, raw headers, conversation content or credentials were exported. The old API supplied no request ID on these error responses and its access lines carried none. Correlation uses the UTC timestamp, method, normalized route and query parameter names.

| Surface or transport | Observed UTC, December 22, 2026 | Method and normalized route | Status | First relevant application frame and database error |
| --- | --- | --- | ---: | --- |
| Home via Web | 18:07:42.085 | GET `/api/workspaces/{workspace}/work-inbox`, `include_summary` | 500 | `task_inbox.py:202 list_work`, PostgreSQL `UndefinedColumn`, `mission_tasks.contract_revision` |
| Task list via Web | 18:07:43.545 | GET same inbox route, `include_summary` | 500 | Same query and missing column |
| Assistant via Web | 18:07:45.565 | GET same inbox route without a query | 500 | Same query and missing column |
| Assistant via Web | 18:07:45.582 and 18:07:45.650 | GET `/api/workspaces/{workspace}/conversations`, `assistant` | 500 | `conversations.py:192 list_conversations`, PostgreSQL `UndefinedColumn`, `conversations.test_agent_version` |
| Direct API | 18:02:57.888 and 18:02:57.913 | GET inbox with and without `include_summary` | 500 | `task_inbox.py:202 list_work`, same missing column |
| Direct API | 18:02:57.931 | GET conversations, `assistant` | 500 | `conversations.py:192 list_conversations`, same missing column |

Home showed one task-status warning and two failed sections. Assistant displayed the recorded generic 500 notice during a read-only visit. The observations did not require a failed write or a replay. The traceback is after Workspace lookup and before response serialization. The API role had SELECT access to the relevant tables. A read-only catalog comparison found 32 missing expected columns across 12 tables and all model tables present. The affected Workspace existed without task or conversation rows at inspection time. PostgreSQL resolves referenced columns before evaluating result rows, so even these empty scoped reads failed.

The running images were:

- Web `sha256:d7d62dedc070e8a8b5fa29c39c73d1ebeb7c80576329f25fddd7805f4b14394c`.
- API `sha256:49e831a1cf6b0d971c44277a87e04143a745497402a22d8e2d8c15737856cbf8`.
- PostgreSQL `sha256:fa7e2700e906190f900a3c9d47e87f9032cfa38b60d9ac25129a357f85c2da8c`.

Web and API image metadata both said `unreleased`. Four relevant packaged source files per image matched the old Local checkout at `82919fc2fe9baac09bbced0f62bd57e28556ed50`. This sample does not establish a complete image source SHA. The installed API packaged Alembic head `0140_task_native_admissions`. The Local PostgreSQL database had no `alembic_version` table. Default Local metadata bootstrap was enabled and the API used the `agentic_company` owner role. The old health endpoint reported process liveness.

## Root cause and correction

`Base.metadata.create_all` creates missing tables and leaves existing columns as installed. The mixed, unversioned schema was therefore accepted when the Local API started. Home and Assistant encountered different missing columns in their own queries. Migration `0107_mission_contracts_and_documents` introduces the task contract column. Migration `0114_agent_test_sessions` introduces the conversation column. The original installation provides no evidence for a reliable Alembic starting revision. This diagnosis comes from the actual query errors and catalog observations, independent of the earlier private Server readiness probe.

The fix checks required columns on existing tables before PostgreSQL metadata bootstrap. It reports schema identifiers and fails startup before doing bootstrap writes. Fresh Local PostgreSQL and compatible existing metadata still start. The check is limited to this bootstrap path. It leaves response handling, SQLite behavior, explicit migration mode, Workspace permissions and presentation intact.

The verified testing remedy is a new disposable database migrated to `0150_retention_events` on separate ports, with the restricted API role provisioned. The original database and running installation were left in place. Recovering their data requires a separately reviewed upgrade on a protected copy. See the [operator procedure](../OPERATIONS.md#local-schema-drift-after-a-build-change).

## Reproduction and verification

The new startup regression first ran against `adf2059793aa4759e5912703dbc1a2c76ca8790a`, tree `d2e05ce5d75b2bb078fb6345e65c5bab1fc093cc`. It reproduced two 500 reads while the health route returned 200. The expected startup error was absent and the regression failed. The compatible Local test passed.

The fix was rebased onto `cff6895` and tested at `8f16af8fdec507bb66413a84490a8b0b99bc2f6e`, tree `f7e822e4c07ab8bb2b439c245419d06b886608ec`. MASTER-P07 is present only through the updated base.

Run from the checkout root with Node and Python test dependencies, Playwright Chromium and Docker. Use a private absolute output directory and keep the original Compose project separate.

```sh
export PYTHONPATH=apps/api:apps/api/tests:scripts
(cd apps/web && npm ci && npm test && npm run build)
python docs/acceptance/assets/contract-input-20261207/rehearse_postgres.py "$OUT/local-schema.xml" \
  apps/api/tests/test_local_bootstrap_schema_drift.py \
  docs/acceptance/assets/local-test-schema/test_migrated_reads.py
python -m pytest -q -ra apps/api/tests/test_task_inbox.py \
  apps/api/tests/test_chat_transcript.py apps/api/tests/test_security.py \
  apps/api/tests/test_native_gate_migrations.py
make check
```
