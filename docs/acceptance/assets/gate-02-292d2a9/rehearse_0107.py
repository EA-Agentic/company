"""Rehearse revision 0107 in isolated databases with synthetic rows."""
import hashlib
import json
import os
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table, create_engine, event, inspect, text

from agentic_company.checkpoint_schema import provision
from agentic_company.db_role_config import DB_ROLE_FILES
from agentic_company.db_role_provision import provision_roles
from agentic_company.migration_check import verify_schema
from ci_postgres_roles import database

PREVIOUS = "call_context_manifest"
TARGET = "mission_contracts_and_documents"
RECORDS = (
    "mission_document_reviews", "mission_document_outputs",
    "mission_criterion_evidence", "mission_contract_revisions",
)
INDEXES = (
    "ix_document_review_history", "ix_document_output_history",
    "ix_criterion_evidence_lookup", "ix_mission_contract_history",
)
CHECKS = []


def connect(url):
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine


def insert(connection, table, **values):
    connection.execute(Table(table, MetaData(), autoload_with=connection).insert(), values)


def workspace(connection, now):
    insert(connection, "workspaces", id="workspace", name="Migration fixture",
           description="", blueprint_id="blank", created_at=now)


def populate(engine, now):
    h = hashlib.sha256(b"proof").hexdigest()
    ws = dict(workspace_id="workspace", created_at=now)
    mission = dict(**ws, mission_id="mission")
    with engine.begin() as conn:
        insert(conn, "missions", **ws, id="mission", objective="Verify revision preservation",
               state="draft", attempts=0, updated_at=now)
        insert(conn, "organization_agents", **ws, id="agent", name="Fixture", role="Writer",
               capabilities_json="[]", skill_ids_json="[]", enabled=True, version=1)
        insert(conn, "conversations", **ws, id="conversation", owner_principal_id="author",
               request_key="conversation-key", title="Fixture", next_sequence=2)
        insert(conn, "conversation_messages", **ws, id="message", conversation_id="conversation",
               request_key="message-key", sequence=1, author_principal_id="author", content="proof")
        insert(conn, "conversation_turns", **ws, id="turn", conversation_id="conversation",
               message_id="message", request_key="turn-key", state="completed", blocked_reason="")
        insert(conn, "model_runs", **ws, id="run", request_key="run-key", agent_id="agent",
               budget_microusd=1, config_snapshot_json="{}", state="completed", version=1)
        insert(conn, "managed_artifacts", **ws, id="artifact", owner_principal_id="author",
               request_key="artifact-key", filename="proof.txt", media_type="text/plain",
               visibility="private", status="active", size_bytes=5, sha256=h, content=b"proof")
        insert(conn, "mission_contract_revisions", **mission, id="contract", original_request="proof",
               revision=1, request_key="contract-key", source_plan_sha256=h, contract_sha256=h,
               contract_json="{}", change_summary="", state="draft", created_by="author")
        insert(conn, "mission_criterion_evidence", **mission, id="evidence", contract_revision=1,
               criterion_id="proof", request_key="evidence-key", evidence_type="artifact",
               evidence_ref_id="artifact", evidence_sha256=h, verdict="available", actor="author")
        insert(conn, "mission_document_outputs", **mission, id="output", conversation_id="conversation",
               turn_id="turn", run_id="run", artifact_id="artifact", request_key="output-key", revision=1,
               title="Proof", filename="proof.txt", media_type="text/plain", content_sha256=h,
               size_bytes=5, source_refs_json="[]", created_by="author")
        insert(conn, "mission_document_reviews", **ws, id="review", output_id="output",
               review_version=1, request_key="review-key", expected_revision=1, artifact_sha256=h,
               reviewer="reviewer", decision="request_changes", feedback="Check exact bytes")


def foreign_keys(engine, table):
    # Use SQLite's catalog directly for composite foreign keys quoted by Alembic.
    if engine.dialect.name == "sqlite":
        groups = {}
        with engine.connect() as conn:
            for number, _, target, column, referred, *_ in conn.execute(
                text("SELECT * FROM pragma_foreign_key_list(:table) ORDER BY id, seq"), {"table": table}
            ):
                row = groups.setdefault(number, dict(referred_table=target, constrained_columns=[], referred_columns=[]))
                row["constrained_columns"].append(column)
                row["referred_columns"].append(referred)
        return list(groups.values())
    return inspect(engine).get_foreign_keys(table)


def run(url):
    config = Config("apps/api/alembic.ini")
    engine = connect(url)
    mode = engine.dialect.name
    now = datetime.now(timezone.utc)
    with patch.dict(os.environ, {"DATABASE_URL": url}):
        command.upgrade(config, PREVIOUS)
        command.upgrade(config, TARGET)
        command.downgrade(config, PREVIOUS)
        assert not set(RECORDS).intersection(inspect(engine).get_table_names())
        CHECKS.append(f"{mode}/empty-0107-round-trip")

        with engine.begin() as conn:
            workspace(conn, now)
        command.upgrade(config, TARGET)
        verifier = inspect(engine)
        for table, index, fk_count in zip(RECORDS, INDEXES, (1, 6, 2, 1), strict=True):
            keys = foreign_keys(engine, table)
            assert len(keys) == fk_count
            assert all(key["constrained_columns"][0] == "workspace_id" for key in keys)
            assert index in {item["name"] for item in verifier.get_indexes(table)}
        for table in ("mission_tasks", "mission_task_dispatches"):
            assert {"contract_revision", "contract_sha256"} <= {c["name"] for c in verifier.get_columns(table)}
            pins = [fk for fk in foreign_keys(engine, table) if fk["referred_table"] == "mission_contract_revisions"]
            assert len(pins) == 1
            assert pins[0]["constrained_columns"] == ["workspace_id", "mission_id", "contract_revision"]
            assert pins[0]["referred_columns"] == ["workspace_id", "mission_id", "revision"]
        CHECKS.append(f"{mode}/scoped-keys-indexes-and-pins")

        populate(engine, now)
        for table in RECORDS:
            try:
                command.downgrade(config, PREVIOUS)
            except RuntimeError as error:
                assert str(error) == f"Cannot discard recorded {table}"
            else:
                raise AssertionError(f"Undetected downgrade over recorded {table}")
            with engine.begin() as conn:
                assert conn.scalar(text(f"SELECT count(*) FROM {table}")) == 1
                conn.execute(text(f"DELETE FROM {table}"))
            CHECKS.append(f"{mode}/downgrade-preserves-{table}")
        command.downgrade(config, PREVIOUS)
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT name FROM workspaces WHERE id='workspace'")) == "Migration fixture"
        CHECKS.append(f"{mode}/populated-0107-round-trip")
        command.upgrade(config, "head")
        verify_schema(engine)
        CHECKS.append(f"{mode}/upgrade-to-current-head")
    engine.dispose()


def grants(owner, port):
    provision(owner)
    urls = {
        role: f"postgresql+psycopg://{role}:{secrets.token_urlsafe(32)}@127.0.0.1:{port}/agentic_company"
        for role in DB_ROLE_FILES.values()
    }
    provision_roles(owner, urls, Path("scripts/db_role_grants.sql"))
    engine = connect(owner)
    with engine.connect() as conn:
        for role in urls:
            for table in RECORDS:
                for privilege in ("INSERT", "UPDATE", "DELETE"):
                    actual = conn.scalar(text("SELECT has_table_privilege(:r,:t,:p)"),
                                         dict(r=role, t=table, p=privilege))
                    assert actual is (role == "agentic_company_api"), (role, table, privilege)
    engine.dispose()
    CHECKS.append("postgresql/0107-business-writes-api-only")


def main():
    with tempfile.TemporaryDirectory() as root:
        run("sqlite:///" + str(Path(root) / "migration.db"))
    with database() as (owner, port):
        run(owner)
        grants(owner, port)
    Path(sys.argv[1]).write_text(json.dumps(CHECKS, indent=2) + "\n")
    print(f"{len(CHECKS)} passed")


if __name__ == "__main__":
    main()
