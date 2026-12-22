"""Diagnose packaged schema readiness on the rehearsal's own database."""
import json
from pathlib import Path
import subprocess
import sys
import time
from deploy import Deployment

env_file, report = map(Path, sys.argv[1:3])
d = Deployment("server", env_file)
d.require_local_context()
assert d.project.startswith("agentic-company-pilot-local-")
assert not d.services_with_status("running", "restarting", "paused")
result = []
try:
    d.compose("up", "-d", "--no-build", "--wait", "db", "api", timeout=180)
    for deadline in (15, 15, 60):
        start = time.monotonic()
        try:
            completed = d.compose("exec", "-T", "api", "python", "-m", "agentic_company.deploy_check",
                                  "ready", capture=True, timeout=deadline, check=False)
            rc = completed.returncode
            status = "PASS" if rc == 0 else "FAIL"
            msg = next((line for line in ((completed.stderr or "") + (completed.stdout or "")).splitlines()
                        if line.startswith(("RuntimeError: Database ", "RuntimeError: Missing critical ",
                                            "Schema matches application metadata", "Deployment readiness:"))), None)
        except subprocess.TimeoutExpired:
            rc, status, msg = None, "TIMEOUT", None
        result.append({"deadline_seconds": deadline, "seconds": round(time.monotonic() - start, 3),
                       "exit": rc, "status": status, "safe_message": msg})
        report.write_text(json.dumps(result, indent=2) + "\n")
finally:
    d.compose("stop", "api", "db", check=False)
