#!/usr/bin/env python3
"""Explicit local/private-server operations; host Python uses only the stdlib."""

from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import hashlib
from getpass import getpass
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from agentic_company.secrets import SERVER_SECRET_NAMES
from agentic_company.storage_ops import validate_archive
from agentic_company.db_role_config import DB_ROLE_FILES, validated_role_urls
from agentic_company.worker_inventory import KINDS, WORKER_SERVICES, WORKER_INVENTORY_VERSION
from local_db_role_secrets import prepare_runtime_copy, verify_runtime_copy
from server_watch_delivery import send_watch_status, watch_delivery
from restore_authority import (marker_digest, marker_path, read_marker, require_review,
                               restore_authority_sql, revision_number)

SHA = re.compile(r"^[0-9a-f]{40}$")
PROJECT = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
BACKUP_FILES = {"database.dump", "workspaces.tar.gz"}
MIN_WORKSPACE_BYTES = 4 * 1024 ** 3
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")


@contextmanager
def operation_lock(root: Path, project: str):
    import fcntl
    directory = root / ".local"
    directory.mkdir(exist_ok=True, mode=0o700)
    descriptor = os.open(directory / ("deploy-" + project + ".lock"),
                         os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("Invalid deployment operation lock")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another operation owns this deployment; wait for it to finish") from None
        yield
    finally:
        os.close(descriptor)


def read_env(path: Path) -> dict[str, str]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Initialize a regular private env file first")
    if path.stat().st_mode & 0o077:
        raise ValueError("The deployment env file must be owner-only (mode 0600)")
    values = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise ValueError("Use KEY=value lines in the private env file")
        if key in values:
            raise ValueError("Duplicate env keys are not allowed")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if "$" in value or "\x00" in value:
            raise ValueError("Deployment env values must be literal, without interpolation")
        values[key] = value
    return values


def write_private(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(content)


def replace_watch_snapshot(path: Path, report: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            json.dump(report, temporary, indent=2)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
            os.replace(temporary_path, path)
        finally:
            temporary_path.unlink(missing_ok=True)


def replace_private_secret(path: Path, value: str) -> None:
    if not value or len(value) > 8192 or any(char in value for char in "\r\n") or value in {"REPLACE_ME", "NOT_CONFIGURED"}:
        raise ValueError("Provide a non-empty real secret as a single line")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
        raise ValueError("Secret destination must be a private regular file without links")
    descriptor, name = tempfile.mkstemp(prefix=".secret-update-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w") as stream:
            current = os.fstat(stream.fileno())
            if (current.st_uid, current.st_gid) != (info.st_uid, info.st_gid):
                os.fchown(stream.fileno(), info.st_uid, info.st_gid)
            os.fchmod(stream.fileno(), 0o600)
            stream.write(value + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def validate_db_role_urls(directory: Path) -> None:
    """Reject wrong users, reused credentials and unexpected DB targets before Compose."""
    validated_role_urls(directory)


def source_revision(root=ROOT) -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


def local_git_checkout(root: Path) -> bool:
    try:
        top = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=root, text=True,
                                      stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return False
    return Path(top).resolve() == root.resolve()


def local_build_revision(root=ROOT) -> str:
    """Only stamp an exact SHA when the Local checkout matches that commit."""
    if not local_git_checkout(root):
        return "unreleased"
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True)
    return "unreleased" if dirty.strip() else source_revision(root)


def initialize(mode: str, env_path: Path, root=ROOT) -> None:
    template = root / "examples" / f"{mode}.env.example"
    if mode == "local":
        if not env_path.exists():
            write_private(env_path, template.read_text())
    else:
        directory = root / ".local/server/secrets"
        if directory.is_symlink():
            raise ValueError("Use a dedicated real secret directory")
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        existing = [directory / name for name in SERVER_SECRET_NAMES if (directory / name).exists()]
        if existing and len(existing) != len(SERVER_SECRET_NAMES):
            raise ValueError("Partial secret set found; recover it explicitly rather than rotating credentials")
        if any(path.is_symlink() for path in existing):
            raise ValueError("Secret files cannot be symlinks")
        if not existing:
            password = secrets.token_hex(32)
            contents = {"db_password": password,
                        "database_url": f"postgresql+psycopg://agentic_company:{password}@db:5432/agentic_company",
                        "oidc_client_secret": "REPLACE_ME", "planner_api_key": "NOT_CONFIGURED",
                        "collab_api_key": "NOT_CONFIGURED", "patch_api_key": "NOT_CONFIGURED"}
            for name, value in contents.items():
                write_private(directory / name, value + "\n")
        if not env_path.exists():
            text = template.read_text().replace("SET_BY_INIT_FROM_GIT", source_revision(root))
            write_private(env_path, text)
    (root / ".local/git-secrets").mkdir(parents=True, exist_ok=True, mode=0o700)
    print(f"Private {mode} configuration initialized; existing files were preserved.")


class Deployment:
    def __init__(self, mode: str, env_path: Path, root=ROOT, *, observe_only=False):
        self.mode, self.root, self.env_path = mode, root, Path(os.path.abspath(env_path))
        self.values = read_env(self.env_path)
        self.project = self.values.get("COMPOSE_PROJECT_NAME", "")
        if not PROJECT.fullmatch(self.project):
            raise ValueError("Set an explicit lower-case COMPOSE_PROJECT_NAME")
        compose_file = "compose.server.yml" if mode == "server" else "compose.yml"
        self.argv = ["docker", "compose", "--project-directory", str(root), "--env-file", str(self.env_path),
                     "-p", self.project, "-f", str(root / compose_file)]
        role_source = self.values.get("AGENTIC_COMPANY_LOCAL_DB_ROLE_SOURCE_DIR")
        role_runtime = self.values.get("AGENTIC_COMPANY_LOCAL_DB_ROLE_RUNTIME_DIR")
        if mode == "local" and bool(role_source) != bool(role_runtime):
            raise ValueError("Configure both Local DB role directories or neither")
        self.local_role_source = Path(role_source) if mode == "local" and role_source else None
        self.local_role_runtime = Path(role_runtime) if mode == "local" and role_runtime else None
        if self.local_role_source is not None:
            validate_db_role_urls(self.local_role_source)
            self.argv.extend(["-f", str(root / "compose.db-roles-local.yml")])
        if self.values.get("AGENTIC_COMPANY_WOO_SECRETS_PATH"):
            catalog_dir = Path(self.values["AGENTIC_COMPANY_WOO_SECRETS_PATH"])
            if (not catalog_dir.is_absolute() or os.path.realpath(catalog_dir) != str(catalog_dir) or
                    not catalog_dir.is_dir() or catalog_dir.stat().st_mode & 0o077):
                raise ValueError("WooCommerce secret path must be an existing private directory")
            self.argv.extend(["-f", str(root / "compose.woocommerce.yml")])
        if self.values.get("AGENTIC_COMPANY_WOO_AGENT_SECRETS_PATH"):
            agent_catalog_dir = Path(self.values["AGENTIC_COMPANY_WOO_AGENT_SECRETS_PATH"])
            if (not agent_catalog_dir.is_absolute() or os.path.realpath(agent_catalog_dir) != str(agent_catalog_dir)
                    or not agent_catalog_dir.is_dir() or agent_catalog_dir.stat().st_mode & 0o077
                    or agent_catalog_dir == Path(self.values.get("AGENTIC_COMPANY_WOO_SECRETS_PATH", ""))):
                raise ValueError("Agent catalog credentials require a separate existing private directory")
            self.argv.extend(["-f", str(root / "compose.woocommerce-agent.yml")])
        self.server_role_source = None
        if mode == "server" and self.values.get("AGENTIC_COMPANY_DB_ROLE_SECRETS_DIR"):
            directory = Path(self.values["AGENTIC_COMPANY_DB_ROLE_SECRETS_DIR"])
            if not observe_only:
                validate_db_role_urls(directory)
                if directory.stat().st_uid != os.geteuid() or any(
                        (directory / name).stat().st_uid != os.geteuid()
                        or stat.S_IMODE((directory / name).stat().st_mode) != 0o600
                        for name in DB_ROLE_FILES):
                    raise ValueError("Use operator-owned DB role sources with mode 0600")
            self.server_role_source = directory
            self.argv.extend(["-f", str(root / "compose.db-roles.yml")])
        # Apply after both role overlays so Compose preserves their !reset.
        if self.values.get("AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH"):
            key_path = Path(self.values["AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH"])
            if (not key_path.is_absolute() or os.path.realpath(key_path) != str(key_path) or
                    not key_path.is_file() or key_path.stat().st_nlink != 1 or
                    key_path.stat().st_mode & 0o077):
                raise ValueError("Provider master key path must be an existing private regular file")
            self.argv.extend(["-f", str(root / "compose.model-registry.yml")])
        if self.values.get("AGENTIC_COMPANY_SKILL_TRUST_PATH"):
            trust_path = Path(self.values["AGENTIC_COMPANY_SKILL_TRUST_PATH"])
            if (not trust_path.is_absolute() or os.path.realpath(trust_path) != str(trust_path) or
                    not trust_path.is_file() or trust_path.stat().st_nlink != 1 or
                    trust_path.stat().st_mode & 0o077):
                raise ValueError("Skill trust path must be an existing private regular file")
            self.argv.extend(["-f", str(root / "compose.skill-trust.yml")])
        # The selected env file is authoritative; stale host Compose/Agentic Company
        # variables must not silently select another project or credential set.
        self.environment = {key: value for key, value in os.environ.items()
                            if not key.startswith(("AGENTIC_COMPANY_", "COMPOSE_"))}

    def compose(self, *args, capture=False, input_text=None, stdin=None, stdout=None, check=True, timeout=None):
        return subprocess.run(self.argv + list(args), cwd=self.root, env=self.environment,
                              check=check, text=capture or input_text is not None,
                              input=input_text, stdin=stdin,
                              stdout=subprocess.PIPE if capture else stdout, timeout=timeout)

    def configuration(self) -> dict:
        return json.loads(self.compose("--profile", "ops", "config", "--format", "json", capture=True).stdout)

    def runtime_services(self) -> list[str]:
        return [name for name, service in self.configuration()["services"].items() if not service.get("profiles")]

    def writers(self) -> list[str]:
        return [name for name in self.runtime_services() if name != "db"]

    def services_with_status(self, *statuses: str) -> list[str]:
        filters = [item for status in statuses for item in ("--status", status)]
        return self.compose("ps", "--all", *filters, "--services", capture=True).stdout.split()

    def basic_checks(self, *, source_check=True) -> None:
        if not shutil.which("docker"):
            raise ValueError("Install Docker Engine and the Compose v2 plugin first")
        version = self.compose("version", "--short", capture=True).stdout.strip().lstrip("v")
        match = re.match(r"(\d+)\.(\d+)", version)
        if not match or tuple(map(int, match.groups())) < (2, 24):
            raise ValueError("Docker Compose 2.24+ is required")
        subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], check=True,
                       stdout=subprocess.DEVNULL, env=self.environment)
        self.require_local_context()
        if self.local_role_source is not None:
            verify_runtime_copy(self.local_role_source, self.local_role_runtime)
        if shutil.disk_usage(self.root).free < MIN_WORKSPACE_BYTES:
            raise ValueError("At least 4 GiB free workspace disk is required; inspect Docker storage separately")
        self.compose("config", "--quiet")
        if self.mode == "server":
            release = self.values.get("AGENTIC_COMPANY_RELEASE", "")
            if not SHA.fullmatch(release):
                raise ValueError("AGENTIC_COMPANY_RELEASE must be the full approved 40-character Git revision")
            if source_check:
                if source_revision(self.root) != release:
                    raise ValueError("Update AGENTIC_COMPANY_RELEASE to the checked-out source revision")
                dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=self.root, text=True)
                if dirty.strip():
                    raise ValueError("Server builds require a clean Git checkout")
            for key in ("AGENTIC_COMPANY_PUBLIC_URL", "AGENTIC_COMPANY_OIDC_ISSUER", "AGENTIC_COMPANY_OIDC_ADMIN_SUBJECTS"):
                value = self.values.get(key, "")
                if not value or "example.com" in value or "REPLACE" in value:
                    raise ValueError("Replace the example server identity configuration")

    def require_local_context(self):
        endpoint = subprocess.check_output(["docker", "context", "inspect", "--format",
                                            "{{.Endpoints.docker.Host}}"], text=True, env=self.environment, timeout=10).strip()
        if os.getenv("DOCKER_HOST") or not endpoint.startswith(("unix://", "npipe://")):
            raise ValueError("Run these file/volume operations on a local Docker context on the target host")

    def standalone_migrate(self):
        self.doctor()
        if any(name != "db" for name in self.services_with_status("running", "restarting", "paused")):
            raise ValueError("Stop application services before standalone migration; use server-upgrade for version changes")
        self.migrate()

    def server_roles(self, *, prepare=False):
        source = self.server_role_source
        if source is not None:
            self.require_local_context()
            operation = prepare_runtime_copy if prepare else verify_runtime_copy
            operation(source, source / "runtime")

    def provision_permissions(self):
        self.server_roles(prepare=True)
        self.compose("run", "--rm", "--no-deps", "-T", "secrets-init")

    def doctor(self):
        self.basic_checks()
        if self.mode == "server":
            self.server_roles()
            secret_dir = self.secret_directory()
            for name in SERVER_SECRET_NAMES:
                info = (secret_dir / name).lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != 10001 or info.st_nlink != 1:
                    raise ValueError("Provision regular UID 10001 mode 0600 secrets; run server-permissions")
            self.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "api",
                         "-m", "agentic_company.deploy_check", "config")
        print(f"{self.mode} preflight: PASS (runtime/provider acceptance is separate)")

    def secret_directory(self) -> Path:
        path = Path(self.values.get("AGENTIC_COMPANY_SERVER_SECRETS_DIR", ".local/server/secrets"))
        return path if path.is_absolute() else self.root / path

    def build(self):
        self.basic_checks()
        self.compose("build", "api", "web")

    def verify_prebuilt_images(self):
        self.basic_checks()
        services = self.configuration()["services"]
        for service in ("api", "web"):
            expected = self.values.get(f"AGENTIC_COMPANY_PREBUILT_{service.upper()}_IMAGE_ID", "")
            if not IMAGE_ID.fullmatch(expected):
                raise ValueError(f"An approved prebuilt {service} image ID is required")
            fmt = '{"image":{{json .Id}},"revision":{{json (index .Config.Labels "org.opencontainers.image.revision")}}}'
            result = subprocess.check_output(["docker", "image", "inspect", "--format", fmt, services[service]["image"]],
                                             text=True, env=self.environment, timeout=15)
            if json.loads(result) != {"image": expected, "revision": self.values["AGENTIC_COMPANY_RELEASE"]}:
                raise ValueError(f"Prebuilt {service} image does not match the approved image ID and source revision")

    def install(self, *, prebuilt=False):
        """One guarded path for initial installation of an already configured host."""
        if prebuilt:
            self.verify_prebuilt_images()
        else:
            self.build()
        self.provision_permissions()
        self.up()
        self.smoke()

    def migrate(self):
        self.compose("up", "-d", "--wait", "db")
        if any(name != "db" for name in self.services_with_status("running", "restarting", "paused")):
            current = self.compose("run", "--rm", "--no-deps", "-T", "migrate",
                                   "python", "-m", "agentic_company.deploy_check", "schema", check=False)
            if current.returncode != 0:
                raise ValueError("Stop application services before applying a pending server migration")
            return
        self.compose("run", "--rm", "--no-deps", "-T", "migrate")

    def api_revision(self) -> tuple[str, str | None]:
        container = self.compose("ps", "-aq", "api", capture=True).stdout.strip()
        if not container:
            return self.values["AGENTIC_COMPANY_RELEASE"], None
        revision = subprocess.check_output(["docker", "inspect", "--format",
            '{{ index .Config.Labels "org.opencontainers.image.revision" }}', container], text=True,
            env=self.environment).strip()
        image = subprocess.check_output(["docker", "inspect", "--format", "{{.Image}}", container],
                                        text=True, env=self.environment).strip()
        if not SHA.fullmatch(revision):
            raise ValueError("Existing API lacks source provenance; use the documented legacy recovery procedure")
        return revision, image

    def up(self, *, upgrading=False):
        if self.mode == "server":
            require_review(self.root, self.project)
        if self.mode == "local":
            self.basic_checks()
            self.compose("build", "--build-arg", "AGENTIC_COMPANY_REVISION=" + local_build_revision(self.root))
            if self.local_role_source is not None:
                self.compose("up", "-d", "--wait", "db")
                active = self.services_with_status("running", "restarting", "paused")
                if any(name != "db" for name in active):
                    current = self.compose("run", "--rm", "--no-deps", "-T", "db-role-ops",
                                           "python", "-m", "agentic_company.deploy_check", "schema", check=False)
                    if current.returncode != 0:
                        raise ValueError("Stop the Local application services before upgrading the database schema")
                else:
                    self.compose("run", "--rm", "--no-deps", "-T", "db-role-ops", "alembic", "upgrade", "head")
                self.compose("run", "--rm", "--no-deps", "-T", "db-role-ops",
                             "python", "-m", "agentic_company.checkpoint_schema", "provision")
                self.compose("run", "--rm", "--no-deps", "-T", "db-role-ops")
            self.compose("up", "--no-build", "-d", "--wait")
            return
        self.doctor()
        revision, _ = self.api_revision()
        if not upgrading and revision != self.values["AGENTIC_COMPANY_RELEASE"]:
            raise ValueError("Use the guarded server-upgrade command when changing an existing deployment")
        self.migrate()
        self.compose("up", "-d", "--no-build", "--wait", *self.runtime_services())

    def smoke(self, *, quiet=False):
        port = self.values.get("AGENTIC_COMPANY_SERVER_PORT", "8080") if self.mode == "server" else self.values.get("AGENTIC_COMPANY_API_PORT", "8000")
        if not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise ValueError("Invalid local health-check port")
        base = "http://127.0.0.1:" + port
        local = build_opener(ProxyHandler({}))
        def get(path, *, origin=base):
            try:
                with local.open(origin + path, timeout=10) as response:
                    return response.status, response.read(1024 * 1024)
            except HTTPError as exc:
                return exc.code, b""
        assert get("/api/health")[0] == 200, "API health failed"
        status, data = get("/api/auth/session")
        session = json.loads(data)
        assert status == 200 and session["mode"] == ("oidc" if self.mode == "server" else "local"), "Unexpected identity mode"
        if self.mode == "server":
            assert not session["authenticated"], "Anonymous client unexpectedly authenticated"
            assert get("/api/workspaces")[0] == 401, "Workspace API must reject anonymous requests"
            assert get("/healthz")[0] == 200, "Web health failed"
            assert b"<html" in get("/")[1].lower(), "Static Web is unavailable"
        else:
            web_port = self.values.get("AGENTIC_COMPANY_WEB_PORT", "5173")
            if not web_port.isdecimal() or not 1 <= int(web_port) <= 65535:
                raise ValueError("Invalid local Web port")
            web = "http://127.0.0.1:" + web_port
            assert b"<html" in get("/", origin=web)[1].lower(), "Local Web page unavailable"
            assert get("/api/health", origin=web)[0] == 200, "Local Web API proxy failed"
        if not quiet:
            print("Read-only HTTP smoke: PASS; live IdP/model and human acceptance remain separate")

    def identity_check(self, destination: Path | None):
        if self.mode != "server":
            raise ValueError("Identity probes are server-only")
        self.doctor()
        revision, image = self.api_revision()
        if image is None or revision != self.values["AGENTIC_COMPANY_RELEASE"]:
            raise ValueError("Start and verify the exact deployed revision before identity probes")
        result = self.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "api",
                              "-m", "agentic_company.identity_preflight", "--revision", revision,
                              capture=True, check=False)
        try:
            report = json.loads(result.stdout)
            if (not isinstance(report, dict) or report.get("format") != 1
                    or report.get("full_identity_acceptance") is not False):
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError("Identity probe did not return a valid sanitized report") from None
        # Only persist fields from the packaged checker; never capture container logs.
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = destination or self.root / ".local/acceptance" / (self.project + "-" + stamp + "-" + secrets.token_hex(3) + ".json")
        write_private(path, json.dumps(report, indent=2) + "\n")
        print(f"Identity preflight report: {path}")
        if result.returncode or report.get("status") != "PRECHECKS_PASS":
            raise ValueError("Identity preflight blocked; read named checks in the private report")
        print("Identity prechecks passed; browser/roles/revocation acceptance remains NOT RUN")

    def runtime_snapshot(self):
        """Observe this deployment without logging configuration or credentials."""
        if self.mode != "server":
            raise ValueError("Runtime reports are server-only")
        checks, images, observations, resources, work = [], {}, [], {}, {}
        def check(name, function):
            try:
                function()
                checks.append({"name": name, "status": "PASS"})
                return True
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, AssertionError, URLError):
                checks.append({"name": name, "status": "BLOCKED"})
                return False
        def workspace_capacity():
            free = shutil.disk_usage(self.root).free
            resources["workspace_free_bytes"] = free
            resources["workspace_min_free_bytes"] = MIN_WORKSPACE_BYTES
            if free < MIN_WORKSPACE_BYTES:
                raise ValueError("Workspace disk is below the deployment headroom")
        def containers():
            raw = self.compose("ps", "--all", "--format", "json", capture=True, timeout=15).stdout.strip()
            rows = json.loads(raw) if raw.startswith("[") else [json.loads(line) for line in raw.splitlines()]
            by_service = {row["Service"]: row for row in rows}
            for name in self.runtime_services():
                row = by_service[name]
                if row["State"] != "running" or row.get("Health", "") not in {"", "healthy"}:
                    raise ValueError("Service is not healthy")
                fmt = '{"image":{{json .Image}},"revision":{{json (index .Config.Labels "org.opencontainers.image.revision")}}}'
                data = json.loads(subprocess.check_output(["docker", "inspect", "--format", fmt, row["ID"]],
                                  text=True, env=self.environment, timeout=10))
                if not IMAGE_ID.fullmatch(data["image"]):
                    raise ValueError("Image identity unavailable")
                images[name] = {"image_id": data["image"]}
                if name != "db":
                    images[name]["source_revision"] = data["revision"]
                    expected_image = self.values.get(f"AGENTIC_COMPANY_PREBUILT_{'WEB' if name == 'web' else 'API'}_IMAGE_ID")
                    if (data["revision"] != self.values["AGENTIC_COMPANY_RELEASE"] or
                            (expected_image and expected_image != data["image"])):
                        raise ValueError("Runtime source differs")
        schema_probe = {"outcome": "NOT_RUN", "deadline_seconds": 15}

        def schema():
            # Never serialize a subprocess exception, command, output or environment.
            start = time.monotonic_ns()
            try:
                self.compose("exec", "-T", "api", "python", "-m", "agentic_company.deploy_check",
                             "ready", capture=True, timeout=schema_probe["deadline_seconds"])
            except subprocess.TimeoutExpired:
                schema_probe["outcome"] = "TIMEOUT"
                raise
            except subprocess.CalledProcessError as exc:
                schema_probe.update(outcome="NONZERO_EXIT", exit_code=exc.returncode)
                raise
            except OSError:
                schema_probe["outcome"] = "OS_ERROR"
                raise
            except (ValueError, KeyError, TypeError, subprocess.SubprocessError, AssertionError):
                schema_probe["outcome"] = "CHECK_ERROR"
                raise
            else:
                schema_probe["outcome"] = "PASS"
            finally:
                schema_probe["elapsed_ms"] = (time.monotonic_ns() - start) // 1_000_000

        def workers():
            nonlocal observations
            code = (
                "import json,time; from sqlalchemy import select; "
                "from agentic_company.db import make_session_factory; from agentic_company.secrets import database_url; "
                "from agentic_company.ux_models import WorkerObservationRow; "
                "from agentic_company.worker_observation import KINDS,observation_state; "
                "e,f=make_session_factory(database_url()); s=f(); "
                "rows={r.kind:r for r in s.scalars(select(WorkerObservationRow))}; "
                "print(json.dumps([{'kind':k,'state':observation_state(rows.get(k),time.time()),"
                "'model_configuration':rows[k].model_configuration if k in rows else 'unknown'} for k in KINDS])); "
                "s.close(); e.dispose()"
            )
            observations = json.loads(self.compose("exec", "-T", "api", "python", "-c", code, capture=True, timeout=15).stdout)
            expected = set(KINDS)
            if (not set(WORKER_SERVICES).issubset(self.runtime_services()) or
                    len(observations) != len(expected) or
                    {row["kind"] for row in observations} != expected or
                    any(row["state"] != "observed_recently" for row in observations)):
                raise ValueError("Worker inventory mismatch or missing/stale process observations")
        def queue_progress():
            raw = self.compose("exec", "-T", "api", "python", "-m", "agentic_company.runtime_work_status",
                               capture=True, timeout=15).stdout
            result = json.loads(raw)
            limit = int(self.values.get("AGENTIC_COMPANY_QUEUE_ALERT_SECONDS", "300"))
            if limit < 1:
                raise ValueError("Queue alert seconds must be positive")
            stalled = [row["kind"] for row in result["queues"] if row["oldest_age_seconds"] is not None
                       and row["oldest_age_seconds"] >= limit]
            work.update(result, queue_alert_seconds=limit, stalled_queues=stalled)
            if stalled:
                raise ValueError("Work has remained queued beyond the alert threshold")
        def lease_progress():
            if "stalled_leases" not in work or work["stalled_leases"]:
                raise ValueError("Lease observation missing or in-progress work has an expired/missing lease")
        def reservation_integrity():
            health = work.get("reservation_health")
            required = ("invalid_settlement", "active_missing_reservation", "active_invalid_reservation", "terminal_with_reservation",
                        "workspace_counter_drift", "project_counter_drift")
            if (not isinstance(health, dict) or any(type(health.get(key)) is not int
                                                    or health[key] != 0 for key in required)):
                raise ValueError("Reservation accounting observation unavailable or inconsistent")
        check("workspace_disk_headroom", workspace_capacity)
        if check("local_docker_context", self.require_local_context):
            check("containers_and_source_images", containers)
            check("schema_parity", schema)
            check("http_and_anonymous_denial", lambda: self.smoke(quiet=True))
            check("worker_process_observations", workers)
            check("queue_progress", queue_progress)
            check("lease_progress", lease_progress)
            check("reservation_integrity", reservation_integrity)
        passed = all(row["status"] == "PASS" for row in checks)
        return {"format": 1, "created_at": datetime.now(timezone.utc).isoformat(),
                "source_revision": self.values.get("AGENTIC_COMPANY_RELEASE"),
                "status": "RUNTIME_CHECKS_PASS" if passed else "BLOCKED", "checks": checks,
                "images": images, "workers": observations, "worker_inventory_version": WORKER_INVENTORY_VERSION,
                "resources": resources, "work": work, "schema_probe": schema_probe, "release_ready": False,
                "real_identity_acceptance": "NOT_RUN", "real_model_uat": "NOT_RUN"}

    def runtime_report(self, destination: Path | None):
        report = self.runtime_snapshot()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = destination or self.root / ".local/acceptance" / ("runtime-" + stamp + "-" + secrets.token_hex(3) + ".json")
        write_private(path, json.dumps(report, indent=2) + "\n")
        print(f"Private runtime report: {path}")
        if report["status"] == "BLOCKED":
            raise ValueError("Runtime checks blocked; inspect named checks in the private report")

    def watch(self):
        """Publish health transitions to the journal and keep one private snapshot."""
        if self.mode != "server":
            raise ValueError("Runtime watch is server-only")
        with operation_lock(self.root, self.project + "-watch"):
            directory = self.root / ".local" / "acceptance" / ("watch-" + self.project)
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            info = directory.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError("Runtime watch directory must be private and owned by the operator")
            latest = directory / "latest.json"
            previous = []
            pending_before = False
            previous_delivery = None
            if latest.exists() or latest.is_symlink():
                info = latest.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                        or info.st_mode & 0o077 or info.st_size > 65536):
                    raise ValueError("Runtime watch snapshot must be a bounded private regular file")
                try:
                    stored = json.loads(latest.read_text())
                    previous = sorted(row["name"] for row in stored["checks"] if row["status"] == "BLOCKED")
                    pending_before = stored.get("watch_model_reservations_pending", False) is True
                    previous_delivery = stored.get("watch_delivery")
                except (ValueError, KeyError, TypeError):
                    raise ValueError("Runtime watch snapshot is malformed") from None
            report = self.runtime_snapshot()
            blocked = sorted(row["name"] for row in report["checks"] if row["status"] == "BLOCKED")
            pending = report.get("work", {}).get("unknown_runs_with_reservation")
            report["watch_model_reservations_pending"] = pending_before if pending is None else pending > 0
            receiver = self.values.get("AGENTIC_COMPANY_ALERT_WEBHOOK_URL")
            delivery = None
            delivery_error = None
            if receiver:
                try:
                    delivery = watch_delivery(receiver, self.project, report, blocked, previous_delivery)
                    report["watch_delivery"] = delivery
                except ValueError as error:
                    delivery_error = error
                    if previous_delivery is not None:
                        report["watch_delivery"] = previous_delivery
            replace_watch_snapshot(latest, report)
            if blocked != previous:
                event = "AGENTIC_COMPANY_RUNTIME_ALERT" if blocked else "AGENTIC_COMPANY_RUNTIME_RECOVERED"
                print(json.dumps({"event": event, "project": self.project, "created_at": report["created_at"],
                                  "blocked_checks": blocked}), flush=True)
            if pending is not None and (pending > 0) != pending_before:
                event = "AGENTIC_COMPANY_MODEL_RESERVATIONS_NEED_REVIEW" if pending else "AGENTIC_COMPANY_MODEL_RESERVATIONS_RECONCILED"
                print(json.dumps({"event": event, "project": self.project, "created_at": report["created_at"],
                                  "unknown_runs_with_reservation": pending}), flush=True)
            if delivery_error is not None:
                raise delivery_error
            if delivery is not None and not delivery["delivered"]:
                if not send_watch_status(receiver, delivery["payload"]):
                    print(json.dumps({"event": "AGENTIC_COMPANY_ALERT_DELIVERY_PENDING", "project": self.project,
                                      "event_id": delivery["payload"]["event_id"]}), file=sys.stderr, flush=True)
                    return False
                delivery["delivered"] = True
                replace_watch_snapshot(latest, report)
            return not blocked

    def model_check(self, destination: Path | None, service: str, confirm: str):
        if self.mode != "server" or confirm != "SEND_MODEL_PROBE":
            raise ValueError("A provider probe may incur cost; use CONFIRM=SEND_MODEL_PROBE explicitly")
        kinds = {"planner-worker": "planner", "advisory-worker": "advisor", "patch-model-worker": "patch"}
        if service not in kinds:
            raise ValueError("Select exactly one model worker with SERVICE")
        if destination is not None and (destination.exists() or destination.is_symlink()):
            raise ValueError("Choose a new private report path before requesting a paid probe")
        self.doctor()
        revision, image = self.api_revision()
        if image is None or revision != self.values["AGENTIC_COMPANY_RELEASE"]:
            raise ValueError("Start the exact configured server revision before model probes")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = destination or self.root / ".local/acceptance" / ("model-" + kinds[service] + "-" + stamp + "-" + secrets.token_hex(3) + ".json")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        report = {"format": 1, "kind": kinds[service], "source_revision": revision,
                  "status": "PROBE_STARTED", "release_ready": False, "workspace_data_sent": False,
                  "full_model_uat": False}
        # Reserve evidence before a potentially paid call. Keep the same private
        # descriptor open, so another operation cannot replace or overwrite it.
        with open_private_binary(path) as output:
            output.write((json.dumps(report) + "\n").encode())
            output.flush(); os.fsync(output.fileno())
            try:
                # Only this worker's key is mounted; no source or Docker socket.
                result = self.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", service,
                    "-m", "agentic_company.model_preflight", "--kind", kinds[service], "--confirm", confirm,
                    capture=True, check=False)
                value = json.loads(result.stdout)
                if (not isinstance(value, dict) or value.get("format") != 1
                        or value.get("kind") != kinds[service] or value.get("release_ready") is not False
                        or value.get("workspace_data_sent") is not False or value.get("full_model_uat") is not False
                        or value.get("status") not in {"PROBE_PASS", "BLOCKED"}
                        or result.returncode not in {0, 2}
                        or (value["status"] == "PROBE_PASS") != (result.returncode == 0)):
                    raise ValueError()
                report = {**value, "source_revision": revision}
            except (OSError, subprocess.SubprocessError, ValueError, TypeError):
                report.update(status="OUTCOME_UNKNOWN", error_code="MODEL_PROBE_OUTCOME_UNKNOWN")
                raise ValueError("Model probe outcome unknown; inspect the report before any new paid request") from None
            finally:
                output.seek(0)
                output.write((json.dumps(report, indent=2) + "\n").encode())
                output.truncate(); output.flush(); os.fsync(output.fileno())
        print(f"Private model probe report: {path}")
        if result.returncode or report["status"] != "PROBE_PASS":
            raise ValueError("Model probe blocked; inspect the named code in the private report")

    def backup(self, destination: Path | None, *, keep_stopped=False) -> Path:
        if self.mode != "server":
            raise ValueError("Managed backups are for server mode; local volumes remain intact on down")
        revision, image = self.api_revision()
        writers = set(self.writers())
        if writers.intersection(self.services_with_status("paused")):
            raise ValueError("Unpause or stop paused application services before taking a backup")
        resume = [name for name in self.services_with_status("running", "restarting") if name in writers]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        directory = destination or self.root / ".local/backups" / (stamp + "-" + secrets.token_hex(3))
        directory = directory.resolve()
        if directory.exists():
            raise ValueError("Backup destination must be a new directory")
        directory.mkdir(parents=True, mode=0o700)
        try:
            if resume:
                self.compose("stop", *resume)
            self.compose("up", "-d", "--wait", "db")
            for filename, args in (
                ("database.dump", ("exec", "-T", "db", "pg_dump", "-U", "agentic_company", "-d", "agentic_company", "-Fc")),
                ("workspaces.tar.gz", ("run", "--rm", "--no-deps", "-T", "archive", "backup")),
            ):
                with open_private_binary(directory / filename) as output:
                    self.compose(*args, stdout=output)
            revision_query = "SELECT version_num FROM alembic_version ORDER BY version_num"
            db_revision = self.compose("exec", "-T", "db", "psql", "-U", "agentic_company", "-d", "agentic_company",
                                        "-Atc", revision_query, capture=True).stdout.strip()
            manifest = {"format": 1, "created_at": datetime.now(timezone.utc).isoformat(),
                        "project": self.project, "runtime_revision": revision, "api_image_id": image,
                        "tooling_revision": source_revision(self.root), "database_revision": db_revision,
                        "files": {name: file_digest(directory / name) for name in sorted(BACKUP_FILES)}}
            write_private(directory / "manifest.json", json.dumps(manifest, indent=2) + "\n")
            validate_backup(directory)
            print(f"Quiesced backup ready: {directory}")
            return directory
        finally:
            if resume and not keep_stopped:
                self.compose("start", *resume)

    def restore(self, directory: Path, confirm: str):
        if self.mode != "server" or confirm != "RESTORE_EMPTY":
            raise ValueError("Server restore requires CONFIRM=RESTORE_EMPTY")
        directory = directory.resolve()
        if ":" in str(directory):
            raise ValueError("Restore paths cannot contain a colon")
        manifest = validate_backup(directory)
        self.server_roles()
        if manifest["runtime_revision"] != self.values.get("AGENTIC_COMPANY_RELEASE"):
            raise ValueError("Restore using the source/images from the backup runtime revision")
        if any(name != "db" for name in self.services_with_status("running", "restarting", "paused")):
            raise ValueError("Stop every application service before restoring")
        self.compose("up", "-d", "--wait", "db")
        tables = self.compose("exec", "-T", "db", "psql", "-U", "agentic_company", "-d", "agentic_company", "-Atc",
                              "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'", capture=True).stdout.strip()
        if tables != "0":
            raise ValueError("Restore requires a fresh empty database; use a new Compose project")
        self.compose("run", "--rm", "--no-deps", "-T", "archive", "empty")
        revision = manifest.get("database_revision")
        revision_number(revision)
        marker = {"schema_version": 1, "project": self.project, "state": "restoring",
                  "runtime_revision": manifest["runtime_revision"], "database_revision": revision,
                  "backup_manifest_sha256": file_digest(directory / "manifest.json")}
        # Create the private fence before writing either restored volume.
        # A partial restore must remain blocked, not accidentally start writers.
        path = marker_path(self.root, self.project)
        write_private(path, json.dumps(marker, sort_keys=True) + "\n")
        with path.open("rb") as marker_file:
            os.fsync(marker_file.fileno())
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        with (directory / "database.dump").open("rb") as source:
            self.compose("exec", "-T", "db", "pg_restore", "--exit-on-error", "--single-transaction", "--no-owner", "--no-acl",
                         "-U", "agentic_company", "-d", "agentic_company", stdin=source)
        with (directory / "workspaces.tar.gz").open("rb") as source:
            self.compose("run", "--rm", "--no-deps", "-T", "archive", "restore-stdin", stdin=source)
        self.compose("exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1",
                     "-U", "agentic_company", "-d", "agentic_company", "-f", "-",
                     input_text=restore_authority_sql(revision))
        marker["state"] = "awaiting_review"
        replace_watch_snapshot(path, marker)
        print("Restore finished with application services stopped and transient authority revoked.")
        print("Review current identity grants, provider keys, work/unknown effects, routine consent and backup integrity offline.")
        print("After actual review, use server restore-review --confirm REVIEW_RESTORED_" + marker_digest(marker))

    def restore_review(self, confirm: str):
        if self.mode != "server":
            raise ValueError("Restore review is server-only")
        self.require_local_context()
        marker = read_marker(self.root, self.project)
        if marker is None or marker["state"] != "awaiting_review":
            raise ValueError("No complete restore is awaiting review")
        if confirm != "REVIEW_RESTORED_" + marker_digest(marker):
            raise ValueError("Explicit confirmation must bind the exact restored backup review marker")
        if marker["runtime_revision"] != self.values.get("AGENTIC_COMPANY_RELEASE"):
            raise ValueError("Review using the exact restored source and images")
        if any(name != "db" for name in self.services_with_status("running", "restarting", "paused")):
            raise ValueError("Keep all application services stopped for restore review")
        if self.values.get("AGENTIC_COMPANY_ROUTINE_SCHEDULER_ENABLED", "false") != "false":
            raise ValueError("Disable automatic routine admission before restore review")
        # Reapply only idempotent revocation of restored transient authority.
        # This also rechecks the exact database schema. Never change manual
        # memberships, immutable evidence or queued/unknown Run accounting.
        self.compose("exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1",
                     "-U", "agentic_company", "-d", "agentic_company", "-f", "-",
                     input_text=restore_authority_sql(marker["database_revision"]))
        marker["state"] = "reviewed"
        marker["reviewed_at"] = datetime.now(timezone.utc).isoformat()
        replace_watch_snapshot(marker_path(self.root, self.project), marker)
        print("Operator review acknowledgement recorded. This is not live identity or release acceptance.")

    def upgrade(self, confirm: str, destination: Path | None):
        if self.mode != "server" or confirm != "UPGRADE_PRIVATE_SERVER":
            raise ValueError("Upgrade requires CONFIRM=UPGRADE_PRIVATE_SERVER")
        require_review(self.root, self.project)
        self.build()
        self.doctor()
        backup = self.backup(destination, keep_stopped=True)
        try:
            self.up(upgrading=True)
            self.smoke()
        except Exception:
            self.compose("stop", *self.writers())
            print(f"Upgrade failed; application stays stopped. Recovery snapshot: {backup}", file=sys.stderr)
            raise


def open_private_binary(path: Path):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb")


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_backup(directory: Path) -> dict:
    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink() or manifest_path.stat().st_size > 65536:
        raise ValueError("Invalid backup manifest")
    manifest = json.loads(manifest_path.read_text())
    if (not isinstance(manifest, dict) or manifest.get("format") != 1
            or not isinstance(manifest.get("files"), dict) or set(manifest["files"]) != BACKUP_FILES
            or not isinstance(manifest.get("runtime_revision"), str)
            or not SHA.fullmatch(manifest["runtime_revision"])):
        raise ValueError("Unsupported backup format or source revision")
    for name, expected in manifest["files"].items():
        path = directory / name
        if (not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected)
                or path.is_symlink() or not path.is_file() or path.stat().st_size == 0 or file_digest(path) != expected):
            raise ValueError("Backup checksum/identity mismatch")
    with (directory / "database.dump").open("rb") as stream:
        if stream.read(5) != b"PGDMP":
            raise ValueError("Database backup must be a PostgreSQL custom-format dump")
    with tempfile.TemporaryDirectory() as target:
        validate_archive(directory / "workspaces.tar.gz", Path(target))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("local", "server"))
    parser.add_argument("action", choices=("init", "config", "doctor", "build", "install", "permissions", "role-prepare", "up", "down",
                                           "stop", "restart", "recreate", "set-secret", "status", "logs", "health", "smoke", "identity-check", "model-check", "report", "migrate", "backup",
                                           "validate-backup", "restore", "restore-review", "upgrade", "watch"))
    parser.add_argument("--prebuilt", action="store_true")
    parser.add_argument("--env-file", type=Path, default=Path(os.environ["ENV_FILE"]) if os.getenv("ENV_FILE") else None)
    parser.add_argument("--backup", type=Path, default=Path(os.environ["BACKUP"]) if os.getenv("BACKUP") else None)
    parser.add_argument("--report", type=Path, default=Path(os.environ["REPORT"]) if os.getenv("REPORT") else None)
    parser.add_argument("--confirm", default=os.getenv("CONFIRM", ""))
    parser.add_argument("--service", default=os.getenv("SERVICE", ""))
    parser.add_argument("--secret", default=os.getenv("SECRET", ""))
    args = parser.parse_args()
    if args.prebuilt and (args.mode, args.action) != ("server", "install"):
        parser.error("--prebuilt is available only for server install")
    if sys.version_info < (3, 12):
        print("Deployment tooling requires Python 3.12+", file=sys.stderr)
        return 2
    os.umask(0o077)
    env_path = args.env_file or ROOT / ".local" / f"{args.mode}.env"
    try:
        if args.action == "init":
            initialize(args.mode, env_path)
            return 0
        deployment = Deployment(args.mode, env_path, observe_only=args.action in {"watch", "report", "status", "stop", "down"})
        mutating = args.action in {"build", "install", "permissions", "role-prepare", "up", "down", "stop", "restart", "recreate", "set-secret", "model-check", "migrate", "backup", "restore", "restore-review", "upgrade"}
        scope = operation_lock(deployment.root, deployment.project) if mutating else nullcontext()
        with scope:
            if args.mode == "server" and args.action in {"up", "install", "restart", "recreate", "upgrade", "model-check", "backup"}:
                require_review(deployment.root, deployment.project)
            if args.action in {"permissions", "backup", "restore"}:
                deployment.require_local_context()
            if args.action == "validate-backup":
                if not args.backup:
                    parser.error("--backup is required")
                validate_backup(args.backup.resolve())
                print("Backup checksums and archive safety: PASS; a restore rehearsal is still required")
            elif args.action == "config": deployment.compose("config", "--quiet")
            elif args.action == "doctor": deployment.doctor()
            elif args.action == "build": deployment.build()
            elif args.action == "install":
                if args.mode != "server": raise ValueError("Install is server-only")
                deployment.install(prebuilt=args.prebuilt)
            elif args.action == "permissions":
                if args.mode != "server": raise ValueError("Permissions provisioning is server-only")
                deployment.provision_permissions()
            elif args.action == "role-prepare":
                if args.mode != "local" or deployment.local_role_source is None:
                    raise ValueError("Configure the opt-in Local DB role directories first")
                deployment.require_local_context()
                prepare_runtime_copy(deployment.local_role_source, deployment.local_role_runtime)
                print("Local DB role runtime files prepared and verified without showing credentials")
            elif args.action == "up": deployment.up()
            elif args.action == "down": deployment.compose("down", "--remove-orphans")
            elif args.action == "stop": deployment.compose("stop", *deployment.writers())
            elif args.action == "restart":
                if args.service and args.service not in deployment.runtime_services():
                    raise ValueError("Unknown runtime service")
                deployment.server_roles()
                deployment.compose("restart", *([args.service] if args.service else deployment.writers()))
            elif args.action == "recreate":
                if args.mode != "server" or args.service not in deployment.writers():
                    raise ValueError("Select one application service for recreation")
                deployment.doctor()
                if deployment.api_revision()[0] != deployment.values["AGENTIC_COMPANY_RELEASE"]:
                    raise ValueError("Use server-upgrade to change the source/image revision")
                deployment.compose("up", "-d", "--no-build", "--no-deps", "--force-recreate", "--wait", args.service)
            elif args.action == "set-secret":
                if args.mode != "server" or args.secret not in {"oidc_client_secret", "planner_api_key", "collab_api_key", "patch_api_key"}:
                    raise ValueError("Select one OIDC/model secret; database rotation follows the operations runbook")
                if not sys.stdin.isatty():
                    raise ValueError("Secret entry requires an interactive terminal; use your secret manager for automation")
                replace_private_secret(deployment.secret_directory() / args.secret, getpass("Secret value (hidden): "))
                print("Private secret updated; recreate the affected service to refresh its bind mount.")
            elif args.action == "status": deployment.compose("ps", "--all")
            elif args.action == "logs":
                if args.service and args.service not in deployment.configuration()["services"]:
                    raise ValueError("Unknown service")
                deployment.compose("logs", "--tail", "100", *([args.service] if args.service else []))
            elif args.action in {"health", "smoke"}: deployment.smoke()
            elif args.action == "identity-check": deployment.identity_check(args.report)
            elif args.action == "report": deployment.runtime_report(args.report)
            elif args.action == "watch": return 0 if deployment.watch() else 1
            elif args.action == "model-check": deployment.model_check(args.report, args.service, args.confirm)
            elif args.action == "migrate":
                if args.mode != "server": raise ValueError("Use explicit migrations only in server mode")
                deployment.standalone_migrate()
            elif args.action == "backup": deployment.backup(args.backup)
            elif args.action == "restore":
                if not args.backup: parser.error("--backup is required")
                deployment.restore(args.backup, args.confirm)
            elif args.action == "restore-review": deployment.restore_review(args.confirm)
            elif args.action == "upgrade": deployment.upgrade(args.confirm, args.backup)
        return 0
    except (ValueError, OSError, subprocess.SubprocessError, AssertionError, URLError, tarfile.TarError) as exc:
        if isinstance(exc, subprocess.SubprocessError):
            print("Deployment command failed; inspect the specific Docker/service diagnostics above.", file=sys.stderr)
        else:
            print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
