"""Owner-only, reference-safe retention on synthetic private plain text."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import select, text

from agentic_company.db import ArtifactRetentionEventRow, ManagedArtifactRow
from test_managed_artifacts import upload
from test_native_gate_migrations import existing_workspace, migration_database  # noqa: F401
from test_security import grant, secured, signing_key, workspace  # noqa: F401
from test_workspace_invitations import parallel


def confirmation(review):
    return {"request_id": str(uuid4()), "expected_review_sha256": review["review_sha256"],
            "older_than_days": review["review"]["older_than_days"], "confirm_action": review["review"]["action"]}


def test_archive_and_recovery_require_fresh_review_and_preserve_content(secured):
    client, app, token, _ = secured
    wid = workspace(client, token)
    other = workspace(client, token, "Other retention workspace")
    grant(client, token, wid, "second", "admin")
    grant(client, token, wid, "writer", "editor")
    owner = {"Authorization": "Bearer " + token()}
    peer = {"Authorization": "Bearer " + token("second")}
    editor = {"Authorization": "Bearer " + token("writer")}
    item = upload(client, wid, b"Private synthetic evidence", headers=owner).json()
    aid = item["id"]
    base = f"/api/workspaces/{wid}"
    route = base + "/operations/retention/" + aid
    file = base + "/artifacts/" + aid
    assert client.get(route, headers=owner).status_code == 409
    factory = app.state.security.factory
    with factory.begin() as session:
        session.get(ManagedArtifactRow, aid).created_at = datetime.now(timezone.utc) - timedelta(days=110)
    review = client.get(route, headers=owner).raise_for_status().json()
    payload = confirmation(review)
    assert review["review"]["generation"] == 0 and "Private synthetic" not in str(review)
    assert client.get(file + "/content", headers=owner).content == b"Private synthetic evidence"
    for url, headers, status in ((route, peer, 404), (route, editor, 403), (route.replace(wid, other), owner, 404)):
        assert client.get(url, headers=headers).status_code == status
        assert client.post(url, headers=headers, json=payload).status_code == status
    for mismatch in ({"older_than_days": 1}, {"confirm_action": "restore"}, {"expected_review_sha256": "0"*64}):
        assert client.post(route, headers=owner, json={**payload, **mismatch}).status_code == 409
    with factory() as session:
        assert session.scalar(select(ArtifactRetentionEventRow)) is None
    contenders = [payload, {**payload, "request_id": str(uuid4())}]
    results = parallel(*(lambda body=body: client.post(route, headers=owner, json=body) for body in contenders))
    assert sorted(r.status_code for r in results) == [200, 409]
    recorded = next(r.json() for r in results if r.is_success)
    winner = next(p for p in contenders if p["request_id"] == recorded["request_id"])
    assert recorded["generation"] == 1 and recorded["current_status"] == "archived"
    assert client.post(route, headers=owner, json=winner).json() == recorded
    assert client.get(file + "/content", headers=owner).status_code == 404
    assert client.get(route, headers=peer).status_code == 404
    restore = confirmation(client.get(route, headers=owner).raise_for_status().json())
    assert restore["confirm_action"] == "restore"
    assert client.post(route, headers=owner, json={**restore, "request_id": winner["request_id"]}).status_code == 409
    response = client.post(route, headers=owner, json=restore).raise_for_status().json()
    assert response["generation"] == 2 and response["current_status"] == "active"
    assert client.post(route, headers=owner, json={**winner, "request_id": str(uuid4())}).status_code == 409
    assert client.post(route, headers=owner, json=winner).json()["current_status"] == "active"
    assert client.get(file + "/content", headers=owner).content == b"Private synthetic evidence"
    from agentic_company.retention_policy import verify_retention_history
    with factory() as session:
        row = session.get(ManagedArtifactRow, aid)
        events = list(session.scalars(select(ArtifactRetentionEventRow).order_by(ArtifactRetentionEventRow.generation)))
        verify_retention_history(row, events)
        for bad in (events[:1], events[1:], events[::-1], events + events):
            with pytest.raises(ValueError):
                verify_retention_history(row, bad)
        events[0].review_sha256 = "0" * 64
        with pytest.raises(ValueError):
            verify_retention_history(row, events)
    # A valid final restore must not hide a changed first receipt.
    with factory.begin() as session:
        first = session.scalar(select(ArtifactRetentionEventRow).filter_by(artifact_id=aid, generation=1))
        first.review_sha256 = "0" * 64
    assert client.get(route, headers=owner).status_code == 409
    assert client.post(route, headers=owner, json=restore).status_code == 409
    assert client.get(file + "/content", headers=owner).content == b"Private synthetic evidence"
    assert client.delete(file, headers=owner).status_code == 204
    assert client.post(route, headers=owner, json=restore).status_code == 404
    with factory() as session:
        assert len(session.scalars(select(ArtifactRetentionEventRow)).all()) == 2
        assert session.get(ManagedArtifactRow, aid).status == "revoked"


def test_reference_created_after_preview_prevents_archive(secured):
    client, app, token, _ = secured
    wid = workspace(client, token)
    owner = {"Authorization": "Bearer " + token()}
    base = f"/api/workspaces/{wid}"
    aid = upload(client, wid, b"Old referenced artifact", headers=owner).json()["id"]
    with app.state.security.factory.begin() as session:
        session.get(ManagedArtifactRow, aid).created_at = datetime.now(timezone.utc) - timedelta(days=110)
    route = base + "/operations/retention/" + aid
    body = confirmation(client.get(route, headers=owner).raise_for_status().json())
    client.post(base + "/knowledge/sources/from-artifact", headers=owner, json={
        "request_id": str(uuid4()), "artifact_id": aid, "title": "Existing use"}).raise_for_status()
    assert client.post(route, headers=owner, json=body).status_code == 409
    assert client.get(route, headers=owner).status_code == 409
    assert client.get(base + f"/artifacts/{aid}/content", headers=owner).content == b"Old referenced artifact"


def test_retention_migration_never_discards_a_receipt(migration_database):
    cfg, engine = migration_database
    command.upgrade(cfg, "0149_published_contracts")
    existing_workspace(engine)
    command.upgrade(cfg, "0150_retention_events")
    command.downgrade(cfg, "0149_published_contracts")
    command.upgrade(cfg, "0150_retention_events")
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO managed_artifacts
            (id,workspace_id,owner_principal_id,request_key,filename,media_type,visibility,status,size_bytes,
             sha256,content,created_at) VALUES ('a','legacy','owner','request','a.txt','text/plain','private',
             'archived',1,'fixture',:data,CURRENT_TIMESTAMP)"""), {"data": b"x"})
        conn.execute(text("""INSERT INTO artifact_retention_events
            (workspace_id,artifact_id,generation,actor,request_id,action,content_sha256,review_sha256,
             older_than_days,created_at) VALUES ('legacy','a',1,'owner','request','archive','fixture','fixture',
             90,CURRENT_TIMESTAMP)"""))
    with pytest.raises(RuntimeError, match="Retain artifact"):
        command.downgrade(cfg, "0149_published_contracts")
