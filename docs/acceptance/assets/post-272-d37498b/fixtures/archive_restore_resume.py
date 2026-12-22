"""Finish a synthetic archived-artifact rehearsal from its verified backup."""
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener
from uuid import UUID, uuid4

from deploy import Deployment, source_revision, validate_backup
from restore_authority import marker_digest, read_marker
from smoke_private_server import api, seed_sessions, sql

out, directory = map(Path, sys.argv[1:3])
snapshot = directory / "snapshot"
target = Deployment("server", directory / (directory.name + "-restore") / "server.env")
original = b"Disposable archived artifact, no real user content."
digest = hashlib.sha256(original).hexdigest()
record = json.loads((out / "archived-recovery-unprepared-target.json").read_text())
assert record["checks"] == ["exact-archive-and-idempotent-replay"]
assert record["source_commit"] == source_revision()
assert record["synthetic_sha256"] == digest
manifest = validate_backup(snapshot)
assert manifest["runtime_revision"] == record["source_commit"]
assert manifest["api_image_id"] == record["image_ids"]["api"]
checks = list(record["checks"])
try:
    target.provision_permissions()
    target = Deployment("server", target.env_path)
    target.restore(snapshot, "RESTORE_EMPTY")
    assert sql(target, "SELECT count(*) FROM security_sessions") == "0"
    assert sql(target, "SELECT count(*) FROM managed_artifacts") == "1"
    # UUID conversion rejects anything other than the expected fixture identifiers.
    workspace, artifact = [str(UUID(part)) for part in sql(target, "SELECT workspace_id,id FROM managed_artifacts").split("|")]
    marker = read_marker(target.root, target.project)
    assert marker["state"] == "awaiting_review"
    target.restore_review("REVIEW_RESTORED_" + marker_digest(marker))
    target.up()
    target.smoke()
    owner = seed_sessions(target, ("admin",))["admin"]
    base = f"/api/workspaces/{workspace}"
    route = f"{base}/operations/retention/{artifact}"
    download = f"{base}/artifacts/{artifact}/content"
    api(target, "GET", download, 404, owner)
    checks.append("restore-preserves-archive-and-invalidates-sessions")
    review = api(target, "GET", route, 200, owner)
    assert review["review"]["action"] == "restore"
    assert review["review"]["content_sha256"] == digest
    payload = {"request_id": str(uuid4()), "expected_review_sha256": review["review_sha256"],
               "older_than_days": review["review"]["older_than_days"], "confirm_action": "restore"}
    receipt = api(target, "POST", route, 200, owner, payload)
    assert receipt["current_status"] == "active"
    assert api(target, "POST", route, 200, owner, payload) == receipt
    host = f"http://127.0.0.1:{target.values['AGENTIC_COMPANY_SERVER_PORT']}"
    headers = {"Origin": target.values["AGENTIC_COMPANY_PUBLIC_URL"],
               "Cookie": "__Host-agentic_company_session=" + owner[0]}
    with build_opener(ProxyHandler({})).open(Request(host + download, headers=headers), timeout=15) as response:
        final = response.read()
    assert final == original and hashlib.sha256(final).hexdigest() == digest
    checks.append("explicit-restore-preserves-original-bytes")
finally:
    (out / "archived-recovery.json").write_text(json.dumps({**record, "checks": checks,
        "backup_file_sha256": manifest["files"],
        "status": "PASS" if len(checks) == 3 else "PARTIAL"}, indent=2) + "\n")
    target.compose("down", "--volumes", "--remove-orphans", check=False)
