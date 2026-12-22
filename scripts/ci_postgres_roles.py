#!/usr/bin/env python3
"""Run the PostgreSQL role suite against a fresh loopback Docker database."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
from xml.etree import ElementTree

from alembic.config import Config
from alembic.script import ScriptDirectory
import psycopg
import yaml

from agentic_company.checkpoint_schema import provision
from agentic_company.db_role_config import DB_ROLE_FILES, validated_role_urls
from agentic_company.db_role_policy import check_process_role_privileges
from agentic_company.db_role_provision import provision_roles

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"
ROLE_SUITE = "apps/api/tests/test_db_roles_postgres.py"
EXPECTED_CASES = 27
APPROVAL_CASES = (
    "docs/acceptance/assets/compact-thread-20261207/a04/test_plan_coverage.py"
    "::test_unresolved_mutually_exclusive_requirements_cannot_bind_task",
    "apps/api/tests/test_mission_contract_approval.py::test_approved_contract_binds_exact_current_task",
)


def command(*args, environment=None, timeout=30):
    return subprocess.check_output(
        args, cwd=ROOT, env=environment, stderr=subprocess.PIPE, text=True, timeout=timeout
    ).strip()


def postgres_image():
    image = yaml.safe_load((ROOT / "compose.yml").read_text())["services"]["db"]["image"]
    match = re.fullmatch(r"\$\{AGENTIC_COMPANY_POSTGRES_IMAGE:-([^}]+@sha256:[0-9a-f]{64})\}", image)
    if not match:
        raise ValueError("The Local PostgreSQL image must have a fixed digest")
    return match[1]


def owner_ready(url):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1), connect_timeout=2):
                return
        except psycopg.OperationalError:
            time.sleep(0.5)
    raise RuntimeError("The disposable database did not become ready")


@contextmanager
def database():
    endpoint = command("docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if os.getenv("DOCKER_HOST") or not endpoint.startswith("unix://"):
        raise ValueError("A local Unix Docker context is required")
    name = "agentic-company-ci-roles-" + uuid4().hex
    password = secrets.token_urlsafe(32)
    environment = {**os.environ, "POSTGRES_PASSWORD": password}
    container = command(
        "docker", "run", "--detach", "--name", name,
        "--publish", "127.0.0.1::5432", "--env", "POSTGRES_PASSWORD",
        "--env", "POSTGRES_USER=agentic_company", "--env", "POSTGRES_DB=agentic_company",
        postgres_image(), environment=environment, timeout=300
    )
    if not re.fullmatch(r"[a-f0-9]{64}", container):
        raise RuntimeError("Docker did not return the generated container ID")
    try:
        binding = command("docker", "port", container, "5432/tcp")
        match = re.fullmatch(r"127\.0\.0\.1:(\d{1,5})", binding)
        if not match or not 1 <= int(match[1]) <= 65535:
            raise RuntimeError("The database publish address is not loopback")
        port = int(match[1])
        owner = f"postgresql+psycopg://agentic_company:{password}@127.0.0.1:{port}/agentic_company"
        owner_ready(owner)
        yield owner, port
    finally:
        command("docker", "rm", "--force", "--volumes", container)


def test_receipt(path, suite_path=ROLE_SUITE):
    suites = ElementTree.parse(path).findall("testsuite")
    if len(suites) != 1:
        raise RuntimeError("Expected one isolated role test suite")
    suite = suites[0]
    totals = {key: int(suite.attrib[key]) for key in ("tests", "failures", "errors", "skipped")}
    cases = []
    for case in suite.findall("testcase"):
        name = case.attrib["name"]
        if not re.fullmatch(r"test_[a-z0-9_]+(?:\[[A-Za-z0-9_.-]+\])?", name):
            raise RuntimeError("Unexpected role case identity")
        failed = case.find("failure") is not None or case.find("error") is not None
        status = "FAIL" if failed else "SKIPPED" if case.find("skipped") is not None else "PASS"
        cases.append({"id": f"{suite_path}::{name}", "status": status})
    if len(cases) != totals["tests"] or len({case["id"] for case in cases}) != len(cases):
        raise RuntimeError("Role test report case inventory differs")
    if totals["failures"] + totals["errors"] != sum(case["status"] == "FAIL" for case in cases):
        raise RuntimeError("Role test report failure totals differ")
    if totals["skipped"] != sum(case["status"] == "SKIPPED" for case in cases):
        raise RuntimeError("Role test report skipped totals differ")
    return totals, cases


def approval_receipt(directory, engine, environment):
    """Run the original issue 145 case and the positive control without emitting connection details."""
    env = {key: environment[key] for key in ("PATH", "HOME", "LANG")}
    env["PYTHONPATH"] = os.pathsep.join(map(str, (API, API / "tests", ROOT / "scripts")))
    if engine == "postgres":
        url = environment.get("AGENTIC_COMPANY_TEST_DB_API_URL")
        if not url or not url.startswith("postgresql+psycopg://agentic_company_api:"):
            raise ValueError("A restricted API role is required")
        env["AGENTIC_COMPANY_TEST_DB_API_URL"] = url
    elif engine != "sqlite":
        raise ValueError("Unexpected approval database")
    junit = directory / f"approval-{engine}.xml"
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *APPROVAL_CASES, f"--junitxml={junit}"],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120
    )
    counts, cases = test_receipt(junit, "approval")
    names = {case["id"].split("::")[-1]: case["status"] for case in cases}
    expected = {selector.split("::")[-1] for selector in APPROVAL_CASES}
    if set(names) != expected:
        raise RuntimeError("Approval regression inventory differs")
    passed = process.returncode == 0 and all(status == "PASS" for status in names.values())
    return {"status": "PASS" if passed else "FAIL", "counts": counts, "cases": names}


def rehearse_rotation(directory, owner, port, urls):
    """Only called inside database() with a freshly generated disposable owner."""
    from urllib.parse import urlsplit
    if (urlsplit(owner).hostname != "127.0.0.1" or urlsplit(owner).port != port
            or set(urls) != set(DB_ROLE_FILES.values())):
        raise RuntimeError("Unexpected isolated role fixture")
    role = DB_ROLE_FILES["model_url"]
    replacement = f"postgresql+psycopg://{role}:{secrets.token_urlsafe(32)}@127.0.0.1:{port}/agentic_company"

    def stage(label, values):
        folder = directory / label
        folder.mkdir(mode=0o700)
        for filename, identity in DB_ROLE_FILES.items():
            fd = os.open(folder / filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(values[identity] + "\n")
        return validated_role_urls(folder, host="127.0.0.1", port=port)

    def connect(url):
        return psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1), connect_timeout=5)

    def switch(values, retired):
        # No generated password or DSN goes into a command line or report.
        with connect(owner) as conn:
            conn.execute("SELECT set_config('agentic_company.role_password', %s, true)",
                         (urlsplit(values[role]).password,))
            conn.execute("""
                DO $rotation$
                BEGIN
                    EXECUTE format('ALTER ROLE agentic_company_model_worker PASSWORD %L',
                                   current_setting('agentic_company.role_password'));
                END
                $rotation$
            """)
        with connect(values[role]) as conn:
            if conn.execute("SELECT current_user").fetchone()[0] != role:
                raise RuntimeError("Rotated worker identity mismatch")
        try:
            with connect(retired) as conn:
                raise RuntimeError("Retired credential still accepted")
        except psycopg.OperationalError as exc:
            if exc.sqlstate != "28P01" and "password authentication failed" not in str(exc):
                raise RuntimeError("Credential rejection could not be established") from None
        for identity, url in values.items():
            with connect(url) as conn, conn.cursor() as cursor:
                if cursor.execute("SELECT current_user").fetchone()[0] != identity:
                    raise RuntimeError("Database role changed unexpectedly")
                check_process_role_privileges(cursor, identity)

    original = stage("original", urls)
    rotated = stage("rotated", {**urls, role: replacement})
    switch(rotated, original[role])
    switch(original, rotated[role])
    return {"status": "PASS", "role_count": len(original), "fresh_login_and_rollback": True}


def run(report):
    result = {"source_commit": command("git", "rev-parse", "HEAD"),
              "source_tree": command("git", "rev-parse", "HEAD^{tree}"), "status": "BLOCKED"}
    step = "source_checkout"
    try:
        if command("git", "status", "--porcelain", "--untracked-files=all"):
            raise RuntimeError("The exact checkout must be clean")
        step = "fixture_start"
        with tempfile.TemporaryDirectory(prefix="agentic-ci-roles-") as directory, database() as (owner, port):
            target = Path(directory)
            # Do not inherit provider, database, Docker host, or user application settings.
            environment = {"PATH": os.environ["PATH"], "HOME": directory, "LANG": "C.UTF-8",
                           "PYTHONPATH": str(API), "AGENTIC_COMPANY_DB_BOOTSTRAP": "false"}
            step = "migration"
            alembic = API / "alembic.ini"
            command(sys.executable, "-m", "alembic", "-c", str(alembic), "upgrade", "head",
                    environment={**environment, "DATABASE_URL": owner}, timeout=180)
            step = "role_provision"
            provision(owner)
            urls = {role: f"postgresql+psycopg://{role}:{secrets.token_urlsafe(32)}@127.0.0.1:{port}/agentic_company"
                    for role in DB_ROLE_FILES.values()}
            provision_roles(owner, urls, ROOT / "scripts/db_role_grants.sql")
            step = "isolated_worker_rotation"
            result["worker_rotation"] = rehearse_rotation(target, owner, port, urls)
            print("Disposable worker rotation, retired credential rejection and rollback: PASS")
            step = "schema_revision"
            with psycopg.connect(owner.replace("postgresql+psycopg://", "postgresql://", 1)) as connection:
                installed = [row[0] for row in connection.execute("SELECT version_num FROM alembic_version")]
            if sorted(installed) != sorted(ScriptDirectory.from_config(Config(str(alembic))).get_heads()):
                raise RuntimeError("Installed role fixture migration head differs")
            result.update(schema_heads=installed, roles=sorted(urls))
            environment.update({
                "AGENTIC_COMPANY_TEST_DB_" + name.removesuffix("_url").upper() + "_URL": urls[role]
                for name, role in DB_ROLE_FILES.items()
            })
            step = "role_suite"
            junit = target / "roles.xml"
            process = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", ROLE_SUITE, f"--junitxml={junit}"],
                cwd=ROOT, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300
            )
            counts, cases = test_receipt(junit)
            result.update(counts=counts, cases=cases, expected_cases=EXPECTED_CASES)
            passed = (process.returncode == 0 and counts["tests"] == EXPECTED_CASES
                      and not any(counts[key] for key in ("failures", "errors", "skipped")))
            if passed:
                result["approval_regressions"] = {}
                for engine in ("sqlite", "postgres"):
                    step = f"contract_approval_{engine}"
                    receipt = approval_receipt(target, engine, environment)
                    result["approval_regressions"][engine] = receipt
                    print(f"Contract approval {engine}: {receipt['status']} {receipt['counts']}")
                    passed = passed and receipt["status"] == "PASS"
            step = "fixture_cleanup"
        result["status"] = "PASS" if passed else "FAIL"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, psycopg.Error, ElementTree.ParseError):
        # Driver and subprocess diagnostics can contain connection strings.
        result.update(status="BLOCKED", blocked_step=step)
    report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Disposable PostgreSQL role suite " + result["status"])
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().report))
