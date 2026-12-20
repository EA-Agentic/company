"""Run the contract/input acceptance selection on a fresh PostgreSQL 17 role fixture."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from agentic_company.checkpoint_schema import provision
from agentic_company.db_role_config import DB_ROLE_FILES
from agentic_company.db_role_provision import provision_roles
from ci_postgres_roles import ROOT, command, database

if len(sys.argv) < 2:
    raise SystemExit("Pass a JUnit path and optionally pytest selectors.")
output = Path(sys.argv[1]).resolve()

with database() as (owner, port), tempfile.TemporaryDirectory() as home:
    environment = {"PATH": os.environ["PATH"], "HOME": home, "LANG": "C.UTF-8",
                   "PYTHONPATH": f"{ROOT}/apps/api:{ROOT}/scripts:{ROOT}/apps/api/tests",
                   "AGENTIC_COMPANY_DB_BOOTSTRAP": "false"}
    config = [sys.executable, "-m", "alembic", "-c", str(ROOT / "apps/api/alembic.ini")]
    migration_environment = {**environment, "DATABASE_URL": owner}
    command(*config, "upgrade", "head", environment=migration_environment, timeout=180)
    provision(owner)
    urls = {role: f"postgresql+psycopg://{role}:{secrets.token_urlsafe(32)}@127.0.0.1:{port}/agentic_company"
            for role in DB_ROLE_FILES.values()}
    provision_roles(owner, urls, ROOT / "scripts/db_role_grants.sql")
    environment.update({
        "AGENTIC_COMPANY_TEST_DB_" + name.removesuffix("_url").upper() + "_URL": urls[role]
        for name, role in DB_ROLE_FILES.items()
    })
    environment["AGENTIC_COMPANY_TEST_QA_OWNER_URL"] = owner
    suite = sys.argv[2:] or [
        "apps/api/tests/test_contract_source_acceptance.py",
        "apps/api/tests/test_task_input_resolution_acceptance.py",
        "apps/api/tests/test_native_continuations.py",
        "apps/api/tests/test_run_admission_fences.py",
        "apps/api/tests/test_native_decisions.py",
        "apps/api/tests/test_task_native_execution.py",
        "apps/api/tests/test_mission_contract_approval.py",
        "docs/acceptance/assets/lifecycle-20261206/test_contract_reference_eligibility.py",
    ]
    if any(any(case in selector for case in ("test_native_recovery_faults.py", "test_m4_recovery.py")) for selector in suite):
        recovery_only = all(any(case in selector for case in ("test_native_recovery_faults.py", "test_m4_recovery.py")) for selector in suite)
        if not recovery_only:
            raise SystemExit("Run the process-death fixture alone on its own empty model queue.")
        for role in ("API", "MODEL"):
            environment[f"AGENTIC_COMPANY_TEST_NATIVE_RECOVERY_DB_{role}_URL"] = environment[
                f"AGENTIC_COMPANY_TEST_DB_{role}_URL"]
    completed = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short",
                                f"--junitxml={output}", *suite], cwd=ROOT, env=environment, timeout=600)
    sys.exit(completed.returncode)
