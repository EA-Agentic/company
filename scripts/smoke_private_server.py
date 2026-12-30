#!/usr/bin/env python3
"""Destructive ONLY to two fresh disposable projects created by this script.

Uses the real standalone server topology and PostgreSQL. Session records are
explicitly synthetic: this is NOT a real IdP, HTTPS or model acceptance test.
"""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

from deploy import DB_ROLE_FILES, Deployment, IMAGE_ID, ROOT, source_revision, validate_backup, write_private
from restore_authority import marker_digest, read_marker


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def configure(name, directory, release, prefix, *, prebuilt=None, isolated_roles=False, postgres_image=None, provider_key=None):
    password = secrets.token_hex(32)
    private = directory / name / "secrets"
    for filename, value in {
        "db_password": password,
        "database_url": f"postgresql+psycopg://agentic_company:{password}@db:5432/agentic_company",
        "oidc_client_secret": secrets.token_hex(32),
        "planner_api_key": "NOT_CONFIGURED", "collab_api_key": "NOT_CONFIGURED",
        "patch_api_key": "NOT_CONFIGURED",
    }.items():
        write_private(private / filename, value + "\n")
    git_dir = directory / name / "git-secrets"
    git_dir.mkdir(parents=True, mode=0o700)
    values = {
        "COMPOSE_PROJECT_NAME": name, "AGENTIC_COMPANY_RELEASE": release,
        "AGENTIC_COMPANY_IMAGE_PREFIX": prefix, "AGENTIC_COMPANY_SERVER_PORT": str(free_port()),
        "AGENTIC_COMPANY_SERVER_SECRETS_DIR": str(private), "AGENTIC_COMPANY_GIT_SECRETS_PATH": str(git_dir),
        "AGENTIC_COMPANY_PUBLIC_URL": "https://agentic-company.ci.invalid",
        "AGENTIC_COMPANY_OIDC_ISSUER": "https://identity.ci.invalid/realms/test",
        "AGENTIC_COMPANY_OIDC_CLIENT_ID": "agentic-company-browser", "AGENTIC_COMPANY_OIDC_AUDIENCE": "agentic-company-api",
        "AGENTIC_COMPANY_OIDC_ADMIN_SUBJECTS": "ci-admin",
        "AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA": "true" if name.endswith("-restore") else "false",
    }
    if provider_key:
        write_private(private / "fixture_provider_key", provider_key + "\n")
        values["AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH"] = str(private / "fixture_provider_key")
    if prebuilt:
        values.update({f"AGENTIC_COMPANY_PREBUILT_{service.upper()}_IMAGE_ID": digest for service, digest in prebuilt.items()})
    if postgres_image:
        values["AGENTIC_COMPANY_POSTGRES_IMAGE"] = postgres_image
    if isolated_roles:
        roles = directory / name / "role-secrets"
        for filename, role in DB_ROLE_FILES.items():
            write_private(roles / filename, f"postgresql+psycopg://{role}:{secrets.token_hex(32)}@db:5432/agentic_company\n")
        values["AGENTIC_COMPANY_DB_ROLE_SECRETS_DIR"] = str(roles)
    env = directory / name / "server.env"
    write_private(env, "".join(f"{key}={value}\n" for key, value in values.items()))
    return Deployment("server", env)


def sql(deployment, query):
    return deployment.compose("exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1", "-U", "agentic_company",
                              "-d", "agentic_company", "-Atc", query, capture=True).stdout.strip()


def api(deployment, method, path, expected, identity=None, body=None, csrf=True, *, raw_response=False):
    headers = {"Content-Type": "application/json", "Origin": deployment.values["AGENTIC_COMPANY_PUBLIC_URL"]}
    if identity:
        headers["Cookie"] = "__Host-agentic_company_session=" + identity[0]
        if csrf:
            headers["X-CSRF-Token"] = identity[1]
    if isinstance(body, bytes):
        headers["Content-Type"] = "text/plain"
        data = body
    else:
        data = json.dumps(body).encode() if body is not None else None
    request = Request("http://127.0.0.1:" + deployment.values["AGENTIC_COMPANY_SERVER_PORT"] + path,
                      data=data, headers=headers, method=method)
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=15) as response:
            status, raw = response.status, response.read(1024 * 1024)
    except HTTPError as error:
        status, raw = error.code, error.read(1024 * 1024)
    assert status == expected, f"Unexpected status {status} for {method} {path}; expected {expected}"
    if raw_response:
        return raw
    return json.loads(raw) if raw else None


def seed_sessions(deployment, names=("admin", "viewer", "editor", "reviewer", "expired")):
    identities = {name: (secrets.token_urlsafe(32), secrets.token_urlsafe(32))
                  for name in names}
    # Values go through stdin, never shell arguments, logs or an artifact.
    code = '''import json,sys,time
from agentic_company.db import make_session_factory
from agentic_company.secrets import database_url
from agentic_company.security import digest
from agentic_company.security_models import SessionRow
from agentic_company.oidc import SecuritySettings
e,f=make_session_factory(database_url())
with f.begin() as s:
    for name,(token,csrf) in json.loads(sys.stdin.readline()).items():
        s.add(SessionRow(token_hash=digest(token),issuer=SecuritySettings.from_env().issuer,
            subject='ci-'+name,display_name='CI fixture',csrf_token=csrf,
            expires_at=int(time.time())+(-10 if name=='expired' else 3600)))
e.dispose()
'''
    # python -c keeps stdin available for the private synthetic session payload.
    deployment.compose("exec", "-T", "api", "python", "-c", code,
                       input_text=json.dumps(identities) + "\n")
    return identities


def seed_and_check_knowledge(source, path, identities):
    sources = path + "/knowledge/sources"
    search = path + "/knowledge/search?q=ci-knowledge-scope-marker"
    def document(title, visibility):
        return api(source, "POST", sources, 201, identities["editor"], {
            "request_id": str(uuid4()), "title": title,
            "content": "ci-knowledge-scope-marker is only synthetic acceptance data",
            "format": "text", "visibility": visibility})
    shared = document("CI shared knowledge", "workspace")
    private = document("CI private knowledge", "private")
    visible = api(source, "GET", search, 200, identities["viewer"])["items"]
    assert len(visible) == 1 and visible[0]["source_id"] == shared["id"]
    owned = api(source, "GET", search, 200, identities["editor"])["items"]
    assert {item["source_id"] for item in owned} == {shared["id"], private["id"]}
    claim = {key: visible[0][key] for key in
             ("source_id", "revision", "content_sha256", "start", "end", "quote")}
    api(source, "POST", path + "/knowledge/citations/verify", 200, identities["viewer"], claim)
    api(source, "POST", sources + "/" + shared["id"] + "/revisions", 201,
        identities["editor"], {"request_id": str(uuid4()), "expected_version": 1,
                               "content": "ci-knowledge-scope-marker has a newer synthetic revision"})
    api(source, "POST", path + "/knowledge/citations/verify", 409, identities["viewer"], claim)
    api(source, "DELETE", sources + "/" + shared["id"] + "?expected_version=2", 204,
        identities["editor"])
    assert api(source, "GET", search, 200, identities["viewer"])["items"] == []
    api(source, "POST", path + "/knowledge/citations/verify", 404, identities["viewer"], claim)
    return private["id"], search


def seed_and_reconcile_execution(source, path, identities):
    """Crash after an exact file write, then reconcile without Git access."""
    source.compose("stop", "execution-worker")
    mission = api(source, "POST", path + "/missions", 201, identities["editor"],
                  {"objective": "Reconcile a synthetic interrupted exact file edit"})
    mission_path = path + "/missions/" + mission["id"]
    applied_mission = api(source, "POST", path + "/missions", 201, identities["editor"],
                          {"objective": "Apply a synthetic exact file edit"})
    applied_path = path + "/missions/" + applied_mission["id"]
    seed = '''import json,sys
from agentic_company.db import GitWorktreeRow,MissionRow,RepositoryCheckoutRow,RepositorySourceRow,make_session_factory
from agentic_company.mission_graph import PlanDraft
from agentic_company.secrets import database_url
values=json.loads(sys.stdin.readline())
engine,factory=make_session_factory(database_url())
with factory.begin() as session:
    for mission_id in values['mission_ids']:
        mission=session.get(MissionRow,mission_id)
        assert mission.workspace_id==values['workspace_id']
        mission.state='proposed'
        mission.proposal_json=PlanDraft(summary='Review one exact synthetic edit',
            steps=['Replace a disposable README'],acceptance_criteria=['Check exact bytes']).model_dump_json()
    source=RepositorySourceRow(workspace_id=values['workspace_id'],
        name='Synthetic source; no remote call',url='https://fixture.invalid/repo.git')
    session.add(source); session.flush()
    checkout=RepositoryCheckoutRow(workspace_id=values['workspace_id'],source_id=source.id,
        state='ready',revision_sha='a'*40)
    session.add(checkout); session.flush()
    tree=GitWorktreeRow(workspace_id=values['workspace_id'],checkout_id=checkout.id,
        task_label='synthetic-reconcile',branch='agentic_company/synthetic-reconcile',
        state='ready',revision_sha='a'*40)
    session.add(tree); session.flush()
    ids={'source_id':source.id,'worktree_id':tree.id}
print(json.dumps(ids))
engine.dispose()
'''
    identifiers = json.loads(source.compose("exec", "-T", "api", "python", "-c", seed,
        input_text=json.dumps({"workspace_id": path.rsplit("/", 1)[-1],
                               "mission_ids": [mission["id"], applied_mission["id"]]}) + "\n",
        capture=True).stdout)
    before = "Before: synthetic interrupted edit\n"
    after = "After: synthetic interrupted edit\n"
    applied_before = "Before: executor applied edit\n"
    applied_after = "After: executor applied edit\n"
    file_code = '''import json,os,sys
from pathlib import Path
from uuid import UUID
values=json.loads(sys.stdin.readline())
wid,sid,tid=(str(UUID(values[key])) for key in ('workspace_id','source_id','worktree_id'))
assert values['file_path'] in ('README.md','ACTUAL.md')
target=Path('/var/lib/agentic_company')/wid/'sources'/sid/'worktrees'/tid/values['file_path']
target.parent.mkdir(parents=True,exist_ok=True)
if values['kind']=='seed':
    assert not target.exists()
    target.write_text(values['content'],encoding='utf-8')
    os.chown(target.parent,10001,10001)
else:
    assert target.read_text(encoding='utf-8')==values['content']
'''
    values = {"workspace_id": path.rsplit("/", 1)[-1], **identifiers}
    def file_action(kind, content, file_path="README.md"):
        source.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python",
            "archive", "-c", file_code,
            input_text=json.dumps({**values, "kind": kind, "content": content,
                                   "file_path": file_path}) + "\n")
    file_action("seed", before)
    file_action("seed", applied_before, "ACTUAL.md")
    api(source, "POST", mission_path + "/approve", 200, identities["admin"])
    queued = api(source, "POST", mission_path + "/execution", 202, identities["editor"], {
        "worktree_id": identifiers["worktree_id"], "file_path": "README.md",
        "expected_sha256": hashlib.sha256(before.encode()).hexdigest(),
        "replacement": after, "confirm": True})
    crash_code = '''import json,os,sys
from pathlib import Path
from agentic_company.db import make_session_factory
from agentic_company.mission_executor import apply_claimed_edit,claim
import agentic_company.mission_executor as executor
from agentic_company.secrets import database_url
execution_id=json.loads(sys.stdin.readline())['execution_id']
engine,factory=make_session_factory(database_url())
lease=claim(factory)
assert lease and lease[0]==execution_id
original_replace=executor.os.replace
def crash_after_replace(source,target):
    original_replace(source,target)
    os._exit(23)
executor.os.replace=crash_after_replace
apply_claimed_edit(factory,Path('/var/lib/agentic_company'),*lease)
raise AssertionError('Crash injection did not run')
'''
    crashed = source.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python",
        "execution-worker", "-c", crash_code,
        input_text=json.dumps({"execution_id": queued["id"]}) + "\n", check=False)
    assert crashed.returncode == 23, "One-off executor did not stop at the file effect"
    running = api(source, "GET", mission_path + "/execution", 200, identities["editor"])
    assert running["state"] == "running" and running["attempts"] == 1
    file_action("verify", after)
    api(source, "POST", mission_path + "/execution/retry", 409, identities["editor"])
    recover_code = '''from datetime import timedelta
from agentic_company.db import make_session_factory
from agentic_company.mission_executor import recover_expired,utcnow
from agentic_company.secrets import database_url
engine,factory=make_session_factory(database_url())
assert recover_expired(factory,now=utcnow()+timedelta(seconds=91))==1
engine.dispose()
'''
    source.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python",
                   "execution-worker", "-c", recover_code)
    reconcile_code = '''import json,sys
from pathlib import Path
from agentic_company.db import make_session_factory
from agentic_company.mission_executor import reconcile_interrupted
from agentic_company.secrets import database_url
engine,factory=make_session_factory(database_url())
assert reconcile_interrupted(factory,Path('/var/lib/agentic_company'))
assert not reconcile_interrupted(factory,Path('/var/lib/agentic_company'))
engine.dispose()
'''
    source.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python",
                   "execution-worker", "-c", reconcile_code)
    observed = api(source, "GET", mission_path + "/execution", 200, identities["editor"])
    assert observed["state"] == "review_ready" and observed["attempts"] == 1
    assert observed["evidence"]["effect_attribution"] == "unknown"
    assert observed["evidence"]["reconciled_after_interrupt"] is True
    assert observed["evidence"]["functional_tests"] == "not_run"
    api(source, "POST", mission_path + "/execution/retry", 409, identities["editor"])
    file_action("verify", after)
    api(source, "POST", applied_path + "/approve", 200, identities["admin"])
    applied = api(source, "POST", applied_path + "/execution", 202, identities["editor"], {
        "worktree_id": identifiers["worktree_id"], "file_path": "ACTUAL.md",
        "expected_sha256": hashlib.sha256(applied_before.encode()).hexdigest(),
        "replacement": applied_after, "confirm": True})
    apply_code = '''from pathlib import Path
from agentic_company.db import make_session_factory
from agentic_company.mission_executor import process_one
from agentic_company.secrets import database_url
engine,factory=make_session_factory(database_url())
assert process_one(factory,Path('/var/lib/agentic_company'))
assert not process_one(factory,Path('/var/lib/agentic_company'))
engine.dispose()
'''
    source.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python",
                   "execution-worker", "-c", apply_code)
    applied_state = api(source, "GET", applied_path + "/execution", 200, identities["editor"])
    assert applied_state["id"] == applied["id"] and applied_state["state"] == "review_ready"
    assert applied_state["attempts"] == 1 and applied_state["evidence"]["recovered_prior_write"] is False
    assert applied_state["evidence"]["after_sha256"] == hashlib.sha256(applied_after.encode()).hexdigest()
    file_action("verify", applied_after, "ACTUAL.md")
    source.compose("up", "-d", "--no-build", "--wait", "execution-worker")
    return mission_path, applied_path, values, after, applied_after, file_code


ARCHIVE_SAMPLE = b"Disposable private retention fixture.\n"


def retention_step(deployment, path, admin, artifact, action, generation):
    route = path + "/operations/retention/" + artifact
    preview = api(deployment, "GET", route, 200, admin)
    review = preview["review"]
    assert review["generation"] == generation and review["action"] == action
    assert review["content_sha256"] == hashlib.sha256(ARCHIVE_SAMPLE).hexdigest()
    body = {"request_id": str(uuid4()), "confirm_action": action,
            "older_than_days": review["older_than_days"], "expected_review_sha256": preview["review_sha256"]}
    result = api(deployment, "POST", route, 200, admin, body)
    assert result["generation"] == generation + 1 and result["recorded_action"] == action
    assert api(deployment, "POST", route, 200, admin, body) == result


def seed_archived_upload(source, path, admin):
    upload = path + "/artifacts?filename=retention.txt&visibility=private&request_id=" + str(uuid4())
    aid = str(UUID(api(source, "POST", upload, 201, admin, ARCHIVE_SAMPLE)["id"]))
    # Only the disposable fixture is aged. All retention transitions use the API.
    sql(source, "UPDATE managed_artifacts SET created_at=now()-interval '110 days' "
                f"WHERE id='{aid}' AND visibility='private' AND status='active'")
    retention_step(source, path, admin, aid, "archive", 0)
    api(source, "GET", path + "/artifacts/" + aid + "/content", 404, admin)
    return aid


def verify_archived_upload(target, path, identities, aid):
    file = path + "/artifacts/" + aid + "/content"
    api(target, "GET", file, 404, identities["admin"])
    retention_step(target, path, identities["admin"], aid, "restore", 1)
    api(target, "GET", file, 404, identities["editor"])
    raw = api(target, "GET", file, 200, identities["admin"], raw_response=True)
    assert raw == ARCHIVE_SAMPLE
    print("Archived private upload, restore review, replay and exact bytes: PASS")
    return hashlib.sha256(raw).hexdigest()


def provision_fixture_key(deployment):
    deployment.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "secrets-init", "-c",
        "from pathlib import Path; from agentic_company.deploy_check import fix_secret_permissions; "
        "fix_secret_permissions(Path('/bootstrap-secrets'), ('fixture_provider_key',))")


def rotate_fixture_credential(source, path, identities):
    route = path + "/model-connections"
    admin = identities["admin"]
    original = {"request_id": str(uuid4()), "name": "Disposable rotation", "provider_kind": "openai_compatible",
                "transport": "openai_chat", "base_url": "https://provider.invalid/v1",
                "api_key": secrets.token_hex(32)}
    created = api(source, "POST", route, 201, admin, original)
    endpoint = route + "/" + str(UUID(created["id"]))
    updated = {**original, "api_key": secrets.token_hex(32)}
    edit = {k: v for k, v in updated.items() if k != "request_id"}
    edit["expected_version"] = created["version"]
    api(source, "PUT", endpoint, 403, identities["editor"], edit)
    changed = api(source, "PUT", endpoint, 200, admin, edit)
    assert changed["version"] == 2 and not changed["execution_available"]
    api(source, "PUT", endpoint, 409, admin, edit)
    api(source, "POST", route, 409, admin, original)
    disabled = api(source, "POST", endpoint + "/disable", 200, admin, {"expected_version": 2})
    assert not disabled["enabled"] and disabled["version"] == 3
    api(source, "PUT", endpoint, 409, admin, {**edit, "expected_version": 3})
    for result in (created, changed, disabled):
        if any(key in json.dumps(result) for key in (original["api_key"], updated["api_key"])):
            raise ValueError("Synthetic credential in connection response")
    return updated, disabled


def check_task_inventory(response, expected):
    # Set equality alone conceals duplicate rows in a paginated read.
    items = response["items"]
    if len(items) != len(expected) or {item["id"] for item in items} != expected:
        raise ValueError("Capacity task inventory changed")


def capacity_check(deployment, workspace, identity):
    path = f"/api/workspaces/{workspace}/manual-tasks"
    parallel = 16
    request = {"request_id": str(uuid4()), "title": "Disposable capacity task",
               "expected_result": "One durable task and one creation event per request ID"}

    def batch(method, bodies, status):
        def measure(body):
            start = time.monotonic()
            result = api(deployment, method, path, status, identity, body=body)
            return result, (time.monotonic() - start) * 1000

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            completed = list(pool.map(measure, bodies))
        duration = time.monotonic() - started
        latencies = sorted(ms for _, ms in completed)
        if not 0 < duration < math.inf or any(not 0 <= ms < math.inf for ms in latencies):
            raise ValueError("Invalid capacity timing before aggregation")
        return [result for result, _ in completed], {
            "count": len(completed), "p50_ms": round(latencies[math.ceil(len(completed) * .5) - 1], 1),
            "p95_ms": round(latencies[math.ceil(len(completed) * .95) - 1], 1),
            "max_ms": round(latencies[-1], 1), "requests_per_second": round(len(completed) / duration, 1),
        }

    duplicates, replay_metrics = batch("POST", [request] * 24, 201)
    assert len({item["id"] for item in duplicates}) == 1
    unique_requests = [{**request, "request_id": str(uuid4())} for _ in range(24)]
    unique, write_metrics = batch("POST", unique_requests, 201)
    ids = {duplicates[0]["id"], *(item["id"] for item in unique)}
    assert len(ids) == 25
    reads, read_metrics = batch("GET", [None] * 96, 200)
    for response in reads:
        check_task_inventory(response, ids)
    fixture = str(UUID(workspace))
    assert sql(deployment, "SELECT count(*) FROM mission_task_events "
                           f"WHERE workspace_id='{fixture}' AND event_kind='manual_created'") == "25"
    metrics = {"parallel_clients": parallel, "durable_tasks": len(ids), "creation_events": 25,
               "same_key_posts": replay_metrics, "distinct_posts": write_metrics, "authenticated_reads": read_metrics}
    return metrics, request, duplicates[0]["id"], ids


def replay_restored_capacity(target, workspace, request, expected_id, ids):
    identity = seed_sessions(target, ("capacity",))["capacity"]
    path = f"/api/workspaces/{workspace}/manual-tasks"
    def replay(_):
        started = time.monotonic()
        task = api(target, "POST", path, 201, identity, request)
        assert task["id"] == expected_id
        return (time.monotonic() - started) * 1000
    with ThreadPoolExecutor(max_workers=16) as pool:
        timings = sorted(pool.map(replay, range(24)))
    if any(not 0 <= ms < math.inf for ms in timings):
        raise ValueError("Invalid restored replay timing")
    restored = api(target, "GET", path, 200, identity)
    check_task_inventory(restored, ids)
    fixture = str(UUID(workspace))
    assert sql(target, "SELECT count(*) FROM mission_task_events "
                       f"WHERE workspace_id='{fixture}' AND event_kind='manual_created'") == "25"
    return {"requests": len(timings), "p95_ms": round(timings[math.ceil(len(timings)*.95)-1], 1),
            "max_ms": round(timings[-1], 1)}



def watch_recovery(deployment, directory):
    output = io.StringIO()
    with redirect_stdout(output):
        assert deployment.watch()
        deployment.compose("stop", "api")
        try:
            assert not deployment.watch()
            assert not deployment.watch()
        finally:
            deployment.compose("up", "-d", "--no-build", "--wait", "api")
        assert deployment.watch()
    events = [json.loads(line) for line in output.getvalue().splitlines()]
    # Retain the exact transition contract. Report only event and check names
    # so a changed blocked set is distinguishable from a duplicate alert.
    transitions = [(item["event"], item.get("blocked_checks", [])) for item in events]
    assert [item["event"] for item in events] == [
        "AGENTIC_COMPANY_RUNTIME_ALERT", "AGENTIC_COMPANY_RUNTIME_RECOVERED"
    ], transitions
    assert "http_and_anonymous_denial" in events[0]["blocked_checks"], transitions
    write_private(directory / "watch-events.json", json.dumps(events, indent=2) + "\n")


def watch_queue_progress(deployment, directory, workspace_path, admin):
    mission = api(deployment, "POST", workspace_path + "/missions", 201, admin,
                  {"objective": "Observe an old planning queue entry in the disposable rehearsal"})
    mission_id = str(UUID(mission["id"]))
    deployment.compose("pause", "planner-worker")
    try:
        api(deployment, "POST", workspace_path + "/missions/" + mission_id + "/plan", 202, admin)
        # Age an actual queued request so the test does not need to wait five minutes.
        sql(deployment, "UPDATE mission_planning_jobs SET updated_at=now()-interval '6 minutes' "
                        f"WHERE mission_id='{mission_id}' AND state='queued'")
        blocked = deployment.runtime_snapshot()
        assert "mission_planning" in blocked["work"]["stalled_queues"]
        assert {"name": "queue_progress", "status": "BLOCKED"} in blocked["checks"]
        # Simulate the same test job's expired claim while its worker is paused.
        sql(deployment, "UPDATE mission_planning_jobs SET state='running', "
                        "claim_token=gen_random_uuid()::text, lease_until=now()-interval '15 seconds' "
                        f"WHERE mission_id='{mission_id}' AND state='queued'")
        leased = deployment.runtime_snapshot()
        assert leased["work"]["stalled_queues"] == []
        assert any(row["kind"] == "mission_planning" and row["expired_count"] == 1
                   for row in leased["work"]["stalled_leases"])
        assert {"name": "lease_progress", "status": "BLOCKED"} in leased["checks"]
    finally:
        deployment.compose("unpause", "planner-worker")
    for _ in range(25):
        if sql(deployment, f"SELECT state FROM mission_planning_jobs WHERE mission_id='{mission_id}'") not in ("queued", "running"):
            break
        time.sleep(1)
    recovered = deployment.runtime_snapshot()
    assert recovered["work"]["stalled_queues"] == []
    assert {"name": "queue_progress", "status": "PASS"} in recovered["checks"]
    assert {"name": "lease_progress", "status": "PASS"} in recovered["checks"]
    write_private(directory / "queue-progress.json", json.dumps({"blocked": blocked["work"],
                                                                "expired_lease": leased["work"],
                                                                "recovered": recovered["work"]}, indent=2) + "\n")


def acceptance(source, target, directory, *, prebuilt=False, capacity=False):
    assert source.configuration()["services"]["api"]["environment"]["AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA"] == "false"
    assert target.configuration()["services"]["api"]["environment"]["AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA"] == "true"
    source.install(prebuilt=prebuilt)
    provision_fixture_key(source)
    if source.server_role_source is not None:
        for action in ("config", "status", "stop", "restart"):
            subprocess.run([sys.executable, str(ROOT / "scripts/deploy.py"), "server", action,
                            "--env-file", str(source.env_path)], check=True, stdout=subprocess.DEVNULL)
        source.compose("up", "-d", "--no-build", "--wait", *source.runtime_services())
        source.smoke()
        print("Fresh operator CLI config, status, stop and restart: PASS")
    identities = seed_sessions(source)
    admin = identities["admin"]
    body = {"name": "CI private server workspace", "description": "Disposable acceptance fixture",
            "blueprint_id": "autonomous-company"}
    first = api(source, "POST", "/api/workspaces", 201, admin, body)["id"]
    second = api(source, "POST", "/api/workspaces", 201, admin, {**body, "name": "Other workspace"})["id"]
    path = f"/api/workspaces/{first}"
    for role in ("viewer", "editor", "reviewer"):
        api(source, "PUT", path + "/members", 200, admin, {"subject": "ci-" + role, "role": role})
        api(source, "GET", path, 200, identities[role])
        api(source, "GET", f"/api/workspaces/{second}", 403, identities[role])
    api(source, "POST", path + "/missions", 403, identities["viewer"], {"objective": "Denied fixture"})
    api(source, "POST", path + "/missions", 403, identities["reviewer"], {"objective": "Denied fixture"})
    api(source, "PUT", path + "/members", 403, identities["editor"], {"subject": "ci-editor", "role": "admin"})
    api(source, "POST", path + "/missions", 403, admin, {"objective": "CSRF denied fixture"}, csrf=False)
    api(source, "GET", path, 401, identities["expired"])
    updated, disabled = rotate_fixture_credential(source, path, identities)
    archived_id = seed_archived_upload(source, path, admin)
    private_source_id, knowledge_search = seed_and_check_knowledge(source, path, identities)
    execution_path, applied_path, execution_file, execution_after, applied_after, execution_file_code = (
        seed_and_reconcile_execution(source, path, identities))
    mission = api(source, "POST", path + "/missions", 201, identities["editor"],
                  {"objective": "Record a bounded plan without configured model credentials"})
    mission_path = path + "/missions/" + mission["id"]
    api(source, "POST", mission_path + "/plan", 202, identities["editor"])
    for _ in range(30):
        state = api(source, "GET", mission_path, 200, admin)
        if state["state"] == "blocked":
            break
        time.sleep(2)
    assert state["state"] == "blocked" and state["error_code"] == "MODEL_NOT_CONFIGURED"
    api(source, "POST", "/api/auth/logout", 204, identities["viewer"])
    api(source, "GET", path, 401, identities["viewer"])
    # Real writable managed volume, including a safe symlink and binary bytes.
    seed = "from pathlib import Path; p=Path('/var/lib/agentic_company/ci-fixture'); p.mkdir(); (p/'data.bin').write_bytes(bytes(range(256))*4096); (p/'link').symlink_to('data.bin')"
    source.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "archive", "-c", seed)
    source.compose("restart", "api", "web")
    source.compose("up", "-d", "--no-build", "--wait", "api", "web")
    api(source, "GET", path, 200, admin)
    source.runtime_report(directory / "runtime-source.json")
    capacity_workspace = None
    if capacity:
        watch_recovery(source, directory)
        watch_queue_progress(source, directory, path, admin)
        capacity_workspace = api(source, "POST", "/api/workspaces", 201, admin,
                                 {**body, "name": "Disposable capacity workspace"})["id"]
        capacity_identity = seed_sessions(source, ("capacity",))["capacity"]
        api(source, "PUT", f"/api/workspaces/{capacity_workspace}/members", 200, admin,
            {"subject": "ci-capacity", "role": "editor"})
        metrics, replay_request, expected_task, expected_ids = capacity_check(source, capacity_workspace, capacity_identity)
        write_private(directory / "capacity.json", json.dumps(metrics, indent=2) + "\n")
    pending = api(source, "POST", path + "/invitations", 201, admin,
                  {"request_id": str(uuid4()), "subject": "restore-fixture", "role": "viewer"})
    assert pending["state"] == "pending"
    invitation_id = str(UUID(pending["id"]))
    started = time.monotonic()
    snapshot = source.backup(directory / "snapshot")
    backup_seconds = time.monotonic() - started
    query = "SELECT row_to_json(t) FROM (SELECT id,name,description,blueprint_id FROM workspaces ORDER BY id) t"
    expected = sql(source, query)
    assert int(sql(source, "SELECT count(*) FROM security_sessions")) > 0
    target.provision_permissions()
    provision_fixture_key(target)
    target = Deployment("server", target.env_path)
    started = time.monotonic()
    target.restore(snapshot, "RESTORE_EMPTY")
    restore_seconds = time.monotonic() - started
    assert sql(target, query) == expected
    assert sql(target, "SELECT count(*) FROM security_sessions") == "0"
    assert sql(target, "SELECT count(*) FROM security_login_flows") == "0"
    assert sql(target, "SELECT count(*) FROM security_workspace_invitations "
               f"WHERE id='{invitation_id}' AND revoked_at IS NOT NULL AND accepted_at IS NULL") == "1"
    assert sql(target, "SELECT count(*) FROM knowledge_sources") == "2"
    assert sql(target, "SELECT count(*) FROM knowledge_sources WHERE status='active'") == "1"
    assert sql(target, "SELECT count(*) FROM mission_executions WHERE state='review_ready' AND attempts=1") == "2"
    if capacity_workspace:
        fixture = str(UUID(capacity_workspace))
        assert sql(target, f"SELECT count(*) FROM mission_tasks WHERE workspace_id='{fixture}'") == "25"
    verify = "from pathlib import Path; p=Path('/var/lib/agentic_company/ci-fixture'); assert (p/'data.bin').read_bytes()==bytes(range(256))*4096; assert (p/'link').is_symlink(); assert (p/'link').read_bytes()==(p/'data.bin').read_bytes()"
    target.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "archive", "-c", verify)
    target.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "archive",
        "-c", execution_file_code,
        input_text=json.dumps({**execution_file, "kind": "verify", "content": execution_after,
                               "file_path": "README.md"}) + "\n")
    target.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "archive",
        "-c", execution_file_code,
        input_text=json.dumps({**execution_file, "kind": "verify", "content": applied_after,
                               "file_path": "ACTUAL.md"}) + "\n")
    try:
        target.restore(snapshot, "RESTORE_EMPTY")
    except ValueError as error:
        assert "empty database" in str(error)
    else:
        raise AssertionError("Restore unexpectedly accepted a populated destination")
    try:
        target.up()
    except ValueError as error:
        assert "requires explicit offline identity and work review" in str(error)
    else:
        raise AssertionError("Startup unexpectedly bypassed the restore review fence")
    marker = read_marker(target.root, target.project)
    assert marker and marker["state"] == "awaiting_review"
    # This acknowledgement is limited to this harness's verified synthetic backup.
    # An operator must perform the corresponding review for their own installation.
    target.restore_review("REVIEW_RESTORED_" + marker_digest(marker))
    assert read_marker(target.root, target.project)["state"] == "reviewed"
    started = time.monotonic()
    target.up()
    target.smoke()
    startup_seconds = time.monotonic() - started
    for old_identity in identities.values():
        api(target, "GET", path, 401, old_identity)
    renewed = seed_sessions(target)
    # A restored session and an old version must never reactivate a disabled connection.
    enable_path = path + "/model-connections/" + str(UUID(disabled["id"])) + "/enable"
    api(target, "POST", enable_path, 401, admin, {"expected_version": disabled["version"]})
    api(target, "POST", enable_path, 403, renewed["editor"], {"expected_version": disabled["version"]})
    api(target, "POST", enable_path, 409, renewed["admin"], {"expected_version": disabled["version"] - 1})
    # Idempotent create checks the restored envelope without enabling it or contacting a provider.
    assert api(target, "POST", path + "/model-connections", 201, renewed["admin"], updated) == disabled
    print("Synthetic credential replacement, disable and restored envelope: PASS")
    recovered_upload = verify_archived_upload(target, path, renewed, archived_id)
    assert api(target, "GET", knowledge_search, 200, renewed["viewer"])["items"] == []
    restored_private = api(target, "GET", knowledge_search, 200, renewed["editor"])["items"]
    assert len(restored_private) == 1 and restored_private[0]["source_id"] == private_source_id
    restored_execution = api(target, "GET", execution_path + "/execution", 200, renewed["editor"])
    assert restored_execution["state"] == "review_ready" and restored_execution["attempts"] == 1
    assert restored_execution["evidence"]["effect_attribution"] == "unknown"
    api(target, "POST", execution_path + "/execution/retry", 409, renewed["editor"])
    restored_applied = api(target, "GET", applied_path + "/execution", 200, renewed["editor"])
    assert restored_applied["state"] == "review_ready" and restored_applied["attempts"] == 1
    assert restored_applied["evidence"]["after_sha256"] == hashlib.sha256(applied_after.encode()).hexdigest()
    if capacity_workspace:
        metrics["post_restore_replay"] = replay_restored_capacity(
            target, capacity_workspace, replay_request, expected_task, expected_ids)
        write_private(directory / "capacity-restored.json", json.dumps(metrics, indent=2) + "\n")
    target.runtime_report(directory / "runtime-restored.json")
    timings = {"quiesced_backup_seconds": round(backup_seconds, 2),
               "empty_restore_seconds": round(restore_seconds, 2),
               "restored_startup_and_smoke_seconds": round(startup_seconds, 2)}
    write_private(directory / "recovery-timings.json", json.dumps(timings, indent=2) + "\n")
    fingerprints = {
        "workspace_rows_sha256": hashlib.sha256(expected.encode()).hexdigest(),
        "workspace_artifact_sha256": hashlib.sha256(bytes(range(256)) * 4096).hexdigest(),
        "recovered_edit_sha256": hashlib.sha256(execution_after.encode()).hexdigest(),
        "private_upload_sha256": recovered_upload,
        "applied_edit_sha256": hashlib.sha256(applied_after.encode()).hexdigest(),
    }
    write_private(directory / "restored-fingerprints.json", json.dumps(fingerprints, indent=2) + "\n")
    print("Standalone server, synthetic ACL, bounded executor edit, interrupted readback and PostgreSQL/workspace DR: PASS")
    print("Real IdP/TLS/model UAT and destination server acceptance: NOT RUN")


def clean_source_tree():
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, text=True).strip():
        raise ValueError("An exact rehearsal receipt requires a clean source checkout")
    return subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, text=True).strip()


def capacity_receipt(metrics):
    """Validate the fixed HTTP workload before publishing aggregate numbers."""
    counts = {"parallel_clients": 16, "durable_tasks": 25, "creation_events": 25}
    if not isinstance(metrics, dict) or any(type(metrics.get(k)) is not int or metrics[k] != v
                                            for k, v in counts.items()):
        raise ValueError("Capacity inventory mismatch")
    result = {**counts, "driver_cpu_count": os.cpu_count(), "workload": "manual-task-http-v1"}
    for key, count in (("same_key_posts", 24), ("distinct_posts", 24), ("authenticated_reads", 96)):
        sample = metrics.get(key)
        fields = ("p50_ms", "p95_ms", "max_ms", "requests_per_second")
        if (not isinstance(sample, dict) or type(sample.get("count")) is not int or sample["count"] != count
                or any(type(sample.get(k)) not in (float, int) or not 0 <= sample[k] < math.inf for k in fields)
                or sample["requests_per_second"] <= 0
                or not sample["p50_ms"] <= sample["p95_ms"] <= sample["max_ms"]):
            raise ValueError("Invalid capacity sample")
        result[key] = {"count": count, **{k: sample[k] for k in fields}}
    return result


def matched_capacity(source, restored):
    """Compare the recorded workload without exporting private driver fields."""
    before = capacity_receipt(source)
    after = capacity_receipt(restored)
    if before != after:
        raise ValueError("Restored workload differs from the original capacity sample")
    return after


def recovery_receipt(directory, revision, *, capacity):
    """Keep generated secrets, session records and backup bytes out of CI artifacts."""
    snapshot = validate_backup(directory / "snapshot")
    if snapshot["runtime_revision"] != revision or snapshot["tooling_revision"] != revision:
        raise ValueError("Backup revision differs from the rehearsed source")
    images = {}
    for role in ("source", "restored"):
        runtime = json.loads((directory / f"runtime-{role}.json").read_text())
        if runtime["source_revision"] != revision or runtime["status"] != "RUNTIME_CHECKS_PASS":
            raise ValueError("Runtime snapshot did not pass for the rehearsed source")
        images[role] = {key: runtime["images"][key]["image_id"] for key in ("api", "web", "db")}
        if any(not IMAGE_ID.fullmatch(image_id) for image_id in images[role].values()):
            raise ValueError("Runtime snapshot image identity is invalid")
    if images["source"] != images["restored"] or snapshot["api_image_id"] != images["source"]["api"]:
        raise ValueError("Source, backup and restored image identities differ")
    timings = json.loads((directory / "recovery-timings.json").read_text())
    fingerprints = json.loads((directory / "restored-fingerprints.json").read_text())
    if fingerprints["private_upload_sha256"] != hashlib.sha256(ARCHIVE_SAMPLE).hexdigest():
        raise ValueError("Recovered private upload does not match the fixture")
    report = {
        "status": "PASS",
        "schema_revision": snapshot["database_revision"],
        "backup_sha256": snapshot["files"],
        "restored_fingerprints": {key: fingerprints[key] for key in
                                  ("workspace_rows_sha256", "workspace_artifact_sha256",
                                   "recovered_edit_sha256", "applied_edit_sha256", "private_upload_sha256")},
        "images": images,
        "timings_seconds": {key: timings[key] for key in
                            ("quiesced_backup_seconds", "empty_restore_seconds", "restored_startup_and_smoke_seconds")},
        "checks": ["synthetic_acl", "interrupted_effect_readback", "database_restore", "artifact_bytes",
                   "reject_nonempty_database", "restored_sessions_invalid", "restored_invitation_revoked",
                   "restore_review_fence", "disabled_provider_recovery", "archived_upload_recovery", "restored_scope", "restored_http_smoke"],
    }
    if any(not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
           for value in report["restored_fingerprints"].values()):
        raise ValueError("Invalid restored fingerprint")
    if report["restored_fingerprints"]["workspace_artifact_sha256"] != hashlib.sha256(bytes(range(256)) * 4096).hexdigest():
        raise ValueError("Recovered workspace artifact differs from the fixture")
    if any(type(value) not in (float, int) or not 0 <= value < math.inf
           for value in report["timings_seconds"].values()):
        raise ValueError("Invalid recovery timing")
    if capacity:
        report["checks"].extend(("watch_recovery", "expired_planner_claim", "bounded_http_concurrency"))
        metrics = json.loads((directory / "capacity-restored.json").read_text())
        report["capacity"] = matched_capacity(json.loads((directory / "capacity.json").read_text()), metrics)
        replay = metrics["post_restore_replay"]
        if (not isinstance(replay, dict) or type(replay.get("requests")) is not int or replay["requests"] != 24
                or any(type(replay.get(k)) not in (int, float) for k in ("p95_ms", "max_ms"))
                or not 0 <= replay["p95_ms"] <= replay["max_ms"] < math.inf):
            raise ValueError("Invalid restored replay sample")
        report["capacity"]["post_restore_replay"] = {k: replay[k] for k in ("requests", "p95_ms", "max_ms")}
        report["checks"].append("post_restore_idempotency")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", required=True, choices=["DISPOSABLE_CI", "DISPOSABLE_LOCAL"])
    parser.add_argument("--prebuilt-api", help="Local exact-source API image ID")
    parser.add_argument("--prebuilt-web", help="Local exact-source Web image ID")
    parser.add_argument("--postgres-image-id", help="Optional local PostgreSQL image ID for both disposable stacks")
    parser.add_argument("--isolated-roles", action="store_true")
    parser.add_argument("--capacity", action="store_true", help="Include monitor recovery and bounded HTTP concurrency")
    parser.add_argument("--report", type=Path, help="Write a sanitized result without backup bytes or secrets")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Rehearsal assertions must be enabled")
    if args.confirm == "DISPOSABLE_CI" and os.getenv("GITHUB_ACTIONS") != "true":
        raise SystemExit("DISPOSABLE_CI requires GitHub CI; use DISPOSABLE_LOCAL for an isolated local rehearsal")
    if args.confirm == "DISPOSABLE_LOCAL" and os.getenv("GITHUB_ACTIONS") == "true":
        raise SystemExit("DISPOSABLE_LOCAL is reserved for a local operator host")
    os.umask(0o077)
    suffix = secrets.token_hex(6)
    local = args.confirm == "DISPOSABLE_LOCAL"
    prebuilt = {"api": args.prebuilt_api, "web": args.prebuilt_web} if args.prebuilt_api or args.prebuilt_web else None
    if prebuilt and (not local or not all(digest and IMAGE_ID.fullmatch(digest) for digest in prebuilt.values())):
        parser.error("Local rehearsal requires both prebuilt image IDs")
    if args.postgres_image_id and (not local or not IMAGE_ID.fullmatch(args.postgres_image_id)):
        parser.error("PostgreSQL image ID is only supported in local rehearsal")
    directory = ROOT / ".local" / (("server-rehearsal-" if local else "server-ci-") + suffix)
    prefix = ("agentic-company-pilot-local-" if local else "agentic-company-pilot-ci-") + suffix
    if directory.exists():
        raise SystemExit("Disposable directory already exists; refusing to reuse it")
    revision = source_revision()
    report = None
    if args.report:
        if args.report.exists() or args.report.is_symlink():
            parser.error("The rehearsal report must use a new path")
        report = {"source_commit": revision, "source_tree": clean_source_tree(), "status": "BLOCKED",
                  "isolated_roles": args.isolated_roles,
                  "real_idp": "NOT_RUN", "tls": "NOT_RUN", "live_model": "NOT_RUN"}
    db_tag = prefix + "-postgres:" + revision if args.postgres_image_id else None
    provider_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    source = configure(prefix + "-source", directory, revision, prefix, prebuilt=prebuilt,
                       isolated_roles=args.isolated_roles, postgres_image=db_tag, provider_key=provider_key)
    target = configure(prefix + "-restore", directory, revision, prefix, prebuilt=prebuilt,
                       isolated_roles=args.isolated_roles, postgres_image=db_tag, provider_key=provider_key)
    source.require_local_context()
    for project in (prefix + "-source", prefix + "-restore"):
        existing = subprocess.check_output(["docker", "ps", "-aq", "--filter",
                                            f"label=com.docker.compose.project={project}"], text=True)
        if existing.strip():
            raise SystemExit("Disposable Compose project already exists; refusing to reuse it")
    completed = False
    try:
        if prebuilt:
            for service, image_id in prebuilt.items():
                subprocess.run(["docker", "tag", image_id, f"{prefix}-{service}:{revision}"], check=True)
        if db_tag:
            subprocess.run(["docker", "tag", args.postgres_image_id, db_tag], check=True)
        acceptance(source, target, directory, prebuilt=bool(prebuilt), capacity=args.capacity)
        if db_tag:
            for name in ("runtime-source.json", "runtime-restored.json"):
                runtime = json.loads((directory / name).read_text())
                assert runtime["images"]["db"]["image_id"] == args.postgres_image_id
        if args.report:
            if source_revision() != revision or clean_source_tree() != report["source_tree"]:
                raise ValueError("The rehearsal checkout changed during execution")
            report.update(recovery_receipt(directory, revision, capacity=args.capacity))
        completed = True
    except BaseException:
        if local:
            for deployment in (target, source):
                deployment.compose("stop", check=False)
            print(f"Local rehearsal stopped after failure; inspect {directory} before explicit cleanup")
        raise
    finally:
        if not local or completed:
            # Only projects freshly generated above are deleted. Never use user envs.
            for deployment in (target, source):
                deployment.compose("down", "--volumes", "--remove-orphans", check=False)
            for image in (prefix + "-api:" + revision, prefix + "-web:" + revision):
                subprocess.run(["docker", "image", "rm", image], check=False)
            if db_tag:
                subprocess.run(["docker", "image", "rm", db_tag], check=False)
        if args.report:
            write_private(args.report, json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
