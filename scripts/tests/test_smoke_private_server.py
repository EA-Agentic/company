"""The local restore harness must never clean up or reuse an unrelated project."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import smoke_private_server as rehearsal


def _prepare(monkeypatch, tmp_path, *, outcome):
    calls = []

    class Disposable:
        def __init__(self, name):
            self.name = name

        def compose(self, *args, **kwargs):
            calls.append((self.name, args))

        def require_local_context(self):
            return None

    monkeypatch.setattr(rehearsal, "ROOT", tmp_path)
    monkeypatch.setattr(rehearsal, "source_revision", lambda: "a" * 40)
    monkeypatch.setattr(rehearsal.secrets, "token_hex", lambda _: "123456789abc")
    monkeypatch.setattr(rehearsal.subprocess, "check_output", lambda *a, **kw: "")
    monkeypatch.setattr(rehearsal.subprocess, "run", lambda *a, **kw: calls.append(("image", a[0])))
    monkeypatch.setattr(rehearsal, "configure", lambda name, *a, **kw: Disposable(name))
    def acceptance(*args, **kwargs):
        if outcome:
            raise outcome
    monkeypatch.setattr(rehearsal, "acceptance", acceptance)
    monkeypatch.setattr(sys, "argv", ["smoke_private_server.py", "--confirm", "DISPOSABLE_LOCAL"])
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    return calls


def test_local_rehearsal_stops_and_preserves_failed_disposable_projects(monkeypatch, tmp_path):
    calls = _prepare(monkeypatch, tmp_path, outcome=KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        rehearsal.main()
    assert len([args for _, args in calls if args == ("stop",)]) == 2
    assert not any(args[:1] == ("down",) for _, args in calls)
    assert not any(name == "image" for name, _ in calls)


def test_successful_local_rehearsal_cleans_only_its_generated_projects(monkeypatch, tmp_path):
    calls = _prepare(monkeypatch, tmp_path, outcome=None)
    rehearsal.main()
    downs = [(name, args) for name, args in calls if args[:1] == ("down",)]
    assert len(downs) == 2
    assert all(name.startswith("agentic-company-pilot-local-123456789abc-") for name, _ in downs)
    assert len([name for name, _ in calls if name == "image"]) == 2


def test_nonlocal_docker_context_fails_before_start_or_cleanup(monkeypatch, tmp_path):
    calls = _prepare(monkeypatch, tmp_path, outcome=None)

    class RemoteDeployment:
        def require_local_context(self):
            raise ValueError("Deployment requires local Docker")

    monkeypatch.setattr(rehearsal, "configure", lambda *a, **kw: RemoteDeployment())
    with pytest.raises(ValueError, match="local Docker"):
        rehearsal.main()
    assert calls == []


def test_recovery_receipt_keeps_only_the_synthetic_result_and_checks_source(monkeypatch, tmp_path):
    revision = "a" * 40
    image = {"image_id": "sha256:" + "b" * 64, "private_path": "private-fixture"}
    runtime = {"source_revision": revision, "status": "RUNTIME_CHECKS_PASS",
               "images": dict.fromkeys(("api", "web", "db"), image)}
    for role in ("source", "restored"):
        (tmp_path / f"runtime-{role}.json").write_text(json.dumps(runtime))
    (tmp_path / "recovery-timings.json").write_text(json.dumps({
        "quiesced_backup_seconds": 1, "empty_restore_seconds": 2, "restored_startup_and_smoke_seconds": 3,
        "private_path": "private-fixture",
    }))
    fingerprints = dict.fromkeys(
        ("workspace_rows_sha256", "workspace_artifact_sha256", "recovered_edit_sha256", "applied_edit_sha256"),
        "d" * 64,
    )
    fingerprints["workspace_artifact_sha256"] = rehearsal.hashlib.sha256(bytes(range(256)) * 4096).hexdigest()
    fingerprints["private_upload_sha256"] = rehearsal.hashlib.sha256(rehearsal.ARCHIVE_SAMPLE).hexdigest()
    (tmp_path / "restored-fingerprints.json").write_text(json.dumps(fingerprints))
    monkeypatch.setattr(rehearsal, "validate_backup", lambda _: {
        "runtime_revision": revision, "tooling_revision": revision,
        "database_revision": "fixture-schema", "api_image_id": image["image_id"],
        "files": {"database.dump": "c" * 64},
    })
    path = tmp_path / "restored-fingerprints.json"
    for field, value in (("workspace_rows_sha256", "private-fixture"), ("workspace_artifact_sha256", "0" * 64)):
        path.write_text(json.dumps({**fingerprints, field: value}))
        with pytest.raises(ValueError, match="fingerprint|workspace artifact"):
            rehearsal.recovery_receipt(tmp_path, revision, capacity=False)
    path.write_text(json.dumps(fingerprints))
    timing_path = tmp_path / "recovery-timings.json"
    original = timing_path.read_text()
    for bad in (-1, True, float("inf"), "2"):
        timing_path.write_text(json.dumps({**json.loads(original), "empty_restore_seconds": bad}))
        with pytest.raises(ValueError, match="Invalid recovery timing"):
            rehearsal.recovery_receipt(tmp_path, revision, capacity=False)
    timing_path.write_text(original)
    report = rehearsal.recovery_receipt(tmp_path, revision, capacity=False)
    assert report["status"] == "PASS"
    assert "archived_upload_recovery" in report["checks"]
    assert "restored_sessions_invalid" in report["checks"]
    assert "private-fixture" not in json.dumps(report)
    runtime["source_revision"] = "d" * 40
    (tmp_path / "runtime-restored.json").write_text(json.dumps(runtime))
    with pytest.raises(ValueError, match="Runtime snapshot did not pass"):
        rehearsal.recovery_receipt(tmp_path, revision, capacity=False)


def test_capacity_receipt_rejects_partial_batches_and_misordered_percentiles():
    sample = {"count": 24, "p50_ms": 1, "p95_ms": 2, "max_ms": 3,
              "requests_per_second": 5, "private_path": "private-fixture"}
    metrics = {"parallel_clients": 16, "durable_tasks": 25, "creation_events": 25,
               "same_key_posts": sample, "distinct_posts": sample,
               "authenticated_reads": {**sample, "count": 96}}
    report = rehearsal.matched_capacity(metrics, {**metrics, "post_restore_replay": {}})
    changed = {**metrics, "distinct_posts": {**sample, "max_ms": 4}}
    with pytest.raises(ValueError, match="differs from the original"):
        rehearsal.matched_capacity(metrics, changed)
    assert "private-fixture" not in json.dumps(report)
    for change in ({"requests_per_second": 0}, {"count": 95}, {"max_ms": 1}, {"p50_ms": True}, {"p95_ms": float("nan")}):
        with pytest.raises(ValueError):
            rehearsal.capacity_receipt({**metrics, "authenticated_reads": {**metrics["authenticated_reads"], **change}})


def test_capacity_inventory_requires_exactly_one_row_per_task():
    items = [{"id": "a"}, {"id": "b"}]
    rehearsal.check_task_inventory({"items": items[::-1]}, {"a", "b"})
    for rows in (items[:1], items + items[:1], [items[0], {"id": "c"}]):
        with pytest.raises(ValueError, match="inventory changed"):
            rehearsal.check_task_inventory({"items": rows}, {"a", "b"})
