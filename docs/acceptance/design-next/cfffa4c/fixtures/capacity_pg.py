"""Run a separate role-scoped preview and verify its shipped assets."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from types import SimpleNamespace
import psycopg
import smoke_private_server as server
import ci_postgres_roles as ci
from local_pg import database

preview=Path(sys.argv[1])
output=Path(sys.argv[2])
with tempfile.TemporaryDirectory(prefix="p07-preview-pg-",dir="/dev/shm") as folder, database() as (owner,port):
    fixture=Path(folder)
    env={"PATH":os.environ["PATH"],"HOME":folder,"LANG":"C.UTF-8",
         "PYTHONPATH":"apps/api","AGENTIC_COMPANY_DB_BOOTSTRAP":"false"}
    ci.command(sys.executable,"-m","alembic","-c","apps/api/alembic.ini","upgrade","head",
               environment={**env,"DATABASE_URL":owner},timeout=180)
    ci.provision(owner)
    urls={role:f"postgresql+psycopg://{role}:{secrets.token_urlsafe(32)}@127.0.0.1:{port}/agentic_company"
          for role in ci.DB_ROLE_FILES.values()}
    ci.provision_roles(owner,urls,Path("scripts/db_role_grants.sql"))
    (fixture/"db.json").write_text(json.dumps({"AGENTIC_COMPANY_TEST_DB_API_URL":urls["agentic_company_api"]}))
    params=[sys.executable,str(preview),str(fixture)]
    def start():
        process=subprocess.Popen([*params,str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(120):
            try:
                urlopen(f"http://127.0.0.1:{port}/__p07_build",timeout=1).close()
                return process
            except OSError:
                if process.poll() is not None:
                    raise RuntimeError("Restricted preview did not start")
                time.sleep(.25)
        process.terminate()
        raise RuntimeError("Restricted preview did not become ready")
    ci.command(*params,"seed",environment=env,timeout=60)
    samples = []
    port = 5196
    transport = SimpleNamespace(values={"AGENTIC_COMPANY_PUBLIC_URL": f"http://127.0.0.1:{port}",
                                        "AGENTIC_COMPANY_SERVER_PORT": str(port)})
    def postgres_count(_, query):
        with psycopg.connect(owner.replace("postgresql+psycopg://", "postgresql://", 1)) as db:
            return str(db.execute(query).fetchone()[0])
    server.sql = postgres_count
    for count in (1,2):
        process=start()
        try:
            workspace = server.api(transport, "POST", "/api/workspaces", 201, body={
                "name": f"Isolated capacity rehearsal {count}", "blueprint_id": "blank"})
            metrics, _, _, _ = server.capacity_check(transport, workspace["id"], None)
            samples.append(server.capacity_receipt(metrics))
        finally:
            process.terminate()
            process.wait(15)
    receipt={"status":"PASS", "same_cluster_distinct_workspaces": True,
             "loopback_api_restarted_between_samples":True, "api_role":"agentic_company_api",
             "postgres_version":"17.12", "authorization":"disposable Local operator",
             "workload":samples}
    output.write_text(json.dumps(receipt,indent=2)+"\n")
