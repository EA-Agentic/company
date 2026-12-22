"""Private-server configuration, migration readiness and secret-file provisioning."""

import argparse
import os
from pathlib import Path
import stat
import sys

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from agentic_company.oidc import SecuritySettings
from agentic_company.secrets import SERVER_SECRET_NAMES, database_url
from agentic_company.db import make_session_factory


def check_configuration() -> None:
    settings = SecuritySettings.from_env()
    if settings.mode != "oidc" or os.getenv("AGENTIC_COMPANY_DB_BOOTSTRAP") != "false":
        raise RuntimeError("Server mode requires OIDC and AGENTIC_COMPANY_DB_BOOTSTRAP=false")
    if settings.client_secret in {"REPLACE_ME", "NOT_CONFIGURED"}:
        raise RuntimeError("Provision a real OIDC client secret before startup")
    if any("example.com" in value or "REPLACE" in value for value in
           (settings.issuer, settings.public_url, *settings.admin_subjects)):
        raise RuntimeError("Replace example identity settings before startup")
    url = make_url(database_url())
    if url.drivername != "postgresql+psycopg" or not url.host or not url.password:
        raise RuntimeError("Server requires an explicit PostgreSQL psycopg URL with credentials")


def check_database() -> None:
    from agentic_company.migration_check import verify_critical_scope_constraints, verify_schema
    config_path = os.getenv("AGENTIC_COMPANY_ALEMBIC_CONFIG", "alembic.ini")
    expected = set(ScriptDirectory.from_config(Config(config_path)).get_heads())
    engine, _ = make_session_factory(database_url(), expected_role=os.getenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE"))
    try:
        with engine.connect() as connection:
            actual = set(MigrationContext.configure(connection).get_current_heads())
        if not expected or actual != expected:
            raise RuntimeError("Database revision differs from packaged migrations; run the migration service")
        verify_schema(engine)
        with engine.connect() as connection:
            verify_critical_scope_constraints(connection)
    except SQLAlchemyError:
        raise RuntimeError("Database readiness failed; inspect database availability and migration status") from None
    finally:
        engine.dispose()


def fix_secret_permissions(directory: Path, names=SERVER_SECRET_NAMES) -> None:
    if directory.is_symlink() or not directory.is_dir():
        raise RuntimeError("Secret root must be a dedicated real directory")
    for name in names:
        path = directory / name
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise RuntimeError("Secret files must be regular files without hard links")
            os.fchown(fd, 10001, 10001)
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("config", "ready", "schema", "permissions"))
    args = parser.parse_args()
    try:
        if args.action == "permissions":
            fix_secret_permissions(Path("/bootstrap-secrets"))
        elif args.action == "schema":
            check_database()
        else:
            check_configuration()
            if args.action == "ready":
                check_database()
        print(f"Deployment {args.action}: PASS")
        return 0
    except (RuntimeError, OSError, ValueError):
        # Configuration/driver exceptions may contain credentials: never print them.
        print("Deployment check failed; verify private files, OIDC configuration and database migration status.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
