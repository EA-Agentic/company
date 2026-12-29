"""Use the CI role provisioning and assertions on a fresh native loopback PostgreSQL cluster."""
from contextlib import contextmanager
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import sys
import tempfile

import ci_postgres_roles as ci

BIN = Path(os.environ["P07_TEST_PG_BIN"])


@contextmanager
def database():
    with tempfile.TemporaryDirectory(prefix="ea-p07-pg-", dir="/dev/shm") as folder:
        root = Path(folder)
        data = root / "data"
        password = secrets.token_urlsafe(32)
        secret = root / "password"
        secret.touch(mode=0o600)
        secret.write_text(password + "\n")

        def pg(name, *args):
            exe = BIN / name
            if not exe.is_file():
                exe = Path("/usr/lib/postgresql/17/bin") / name
            subprocess.run([str(exe), *map(str, args)], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=100)

        pg("initdb", "-D", data, "-U", "agentic_company", "--auth-host=scram-sha-256",
           "--auth-local=trust", f"--pwfile={secret}", "--no-locale", "-E", "UTF8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        pg("pg_ctl", "-D", data, "-l", root / "postgres.log", "-w", "-o",
           f"-h 127.0.0.1 -p {port} -k {root} -c shared_buffers=32MB -c max_connections=35", "start")
        try:
            pg("createdb", "-h", root, "-p", port, "-U", "agentic_company", "agentic_company")
            owner = f"postgresql+psycopg://agentic_company:{password}@127.0.0.1:{port}/agentic_company"
            ci.owner_ready(owner)
            yield owner, port
        finally:
            pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    ci.database = database
    if sys.argv[1] == "roles":
        report = Path(sys.argv[2])
        ci.run(report)
        import json
        sys.exit(json.loads(report.read_text())["status"] != "PASS")
    else:
        sys.argv = ["rehearse_postgres.py", *sys.argv[2:]]
        runpy.run_path("docs/acceptance/assets/contract-input-20261207/rehearse_postgres.py", run_name="__main__")
