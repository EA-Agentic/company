from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, text

from agentic_company.db import Base
from agentic_company.migration_check import verify_schema
from agentic_company.task_qa_flow import TaskQAJobRow, TaskQAReviewRow  # noqa: F401
from agentic_company.task_qa_registry import TaskQARecipeRow, TaskQAReceiptRow  # noqa: F401

API_ROOT = Path(__file__).resolve().parents[1]


def test_browser_session_migration_preserves_existing_session_data(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'browser-sessions.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "security_audit_history")
    engine = create_engine(url)
    try:
        legacy = ("a" * 64, "https://identity.example", "operator", "Operator", "fixture-csrf", 2_000_000_000)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO security_sessions (token_hash, issuer, subject, display_name, csrf_token, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?)", legacy,
            )
        command.upgrade(config, "browser_session_inventory")
        command.upgrade(config, "browser_session_inventory")
        with engine.connect() as connection:
            row = connection.execute(text(
                "SELECT token_hash, issuer, subject, display_name, csrf_token, expires_at, public_id, created_at "
                "FROM security_sessions"
            )).one()
        assert tuple(row[:6]) == legacy
        assert UUID(row.public_id).version == 4 and row.created_at is None
        command.downgrade(config, "security_audit_history")
        with engine.connect() as connection:
            assert tuple(connection.execute(text(
                "SELECT token_hash, issuer, subject, display_name, csrf_token, expires_at FROM security_sessions"
            )).one()) == legacy
    finally:
        engine.dispose()


def test_initial_migration_matches_application_metadata(tmp_path, monkeypatch) -> None:
    database_url = f"sqlite:///{tmp_path / 'agentic-company-migrations.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))

    command.upgrade(config, "head")
    command.upgrade(config, "head")

    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
        assert tables == set(Base.metadata.tables)
        events = "model_run_state_events"
        schema = inspect(engine)
        assert ["run_id", "run_version"] in [
            key["column_names"] for key in schema.get_unique_constraints(events)]
        assert ["workspace_id", "run_id", "id"] in [
            index["column_names"] for index in schema.get_indexes(events)]
        assert {"workspace_id", "run_id", "state", "created_at", "run_version"} <= {
            col["name"] for col in schema.get_columns(events) if not col["nullable"]}
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine(database_url)
    try:
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    finally:
        engine.dispose()


def test_model_compatibility_migration_preserves_legacy_profiles(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'compatibility-migration.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "mcp_server_catalog")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO workspaces (id, name, description, blueprint_id, created_at)
                VALUES ('workspace', 'Fixture', '', 'blank', CURRENT_TIMESTAMP)
            """))
            connection.execute(text("""
                INSERT INTO model_connections
                    (id, workspace_id, request_key, name, provider_kind, transport,
                     base_url, credential_envelope, enabled, version, created_at)
                VALUES ('connection', 'workspace', 'connection-request', 'Provider', 'openai_compatible',
                        'openai_chat', 'https://provider.example', '', TRUE, 1, CURRENT_TIMESTAMP)
            """))
            connection.execute(text("""
                INSERT INTO model_profiles
                    (id, workspace_id, connection_id, request_key, request_sha256, name, model_id,
                     connection_version, reasoning_effort, timeout_seconds, enabled, version, created_at)
                VALUES ('profile', 'workspace', 'connection', 'profile-request', 'digest', 'Example',
                        'example-model', 1, 'medium', 60, TRUE, 4, CURRENT_TIMESTAMP)
            """))
        command.upgrade(config, "head")
        with engine.begin() as connection:
            row = connection.execute(text(
                "SELECT version, image_input_enabled, response_model_id FROM model_profiles"
            )).one()
            assert row == (4, 0, None)
            connection.execute(text("UPDATE model_profiles SET response_model_id = 'example-reported'"))
        with pytest.raises(RuntimeError, match="Model compatibility settings exist"):
            command.downgrade(config, "mcp_server_catalog")
    finally:
        engine.dispose()


def test_audit_history_index_preserves_events_during_upgrade_and_downgrade(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'audit-history.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "model_compatibility")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO security_audit_events
                    (id, request_id, bindings_json, action, route, method, status_code, created_at)
                VALUES ('event', 'request', '{}', 'access_denied', '/api/workspaces', 'GET', 403, 1000)
            """))
        command.upgrade(config, "security_audit_history")
        indexes = {index["name"]: index for index in inspect(engine).get_indexes("security_audit_events")}
        assert indexes["ix_security_audit_workspace_history"]["column_names"] == ["workspace_id", "created_at", "id"]
        command.downgrade(config, "model_compatibility")
        assert "ix_security_audit_workspace_history" not in {
            index["name"] for index in inspect(engine).get_indexes("security_audit_events")
        }
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT id FROM security_audit_events")) == "event"
    finally:
        engine.dispose()


def test_task_return_consultation_migration_refuses_data_loss(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'return-migration.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "task_interaction_scope_fk")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO mission_task_consultations "
                "(id, task_id, collaboration_id, workspace_id, mission_id, state, "
                "delegation_return_id, created_at) VALUES "
                "('consult-1', 'task-1', 'request-1', 'workspace-1', 'mission-1', "
                "'waiting', 'return-1', CURRENT_TIMESTAMP)"))
        with pytest.raises(RuntimeError, match="child returns"):
            command.downgrade(config, "model_unknown_closures")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT delegation_return_id FROM "
                "mission_task_consultations WHERE id='consult-1'")).scalar_one() == "return-1"
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "task_interaction_scope_fk"
    finally:
        engine.dispose()


def test_task_return_scope_migration_rejects_mismatched_parent_before_ddl(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'return-scope-migration.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "task_return_consultations")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO mission_task_delegation_returns "
                "(collaboration_id, workspace_id, mission_id, parent_task_id, child_task_id, "
                "child_owner_agent_id, child_review_version, evidence_ref_id, evidence_sha256, "
                "receipt_sha256, created_at) VALUES "
                "('return-one', 'workspace-one', 'mission-one', 'parent-one', 'child-one', "
                "'agent-one', 1, 'evidence-one', :sha, :sha, CURRENT_TIMESTAMP)"),
                {"sha": "a" * 64})
            connection.execute(text("INSERT INTO mission_task_consultations "
                "(id, task_id, collaboration_id, delegation_return_id, workspace_id, "
                "mission_id, state, created_at) VALUES "
                "('consult-one', 'wrong-parent', 'request-one', 'return-one', "
                "'workspace-one', 'mission-one', 'waiting', CURRENT_TIMESTAMP)"))
        with pytest.raises(RuntimeError, match="scope audit failed"):
            command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "task_return_consultations"
        with engine.begin() as connection:
            connection.execute(text("UPDATE mission_task_consultations "
                "SET task_id='parent-one' WHERE id='consult-one'"))
        command.upgrade(config, "task_return_scope_fk")
        assert len(inspect(engine).get_table_names()) - 1 == 63
    finally:
        engine.dispose()


def test_task_dependency_scope_migration_rejects_cross_mission_before_ddl(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'dependency-scope.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "task_return_scope_fk")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            for task_id, mission_id in (("task-one", "mission-one"),
                                        ("task-two", "mission-two")):
                connection.execute(text("INSERT INTO mission_tasks "
                    "(id, workspace_id, mission_id, task_key, title, expected_result, "
                    "state, attempts, version, created_at, updated_at) VALUES "
                    "(:id, 'workspace-one', :mission, :id, 'Task', 'Result', "
                    "'pending', 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                    {"id": task_id, "mission": mission_id})
            connection.execute(text("INSERT INTO mission_task_dependencies "
                "(id, workspace_id, mission_id, task_id, prerequisite_id) VALUES "
                "('dependency-one', 'workspace-one', 'mission-one', 'task-one', 'task-two')"))
        with pytest.raises(RuntimeError, match="dependency scope audit failed"):
            command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "task_return_scope_fk"
        with engine.begin() as connection:
            connection.execute(text("UPDATE mission_tasks SET mission_id='mission-one' WHERE id='task-two'"))
        command.upgrade(config, "task_dependency_scope_fk")
        assert len(inspect(engine).get_table_names()) - 1 == 63
        assert {item["name"] for item in inspect(engine).get_foreign_keys("mission_task_dependencies")} >= {
            "fk_dependency_task_scope", "fk_dependency_prerequisite_scope"}
        with pytest.raises(RuntimeError, match="Task dependencies exist"):
            command.downgrade(config, "task_return_scope_fk")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "task_dependency_scope_fk"
    finally:
        engine.dispose()


def test_task_interaction_scope_migration_rejects_cross_mission_before_ddl(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'interaction-scope.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "task_dependency_scope_fk")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            for task_id, mission_id in (("parent-one", "mission-one"),
                                        ("child-one", "mission-two")):
                connection.execute(text("INSERT INTO mission_tasks "
                    "(id, workspace_id, mission_id, task_key, title, expected_result, "
                    "state, attempts, version, created_at, updated_at) VALUES "
                    "(:id, 'workspace-one', :mission, :id, 'Task', 'Result', "
                    "'pending', 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                    {"id": task_id, "mission": mission_id})
            connection.execute(text("INSERT INTO mission_task_interactions "
                "(collaboration_id, task_id, child_task_id, workspace_id, mission_id, "
                "expected_owner_agent_id, state, created_at) VALUES "
                "('interaction-one', 'parent-one', 'child-one', 'workspace-one', "
                "'mission-one', 'agent-one', 'waiting', CURRENT_TIMESTAMP)"))
        with pytest.raises(RuntimeError, match="interaction scope audit failed"):
            command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "task_dependency_scope_fk"
        with engine.begin() as connection:
            connection.execute(text("UPDATE mission_tasks SET mission_id='mission-one' WHERE id='child-one'"))
            connection.execute(text("INSERT INTO mission_task_delegation_returns "
                "(collaboration_id, workspace_id, mission_id, parent_task_id, child_task_id, "
                "child_owner_agent_id, child_review_version, evidence_ref_id, evidence_sha256, "
                "receipt_sha256, created_at) VALUES "
                "('interaction-one', 'workspace-one', 'mission-one', 'wrong-parent', 'child-one', "
                "'agent-one', 1, 'evidence-one', :sha, :sha, CURRENT_TIMESTAMP)"),
                {"sha": "a" * 64})
        with pytest.raises(RuntimeError, match="interaction scope audit failed"):
            command.upgrade(config, "head")
        with engine.begin() as connection:
            connection.execute(text("UPDATE mission_task_delegation_returns "
                "SET parent_task_id='parent-one' WHERE collaboration_id='interaction-one'"))
        command.upgrade(config, "task_interaction_scope_fk")
        assert len(inspect(engine).get_table_names()) - 1 == 63
        assert {item["name"] for item in inspect(engine).get_foreign_keys("mission_task_interactions")} >= {
            "fk_task_interaction_parent_scope", "fk_task_interaction_child_scope"}
        assert {item["name"] for item in inspect(engine).get_foreign_keys("mission_task_delegation_returns")} >= {
            "fk_task_return_parent_task_scope", "fk_task_return_child_task_scope"}
        with pytest.raises(RuntimeError, match="Task interactions exist"):
            command.downgrade(config, "task_dependency_scope_fk")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "task_interaction_scope_fk"
    finally:
        engine.dispose()


def test_task_title_migration_preserves_data_and_refuses_unsafe_downgrade(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'upgrade.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "ux_evidence")
    engine = create_engine(database_url)
    with pytest.raises(RuntimeError, match="Database"):
        verify_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO mission_tasks (id, workspace_id, mission_id, plan_sha256, task_key, title, expected_result, state, attempts, version, created_at, updated_at) VALUES (:id, :wid, :mid, :sha, :task_key, :title, :result, :state, 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                           {"id": "old", "wid": "w", "mid": "m", "sha": "a" * 64, "task_key": "old", "title": "old title", "result": "result", "state": "pending"})
    command.upgrade(config, "task_title_length")
    with engine.begin() as connection:
        assert connection.execute(text("SELECT title FROM mission_tasks WHERE id = 'old'")).scalar_one() == "old title"
        connection.execute(text("INSERT INTO mission_tasks (id, workspace_id, mission_id, plan_sha256, task_key, title, expected_result, state, attempts, version, created_at, updated_at) VALUES (:id, :wid, :mid, :sha, :task_key, :title, :result, :state, 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                           {"id": "new", "wid": "w", "mid": "m", "sha": "a" * 64, "task_key": "new", "title": "Y" * 400, "result": "result", "state": "pending"})
    with pytest.raises(RuntimeError, match="longer than 160"):
        command.downgrade(config, "ux_evidence")
    with engine.begin() as connection:
        assert connection.execute(text("SELECT title FROM mission_tasks WHERE id = 'new'")).scalar_one() == "Y" * 400
        connection.execute(text("DELETE FROM mission_tasks WHERE id = 'new'"))
    command.downgrade(config, "ux_evidence")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title FROM mission_tasks WHERE id = 'old'")).scalar_one() == "old title"
    engine.dispose()


def test_manual_task_migration_rejects_downgrade_with_standalone_records(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'manual-upgrade.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "manual_task_foundation")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO mission_tasks (id, workspace_id, mission_id, plan_sha256, request_key, task_key, title, expected_result, state, attempts, version, created_at, updated_at) VALUES ('one', 'w', NULL, NULL, 'request', 'manual-one', 'A task', 'An expected result', 'pending', 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
    with pytest.raises(RuntimeError, match="standalone tasks"):
        command.downgrade(config, "task_title_length")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title FROM mission_tasks WHERE id='one'")).scalar_one() == "A task"
    engine.dispose()


def test_manual_task_digest_migration_backfills_without_losing_original_data(tmp_path, monkeypatch):
    from agentic_company.manual_tasks import request_digest
    database_url = f"sqlite:///{tmp_path / 'manual-digest.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "manual_task_foundation")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO workspaces (id,name,description,blueprint_id,created_at) "
            "VALUES ('w','Synthetic workspace','','blank',CURRENT_TIMESTAMP)"))
        connection.execute(text("INSERT INTO mission_tasks (id, workspace_id, mission_id, plan_sha256, request_key, task_key, title, expected_result, state, attempts, version, created_at, updated_at) VALUES ('one', 'w', NULL, NULL, 'request', 'manual-one', :title, :result, 'pending', 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                           {"title": "Review the item", "result": "A clear result"})
    command.upgrade(config, "manual_task_request_digest")
    with pytest.raises(RuntimeError, match="request identity"):
        command.downgrade(config, "manual_task_foundation")
    command.upgrade(config, "head")
    with engine.connect() as connection:
        row = connection.execute(text("SELECT title, expected_result, request_sha256 FROM mission_tasks WHERE id='one'")).one()
        assert row[0] == "Review the item" and row[1] == "A clear result"
        assert row[2] == request_digest(row[0], row[1], None)
    with pytest.raises(RuntimeError, match="application data exists"):
        command.downgrade(config, "manual_task_foundation")
    engine.dispose()


@pytest.mark.parametrize('start,reason', [('private_conversations','conversations or messages'),
                                         ('head','application data exists')])
def test_conversation_migration_refuses_to_drop_orphaned_messages(tmp_path, monkeypatch, start, reason):
    database_url = f"sqlite:///{tmp_path / 'conversation-upgrade.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, start)
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO conversation_messages (id, workspace_id, conversation_id, request_key, sequence, author_principal_id, content, created_at) VALUES ('one','w','missing','request',1,'owner','message',CURRENT_TIMESTAMP)"))
    with pytest.raises(RuntimeError, match=reason):
        command.downgrade(config, "manual_task_request_digest")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT content FROM conversation_messages WHERE id='one'")).scalar_one() == "message"
    engine.dispose()
