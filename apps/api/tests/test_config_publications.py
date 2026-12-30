"""Only explicitly published immutable contract pins enter configuration history."""
from uuid import uuid4

from test_native_gate_migrations import migration_database  # noqa: F401
from test_model_connections import master_key  # noqa: F401
from test_run_capabilities import bundle  # noqa: F401


def test_admin_model_contract_can_be_pinned_without_a_connection(bundle, monkeypatch):
    client, wid = bundle["client"], bundle["wid"]
    repo = f"/api/workspaces/{wid}/version-control"
    candidates = client.get(repo + "/contract-candidates")
    assert candidates.status_code == 200, candidates.text
    item = next(x for x in candidates.json()["items"] if x["source_id"] == bundle["model_record"])
    review = item["review"]
    ref = review["revision"]
    assert ref["resource_kind"] == "model_contract" and review["execution_authority"] is False
    body = {"kind": "model_contract", "source_id": item["source_id"], "version": ref["revision_number"],
            "expected_sha256": ref["content_sha256"]}
    publish = repo + "/contract-publications"
    assert client.post(publish, json={**body, "expected_sha256": "0" * 64}).status_code == 409
    assert client.post(publish, json={**body, "version": body["version"] + 1}).status_code == 409
    assert client.post(publish, json={**body, "definition": {}}).status_code == 422
    assert client.post(repo + "/initialize", json={"request_id": str(uuid4())}).status_code == 201
    assert client.post(repo + "/branches", json={"request_id": str(uuid4()), "name": "contracts", "source": "main",
                       "expected_source_generation": 1, "expected_source_head": None}).status_code == 201
    commit = repo + "/branches/contracts/commits"
    data = {"expected_generation": 1, "expected_head": None, "message": "Review model contract"}
    def pin(revision):
        return client.post(commit, json={**data, "entries": [revision], "request_id": str(uuid4())})
    assert pin(ref).status_code == 404
    for _ in range(2):
        result = client.post(publish, json=body)
        assert result.json() == review, result.text
        assert item["source_id"] not in result.text and "connection_id" not in result.text
    assert client.get(repo + "/extended-resources").json()["published_contracts"] == [review]
    assert pin({**ref, "content_sha256": "0" * 64}).status_code == 409
    saved = pin(ref)
    assert saved.status_code == 201, saved.text
    preview = client.get(repo + "/merge-preview?source=contracts&target=main").raise_for_status().json()
    change = client.post(repo + "/changes", json={"source": "contracts", "target": "main",
        "expected_preview_sha256": preview["preview_sha256"], "request_id": str(uuid4()),
        "reason": "Inspect the published model contract"}).raise_for_status().json()
    from agentic_company.config_changes import get_change, change_contributors
    from agentic_company.version_control_models import PublishedContractRow
    with bundle["factory"]() as session:
        candidate = get_change(session, wid, change["id"])
        publisher = session.get(PublishedContractRow, ref["revision_id"])
        assert publisher.author in change_contributors(session, candidate)
    url = repo + "/changes/" + change["id"] + "/comments"
    payload = {"request_id": str(uuid4()), "expected_version": change["version"],
        "expected_preview_sha256": change["preview_sha256"], "body": "Please verify the contract version.",
        "expected_candidate_tree_sha256": change["candidate_tree_sha256"]}
    from agentic_company.config_ownership import SETTING
    import json
    with monkeypatch.context() as settings:
        settings.setenv(SETTING, json.dumps({wid: {"model_contract/*": ["independent"]}}))
        decision = {key: value for key, value in payload.items() if key != "body"}
        decision.update(decision="accepted", note="Review exact revision")
        denied = client.post(url.removesuffix("/comments") + "/review", json=decision)
        assert denied.status_code == 403 and "resource owner" in denied.text
    assert client.post(url, json={**payload, "task_id": str(uuid4())}).status_code == 404
    assert client.post(url, json={**payload, "expected_version": 9}).status_code == 409
    posted = client.post(url, json=payload).raise_for_status().json()
    assert client.post(url, json=payload).json() == posted
    assert client.post(url, json={**payload, "body": "A different comment"}).status_code == 409
    rows = client.get(url).raise_for_status().json()["items"]
    assert len(rows) == 1 and rows[0]["body"] == payload["body"] and rows[0]["task"] is None
    task = client.post(f"/api/workspaces/{wid}/manual-tasks", json={
        "request_id": str(uuid4()), "title": "Check the selected model contract",
        "expected_result": "Verify the pinned public revision"}).raise_for_status().json()
    linked = {**payload, "task_id": task["id"], "request_id": str(uuid4())}
    assert client.post(url, json=linked).status_code == 201
    assert [row["task"] for row in client.get(url).json()["items"] if row["task"]] == [
        {"id": task["id"], "mission_id": None}]
    assert client.get(url.removesuffix("/comments")).json()["review"] is None
    assert client.get(repo + "/releases", params={"before": str(uuid4())}).status_code == 404
    with bundle["factory"]() as session:
        if session.get_bind().dialect.name == "sqlite":
            from agentic_company.config_repository import RevisionRef, build_tree
            from agentic_company.m7_evaluation_engine import SuiteDefinition, run_comparison
            comparison = run_comparison(session, wid, build_tree(session, wid, []),
                build_tree(session, wid, [RevisionRef.model_validate(ref)]), SuiteDefinition(), "a" * 64)
            assert comparison["gate_passed"]
            assert "resource.model_contract" in comparison["selection"]["required"]


def test_publication_migration_preserves_history(migration_database):
    import pytest
    from alembic import command
    from sqlalchemy import inspect, text
    from test_native_gate_migrations import existing_workspace, workspace_preserved

    config, engine = migration_database
    previous = "0148_native_dependency_inputs"
    command.upgrade(config, previous)
    existing_workspace(engine)
    command.upgrade(config, "0149_published_contracts")
    command.downgrade(config, previous)
    assert not inspect(engine).has_table("published_config_contracts")
    command.upgrade(config, "0149_published_contracts")
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO published_config_contracts
              (id,workspace_id,kind,resource_id,version,definition_json,content_sha256,author,created_at)
            VALUES ('fixture','legacy','model_contract','profile',1,'{}','fixture','operator',CURRENT_TIMESTAMP)
        """))
    with pytest.raises(RuntimeError, match="Preserve published"):
        command.downgrade(config, previous)
    workspace_preserved(engine)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM published_config_contracts")) == 1


def test_history_cursor_does_not_lose_equal_timestamp_revisions(bundle):
    from datetime import datetime, timezone
    from agentic_company.config_publications import _review, Publication

    client, wid = bundle["client"], bundle["wid"]
    base = f"/api/workspaces/{wid}/version-control"
    stamp = datetime.now(timezone.utc)
    resource = str(uuid4())
    with bundle["factory"].begin() as session:
        for n in range(1, 132):
            ref = _review(wid, "model_contract", resource, n, {})["revision"]
            session.add(Publication(id=ref["revision_id"], workspace_id=wid, kind="model_contract",
                version=n, resource_id=resource, created_at=stamp, content_sha256=ref["content_sha256"],
                author="internal", definition_json="{}"))
    items = client.get(base + "/extended-resources").json()["published_contracts"]
    assert len(items) == 64
    for remaining in (True, False):
        response = client.get(base + "/contract-publications", params={"before": items[-1]["revision"]["revision_id"]})
        assert response.headers["Cache-Control"] == "no-store" and "internal" not in response.text
        assert response.json()["more"] is remaining
        items.extend(response.json()["items"])
    assert len(items) == 131
    assert {i["revision"]["revision_number"] for i in items} == set(range(1, 132))


def test_private_candidate_pages_are_kind_and_workspace_bound(bundle):
    from agentic_company.db import ModelProfileRow

    client, wid = bundle["client"], bundle["wid"]
    path = f"/api/workspaces/{wid}/version-control/contract-candidates"
    with bundle["factory"].begin() as session:
        template = session.get(ModelProfileRow, bundle["model_record"])
        values = {col.name: getattr(template, col.name) for col in ModelProfileRow.__table__.columns}
        ids = {template.id}
        for _ in range(65):
            uid = str(uuid4())
            ids.add(uid)
            session.add(ModelProfileRow(**{**values, "id": uid, "request_key": uid,
                                          "model_id": uid, "name": uid}))
    params = {"source_kind": "model_contract"}
    seen = []
    for _ in range(4):
        page = client.get(path, params=params).raise_for_status().json()
        assert 0 < len(page["items"]) <= 32
        seen.extend(item["source_id"] for item in page["items"])
        if not page["truncated"]:
            assert not page["continuations"]
            break
        params["after"] = page["continuations"]["model_contract"]
        assert params["after"] == seen[-1]
    assert seen == sorted(set(seen)) and ids <= set(seen)
    assert client.get(path, params={"after": seen[0]}).status_code == 400
    assert client.get(path, params={"source_kind": "mcp_catalog", "after": seen[0]}).status_code == 409
    assert client.get(path, params={**params, "after": str(uuid4())}).status_code == 409


def test_discussion_migration_round_trip_without_comments(migration_database):
    from alembic import command
    from sqlalchemy import inspect
    config, engine = migration_database
    command.upgrade(config, "0151_config_discussion")
    inspector = inspect(engine)
    table = "workspace_config_comments"
    assert {fk["referred_table"] for fk in inspector.get_foreign_keys(table)} == {
        "mission_tasks", "workspace_config_changes"}
    command.downgrade(config, "0150_retention_events")
    assert not inspect(engine).has_table(table)
