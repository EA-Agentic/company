"""Managed file scope, upload limits, provenance and integrity."""
import base64
from uuid import uuid4
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from agentic_company.db import ManagedArtifactRow
from agentic_company.main import create_app
from agentic_company.migration_check import verify_schema
from test_security import grant, secured, signing_key, workspace  # noqa: F401

CLIPBOARD_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jZXQAAAAASUVORK5CYII="
)


def upload(client, wid, data="SKU-42 Café".encode(), *, key=None, name="items.txt", visibility="private", headers=None):
    return client.post(f"/api/workspaces/{wid}/artifacts", params={
        "request_id": key or str(uuid4()), "filename": name, "visibility": visibility,
        "confirm_workspace_visibility": visibility == "workspace"},
        headers={"Content-Type": "text/plain", **(headers or {})}, content=data)


def test_upload_import_search_and_idempotency(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'artifact.db'}")) as client:
        wid = client.post("/api/workspaces", json={"name": "Fixture", "blueprint_id": "blank"}).json()["id"]
        key = str(uuid4())
        created = upload(client, wid, key=key)
        assert created.status_code == 201, created.text
        artifact = created.json()
        assert artifact["size_bytes"] == len("SKU-42 Café".encode())
        assert upload(client, wid, key=key).json()["id"] == artifact["id"]
        assert upload(client, wid, key=key, data=b"changed").status_code == 409
        base = f"/api/workspaces/{wid}/artifacts/{artifact['id']}"
        download = client.get(base + "/content")
        assert download.status_code == 200 and download.content == "SKU-42 Café".encode()
        assert download.headers["x-content-type-options"] == "nosniff"
        assert download.headers["content-disposition"].startswith("attachment;")
        import_key = str(uuid4())
        route = f"/api/workspaces/{wid}/knowledge/sources/from-artifact"
        payload = {"request_id": import_key, "artifact_id": artifact["id"], "title": "Imported"}
        imported = client.post(route, json=payload)
        assert imported.status_code == 201, imported.text
        source = imported.json()
        assert client.post(route, json=payload).json()["id"] == source["id"]
        assert client.post(route, json={**payload, "title": "Other"}).status_code == 409
        detail = client.get(f"/api/workspaces/{wid}/knowledge/sources/{source['id']}").json()
        assert detail["artifact_id"] == artifact["id"] and detail["content"] == "SKU-42 Café"
        assert client.get(f"/api/workspaces/{wid}/knowledge/search", params={"q": "sku-42"}).json()["items"][0]["source_id"] == source["id"]


def test_upload_rejects_unsafe_and_oversize(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'invalid.db'}")) as client:
        wid = client.post("/api/workspaces", json={"name": "Fixture", "blueprint_id": "blank"}).json()["id"]
        assert upload(client, wid, b"\xff").status_code == 422
        assert upload(client, wid, b"a\x00b").status_code == 422
        assert upload(client, wid, b"").status_code == 422
        assert upload(client, wid, b"x" * (256 * 1024 + 1)).status_code == 413
        assert upload(client, wid, name="../secret.txt").status_code == 422
        assert upload(client, wid, headers={"Content-Type": "application/xml"}).status_code == 415
        assert client.post(f"/api/workspaces/{wid}/artifacts", params={
            "request_id": str(uuid4()), "filename": "a.txt", "visibility": "workspace"},
            headers={"Content-Type": "text/plain"}, content=b"secret").status_code == 422
        large = upload(client, wid, b"x" * 60001).json()
        assert client.post(f"/api/workspaces/{wid}/knowledge/sources/from-artifact", json={
            "request_id": str(uuid4()), "artifact_id": large["id"], "title": "Too long"}).status_code == 422


def test_private_image_attachment_in_chat(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'clipboard.db'}")) as client:
        wid = client.post("/api/workspaces", json={"name": "Clipboard", "blueprint_id": "blank"}).json()["id"]
        headers = {"Content-Type": "image/png"}
        assert upload(client, wid, b"<svg/>", name="copied.png", headers=headers).status_code == 422
        assert upload(client, wid, CLIPBOARD_PNG, name="copied.svg", headers=headers).status_code == 422
        assert upload(client, wid, b"0" * (2 * 1024 * 1024 + 1), name="copied.png", headers=headers).status_code == 413
        saved = upload(client, wid, CLIPBOARD_PNG, name="clipboard-image.png", headers=headers)
        assert saved.status_code == 201, saved.text
        artifact = saved.json()
        base = f"/api/workspaces/{wid}"
        chat = client.post(base + "/conversations", json={"request_id": str(uuid4()), "title": "Fixture"}).json()
        messages = base + f"/conversations/{chat['id']}/messages"
        attachment = {"artifact_id": artifact["id"], "sha256": artifact["sha256"]}
        message = client.post(messages, json={"request_id": str(uuid4()), "content": "Review this view", "attachments": [attachment]})
        assert message.status_code == 201, message.text
        readback = client.get(messages).json()["items"][0]
        assert readback["attachments"] == message.json()["attachments"] == [{
            "artifact_id": artifact["id"], "available": True, "filename": "clipboard-image.png",
            "media_type": "image/png", "size_bytes": len(CLIPBOARD_PNG),
        }]
        download = client.get(base + f"/artifacts/{artifact['id']}/content")
        assert download.content == CLIPBOARD_PNG and download.headers["content-type"] == "application/octet-stream"
        assert download.headers["content-disposition"] == "attachment; filename*=UTF-8''clipboard-image.png"


def test_revoking_artifact_hides_every_import_and_removes_search_chunks(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'revoke.db'}")) as client:
        wid = client.post("/api/workspaces", json={"name": "Fixture", "blueprint_id": "blank"}).json()["id"]
        artifact = upload(client, wid).json()
        import_route = f"/api/workspaces/{wid}/knowledge/sources/from-artifact"
        sources = [client.post(import_route, json={"request_id": str(uuid4()),
            "artifact_id": artifact["id"], "title": title}).json()
            for title in ("First", "Second")]
        assert all(source["id"] for source in sources)
        revised = client.post(f"/api/workspaces/{wid}/knowledge/sources/{sources[0]['id']}/revisions",
            json={"request_id": str(uuid4()), "expected_version": 1, "content": "new text"})
        assert revised.status_code == 201
        search = f"/api/workspaces/{wid}/knowledge/search"
        assert len(client.get(search, params={"q": "SKU-42"}).json()["items"]) == 1
        base = f"/api/workspaces/{wid}/artifacts/{artifact['id']}"
        assert client.delete(base).status_code == 204
        assert client.delete(base).status_code == 204
        assert client.get(base).status_code == 404
        assert client.get(base + "/content").status_code == 404
        assert client.post(import_route, json={"request_id": str(uuid4()),
            "artifact_id": artifact["id"], "title": "Late"}).status_code == 404
        assert client.get(search, params={"q": "SKU-42"}).json()["items"] == []
        assert client.get(search, params={"q": "new text"}).json()["items"] == []
        for source in sources:
            source_base = f"/api/workspaces/{wid}/knowledge/sources/{source['id']}"
            assert client.get(source_base).status_code == 404
            assert client.get(source_base + "/revisions/1").status_code == 404
        engine = create_engine(f"sqlite:///{tmp_path / 'revoke.db'}")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM knowledge_chunks WHERE workspace_id=:wid"),
                {"wid": wid}).scalar_one() == 0
        engine.dispose()


def test_artifact_scope_and_integrity(secured):
    client, app, token, _ = secured
    first = workspace(client, token)
    second = workspace(client, token, "Other")
    grant(client, token, first, "editor", "editor")
    grant(client, token, first, "viewer", "viewer")
    admin = {"Authorization": "Bearer " + token()}
    editor = {"Authorization": "Bearer " + token("editor")}
    viewer = {"Authorization": "Bearer " + token("viewer")}
    private = upload(client, first, headers=admin).json()
    shared = upload(client, first, visibility="workspace", headers=admin).json()
    base = f"/api/workspaces/{first}/artifacts"
    assert client.get(f"{base}/{private['id']}", headers=editor).status_code == 404
    assert client.get(f"{base}/{private['id']}/content", headers=viewer).status_code == 404
    assert client.get(f"{base}/{shared['id']}/content", headers=viewer).status_code == 200
    assert client.delete(f"{base}/{shared['id']}", headers=editor).status_code == 404
    assert client.delete(f"{base}/{shared['id']}", headers=viewer).status_code == 403
    assert client.delete(f"/api/workspaces/{second}/artifacts/{shared['id']}", headers=admin).status_code == 404
    assert client.get(f"{base}/{shared['id']}/content", headers=admin).status_code == 200
    assert client.post(f"/api/workspaces/{first}/knowledge/sources/from-artifact", headers=editor,
        json={"request_id": str(uuid4()), "artifact_id": shared["id"], "title": "Steal"}).status_code == 404
    assert client.get(f"/api/workspaces/{second}/artifacts/{shared['id']}", headers=admin).status_code == 404
    assert client.get(f"/api/workspaces/{second}/artifacts/{shared['id']}", headers=viewer).status_code == 403
    with app.state.security.factory.begin() as session:
        session.get(ManagedArtifactRow, shared["id"]).content = b"changed"
    assert client.get(f"{base}/{shared['id']}/content", headers=admin).status_code == 503
    assert client.post(f"/api/workspaces/{first}/knowledge/sources/from-artifact", headers=admin,
        json={"request_id": str(uuid4()), "artifact_id": shared["id"], "title": "Bad"}).status_code == 503


def test_artifact_migration_scope_and_downgrade_guard(tmp_path, monkeypatch):
    from migration_test_helpers import assert_legacy_and_current_downgrade_guards
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    engine = create_engine(url)
    verify_schema(engine)
    with TestClient(create_app(url)) as client:
        first = client.post("/api/workspaces", json={"name": "First", "blueprint_id": "blank"}).json()["id"]
        second = client.post("/api/workspaces", json={"name": "Second", "blueprint_id": "blank"}).json()["id"]
        artifact = upload(client, first).json()["id"]
        sid = client.post(f"/api/workspaces/{second}/knowledge/sources", json={
            "request_id": str(uuid4()), "title": "Second source", "content": "ordinary",
            "format": "text", "visibility": "private"}).json()["id"]
        with engine.begin() as connection:
            rid = connection.execute(text("SELECT id FROM knowledge_revisions WHERE source_id=:sid"), {"sid": sid}).scalar_one()
        try:
            with engine.begin() as connection:
                connection.execute(text("PRAGMA foreign_keys=ON"))
                connection.execute(text("UPDATE knowledge_revisions SET artifact_id=:aid WHERE id=:rid"),
                                   {"aid": artifact, "rid": rid})
        except IntegrityError:
            pass
        else:
            raise AssertionError("Cross-workspace artifact provenance was accepted")
        assert_legacy_and_current_downgrade_guards(
            config, 'managed_text_artifacts', 'memory_records', 'managed artifacts')
    engine.dispose()


def test_retention_archive_requires_current_owner_and_exact_selected_old_content(secured):
    from datetime import datetime, timedelta, timezone
    from agentic_company.config_repository import digest
    client, app, token, _ = secured
    first = workspace(client, token)
    second = workspace(client, token, "Other archive workspace")
    grant(client, token, first, "archive-admin", "admin")
    grant(client, token, first, "archive-editor", "editor")
    admin = {"Authorization": "Bearer " + token()}
    peer = {"Authorization": "Bearer " + token("archive-admin")}
    editor = {"Authorization": "Bearer " + token("archive-editor")}
    owned = upload(client, first, b"old evidence", name="old.txt", headers=admin).json()
    shared = upload(client, first, b"peer evidence", visibility="workspace", headers=peer).json()
    foreign = upload(client, second, b"other workspace", headers=admin).json()
    fresh = upload(client, first, b"new evidence", headers=admin).json()
    with app.state.security.factory.begin() as session:
        for item in (owned, shared, foreign):
            session.get(ManagedArtifactRow, item["id"]).created_at = datetime.now(timezone.utc) - timedelta(days=120)
    route = f"/api/workspaces/{first}/operations/retention-preview"
    summary = client.get(route, headers=admin).json()
    assert summary["artifacts"]["active"]["count"] == 1
    assert "archive" not in summary and owned["id"] not in str(summary)
    selected = client.get(route, params={"artifact_id": owned["id"]}, headers=admin)
    assert selected.status_code == 200, selected.text
    archive = selected.json()["archive"]
    manifest = archive["manifest"]
    assert archive["manifest_sha256"] == digest(manifest)
    assert archive["contains_content"] is False
    assert manifest["items"][0]["sha256"] == owned["sha256"]
    assert manifest["size_bytes"] == owned["size_bytes"]
    assert client.get(manifest["items"][0]["download_href"], headers=admin).content == b"old evidence"
    for artifact, code in ((shared, 404), (foreign, 404), (fresh, 409)):
        assert client.get(route, params={"artifact_id": artifact["id"]}, headers=admin).status_code == code
    assert client.get(route, params={"artifact_id": owned["id"]}, headers=editor).status_code == 403
    assert client.get(route, params=[("artifact_id", owned["id"])] * 2, headers=admin).status_code == 422
    assert client.get(route, params=[("artifact_id", owned["id"])] * 17, headers=admin).status_code == 422
    assert client.delete(f"/api/workspaces/{first}/artifacts/{owned['id']}", headers=admin).status_code == 204
    assert client.get(manifest["items"][0]["download_href"], headers=admin).status_code == 404
    assert client.get(route, params={"artifact_id": owned["id"]}, headers=admin).status_code == 404
    with app.state.security.factory() as session:
        assert session.get(ManagedArtifactRow, owned["id"]).content == b"old evidence"
