"""Private audit checkpoint persistence and exact continuation validation."""

import sys
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store_audit_export import resume, store
from agentic_company.audit_sink import canonical, seal_export, verify_export


def payload(wid):
    item = {
        "id": str(uuid4()), "request_id": str(uuid4()), "principal_id": "a" * 64,
        "target_principal_id": None, "target_role": None, "action": "access_denied",
        "route": "/api/workspaces/{workspace_id}/members", "method": "GET",
        "status_code": 403, "created_at": 42,
    }
    return {
        "workspace_id": wid, "request_id": str(uuid4()), "exported_at": 50,
        "action": "access_denied", "limit": 1, "truncated": True, "items": [item],
    }


def write_private(path, data):
    path.write_bytes(data)
    path.chmod(0o600)


def test_cursor_checkpoint_repeat_resume_and_failure(tmp_path):
    wid = str(uuid4())
    data = payload(wid)
    data.update(after=None, next_cursor=data["items"][0]["id"])
    envelope = seal_export(data, cursor_bound=True)
    source = tmp_path / "source.json"
    write_private(source, canonical(envelope))
    sink = tmp_path / "sink"
    sink.mkdir(mode=0o700)
    report = store(source, sink, wid)
    assert report["cursor_bound"] is True
    assert report["next_cursor"] == data["next_cursor"]
    assert store(source, sink, wid) == report
    source.unlink()
    assert resume(sink, wid, report["stored_sha256"]) == report
    with pytest.raises(ValueError):
        resume(sink, str(uuid4()), report["stored_sha256"])
    target = sink / (report["stored_sha256"] + ".json")
    write_private(target, b"{}")
    with pytest.raises(ValueError):
        resume(sink, wid, report["stored_sha256"])


def test_legacy_pages_preserved_but_not_eligible_for_cursor_resume(tmp_path):
    wid = str(uuid4())
    envelope = seal_export(payload(wid))
    source = tmp_path / "source.json"
    write_private(source, canonical(envelope))
    sink = tmp_path / "sink"
    sink.mkdir(mode=0o700)
    report = store(source, sink, wid)
    assert report["cursor_bound"] is False
    with pytest.raises(ValueError, match="cursor-bound"):
        resume(sink, wid, report["stored_sha256"])


@pytest.mark.parametrize("defect", ["wrong_next", "repeated_anchor", "no_more", "short_page", "unsorted"])
def test_correct_digest_cannot_cover_malformed_checkpoint(defect):
    wid = str(uuid4())
    data = payload(wid)
    data.update(after=None, next_cursor=data["items"][-1]["id"])
    if defect == "wrong_next":
        data["next_cursor"] = str(uuid4())
    elif defect == "repeated_anchor":
        data["after"] = data["next_cursor"]
    elif defect == "no_more":
        data["truncated"] = False
    elif defect == "short_page":
        data["limit"] = 2
    else:
        data["limit"] = 2
        data["items"].append({**data["items"][0], "id": str(uuid4()), "created_at": 49})
        data["next_cursor"] = data["items"][-1]["id"]
    envelope = seal_export(data, cursor_bound=True)
    with pytest.raises(ValueError, match="cursor"):
        verify_export(envelope, wid)


def test_resume_refuses_changed_permissions_and_bad_digest(tmp_path):
    wid = str(uuid4())
    data = payload(wid)
    data.update(after=None, next_cursor=data["items"][0]["id"])
    source = tmp_path / "source.json"
    write_private(source, canonical(seal_export(data, cursor_bound=True)))
    sink = tmp_path / "sink"
    sink.mkdir(mode=0o700)
    report = store(source, sink, wid)
    with pytest.raises(ValueError):
        resume(sink, wid, "../source")
    sink.chmod(0o755)
    with pytest.raises(ValueError):
        resume(sink, wid, report["stored_sha256"])


def test_interrupted_publish_retries_without_checkpoint_advancing(tmp_path, monkeypatch):
    import os
    wid = str(uuid4())
    data = payload(wid)
    data.update(after=None, next_cursor=data["items"][0]["id"])
    envelope = seal_export(data, cursor_bound=True)
    source = tmp_path / "source.json"
    write_private(source, canonical(envelope))
    sink = tmp_path / "sink"
    sink.mkdir(mode=0o700)

    def interrupted(*args, **kwargs):
        raise OSError("fixture disk interruption")

    with monkeypatch.context() as change:
        change.setattr(os, "rename", interrupted)
        with pytest.raises(OSError):
            store(source, sink, wid)
    assert list(sink.glob("*.json")) == []
    report = store(source, sink, wid)
    target = sink / (report["stored_sha256"] + ".json")
    assert target.stat().st_nlink == 1
    assert resume(sink, wid, report["stored_sha256"]) == report
