"""Local PostgreSQL bootstrap must not advertise health with missing columns."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from agentic_company.db import Base
from agentic_company.main import create_app
from agentic_company.oidc import SecuritySettings
from test_native_gate_migrations import existing_workspace, migration_database, workspace_preserved


def postgres_local(migration_database, monkeypatch):
    _, engine = migration_database
    if engine.dialect.name != "postgresql":
        pytest.skip("Disposable PostgreSQL migration fixture required")
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "true")
    monkeypatch.delenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", raising=False)
    return engine, engine.url.render_as_string(hide_password=False)


def test_local_bootstrap_rejects_existing_column_drift(migration_database, monkeypatch):
    engine, url = postgres_local(migration_database, monkeypatch)
    Base.metadata.create_all(engine)
    existing_workspace(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE mission_tasks DROP COLUMN contract_revision")
        connection.exec_driver_sql("ALTER TABLE conversations DROP COLUMN test_agent_version")

    app = create_app(url, security_settings=SecuritySettings(mode="local"))
    try:
        with pytest.raises(RuntimeError, match="Local PostgreSQL schema has missing columns") as blocked:
            with TestClient(app, raise_server_exceptions=False) as client:
                work = client.get("/api/workspaces/legacy/work-inbox", params={"include_summary": "true"})
                chat = client.get("/api/workspaces/legacy/conversations", params={"assistant": "true"})
                assert (client.get("/api/health").status_code, work.status_code, chat.status_code) == (200, 500, 500)
        assert "mission_tasks.contract_revision" in str(blocked.value)
        assert "conversations.test_agent_version" in str(blocked.value)
    finally:
        app.state.security.factory.kw["bind"].dispose()
    inspector = inspect(engine)
    assert "alembic_version" not in inspector.get_table_names()
    assert "contract_revision" not in {col["name"] for col in inspector.get_columns("mission_tasks")}
    assert "test_agent_version" not in {col["name"] for col in inspector.get_columns("conversations")}
    workspace_preserved(engine)


def test_local_bootstrap_accepts_fresh_and_compatible_unversioned_data(migration_database, monkeypatch):
    engine, url = postgres_local(migration_database, monkeypatch)
    assert inspect(engine).get_table_names() == []

    def app():
        return create_app(url, security_settings=SecuritySettings(mode="local"))

    with TestClient(app()) as client:
        response = client.post("/api/workspaces", json={"name": "Bootstrap fixture", "blueprint_id": "blank"})
        assert response.status_code == 201
        wid = response.json()["id"]
    with TestClient(app()) as client:
        workspace = f"/api/workspaces/{wid}"
        assert client.get(workspace).status_code == 200
        tasks = client.get(workspace + "/work-inbox", params={"include_summary": "true"})
        assert tasks.status_code == 200 and tasks.json()["items"] == []
        chats = client.get(workspace + "/conversations", params={"assistant": "true"})
        assert chats.status_code == 200 and chats.json()["items"] == []
    assert "alembic_version" not in inspect(engine).get_table_names()
