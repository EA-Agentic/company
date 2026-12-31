"""Run one SHA/backend of the checkpoint matrix and print sanitized case outcomes."""
from contextlib import contextmanager, nullcontext
from pathlib import Path
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

SOURCE = Path.cwd()
API = SOURCE / "apps/api"
sys.path[:0] = [str(API), str(SOURCE / "scripts")]
import ci_postgres_roles as ci

FIXTURES = Path(__file__).parent / "fixtures"
COMBINED = "73bb845240e1d27a56d43eeb8ca80b8da251d8f2"
INTEGRATED = "0ef9934dd7acb22d64ab78d2839b4c839901c499"
sha = ci.command("git","rev-parse","HEAD")
tree = ci.command("git","rev-parse","HEAD^{tree}")
assert sha in {COMBINED,INTEGRATED}
backend = sys.argv[1]
assert backend in {"sqlite","postgres"}
base = {k: os.environ[k] for k in ("PATH","HOME","LANG") if k in os.environ}
base.update(PYTHONPATH=str(API), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
for file in FIXTURES.glob("test_*.py"):
    if file.name.startswith(("test_m2_","test_budget_")):
        shutil.copyfile(file,API/"tests"/file.name)


@contextmanager
def restricted():
    with ci.database() as (owner,port):
        ci.command(sys.executable,"-m","alembic","-c",str(API/"alembic.ini"),"upgrade","head",
                   environment=dict(base,DATABASE_URL=owner),timeout=300)
        ci.provision(owner)
        urls = {r:f"postgresql+psycopg://{r}:{secrets.token_urlsafe(32)}@127.0.0.1:{port}/agentic_company"
                for r in ci.DB_ROLE_FILES.values()}
        ci.provision_roles(owner,urls,SOURCE/"scripts/db_role_grants.sql")
        env = dict(base)
        for key,role in ci.DB_ROLE_FILES.items():
            env["AGENTIC_COMPANY_TEST_DB_"+key.upper()] = urls[role]
        yield env


def run(group,nodes,env):
    selectors=["apps/api/tests/test_"+n for n in nodes.split()]
    with tempfile.TemporaryDirectory() as folder:
        xml=Path(folder)/"cases.xml"
        args=[sys.executable,"-m","pytest","-q","--disable-warnings","--tb=short",*selectors,"--junitxml="+str(xml)]
        proc=subprocess.run(args,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        cases=[]
        for c in ElementTree.parse(xml).iter("testcase") if xml.exists() else []:
            status=next((k for k in ("failure","error","skipped") if c.find(k) is not None),"passed")
            case=dict(node=c.get("classname")+"::"+c.get("name"),status=status)
            if status in {"error","failure"}:
                problem=c.find(status)
                # Record diagnostic locations; raw driver and HTTP payloads stay private.
                case["locations"]=re.findall(r"(?:apps/api|docs/acceptance)/[A-Za-z0-9_./-]+\.py:\d+", problem.text or "")[-8:]
                msg=problem.get("message","").splitlines()[0][:130]
                if re.fullmatch(r"[a-zA-Z0-9_: .<>=\[\](){},'-]+",msg):
                    case["summary"]=msg
            cases.append(case)
        row=dict(sha=sha,tree=tree,backend=backend,group=group,selectors=selectors,exit_code=proc.returncode,cases=cases)
        print("NATIVE_RECEIPT "+json.dumps(row,separators=(",",":")),flush=True)
        return bool(cases) and proc.returncode==0 and all(c["status"]=="passed" for c in cases)


ok=True
with restricted() if backend=="postgres" else nullcontext(base) as env:
    if sha==COMBINED:
        ok=run("worker","m2_lineage_admission.py::test_worker_cancels_invalid_checkpoint_without_transport",env) and ok
    ok=run("admission","run_capabilities.py::test_quote_is_ordered_finite_and_scope_checked m2_dispatch_acceptance.py::test_stale_review_denied_after_concurrent_grant_change",env) and ok
    ok=run("budget","run_capabilities.py::test_parallel_bundle_runs_cannot_double_spend_the_remaining_grant budget_contention_acceptance.py::test_one_remaining_read_settles_both_runs_exactly budget_contention_acceptance.py::test_concurrent_exact_settlement_and_rolled_back_failure",env) and ok
    if backend=="sqlite":
        ok=run("busy-and-budget","budget_contention_acceptance.py::test_sqlite_busy_writer_rolls_back_without_counter_change model_budgets.py project_execution.py::test_project_budget_and_revocation chat_tool_dispatch.py::test_definitively_unsent_second_call_settles_first_receipt chat_tool_dispatch.py::test_second_send_timeout_keeps_full_reservation_without_replay",env) and ok
    ok=run("tools","run_capabilities.py::test_worker_binds_both_results_to_the_exact_continuation_payload",env) and ok
    ok=run("typed","m2_decision_acceptance.py",env) and ok
    ok=run("fences","m2_dispatch_acceptance.py::test_stop_prevents_next_effect m2_dispatch_acceptance.py::test_inflight_final_or_unknown_is_never_replayed",env) and ok
    if sha==COMBINED:
        ok=run("checkpoint","run_capabilities.py::test_resume_preserves_tool_receipt_and_historical_parent run_capabilities.py::test_resume_denies_revoked_or_indeterminate_parent run_capabilities.py::test_resume_counts_a_pending_proposal_without_charging_a_read m2_checkpoint_acceptance.py m2_lineage_admission.py::test_worker_denies_changed_lineage_before_transport m2_lineage_admission.py::test_admission_denial_has_no_child_or_second_reservation",env) and ok
sys.exit(0 if ok else 1)
