# Home summary on a new restricted PostgreSQL connection

Base cff6895dd6e646032ab0c939078be247a9aedaf1. The connection hook runs read-only role checks before SQLAlchemy manages the connection. Those checks left a transaction open. On a new pool connection psycopg refused to switch autocommit while preparing REPEATABLE READ. The guard now rolls back its own reads before checkout. No caller transaction exists at this point. Role checks and snapshot isolation remain mandatory.

## Isolated verification

Disposable PostgreSQL 19, Alembic through 0150_retention_events, checkpoint provisioning and separate process roles. No provider use. With the new tests against the old hook, the additional physical connection failed with INTRANS while the HTTP and existing snapshot case passed. The HTTP request alone does not deterministically trigger pool growth. With the fix, 60 passed across the following files with AGENTIC_COMPANY_TEST_DB_API_URL set to the disposable API login.

```sh
python -m pytest -q apps/api/tests/test_workspace_work_summary_postgres.py \
  apps/api/tests/test_database_process_role.py apps/api/tests/test_workspace_work_summary.py
```

## Local Codex handoff

Integrate develop into the local startup fix branch without dropping local evidence. Compare the original traceback to the fresh-connection failure above. On a disposable migrated copy, verify both previously missing columns, run the tests above, then exercise concurrent Home loads and Assistant with restricted roles. Verify work-inbox with include_summary=true, returned records, isolation between workspaces, forbidden access and a restart. Capture sanitized request IDs and screenshots. Verify which build actually serves port 5173. Do not overwrite the original installation or volumes, call providers or alter reservations. Publish the startup fix and evidence in a PR to develop. Run DSN-G00 through DSN-G11 in order against a single identified build and retain any pending human visual decisions. This regression does not certify local recovery or design acceptance.
