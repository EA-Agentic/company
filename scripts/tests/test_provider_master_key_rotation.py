"""Offline credential rotation checks. Never dispatch provider calls or commit fixture rows."""
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from agentic_company.db import ModelConnectionRow, WorkspaceRow
from agentic_company.model_connections import ConnectionFields, read_bound_envelope, seal

spec = spec_from_file_location(
    "provider_rotation", Path(__file__).resolve().parents[1] / "rotate_provider_master_key.py"
)
rotation = module_from_spec(spec)
spec.loader.exec_module(rotation)


def test_rotation_key_files_canonical_private_and_not_links(tmp_path):
    key = tmp_path / "key"
    fixture = Fernet.generate_key()
    key.write_bytes(fixture + b"\r\n")
    key.chmod(0o600)
    assert rotation.key_file(key, os.geteuid()) == fixture
    with pytest.raises(ValueError):
        rotation.key_file(key, os.geteuid() + 1)
    key.chmod(0o644)
    with pytest.raises(ValueError):
        rotation.key_file(key, os.geteuid())
    key.chmod(0o400)
    symlink = tmp_path / "link"
    symlink.symlink_to(key)
    with pytest.raises(ValueError):
        rotation.key_file(symlink, os.geteuid())
    symlink.unlink()
    os.link(key, symlink)
    with pytest.raises(ValueError):
        rotation.key_file(key, os.geteuid())
    symlink.unlink()
    key.chmod(0o600)
    for malformed in (fixture + b"\n\n", fixture + b"X", fixture[:-1], b"invalid"):
        key.write_bytes(malformed)
        with pytest.raises(ValueError):
            rotation.key_file(key, os.geteuid())


def test_rotation_rejects_non_postgresql_target():
    engine = create_engine("sqlite://")
    try:
        with engine.connect() as conn, pytest.raises(ValueError, match="requires PostgreSQL"):
            rotation.rotate(conn, Fernet.generate_key(), Fernet.generate_key(),
                            revision="unused", expected_count=0, apply=True)
    finally:
        engine.dispose()


@pytest.fixture
def isolated_rotation_engine():
    """Explicit disposable migrated owner URL only. No fallback to DATABASE_URL."""
    raw = os.getenv("AGENTIC_COMPANY_TEST_ROTATION_DB_URL")
    if not raw:
        pytest.skip("Explicit migrated isolated empty rotation PostgreSQL fixture required")
    url = make_url(raw)
    if url.drivername != "postgresql+psycopg" or url.host not in ("127.0.0.1", "::1", "localhost"):
        pytest.fail("Rotation fixture must be explicit local PostgreSQL")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as conn:
            if conn.execute(select(WorkspaceRow.__table__.c.id).limit(1)).first():
                pytest.fail("Rotation fixture must be an empty disposable workspace database")
            if conn.execute(select(ModelConnectionRow.__table__.c.id).limit(1)).first():
                pytest.fail("Rotation fixture must have no credentials")
        yield engine
    finally:
        engine.dispose()


def test_postgres_rotation_bound_atomic_and_replay(isolated_rotation_engine, monkeypatch):
    engine = isolated_rotation_engine
    old_key, new_key = Fernet.generate_key(), Fernet.generate_key()
    old_box, new_box = Fernet(old_key), Fernet(new_key)
    table = ModelConnectionRow.__table__
    with engine.connect() as conn:
        with conn.begin():
            revision = conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            conn.exec_driver_sql("LOCK TABLE model_connections IN ACCESS SHARE MODE")
            # Contention must stop before any credential can be mutated.
            with engine.connect() as contender, pytest.raises(OperationalError), contender.begin():
                rotation.rotate(contender, old_key, new_key, revision=revision,
                                expected_count=0, apply=True)
        tx = conn.begin()
        try:
            # Stop all fixture writers before creating or rotating synthetic rows.
            conn.exec_driver_sql("LOCK TABLE model_connections IN ACCESS EXCLUSIVE MODE NOWAIT")
            assert conn.execute(select(table.c.id).limit(1)).first() is None
            expected = {}
            for version in (1, 3):
                wid, cid = str(uuid4()), str(uuid4())
                conn.execute(WorkspaceRow.__table__.insert().values(
                    id=wid, name="Synthetic rotation fixture", blueprint_id="fixture"))
                payload = ConnectionFields(name="Local synthetic connection", provider_kind="openai_compatible",
                                           transport="openai_chat", base_url="https://example.invalid/v1",
                                           api_key=f"synthetic-disposable-{uuid4()}")
                envelope = seal(old_box, wid, cid, payload)
                conn.execute(table.insert().values(id=cid, workspace_id=wid, request_key=str(uuid4()),
                             name=payload.name, provider_kind=payload.provider_kind, transport=payload.transport,
                             base_url=payload.base_url, credential_envelope=envelope, version=version))
                expected[cid] = (envelope, version)

            def rotate(*, apply=False, count=2, candidate_revision=revision, prior_key=old_key):
                return rotation.rotate(conn, prior_key, new_key, revision=candidate_revision,
                                       expected_count=count, apply=apply)

            def rows():
                return {r["id"]: dict(r) for r in conn.execute(select(table)).mappings()}

            def originals():
                for cid, row in rows().items():
                    assert (row["credential_envelope"], row["version"]) == expected[cid]

            assert rotate()["database_key_state"] == "old"
            originals()
            for overrides in ({"count": 1}, {"candidate_revision": "invalid"}, {"prior_key": Fernet.generate_key()},
                              {"prior_key": new_key}):
                with pytest.raises(ValueError):
                    rotate(apply=True, **overrides)
                originals()

            first, second = sorted(expected)
            # Same valid key but the other connection's bound envelope must be rejected.
            with conn.begin_nested() as sp:
                conn.execute(update(table).where(table.c.id == second).values(
                    credential_envelope=expected[first][0]))
                with pytest.raises(ValueError, match="bound-envelope"):
                    rotate(apply=True)
                sp.rollback()
            originals()
            # Mixed valid rows imply an inconsistent cutover; fail closed.
            with conn.begin_nested() as sp:
                conn.execute(update(table).where(table.c.id == first).values(
                    credential_envelope=new_box.encrypt(old_box.decrypt(expected[first][0].encode())).decode()))
                with pytest.raises(ValueError, match="Mixed key state"):
                    rotate(apply=True)
                sp.rollback()
            originals()
            # Injection at the second newly sealed row proves the first write rolls back too.
            good_bound = rotation.bound
            with monkeypatch.context() as patch:
                def interrupted(box, row):
                    if (row.id == second and row.credential_envelope != expected[second][0]
                            and good_bound(box, row)):
                        raise ValueError("Synthetic interruption")
                    return good_bound(box, row)

                patch.setattr(rotation, "bound", interrupted)
                with pytest.raises(ValueError, match="Synthetic interruption"), conn.begin_nested():
                    rotate(apply=True)
            originals()
            result = rotate(apply=True)
            assert result["database_key_state"] == "new" and not result["key_mount_changed"]
            for cid, row in rows().items():
                assert row["version"] == expected[cid][1]
                assert bytes(row["credential_envelope"], "ascii") != expected[cid][0].encode()
                assert new_box.decrypt(row["credential_envelope"].encode()) == old_box.decrypt(expected[cid][0].encode())
                read_bound_envelope(new_box, SimpleNamespace(**row))
                assert not rotation.bound(old_box, SimpleNamespace(**row))
            before = rows()
            assert rotate()["database_key_state"] == "new"
            assert rotate(apply=True)["database_key_state"] == "new"
            assert rows() == before
        finally:
            tx.rollback()
    with engine.connect() as conn:
        assert conn.execute(select(table.c.id).limit(1)).first() is None
        assert conn.execute(select(WorkspaceRow.__table__.c.id).limit(1)).first() is None
