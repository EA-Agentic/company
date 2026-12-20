"""CAP-01/02 through the existing Mission API, split workers and static QA."""
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from agentic_company import manifest_executor, mission_executor, patch_model_worker, patch_snapshot_worker, qa_worker
from agentic_company.db import GitWorktreeRow, MissionPatchDraftRow
from agentic_company.mission_delivery import digest
from test_delivery import setup_execution


@pytest.fixture
def job(tmp_path):
    client, engine, factory, root, base, mid, tree, folder = setup_execution(tmp_path)
    try:
        (folder / "notes.txt").write_text("before")
        assert client.post(f"{base}/{mid}/approve").status_code == 200
        data = {"worktree_id": tree, "file_paths": ["notes.txt", "README.md"],
                "instruction": "Repair both documentation examples.", "consent_send_source_to_model": True}
        yield client, factory, root, f"{base}/{mid}/patch-draft", data, folder
    finally:
        client.__exit__(None, None, None)
        engine.dispose()


def suggest(_, context):
    snapshot = json.loads(context["original"])
    return {"version": 1, "snapshot_sha256": digest(context["original"]),
            "rationale": "Repair the examples.",
            "files": [{"path": item["path"], "expected_sha256": item["source_sha256"],
                       "replacement": "after " + item["path"]} for item in snapshot["files"]]}


def proposal(job, callback=suggest):
    client, factory, root, url, data, _ = job
    assert client.post(url, json=data).status_code == 202
    assert patch_snapshot_worker.process_one(factory, root)
    assert patch_model_worker.process_one(factory, "offline", suggest=callback)
    return client.get(url).json()


def accept(job):
    client, _, _, url, _, _ = job
    draft = proposal(job)
    assert draft["state"] == "proposed", draft
    payload = {"proposal_id": draft["id"], "expected_proposal_sha256": draft["proposed_sha256"],
               "confirm": True}
    result = client.post(url + "/accept", json=payload)
    assert result.status_code == 202, result.text
    assert client.post(url + "/accept", json=payload).json() == result.json()
    return result.json()["execution_id"]


def test_manifest_selection_and_review(job):
    client, factory, _, url, data, folder = job
    for changes in ({"file_path": "README.md"}, {"consent_send_source_to_model": False},
                    {"file_paths": ["README.md", "../data.txt"]}, {"file_paths": ["x.py", "x.py"]}):
        assert client.post(url, json={**data, **changes}).status_code == 422
    draft = proposal(job)
    assert draft["state"] == "proposed", draft
    assert client.post(url, json={**data, "file_paths": ["a.py", "b.py"]}).status_code == 409
    assert client.get(url.replace(url.split("/")[3], str(uuid4()))).status_code == 404
    review = draft["manifest"]
    assert review["proposal_sha256"] == draft["proposed_sha256"]
    assert [f["path"] for f in review["changes"]] == ["README.md", "notes.txt"]
    for change in review["changes"]:
        assert digest((folder / change["path"]).read_text()) == change["before_sha256"]
        assert "+after " + change["path"] in change["diff"]
    assert "-before\n" in review["changes"][1]["diff"]
    payload = {"proposal_id": draft["id"], "expected_proposal_sha256": "f" * 64, "confirm": True}
    assert client.post(url + "/accept", json=payload).status_code == 409
    with factory.begin() as session:
        session.get(GitWorktreeRow, data["worktree_id"]).revision_sha = "b" * 40
    payload["expected_proposal_sha256"] = draft["proposed_sha256"]
    assert client.post(url + "/accept", json=payload).status_code == 409


@pytest.mark.parametrize("bad", ["extra", "partial", "scope", "binary", "execution", "unknown"])
def test_manifest_rejects_bad_provider_results(job, bad):
    def invalid(rid, context):
        answer = suggest(rid, context)
        if bad == "extra":
            answer["files"][1]["path"] = "secret.txt"
        elif bad == "partial":
            answer["files"].pop()
        elif bad == "scope":
            answer["snapshot_sha256"] = "d" * 64
        elif bad == "binary":
            answer["files"][0]["replacement"] = "\x00"
        elif bad == "execution":
            answer["executed"] = True
        else:
            raise TimeoutError
        return answer

    client, _, _, url, _, _ = job
    draft = proposal(job, invalid)
    assert draft["state"] == "failed"
    assert draft["manifest"] is None and draft["proposed_sha256"] is None
    assert client.post(url + "/retry").status_code == 409


def test_manifest_roles(tmp_path):
    """Use a fresh dedicated database when the restricted-role suite supplies URLs."""
    import os
    from agentic_company.db import make_session_factory
    from agentic_company.db_role_config import DB_ROLE_FILES

    api_url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL")
    client, engine, factory, root, base, mid, tree, folder = setup_execution(tmp_path, database_url=api_url)
    engines = [engine]

    def worker(name):
        if not api_url:
            return factory
        url = os.environ[f"AGENTIC_COMPANY_TEST_DB_{name.upper()}_URL"]
        service_engine, worker_factory = make_session_factory(url, expected_role=DB_ROLE_FILES[name + "_url"])
        engines.append(service_engine)
        return worker_factory

    try:
        (folder / "main.py").write_text("before")
        url = f"{base}/{mid}/patch-draft"
        assert client.post(f"{base}/{mid}/approve").status_code == 200
        data = {"worktree_id": tree, "file_paths": ["main.py", "README.md"],
                "instruction": "Repair both examples.", "consent_send_source_to_model": True}
        assert client.post(url, json=data).status_code == 202
        assert patch_snapshot_worker.process_one(worker("snapshot"), root)

        def valid_code(rid, context):
            result = suggest(rid, context)
            result["files"][1]["replacement"] = "value = 1\n"
            return result

        assert patch_model_worker.process_one(worker("patch_model"), "offline", suggest=valid_code)
        draft = client.get(url).json()
        assert draft["state"] == "proposed"
        payload = {"proposal_id": draft["id"], "expected_proposal_sha256": draft["proposed_sha256"],
                   "confirm": True}
        response = client.post(url + "/accept", json=payload)
        assert response.status_code == 202
        assert mission_executor.process_one(worker("executor"), root)
        execution = f"{base}/{mid}/execution"
        result = client.get(execution).json()
        assert result["state"] == "review_ready", result
        assert (folder / "main.py").read_text() == "before"
        assert (folder / "README.md").read_text() == "Before: broken example\n"
        receipt = result["evidence"]["manifest"]
        assert receipt["claim_id"] == response.json()["execution_id"]
        assert receipt["proposal_sha256"] == draft["proposed_sha256"]
        assert len(receipt["files"]) == 2
        for item in receipt["files"]:
            path = root / "manifest-candidates" / receipt["claim_id"] / "published" / "files" / item["path"]
            assert digest(path.read_text()) == item["after_sha256"]
        assert client.post(execution + "/qa").status_code == 202
        assert qa_worker.process_one(worker("qa"), root)
        qa = client.get(execution + "/qa").json()
        assert qa["state"] == "blocked", qa
        assert qa["report"]["artifact"]["applied_sha256"] == draft["proposed_sha256"]
        assert qa["report"]["checks"][1]["code"] == "a" * 40
        assert qa["report"]["release_ready"] is False
    finally:
        client.__exit__(None, None, None)
        for db in engines:
            db.dispose()


@pytest.mark.parametrize("cut", [1, 2, 3, 4])
def test_manifest_crash_reconciliation(job, monkeypatch, cut):
    client, factory, root, url, _, folder = job
    execution_id = accept(job)
    claim = mission_executor.claim(factory)
    assert claim[0] == execution_id and mission_executor.claim(factory) is None
    original = manifest_executor._write
    writes = []

    def interrupted(path, content):
        original(path, content)
        writes.append(path)
        if len(writes) == cut:
            raise RuntimeError("Crash during candidate write")

    monkeypatch.setattr(manifest_executor, "_write", interrupted)
    if cut <= 3:
        with pytest.raises(RuntimeError, match="Crash"):
            mission_executor.apply_claimed_edit(factory, root, *claim)
    else:
        mission_executor.apply_claimed_edit(factory, root, *claim)
    assert mission_executor.recover_expired(factory, now=mission_executor.utcnow() + timedelta(days=1)) == 1
    with pytest.raises(mission_executor.EditFailure, match="EXECUTION_LEASE_LOST"):
        mission_executor.apply_claimed_edit(factory, root, *claim)
    assert mission_executor.reconcile_interrupted(factory, root)
    execution = url.removesuffix("/patch-draft") + "/execution"
    result = client.get(execution).json()
    assert result["state"] == ("review_ready" if cut == 4 else "interrupted")
    assert (folder / "notes.txt").read_text() == "before"
    assert (folder / "README.md").read_text() == "Before: broken example\n"
    if cut == 4:
        assert result["evidence"]["effect_attribution"] == "unknown"
    else:
        assert result["evidence"] is None
        assert client.post(execution + "/retry").status_code == 409
    assert not mission_executor.process_one(factory, root)


@pytest.mark.parametrize("fault", ["approval", "symlink", "content", "extra", "postimage"])
def test_manifest_preserves_original_on_fault(job, monkeypatch, fault):
    client, factory, root, url, _, folder = job
    execution_id = accept(job)
    claim = mission_executor.claim(factory)
    if fault == "approval":
        with factory.begin() as session:
            session.scalar(select(MissionPatchDraftRow)).state = "invalid"
    elif fault == "symlink":
        (folder / "notes.txt").unlink()
        (folder / "notes.txt").symlink_to("README.md")
    elif fault == "content":
        (folder / "notes.txt").write_text("different")
    else:
        original = manifest_executor._write

        def tamper(path, content):
            original(path, content)
            if path.name == "manifest.json":
                name = "README.md" if fault == "postimage" else "unexpected.txt"
                (path.parent / "files" / name).write_text("different")

        monkeypatch.setattr(manifest_executor, "_write", tamper)
    with pytest.raises(mission_executor.EditFailure):
        mission_executor.apply_claimed_edit(factory, root, *claim)
    assert not (root / "manifest-candidates" / execution_id / "published").exists()
    assert (folder / "README.md").read_text() == "Before: broken example\n"


def test_manifest_publication_rechecks_authority_between_staging_and_cas(job):
    client, factory, root, url, _, _ = job
    execution_id = accept(job)
    claim = mission_executor.claim(factory)
    evidence = mission_executor.apply_claimed_edit(factory, root, *claim)
    with factory.begin() as session:
        session.scalar(select(MissionPatchDraftRow)).state = "invalid"
    with pytest.raises(mission_executor.EditFailure, match="EXECUTION_AUTHORITY_INVALID"):
        mission_executor.finish(factory, execution_id, claim[1], evidence=evidence, root=root)
    result = client.get(url.removesuffix("/patch-draft") + "/execution").json()
    assert result["evidence"] is None and result["state"] != "review_ready"


def test_over_budget_snapshot_withholds_source_from_model(job):
    client, factory, root, url, data, folder = job
    names = [f"file{i}.txt" for i in range(3)]
    for name in names:
        (folder / name).write_text("a" * 23000)
    assert client.post(url, json={**data, "file_paths": names}).status_code == 202
    assert patch_snapshot_worker.process_one(factory, root)
    assert client.get(url).json()["state"] == "failed"
    assert patch_model_worker.claim(factory) is None
