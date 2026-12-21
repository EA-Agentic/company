"""Current scope, provenance and explicit exact duplicate retirement."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agentic_company.db import MemoryRecordRow, MemoryRevisionRow
from agentic_company.main import create_app
from test_model_connections import master_key  # noqa: F401
from test_security import grant, secured, signing_key, workspace  # noqa: F401


def note(client, root, *, text="Identical fixture note", headers=None, **extra):
    value = client.post(root + "/memory", json={"request_id": str(uuid4()), "kind": "fact",
        "content": text, **extra}, headers=headers)
    assert value.status_code == 201, value.text
    return value.json()


def select_duplicate(keep, retire):
    return {"keep_record_id": keep["id"], "retire_record_id": retire["id"]}


def test_exact_duplicate_requires_current_review_invalidates_all_retired_views(tmp_path):
    app = create_app(f"sqlite:///{tmp_path}/studio.db")
    with TestClient(app) as client:
        wid = client.post("/api/workspaces", json={"name": "Memory fixture", "blueprint_id": "blank"}).json()["id"]
        root = f"/api/workspaces/{wid}"
        base = root + "/memory-studio"
        keep, retire = note(client, root), note(client, root)
        selection = select_duplicate(keep, retire)
        graph = client.get(base + "/graph").json()
        assert len(graph["nodes"]) == 2 and graph["edges"][0]["basis"] == "exact_equal_content"
        assert all(node["owner_is_current_user"] is True for node in graph["nodes"])
        preview = client.post(base + "/consolidation/preview", json=selection)
        assert preview.is_success, preview.text
        inspected = preview.json()
        assert inspected["content_sha256"] == keep["content_sha256"] == retire["content_sha256"]
        assert inspected["execution_authority"] is False
        endpoint = base + "/consolidation/confirm"
        body = {**selection, "expected_preview_sha256": inspected["preview_sha256"], "confirm_forget_duplicate": True}
        assert client.post(endpoint, json={**body, "confirm_forget_duplicate": False}).status_code == 422
        assert client.post(endpoint, json={**body, "expected_preview_sha256": "0" * 64}).status_code == 409
        # Same bytes but a new version invalidate the preview. Keep that
        # version's history intact when reviewing and retiring the duplicate.
        revised = client.post(f"{root}/memory/{keep['id']}/revisions", json={"request_id": str(uuid4()),
            "expected_version": 1, "content": keep["content"]})
        assert revised.is_success, revised.text
        assert client.post(endpoint, json=body).status_code == 409
        assert len(client.get(base + "/graph").json()["nodes"]) == 2
        inspected = client.post(base + "/consolidation/preview", json=selection).json()
        assert inspected["keep_version"] == 2 and inspected["retire_version"] == 1
        body["expected_preview_sha256"] = inspected["preview_sha256"]
        saved = client.post(endpoint, json=body)
        assert saved.is_success, saved.text
        assert saved.json() == {"keep_record_id": keep["id"], "retired_record_id": retire["id"],
                               "retired": True, "retired_references_invalidated": True}
        assert client.post(endpoint, json=body).status_code == 404
        assert client.get(root + f"/memory/{retire['id']}").status_code == 404
        assert client.get(base + f"/{retire['id']}/timeline").status_code == 404
        assert client.get(base + f"/{retire['id']}/diff", params={"from_revision": 1, "to_revision": 1}).status_code == 404
        assert [node["object_id"] for node in client.get(base + "/graph").json()["nodes"]] == [keep["id"]]
        assert [hit["record_id"] for hit in client.get(root + "/memory/search", params={"q": "Identical"}).json()["items"]] == [keep["id"]]
        refs = {"memory": [{"record_id": retire["id"], "revision": 1, "content_sha256": retire["content_sha256"]}]}
        assert client.post(root + "/context-preview", json=refs).status_code == 404
        with app.state.security.factory() as session:
            record = session.get(MemoryRecordRow, retire["id"])
            assert (record.status, record.current_revision, record.version) == ("forgotten", 0, 2)
            assert not session.scalars(select(MemoryRevisionRow).where(MemoryRevisionRow.record_id == retire["id"])).all()
            assert len(session.scalars(select(MemoryRevisionRow).where(MemoryRevisionRow.record_id == keep["id"])).all()) == 2


def test_duplicate_retirement_excludes_visibility_provenance_expiry_and_history(tmp_path):
    app = create_app(f"sqlite:///{tmp_path}/negative.db")
    with TestClient(app) as client:
        wid = client.post("/api/workspaces", json={"name": "Memory fixture", "blueprint_id": "blank"}).json()["id"]
        root = f"/api/workspaces/{wid}"
        base = root + "/memory-studio/consolidation/preview"
        keep = note(client, root)
        cases = [note(client, root, text="Different content"),
                 note(client, root, visibility="workspace", confirm_workspace_visibility=True),
                 note(client, root, expires_at="2099-01-01T00:00:00Z"),
                 note(client, root, kind="preference")]
        history = note(client, root)
        assert client.post(f"{root}/memory/{history['id']}/revisions", json={"request_id": str(uuid4()),
            "expected_version": 1, "content": history["content"]}).is_success
        cases.append(history)
        for other in cases:
            response = client.post(base, json=select_duplicate(keep, other))
            assert response.status_code == 409, response.text
        assert client.post(base, json=select_duplicate(keep, keep)).status_code == 422
        assert len(client.get(root + "/memory-studio/graph").json()["nodes"]) == 6


def test_private_relationship_and_consolidation_do_not_cross_owners(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    grant(client, token, wid, "first", "editor")
    grant(client, token, wid, "second", "editor")
    first = {"Authorization": "Bearer " + token("first")}
    second = {"Authorization": "Bearer " + token("second")}
    root = f"/api/workspaces/{wid}"
    left, right = note(client, root, headers=first), note(client, root, headers=first)
    graph = root + "/memory-studio/graph"
    assert len(client.get(graph, headers=first).json()["nodes"]) == 2
    assert client.get(graph, headers=second).json()["nodes"] == []
    preview = root + "/memory-studio/consolidation/preview"
    assert client.post(preview, json=select_duplicate(left, right), headers=second).status_code == 404
    archived = client.get(root + f"/memory-studio/{right['id']}/timeline", headers=second)
    assert archived.status_code == 404


def test_memory_revision_diff_displays_unterminated_lines_and_withholds_expired(tmp_path):
    from datetime import datetime, timezone
    app = create_app(f"sqlite:///{tmp_path}/timeline.db")
    with TestClient(app) as client:
        wid = client.post("/api/workspaces", json={"name": "Memory fixture", "blueprint_id": "blank"}).json()["id"]
        root = f"/api/workspaces/{wid}"
        record = note(client, root, text="Old wording")
        rid = record["id"]
        assert client.post(root + f"/memory/{rid}/revisions", json={"request_id": str(uuid4()),
            "expected_version": 1, "content": "New wording"}).is_success
        base = root + f"/memory-studio/{rid}"
        compared = client.get(base + "/diff", params={"from_revision": 1, "to_revision": 2}).json()
        assert "-Old wording\n\\ No newline at end of file\n+New wording\n" in compared["diff"]
        with app.state.security.factory.begin() as session:
            row = session.scalar(select(MemoryRevisionRow).where(MemoryRevisionRow.record_id == rid,
                                                                  MemoryRevisionRow.revision == 1))
            row.expires_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
        items = client.get(base + "/timeline").json()["items"]
        assert items[1]["available"] is False and items[1]["content_sha256"] is None
        assert client.get(base + "/diff", params={"from_revision": 1, "to_revision": 2}).status_code == 409
