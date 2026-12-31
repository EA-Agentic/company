# Reproducing the execution receipts

Use a separate checkout for each source SHA in the report. The integration checkout and the PR merge preview have different trees. Preserve the existing acceptance ledgers when preparing a test workspace.

The native API fixtures use Python 3.12 and the development dependencies in `apps/api/pyproject.toml`. Copy the matching M2 test fixtures from this evidence directory into the candidate's `apps/api/tests/` to reproduce the case selectors in the JSON receipts. The milestone fixtures can instead be selected by absolute path with pytest’s pythonpath option set to the absolute apps/api and apps/api/tests directories of the selected source checkout in the integrated checkout. SHA-256 digests in the receipt inventory bind any test file added to the checkout. All provider responses are deterministic fixture values.

For SQLite run the recorded pytest command with `PYTHONPATH=apps/api` and the test database URL variables unset. Pytest uses one worker. Tests exercising contention use their own two callers or a transaction hook. Each JSON group records the real pytest exit code independently of the collection harness.

For PostgreSQL use the disposable database lifecycle in `scripts/ci_postgres_roles.py`. Use the digest from `compose.yml`, publish only to an ephemeral loopback port and run Alembic upgrade to head. Run the existing checkpoint and role provisioners. Pass the distinct restricted role URLs through `AGENTIC_COMPANY_TEST_DB_<ROLE>_URL` to the corresponding pytest process. The model recovery group requires its own empty queue and `AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_API_URL` and `AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_MODEL_URL`. The 0118-to-0119 migration test uses a separate empty schema and a disposable owner for DDL. Keep connection strings, keys and raw provider payloads out of publication.

## Execution limits

The local invocations shared one exclusive lock, used one logical CPU and ran at nice 15 in a user service with a 50% CPU quota, 1100 MiB memory high-water mark, 1600 MiB hard memory limit and zero swap allowance. The wrapper suspended its test process group between 160 ms bursts and waited whenever host available memory fell below 5 GiB. Each separate PostgreSQL container had a 0.35 CPU limit, 256 MiB memory limit and zero extra swap. Hosted GitHub jobs used the repository workflow's own runner settings.

## Initial setup diagnostics

The initial offline dependency command hit the read-only uv cache lock. The scoped retry used the existing offline cache to prepare `/tmp/m2-112-venv`. The candidate used a read-only network fetch after the sandbox resolver denied GitHub lookup. A direct Docker image check initially lacked socket access. The scoped retry confirmed the pinned image and all subsequent test databases used newly generated credentials. These setup errors are separate from test failures.

## Hosted verification

The repair runner and its exact workflow are retained in [c750946](https://github.com/ehsanasadi72/agentic-company/tree/c7509461da2e0740f4da0a6d737a926a984afdb4). Run `python /path/to/evidence/hosted.py sqlite` or `postgres` in a disposable checkout of one of the two allowed source commits. The runner copies fixtures there and records per-case verdicts. The [repair workflow](https://github.com/ehsanasadi72/agentic-company/actions/runs/47658903490) contains four successful jobs. The subsequent milestone wrapper and two-source workflow are retained in [aeb28b8](https://github.com/ehsanasadi72/agentic-company/tree/aeb28b88439960e1ee122976829f7f809926b951). Its strict documentation builds, whitespace, catalog and public-language commands are recorded separately from pytest cases.

Local fixture files beginning test_m2 follow the candidate checkout and fixture revision in the report. For the later milestone groups, select the named evidence fixture directly from the integrated checkout. Scope and history fixtures use a restricted API connection where they inspect state and the separate model connection where they run a worker. Do not retain or print generated database credentials. For the new revision-0119 fixture, ACCEPTANCE_EMPTY_MIGRATION_DB is exclusively the owner connection to a fresh, empty loopback database.

The first milestone launcher had an unterminated string in its orchestration wrapper. Python returned 1 before starting a test. It was corrected and syntax-checked, then restarted with the same resource limits. The hosted knowledge negative control initially compared the order of equal-ranked hits from separately seeded databases. Its independent UUIDs reversed two ties. The corrected test compares result membership with multiplicity per query and keeps the separate score, corpus identity and negative assertions. Both corrected controls passed on the same source revision.

For the initial E-VER-05 trial on a221f2e, apply receipts/original-repository-fixture.patch with git apply --unidiff-zero relative to this evidence directory. The integrated version adds the private-kind rejection and checks the durable tree before comparing replay timestamps. [Original validation on SQLite](receipts/base-sqlite-repo-and-lease.json) · [Integrated failure](receipts/integrated-sqlite-commit-replay.json)
