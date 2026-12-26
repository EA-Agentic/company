"""PostgreSQL acceptance for repeatable work-summary snapshots.

Run against a disposable PostgreSQL database through AGENTIC_COMPANY_TEST_DB_URL.
No external model provider is contacted.
"""
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update

from agentic_company.db import MissionTaskRow, make_session_factory
from agentic_company.main import create_app
from agentic_company.workspace_work_summary import prepare_summary_snapshot


@pytest.mark.skipif(not (os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL") or os.getenv("AGENTIC_COMPANY_TEST_DB_URL")),
                    reason="Disposable PostgreSQL URL is required")
def test_work_summary_uses_one_repeatable_read_snapshot(monkeypatch):
    api_url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL")
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false" if api_url else "true")
    if api_url:
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    url = api_url or os.environ["AGENTIC_COMPANY_TEST_DB_URL"]
    with TestClient(create_app(url)) as client:
        wid = client.post("/api/workspaces", json={
            "name": "PostgreSQL snapshot", "blueprint_id": "blank",
        }).json()["id"]
        task_id = str(uuid4())
        factory = client.app.state.security.factory
        with factory.begin() as writer:
            writer.add(MissionTaskRow(
                id=task_id, workspace_id=wid, task_key="snapshot",
                title="Snapshot consistency", expected_result="One stable view",
                state="pending", created_at=datetime.now(timezone.utc),
            ))

        with factory() as busy:
            busy.connection()
            response = client.get(f"/api/workspaces/{wid}/work-inbox", params={"include_summary": True})
            assert response.status_code == 200, response.text
            assert response.json()["summary"]["total"] == 1
            assert response.json()["items"][0]["id"] == task_id

        reader = factory()
        try:
            prepare_summary_snapshot(reader)
            if api_url:
                assert reader.scalar(text("SELECT current_user")) == "agentic_company_api"
            first_state = reader.scalar(select(MissionTaskRow.state).where(
                MissionTaskRow.workspace_id == wid, MissionTaskRow.id == task_id,
            ))
            assert first_state == "pending"

            with factory.begin() as writer:
                writer.execute(update(MissionTaskRow).where(
                    MissionTaskRow.workspace_id == wid, MissionTaskRow.id == task_id,
                ).values(state="blocked"))

            # The first page and its summary share the same REPEATABLE READ snapshot.
            summary_state = reader.scalar(select(MissionTaskRow.state).where(
                MissionTaskRow.workspace_id == wid, MissionTaskRow.id == task_id,
            ))
            assert summary_state == "pending"
            reader.commit()
        finally:
            reader.close()

        with factory() as fresh_reader:
            current_state = fresh_reader.scalar(select(MissionTaskRow.state).where(
                MissionTaskRow.workspace_id == wid, MissionTaskRow.id == task_id,
            ))
            assert current_state == "blocked"


def test_summary_can_start_on_a_fresh_restricted_connection():
    api_url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL")
    if not api_url:
        pytest.skip("Disposable restricted PostgreSQL API role is required")
    engine, factory = make_session_factory(api_url, expected_role="agentic_company_api")
    try:
        # Keep the first checkout busy so the pool must open another physical connection.
        with engine.connect(), factory() as reader:
            prepare_summary_snapshot(reader)
            assert reader.scalar(text("SHOW transaction_isolation")) == "repeatable read"
            assert reader.scalar(text("SELECT current_user")) == "agentic_company_api"
    finally:
        engine.dispose()
