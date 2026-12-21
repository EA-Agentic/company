"""Normal native config API, exact scope and recovery of retired references."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from agentic_company.config_repository import digest
from agentic_company.main import create_app
from test_knowledge_sources import source
from test_memory_records import memory
from test_managed_artifacts import upload
from test_security import grant, secured, signing_key, workspace  # noqa: F401


def ok(response, status=None):
    assert response.status_code == status if status else response.is_success, response.text
    return response.json()


def post(client, path, headers=None, **body):
    return client.post(path, headers=headers, json={"request_id": str(uuid4()), **body})


def initialize(client, repo, headers=None):
    return ok(post(client, repo + "/initialize", headers=headers), 201)


def branch(client, repo, name, headers=None):
    main = next(b for b in ok(client.get(repo + "/branches", headers=headers))["items"] if b["name"] == "main")
    ok(post(client, repo + "/branches", headers=headers, name=name, source="main",
            expected_source_generation=main["generation"], expected_source_head=main["head_commit_id"]), 201)
    return main["head_commit_id"]


def commit(client, repo, name, entries, previous, generation=1, headers=None):
    return ok(post(client, repo + f"/branches/{name}/commits", headers=headers,
                   entries=entries, expected_generation=generation, expected_head=previous,
                   message="Record exact native configuration"), 201)


def open_change(client, repo, name, headers=None):
    preview = ok(client.get(repo + "/merge-preview", headers=headers, params={"source": name, "target": "main"}))
    assert preview["candidate_tree"] is not None, preview
    row = ok(post(client, repo + "/changes", headers=headers, source=name, target="main",
                  expected_preview_sha256=preview["preview_sha256"],
                  reason="Review current native configuration"), 201)
    binding = {"expected_preview_sha256": row["preview_sha256"],
               "expected_candidate_tree_sha256": row["candidate_tree_sha256"]}
    return preview, row, binding


def review(client, repo, row, binding, headers=None):
    return post(client, repo + "/changes/" + row["id"] + "/review", headers=headers,
                expected_version=1, decision="accepted", note="Checked exact native configuration", **binding)


def merge(client, repo, row, binding, headers=None):
    return ok(post(client, repo + "/changes/" + row["id"] + "/merge", headers=headers,
                   expected_version=2, confirm=True, **binding), 200)


def release(client, repo, name, row, merged, headers=None, **extra):
    committed = ok(client.get(repo + "/commits/" + merged["head_commit_id"], headers=headers))
    body = {"request_id": str(uuid4()), "tag": name, "change_id": row["id"],
            "commit_id": committed["id"], "expected_commit_sha256": committed["commit_sha256"], **extra}
    return body


def test_shareable_references_portable_review_and_retirement_recovery(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'm5-share.db'}")) as client:
        wid = ok(client.post("/api/workspaces", json={"name":"Shared references", "blueprint_id":"blank"}), 201)["id"]
        root = f"/api/workspaces/{wid}"
        repo = root + "/version-control"
        sources, memories = root + "/knowledge/sources", root + "/memory"
        knowledge = ok(client.post(sources, json=source("Reviewed docs", "Shared source bytes", "workspace")), 201)
        private = ok(client.post(sources, json=source("Private", "Private source bytes")), 201)
        note = ok(client.post(memories, json=memory("Shared note bytes", visibility="workspace")), 201)
        hidden = ok(client.post(memories, json=memory("Private note bytes")), 201)
        expired = ok(client.post(memories, json={**memory("Expired fixture", visibility="workspace"),
                    "expires_at": (datetime.now(timezone.utc)-timedelta(days=1)).isoformat()}), 201)
        suite = ok(post(client, root + "/evaluation/suites", name="release-verification",
                        expected_latest_version=0, definition={}), 201)
        catalog = ok(client.get(repo + "/extended-resources"))
        refs = catalog["items"]
        assert catalog["tool_contract_reviews"]
        for contract_review in catalog["tool_contract_reviews"]:
            assert contract_review["execution_authority"] is False and contract_review["revision"] in refs
            pin = dict(contract_review["revision"])
            sha = pin.pop("content_sha256")
            assert contract_review["definition"]["spec"]["effect"] == "read"
            assert digest({**pin, **contract_review["definition"]}) == sha
        assert {"knowledge.search", "knowledge.artifact_excerpt", "http.read", "repository.inspect",
                "woocommerce.catalog_read", "mcp.read"} == {
                    ref["resource_id"] for ref in refs if ref["resource_kind"] == "tool_contract"}
        refs = [r for r in refs if r["resource_kind"] != "tool_contract" or r["resource_id"] == "knowledge.search"]
        refs_by_kind = {ref["resource_kind"]: ref for ref in refs}
        assert set(refs_by_kind) == {"knowledge_source", "memory_note", "evaluation_suite", "tool_contract"}
        assert refs_by_kind["knowledge_source"]["resource_id"] == knowledge["id"]
        assert refs_by_kind["memory_note"]["resource_id"] == note["id"]
        assert refs_by_kind["evaluation_suite"]["revision_id"] == suite["id"]
        assert not {private["id"], hidden["id"], expired["id"]} & {r["resource_id"] for r in refs}
        assert "Shared source bytes" not in repr(refs) and "Shared note bytes" not in repr(refs)
        initialize(client, repo)
        branch(client, repo, "references")
        for changed in (
            {**refs_by_kind["knowledge_source"], "resource_id": private["id"]},
            {**refs_by_kind["memory_note"], "resource_id": hidden["id"]},
            {**refs_by_kind["knowledge_source"], "workspace_id": str(uuid4())},
            {**refs_by_kind["tool_contract"], "resource_id": "draft.label.set"},
        ):
            assert post(client, repo + "/branches/references/commits", expected_generation=1, expected_head=None,
                        message="Deny foreign or private resource", entries=[changed]).status_code == 404
        assert post(client, repo + "/branches/references/commits", expected_generation=1, expected_head=None,
                    message="Deny wrong digest", entries=[{**refs_by_kind["memory_note"], "content_sha256":"0"*64}]).status_code == 409
        event = commit(client, repo, "references", refs, None)
        chosen_commit = event["head_commit_id"]
        snapshot = ok(client.get(repo + "/commits/" + chosen_commit))
        portable = ok(client.get(repo + "/commits/" + chosen_commit + "/portable"))
        assert portable["manifest"]["tree"] == snapshot["tree"] and portable["manifest_sha256"] == digest(portable["manifest"])
        branch(client, repo, "portability")
        preview = ok(client.post(repo + "/branches/portability/import-preview", json=portable["manifest"]))
        imported = ok(post(client, repo + "/branches/portability/import", manifest=portable["manifest"],
                           expected_manifest_sha256=preview["manifest_sha256"], expected_generation=1,
                           expected_head=None, message="Roundtrip exact reference-only manifest"), 201)
        assert ok(client.get(repo + "/commits/" + imported["head_commit_id"]))["tree"] == snapshot["tree"]
        _, change, binding = open_change(client, repo, "references")
        ok(review(client, repo, change, binding))
        merged = merge(client, repo, change, binding)
        shared_artifact = ok(upload(client, wid, b"Shared review evidence", visibility="workspace"), 201)
        private_artifact = ok(upload(client, wid, b"Private review evidence"), 201)
        assert not any(r["resource_id"] in {shared_artifact["id"], private_artifact["id"]}
                       for r in ok(client.get(repo + "/extended-resources"))["items"])
        artifact_ref = {"artifact_id": shared_artifact["id"], "content_sha256": shared_artifact["sha256"]}
        body = release(client, repo, "reference-v1", change, merged, notes="  Recorded shared definitions.  ",
                       artifact_refs=[artifact_ref])
        for invalid, status in (
            ([{"artifact_id": private_artifact["id"], "content_sha256": private_artifact["sha256"]}], 404),
            ([{**artifact_ref, "content_sha256": "0"*64}], 409),
            ([artifact_ref, artifact_ref], 422),
        ):
            assert client.post(repo + "/releases", json={**body, "artifact_refs": invalid}).status_code == status
        published = ok(client.post(repo + "/releases", json=body), 201)
        assert published["manifest"]["schema_version"] == 2 and published["manifest"]["notes"] == "Recorded shared definitions."
        assert published["manifest"]["artifact_refs"] == [artifact_ref]
        assert "Shared review evidence" not in repr(published)
        assert ok(client.post(repo + "/releases", json=body), 201) == published
        assert client.delete(root + "/artifacts/" + shared_artifact["id"]).status_code == 204
        assert client.get(repo + "/releases/" + published["id"]).status_code == 404
        # Offline integrity inspection can validate the original manifest but
        # cannot select or publish the retired artifact again.
        from agentic_company.config_releases import _release
        with client.app.state.security.factory() as session:
            _, historical = _release(session, wid, published["id"], historical=True)
            assert historical == published["manifest"]
        assert client.delete(sources + "/" + knowledge["id"], params={"expected_version": 1}).status_code == 204
        assert client.delete(memories + "/" + note["id"], params={"expected_version": 1}).status_code == 204
        assert client.get(repo + "/commits/" + chosen_commit).status_code == 404
        assert client.get(repo + "/commits/" + chosen_commit + "/portable").status_code == 404
        assert client.get(repo + "/releases/" + published["id"]).status_code == 404
        assert post(client, repo + "/channels/sandbox", release_id=published["id"],
                    manifest_sha256=published["manifest_sha256"], expected_generation=0).status_code == 404
        parent = branch(client, repo, "remove-retired")
        assert parent == merged["head_commit_id"]
        retained = [refs_by_kind["evaluation_suite"], refs_by_kind["tool_contract"]]
        commit(client, repo, "remove-retired", retained, parent)
        removal, change, binding = open_change(client, repo, "remove-retired")
        assert len(removal["changes"]) == 2 and all(r["unavailable"] for r in removal["changes"])
        assert knowledge["id"] not in repr(removal) and note["id"] not in repr(removal)
        assert refs_by_kind["knowledge_source"]["content_sha256"] not in repr(removal)
        ok(review(client, repo, change, binding))
        merged = merge(client, repo, change, binding)
        new_tree = ok(client.get(repo + "/commits/" + merged["head_commit_id"]))["tree"]
        assert [e["revision"] for e in new_tree["entries"]] == retained


def test_all_source_contributors_and_publisher_must_be_independent(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    for name, role in (("contributor", "admin"), ("editor", "editor"),
                       ("reviewer", "reviewer"), ("publisher", "reviewer")):
        grant(client, token, wid, name, role)
    def headers(name="admin"):
        return {"Authorization": "Bearer " + token(name)}
    root = f"/api/workspaces/{wid}"
    repo = root + "/version-control"
    initialize(client, repo, headers())
    branch(client, repo, "collaboration", headers("editor"))
    first = ok(client.post(root + "/organization/agents", headers=headers("contributor"),
                           json={"name":"First agent", "role":"Writer", "skills":[]}), 201)
    second = ok(client.post(root + "/organization/agents", headers=headers(),
                           json={"name":"Second agent", "role":"Writer", "skills":[]}), 201)
    def ref(agent):
        raw = ok(client.get(root + "/organization/agents/" + agent["id"] + "/revisions/1", headers=headers()))
        return {key: raw[key] for key in ("schema_version", "workspace_id", "resource_kind", "resource_id",
                                         "revision_id", "revision_number", "content_sha256")}
    one, two = ref(first), ref(second)
    event = commit(client, repo, "collaboration", [one], None, headers=headers("contributor"))
    commit(client, repo, "collaboration", [one, two], event["head_commit_id"], generation=2, headers=headers("editor"))
    _, change, binding = open_change(client, repo, "collaboration", headers("editor"))
    assert review(client, repo, change, binding, headers("contributor")).status_code == 403
    ok(review(client, repo, change, binding, headers("reviewer")))
    merged = merge(client, repo, change, binding, headers("reviewer"))
    body = release(client, repo, "collaborative-v1", change, merged, headers("publisher"))
    for actor in ("reviewer", "contributor"):
        assert client.post(repo + "/releases", headers=headers(actor), json=body).status_code == 403
    result = ok(client.post(repo + "/releases", headers=headers("publisher"), json=body), 201)
    assert result["manifest"]["schema_version"] == 1
    assert ok(client.post(repo + "/releases", headers=headers("publisher"), json=body), 201) == result


def test_git_object_proof_and_reviewed_import(tmp_path):
    import base64
    import hashlib
    import json
    from pathlib import Path
    import subprocess
    import sys

    from agentic_company.agent_revision_codec import canonical_json
    from agentic_company.config_git_bridge import object_hash

    bridge_script = Path(__file__).resolve().parents[3] / "scripts" / "config_git_bridge.py"
    with TestClient(create_app(f"sqlite:///{tmp_path / 'm5-git.db'}")) as client:
        wid = ok(client.post("/api/workspaces", json={"name":"Git review fixture", "blueprint_id":"blank"}), 201)["id"]
        repo = f"/api/workspaces/{wid}/version-control"
        initialize(client, repo)
        branch(client, repo, "native-ref")
        ref = next(r for r in ok(client.get(repo + "/extended-resources"))["items"]
                   if r["resource_kind"] == "tool_contract" and r["resource_id"] == "knowledge.search")
        event = commit(client, repo, "native-ref", [ref], None)
        candidate = ok(client.get(repo + "/commits/" + event["head_commit_id"] + "/portable"))
        branch(client, repo, "git-ref")
        manifest = tmp_path / "manifest.json"
        manifest.write_bytes(canonical_json(candidate["manifest"]))
        for algorithm in ("sha1", "sha256"):
            git_dir = tmp_path / (algorithm + ".git")
            def git(*args):
                return subprocess.run(["git", "--git-dir", str(git_dir), *args],
                                      capture_output=True, check=True).stdout
            git("init", "--bare", "--object-format=" + algorithm)
            def script(*args, expected=0):
                result = subprocess.run([sys.executable, str(bridge_script), "--git-dir", str(git_dir),
                                         *args], capture_output=True, text=True, timeout=30)
                assert result.returncode == expected, result.stderr
                return json.loads(result.stdout) if expected == 0 else None
            sha = hashlib.sha256(manifest.read_bytes()).hexdigest()
            args = ("export", "--manifest", str(manifest), "--expected-manifest-sha256", sha, "--expected-head")
            proof = script(*args, "empty")
            previous = proof["commit_sha"]
            assert proof["object_format"] == algorithm and script("import-proof", "--commit", previous) == proof
            script(*args, "empty", expected=2)  # Existing ref cannot be replaced by an empty-head request.
            git("update-ref", "refs/heads/another", previous)
            git("symbolic-ref", "refs/heads/agentic-config", "refs/heads/another")
            script(*args, previous, expected=2)
            assert git("rev-parse", "refs/heads/another").decode().strip() == previous
            git("symbolic-ref", "--delete", "refs/heads/agentic-config")
            git("update-ref", "refs/heads/agentic-config", previous)
            proof = script(*args, previous)
            assert proof["commit_sha"] != previous
            path = repo + "/branches/git-ref"
            wrong = {**proof}
            forged = f"tree {proof['tree_sha']}\n\nNot a valid Git commit\n".encode()
            wrong["commit_b64"] = base64.b64encode(forged).decode()
            wrong["commit_sha"] = object_hash("commit", forged, algorithm)
            assert client.post(path + "/git-import-preview", json=wrong).status_code == 422
            valid = ok(client.post(path + "/git-import-preview", json=proof))
            assert valid["runtime_activated"] is False
            if algorithm == "sha1":
                payload = {"request_id": str(uuid4()), "proof": proof, "expected_proof_sha256": valid["proof_sha256"],
                           "expected_generation": valid["generation"], "expected_head": valid["head_commit_id"],
                           "message": "Import the reviewed native manifest"}
                assert client.post(path + "/git-import", json={**payload,
                            "expected_proof_sha256": "0"*64}).status_code == 409
                assert client.post(repo + "/branches/main/git-import", json=payload).status_code == 403
                imported = ok(client.post(path + "/git-import", json=payload), 201)
                assert ok(client.post(path + "/git-import", json=payload), 201) == imported
                assert ok(client.get(repo + "/commits/" + imported["head_commit_id"]))["tree"] == candidate["manifest"]["tree"]
