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
import ci_postgres_roles as ci
from local_pg import database

preview=Path(sys.argv[1])
verify=Path(sys.argv[2])
output=Path(sys.argv[3])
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
        process=subprocess.Popen([*params,"5194"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(120):
            try:
                urlopen("http://127.0.0.1:5194/__p07_build",timeout=1).close()
                return process
            except OSError:
                if process.poll() is not None:
                    raise RuntimeError("Restricted preview did not start")
                time.sleep(.25)
        process.terminate()
        raise RuntimeError("Restricted preview did not become ready")
    ci.command(*params,"seed",environment=env,timeout=60)
    for count in (1,2):
        process=start()
        try:
            subprocess.run([sys.executable,str(verify),str(output),"5194",str(fixture/"preview-workspaces.json")],check=True)
        finally:
            process.terminate()
            process.wait(15)
    receipt=json.loads(output.read_text())
    receipt.update(restart_fixture_same=True,api_role="agentic_company_api",postgres_version="17.12",stopped=True)
    output.write_text(json.dumps(receipt,indent=2)+"\n")
