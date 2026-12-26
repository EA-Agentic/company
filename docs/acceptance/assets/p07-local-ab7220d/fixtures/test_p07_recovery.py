"""Verify retained Local schema shape, the supported migration and concurrent scoped reads."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import os
from runpy import run_path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, text

from agentic_company.main import create_app
from agentic_company.oidc import SecuritySettings
from test_security import grant, secured_client, signing_key, workspace

add_work = run_path("docs/acceptance/assets/local-test-schema/test_migrated_reads.py")["add_work"]


def test_catalog_copy_rejects_bootstrap_before_serving(monkeypatch):
    url = os.environ["P07_LEGACY_SCHEMA_URL"]
    engine = create_engine(url)
    try:
        inspector = inspect(engine)
        assert "alembic_version" not in inspector.get_table_names()
        expected = {"mission_tasks": "contract_revision", "conversations": "test_agent_version"}
        for table, field in expected.items():
            assert field not in {x["name"] for x in inspector.get_columns(table)}
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "true")
        app = create_app(url, security_settings=SecuritySettings(mode="local"))
        try:
            with pytest.raises(RuntimeError, match="Local PostgreSQL schema has missing columns") as blocked:
                with TestClient(app):
                    pytest.fail("The drifted schema unexpectedly started")
            for table, field in expected.items():
                assert f"{table}.{field}" in str(blocked.value)
                assert field not in {x["name"] for x in inspector.get_columns(table)}
            assert "alembic_version" not in inspector.get_table_names()
        finally:
            app.state.security.factory.kw["bind"].dispose()
    finally:
        engine.dispose()


def test_versioned_upgrade_preserves_workspace_and_adds_both_columns(monkeypatch):
    url = os.environ["P07_VERSIONED_URL"]
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("apps/api/alembic.ini")
    engine = create_engine(url)
    try:
        command.upgrade(config, "call_context_manifest")
        wid = str(uuid4())
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO workspaces (id,name,description,blueprint_id,created_at) "
                              "VALUES (:id,'Upgrade fixture','','blank',CURRENT_TIMESTAMP)"), {"id":wid})
        command.upgrade(config, "head")
        inspector = inspect(engine)
        assert "contract_revision" in {x["name"] for x in inspector.get_columns("mission_tasks")}
        assert "test_agent_version" in {x["name"] for x in inspector.get_columns("conversations")}
        with TestClient(create_app(url, security_settings=SecuritySettings(mode="local"))) as client:
            base = f"/api/workspaces/{wid}"
            assert client.get(base).json()["name"] == "Upgrade fixture"
            assert client.get(base + "/work-inbox?include_summary=true").json()["summary"]["total"] == 0
            assert client.get(base + "/conversations?assistant=true").json()["items"] == []
    finally:
        engine.dispose()


def test_concurrent_home_and_assistant_and_restart(monkeypatch, signing_key):
    url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with secured_client(url, signing_key) as (client, app, token, _):
        wid = workspace(client, token, "Concurrent read fixture")
        other = workspace(client, token, "Separate read fixture")
        grant(client, token, wid, "p07-review-viewer", "viewer")
        headers = {"Authorization": "Bearer " + token()}
        viewer = {"Authorization": "Bearer " + token("p07-review-viewer")}
        root = f"/api/workspaces/{wid}"
        other_root = f"/api/workspaces/{other}"
        task, conversation = add_work(client, root, headers)

        def read(index):
            if index % 2:
                response = client.get(root + "/conversations?assistant=true", headers=headers)
                assert response.status_code == 200
                assert [item["id"] for item in response.json()["items"]] == [conversation]
            else:
                response = client.get(root + "/work-inbox?include_summary=true", headers=headers)
                assert response.status_code == 200
                assert response.json()["summary"]["total"] == 1
                assert [item["id"] for item in response.json()["items"]] == [task]

        with ExitStack() as held:
            for _ in range(3):
                held.enter_context(app.state.security.factory.kw["bind"].connect())
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(read, range(24)))

        for suffix in ("/work-inbox?include_summary=true", "/conversations?assistant=true"):
            assert client.get(other_root + suffix, headers=viewer).status_code == 403
        assert client.get(root + "/conversations?assistant=true", headers=viewer).json()["items"] == []

    with secured_client(url, signing_key) as (client, _, token, _):
        headers = {"Authorization": "Bearer " + token()}
        assert [x["id"] for x in client.get(root + "/work-inbox?include_summary=true", headers=headers).json()["items"]] == [task]
        assert [x["id"] for x in client.get(root + "/conversations?assistant=true", headers=headers).json()["items"]] == [conversation]
