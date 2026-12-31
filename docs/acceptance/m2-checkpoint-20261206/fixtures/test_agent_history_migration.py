"""Migrate a fresh 0118 fixture with a single existing version-seven Agent."""
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, text


def test_only_current_profile_backfilled_and_unsafe_downgrade_refused(tmp_path,monkeypatch):
    url = os.getenv("ACCEPTANCE_EMPTY_MIGRATION_DB") or f"sqlite:///{tmp_path/'history.db'}"
    engine = create_engine(url)
    try:
        # Never touch an existing schema or a non-loopback server.
        assert engine.url.get_backend_name() == "sqlite" or engine.url.host == "127.0.0.1"
        assert not inspect(engine).get_table_names()
        monkeypatch.setenv("DATABASE_URL",url)
        config = Config(str(Path.cwd()/"apps/api/alembic.ini"))
        command.upgrade(config,"0118_task_context_packets")
        wid,aid = str(uuid4()),str(uuid4())
        now = datetime.now(timezone.utc)
        with engine.begin() as s:
            s.execute(text("INSERT INTO workspaces(id,name,description,blueprint_id,version,created_at) "
                           "VALUES(:w,'Fixture','','blank',1,:t)"),dict(w=wid,t=now))
            s.execute(text("INSERT INTO organization_agents(id,workspace_id,name,role,capabilities_json,"
                           "skill_ids_json,enabled,version,created_at) VALUES(:a,:w,'Fixture','Research','[]','[]',:b,7,:t)"),
                      dict(a=aid,w=wid,b=True,t=now))
        command.upgrade(config,"0119_agent_profile_revisions")
        def history():
            with engine.connect() as s:
                return s.execute(text("SELECT agent_id, profile_version, reason, content_json, content_sha256 "
                                      "FROM agent_profile_revisions WHERE workspace_id=:w"), dict(w=wid)).all()
        rows = history()
        assert len(rows) == 1 and tuple(rows[0][:3]) == (aid,7,"baseline")
        assert sha256(rows[0][3].encode()).hexdigest() == rows[0][4]
        with pytest.raises(RuntimeError,match="Cannot discard recorded immutable Agent profile history"):
            command.downgrade(config,"0118_task_context_packets")
        assert history() == rows
    finally:
        engine.dispose()
