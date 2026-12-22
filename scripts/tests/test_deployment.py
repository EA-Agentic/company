"""Deploy topology, non-destructive operations and real archive/manifest checks."""

import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import ssl
import stat
import subprocess
import sys
from threading import Thread
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import deploy
from agentic_company.secrets import SERVER_SECRET_NAMES
from agentic_company.storage_ops import create_archive, restore_archive


def test_local_restarting_services_do_not_depend_on_non_restarting_services():
    services = yaml.safe_load((ROOT / 'compose.yml').read_text())['services']
    for root in ('db', 'api', 'web'):
        assert services[root].get('restart') == 'unless-stopped'
    for name, service in services.items():
        if service.get('restart') != 'unless-stopped':
            continue
        for dependency in service.get('depends_on', {}):
            assert services[dependency].get('restart') == 'unless-stopped', (
                f'{name} restarts without its dependency {dependency}')
    assert services['api']['depends_on']['db']['condition'] == 'service_healthy'
    assert services['web']['depends_on']['api']['condition'] == 'service_healthy'
    assert '5173/api/health' in ' '.join(services['web']['healthcheck']['test'])


def test_local_smoke_checks_browser_origin_as_well_as_direct_api(monkeypatch):
    api = "http://127.0.0.1:18000"
    web = "http://127.0.0.1:15173"
    routes = {
        api + "/api/health": b'{"status":"ok"}',
        api + "/api/auth/session": b'{"mode":"local"}',
        web + "/": b'<html><title>Agentic Company</title></html>',
        web + "/api/health": b'{"status":"ok"}',
    }

    def open_url(url, *, timeout):
        assert timeout == 10
        if url not in routes:
            raise deploy.HTTPError(url, 502, "Unreachable", {}, None)
        result = io.BytesIO(routes[url])
        result.status = 200
        return result

    monkeypatch.setattr(deploy, "build_opener", lambda *_: SimpleNamespace(open=open_url))
    instance = SimpleNamespace(mode="local", values={
        "AGENTIC_COMPANY_API_PORT": "18000", "AGENTIC_COMPANY_WEB_PORT": "15173",
    })
    deploy.Deployment.smoke(instance, quiet=True)
    routes.pop(web + "/api/health")
    with pytest.raises(AssertionError, match="Local Web API proxy failed"):
        deploy.Deployment.smoke(instance, quiet=True)


@pytest.fixture
def configured(tmp_path, monkeypatch):
    (tmp_path / "examples").mkdir()
    for mode in ("server", "local"):
        (tmp_path / "examples" / f"{mode}.env.example").write_text((ROOT / "examples" / f"{mode}.env.example").read_text())
    monkeypatch.setattr(deploy, "source_revision", lambda root=ROOT: "a" * 40)
    path = tmp_path / ".local/server.env"
    deploy.initialize("server", path, tmp_path)
    return tmp_path, path


def test_initialization_is_private_idempotent_and_not_printing_secrets(configured, capsys):
    root, env_path = configured
    directory = root / ".local/server/secrets"
    before = {name: (directory / name).read_bytes() for name in SERVER_SECRET_NAMES}
    deploy.initialize("server", env_path, root)
    assert before == {name: (directory / name).read_bytes() for name in SERVER_SECRET_NAMES}
    for name in SERVER_SECRET_NAMES:
        assert stat.S_IMODE((directory / name).stat().st_mode) == 0o600
    password = before["db_password"].decode().strip()
    assert password in before["database_url"].decode()
    assert password not in capsys.readouterr().out
    assert stat.S_IMODE(env_path.stat().st_mode) == 0o600
    (directory / "database_url").unlink()
    with pytest.raises(ValueError, match="Partial"):
        deploy.initialize("server", env_path, root)


@pytest.mark.parametrize("body", ["A=one\nA=two\n", "A=$EXPAND\n", "not an env line\n"])
def test_env_parser_rejects_ambiguous_configuration(tmp_path, body):
    path = tmp_path / "env"
    path.write_text(body)
    path.chmod(0o600)
    with pytest.raises(ValueError):
        deploy.read_env(path)


def test_deployment_rejects_symlink_and_public_env_file(configured):
    root, env_path = configured
    link = root / "linked.env"
    link.symlink_to(env_path)
    with pytest.raises(ValueError):
        deploy.Deployment("server", link, root)
    env_path.chmod(0o644)
    with pytest.raises(ValueError):
        deploy.Deployment("server", env_path, root)


@pytest.mark.parametrize("mode", ["local", "server"])
def test_provider_overlay_requires_a_private_explicit_file(tmp_path, mode):
    local = tmp_path / "local.env"
    key = tmp_path / "provider.key"
    key.write_text("fixture-only")
    key.chmod(0o600)
    local.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-local\nAGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH={key}\n")
    local.chmod(0o600)
    selected = deploy.Deployment(mode, local, tmp_path)
    assert selected.argv[-2:] == ["-f", str(tmp_path / "compose.model-registry.yml")]
    key.chmod(0o644)
    with pytest.raises(ValueError, match="private regular file"):
        deploy.Deployment(mode, local, tmp_path)
    key.chmod(0o600)
    link = tmp_path / "linked.key"
    link.symlink_to(key)
    local.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-local\nAGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH={link}\n")
    with pytest.raises(ValueError, match="private regular file"):
        deploy.Deployment(mode, local, tmp_path)


def test_woocommerce_overlay_requires_private_directory(tmp_path):
    local = tmp_path / "local.env"
    directory = tmp_path / "woo"
    directory.mkdir(mode=0o700)
    local.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-local\nAGENTIC_COMPANY_WOO_SECRETS_PATH={directory}\n")
    local.chmod(0o600)
    selected = deploy.Deployment("local", local, tmp_path)
    assert selected.argv[-2:] == ["-f", str(tmp_path / "compose.woocommerce.yml")]
    directory.chmod(0o755)
    with pytest.raises(ValueError, match="private directory"):
        deploy.Deployment("local", local, tmp_path)
    directory.chmod(0o700)
    link = tmp_path / "linked"
    link.symlink_to(directory, target_is_directory=True)
    local.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-local\nAGENTIC_COMPANY_WOO_SECRETS_PATH={link}\n")
    with pytest.raises(ValueError, match="private directory"):
        deploy.Deployment("local", local, tmp_path)


def test_agent_woocommerce_overlay_is_opt_in_and_separate(tmp_path):
    local = tmp_path / "local.env"
    human, agent = tmp_path / "human", tmp_path / "agent"
    human.mkdir(mode=0o700)
    agent.mkdir(mode=0o700)
    local.touch(mode=0o600)
    base = f"COMPOSE_PROJECT_NAME=agentic-company-local\nAGENTIC_COMPANY_WOO_SECRETS_PATH={human}\n"
    local.write_text(base + f"AGENTIC_COMPANY_WOO_AGENT_SECRETS_PATH={agent}\n")
    selection = deploy.Deployment("local", local, tmp_path)
    assert selection.argv[-2:] == ["-f", str(tmp_path / "compose.woocommerce-agent.yml")]
    local.write_text(base + f"AGENTIC_COMPANY_WOO_AGENT_SECRETS_PATH={human}\n")
    with pytest.raises(ValueError, match="separate existing private directory"):
        deploy.Deployment("local", local, tmp_path)


def test_server_role_overlay_requires_thirteen_private_url_files(tmp_path):
    env = tmp_path / "server.env"
    directory = tmp_path / "db-roles"
    directory.mkdir(mode=0o700)
    env.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-test\nAGENTIC_COMPANY_DB_ROLE_SECRETS_DIR={directory}\n")
    env.chmod(0o600)
    for name, role in deploy.DB_ROLE_FILES.items():
        path = directory / name
        path.write_text(f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
        path.chmod(0o600)
    selected = deploy.Deployment("server", env, tmp_path)
    assert selected.argv[-2:] == ["-f", str(tmp_path / "compose.db-roles.yml")]
    (directory / "model_url").chmod(0o644)
    with pytest.raises(ValueError, match="private regular file"):
        deploy.Deployment("server", env, tmp_path)
    (directory / "model_url").chmod(0o600)
    (directory / "model_url").unlink()
    (directory / "model_url").symlink_to(directory / "api_url")
    with pytest.raises(ValueError, match="private regular file"):
        deploy.Deployment("server", env, tmp_path)


def test_server_provider_mount_preserves_separate_database_roles(tmp_path):
    if subprocess.run(["docker", "compose", "version"], capture_output=True, check=False).returncode:
        pytest.skip("Docker Compose unavailable")
    roles = tmp_path / "roles"
    roles.mkdir(mode=0o700)
    for filename, role in deploy.DB_ROLE_FILES.items():
        path = roles / filename
        path.write_text(f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
        path.chmod(0o600)
    key = tmp_path / "provider.key"
    key.write_text("fixture-file")
    key.chmod(0o600)
    env = tmp_path / "server.env"
    template = (ROOT / "examples/server.env.example").read_text()
    env.write_text(template.replace("SET_BY_INIT_FROM_GIT", "a" * 40)
                   .replace("AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH=", f"AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH={key}")
                   + f"\nAGENTIC_COMPANY_DB_ROLE_SECRETS_DIR={roles}\n")
    env.chmod(0o600)
    services = deploy.Deployment("server", env, ROOT).configuration()["services"]
    mounts = {name for name, row in services.items()
              if any(item["target"] == "/run/secrets/provider_master_key" for item in row.get("volumes", []))}
    assert mounts == {"api", "chat-model-worker"}
    for name, role, secret in (("api", "agentic_company_api", "database_url_api"),
                               ("chat-model-worker", "agentic_company_model_worker", "database_url_model")):
        environment = services[name]["environment"]
        assert environment["AGENTIC_COMPANY_EXPECTED_DB_ROLE"] == role
        assert environment["DATABASE_URL_FILE"] == f"/run/secrets/{secret}"
        assert "DATABASE_URL" not in environment


def test_server_role_overlay_rejects_wrong_user_reused_password_and_target(tmp_path):
    directory = tmp_path / "db-roles"
    directory.mkdir(mode=0o700)
    env = tmp_path / "server.env"
    env.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-test\nAGENTIC_COMPANY_DB_ROLE_SECRETS_DIR={directory}\n")
    env.chmod(0o600)
    for name, role in deploy.DB_ROLE_FILES.items():
        path = directory / name
        path.write_text(f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
        path.chmod(0o600)
    assert deploy.Deployment("server", env, tmp_path).argv[-1].endswith("compose.db-roles.yml")
    model = directory / "model_url"
    original = model.read_text()
    for replacement in (
        original.replace("agentic_company_model_worker", "agentic_company_api", 1),
        original.replace("fixture-agentic_company_model_worker", "fixture-agentic_company_api", 1),
        original.replace("@db:5432/agentic_company", "@other:5432/agentic_company"),
        original.replace("@db:5432/agentic_company", "@db:5432/other"),
    ):
        model.write_text(replacement)
        with pytest.raises(ValueError, match="distinct role credential"):
            deploy.Deployment("server", env, tmp_path)
    model.write_text(original)
    assert deploy.Deployment("server", env, tmp_path).argv[-1].endswith("compose.db-roles.yml")


def test_local_role_overlay_removes_shared_credentials_and_is_opt_in(tmp_path, monkeypatch):
    source = tmp_path / "db-role-source"
    runtime = tmp_path / "db-role-runtime"
    source.mkdir(mode=0o700)
    runtime.mkdir(mode=0o711)
    for name, role in deploy.DB_ROLE_FILES.items():
        for directory in (source, runtime):
            path = directory / name
            path.write_text(f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
            path.chmod(0o600)
    key = tmp_path / "provider.key"
    key.write_text("fixture-key")
    key.chmod(0o600)
    env = tmp_path / "local.env"
    env.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-fixture\n"
                   f"AGENTIC_COMPANY_LOCAL_DB_ROLE_SOURCE_DIR={source}\n"
                   f"AGENTIC_COMPANY_LOCAL_DB_ROLE_RUNTIME_DIR={runtime}\n"
                   f"AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH={key}\n")
    env.chmod(0o600)
    selected = deploy.Deployment("local", env, ROOT)
    assert selected.argv[-3].endswith("compose.db-roles-local.yml")
    assert selected.argv[-1].endswith("compose.model-registry.yml")
    if subprocess.run(["docker", "compose", "version"], capture_output=True, check=False).returncode:
        pytest.skip("Docker Compose unavailable")
    config = selected.configuration()
    services = config["services"]
    expected = {
        "api": ("database_url_api", "agentic_company_api"),
        "chat-model-worker": ("database_url_model", "agentic_company_model_worker"),
        "execution-worker": ("database_url_executor", "agentic_company_executor"),
        "worker": ("database_url_git", "agentic_company_git_worker"),
        "qa-worker": ("database_url_qa", "agentic_company_qa_worker"),
        "patch-snapshot-worker": ("database_url_snapshot", "agentic_company_snapshot_worker"),
        "task-dispatcher": ("database_url_dispatcher", "agentic_company_dispatcher"),
        "task-coordinator": ("database_url_task_coordinator", "agentic_company_task_coordinator"),
        "task-delivery-worker": ("database_url_task_delivery", "agentic_company_task_delivery"),
        "task-interaction-worker": ("database_url_interactions", "agentic_company_interactions"),
        "planner-worker": ("database_url_planner", "agentic_company_planner_worker"),
        "advisory-worker": ("database_url_advisory", "agentic_company_advisory_worker"),
        "patch-model-worker": ("database_url_patch_model", "agentic_company_patch_model_worker"),
    }
    for name, (secret, role) in expected.items():
        row = services[name]
        assert "DATABASE_URL" not in row["environment"]
        assert row["environment"]["DATABASE_URL_FILE"] == "/run/secrets/role_url"
        assert row["environment"]["AGENTIC_COMPANY_EXPECTED_DB_ROLE"] == role
        assert {item["source"] for item in row["secrets"]} == {secret}
    assert services["api"]["environment"]["AGENTIC_COMPANY_PROVIDER_MASTER_KEY_FILE"]
    assert services["chat-model-worker"]["environment"]["AGENTIC_COMPANY_PROVIDER_MASTER_KEY_FILE"]
    assert services["api"]["environment"]["AGENTIC_COMPANY_DB_BOOTSTRAP"] == "false"
    assert "db-role-ops" not in selected.runtime_services()
    assert services["db-role-ops"]["environment"]["AGENTIC_COMPANY_ROLE_URL_ROOT"] == "/run/role-secrets"
    (source / "api_url").chmod(0o644)
    with pytest.raises(ValueError, match="private regular file"):
        deploy.Deployment("local", env, ROOT)


@pytest.mark.parametrize(("running", "current"), [("db", True), ("db\napi", True), ("db\napi", False)])
def test_local_role_up_provisions_before_starting_applications(tmp_path, monkeypatch, running, current):
    source = tmp_path / "source"
    source.mkdir(mode=0o700)
    for name, role in deploy.DB_ROLE_FILES.items():
        path = source / name
        path.write_text(f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
        path.chmod(0o600)
    env = tmp_path / "local.env"
    env.write_text(f"COMPOSE_PROJECT_NAME=agentic-company-fixture\n"
                   f"AGENTIC_COMPANY_LOCAL_DB_ROLE_SOURCE_DIR={source}\n"
                   f"AGENTIC_COMPANY_LOCAL_DB_ROLE_RUNTIME_DIR={tmp_path / 'runtime'}\n")
    env.chmod(0o600)
    instance = deploy.Deployment("local", env, tmp_path)
    calls = []
    monkeypatch.setattr(instance, "basic_checks", lambda: None)
    monkeypatch.setattr(deploy, "local_build_revision", lambda root: "a" * 40)
    def compose(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout=running, returncode=0 if current else 255)
    monkeypatch.setattr(instance, "compose", compose)
    steps = [
        ("build", "--build-arg", "AGENTIC_COMPANY_REVISION=" + "a" * 40),
        ("up", "-d", "--wait", "db"),
        ("ps", "--all", "--status", "running", "--status", "restarting", "--status", "paused", "--services"),
    ]
    alembic = ("run", "--rm", "--no-deps", "-T", "db-role-ops", "alembic")
    if running == "db":
        steps.append(alembic + ("upgrade", "head"))
    else:
        steps.append(("run", "--rm", "--no-deps", "-T", "db-role-ops", "python", "-m",
                      "agentic_company.deploy_check", "schema"))
    if not current:
        with pytest.raises(ValueError, match="Stop the Local application services"):
            instance.up()
        assert calls == steps
        return
    instance.up()
    assert calls == steps + [
        ("run", "--rm", "--no-deps", "-T", "db-role-ops", "python", "-m",
         "agentic_company.checkpoint_schema", "provision"),
        ("run", "--rm", "--no-deps", "-T", "db-role-ops"),
        ("up", "--no-build", "-d", "--wait"),
    ]


def test_role_overlay_separates_database_urls_and_checks_roles():
    base = yaml.safe_load((ROOT / "compose.server.yml").read_text())
    class OverrideLoader(yaml.SafeLoader):
        pass
    OverrideLoader.add_constructor("!override", lambda loader, node: loader.construct_sequence(node))
    overlay = yaml.load((ROOT / "compose.db-roles.yml").read_text(), Loader=OverrideLoader)
    expected = {
        "api": ("database_url_api", "agentic_company_api"),
        "chat-model-worker": ("database_url_model", "agentic_company_model_worker"),
        "execution-worker": ("database_url_executor", "agentic_company_executor"),
        "worker": ("database_url_git", "agentic_company_git_worker"),
        "qa-worker": ("database_url_qa", "agentic_company_qa_worker"),
        "patch-snapshot-worker": ("database_url_snapshot", "agentic_company_snapshot_worker"),
        "task-dispatcher": ("database_url_dispatcher", "agentic_company_dispatcher"),
        "task-coordinator": ("database_url_task_coordinator", "agentic_company_task_coordinator"),
        "task-delivery-worker": ("database_url_task_delivery", "agentic_company_task_delivery"),
        "task-interaction-worker": ("database_url_interactions", "agentic_company_interactions"),
        "planner-worker": ("database_url_planner", "agentic_company_planner_worker"),
        "advisory-worker": ("database_url_advisory", "agentic_company_advisory_worker"),
        "patch-model-worker": ("database_url_patch_model", "agentic_company_patch_model_worker"),
    }
    for service, (secret, role) in expected.items():
        row = overlay["services"][service]
        assert row["environment"]["DATABASE_URL_FILE"] == "/run/secrets/" + secret
        assert row["environment"]["AGENTIC_COMPANY_EXPECTED_DB_ROLE"] == role
        assert secret in row["secrets"]
        assert "database_url" not in row["secrets"]
    assert "secrets-init" not in overlay["services"]
    assert {entry["file"].split("}/")[-1] for entry in overlay["secrets"].values()} == {
        "runtime/" + name for name in deploy.DB_ROLE_FILES}
    migration = overlay["services"]["migrate"]
    assert "python -m agentic_company.db_role_provision" in migration["command"][-1]
    assert "database_url" in migration["secrets"]
    assert len(migration["secrets"]) == len(expected) + 1
    assert migration["volumes"][0]["read_only"] is True
    assert "database_url" in base["services"]["migrate"]["secrets"]


def test_local_up_builds_every_service_from_exact_source_before_start(configured, monkeypatch):
    root, _ = configured
    local = root / ".local/local.env"
    deploy.initialize("local", local, root)
    instance = deploy.Deployment("local", local, root)
    calls = []
    monkeypatch.setattr(instance, "basic_checks", lambda: None)
    monkeypatch.setattr(deploy, "local_build_revision", lambda root: "a" * 40)
    monkeypatch.setattr(instance, "compose", lambda *args: calls.append(args))
    instance.up()
    assert calls == [
        ("build", "--build-arg", "AGENTIC_COMPANY_REVISION=" + "a" * 40),
        ("up", "--no-build", "-d", "--wait"),
    ]


def test_local_build_revision_distinguishes_archives_and_git_checkouts(tmp_path):
    assert deploy.local_build_revision(tmp_path) == "unreleased"
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    source = tmp_path / "source.txt"
    source.write_text("original\n")
    subprocess.run(["git", "add", "source.txt"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=Sample Author", "-c", "user.email=sample@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-qm", "Add sample source"], cwd=tmp_path, check=True)
    assert deploy.local_build_revision(tmp_path) == deploy.source_revision(tmp_path)
    source.write_text("changed\n")
    assert deploy.local_build_revision(tmp_path) == "unreleased"
    archive = tmp_path / "extracted"
    archive.mkdir()
    (archive / "source.txt").write_text("archive\n")
    assert deploy.local_build_revision(archive) == "unreleased"


def test_server_topology_has_only_private_web_and_scoped_secret_mounts():
    config = yaml.safe_load((ROOT / "compose.server.yml").read_text())
    services = config["services"]
    assert [name for name, row in services.items() if row.get("ports")] == ["web"]
    assert services["web"]["ports"][0].startswith("127.0.0.1:")
    assert services["web"]["build"]["target"] == "server"
    assert services["api"]["environment"]["AGENTIC_COMPANY_SECURITY_MODE"] == "oidc"
    assert services["api"]["environment"]["AGENTIC_COMPANY_DB_BOOTSTRAP"] == "false"
    assert services["api"]["environment"]["AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA"] == "${AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA:-false}"
    assert "AGENTIC_COMPANY_ENABLE_TASK_FUNCTIONAL_QA=false" in (ROOT / "examples/server.env.example").read_text()
    assert set(services["api"]["secrets"]) == {"database_url", "oidc_client_secret"}
    for name, key in [("planner-worker", "planner_api_key"), ("patch-model-worker", "patch_api_key")]:
        assert set(services[name]["secrets"]) == {"database_url", key}
    assert services["advisory-worker"]["secrets"] == ["database_url"]
    assert services["advisory-worker"]["networks"] == ["backend"]
    for name, row in services.items():
        if "tmpfs" in row:
            # Commas in a YAML flow sequence split unquoted mount options.
            # The Docker daemon needs one complete absolute mount specification.
            assert len(row["tmpfs"]) == 1
            assert row["tmpfs"][0].startswith("/tmp:")
            assert ",noexec,nosuid,size=64m" in row["tmpfs"][0]
        assert "docker.sock" not in json.dumps(row)
        assert not row.get("privileged", False)
        assert row["logging"]["options"]["max-size"] == "10m"
        if name not in {"db", "web", "secrets-init"}:
            assert row["user"] == "10001:10001" and row["read_only"]
    assert services["archive"]["network_mode"] == "none" and "secrets" not in services["archive"]
    assert services["secrets-init"]["network_mode"] == "none"
    assert len(services["secrets-init"]["volumes"]) == 1
    assert config["networks"]["backend"]["internal"] is True
    for name in ("qa-worker", "patch-snapshot-worker"):
        assert services[name]["volumes"] == ["agentic_company_workspaces:/var/lib/agentic_company:ro"]


def test_nginx_does_not_log_callback_queries_and_uses_static_spa():
    conf = (ROOT / "apps/web/nginx.conf").read_text()
    assert "$request_uri" not in conf and "log_format safe" in conf
    assert "location /api/auth/" in conf and "error_log /dev/null crit" in conf
    assert "try_files $uri /index.html" in conf
    assert "frame-ancestors 'none'" in conf


@pytest.fixture
def fake_deployment(configured, monkeypatch):
    root, env_path = configured
    instance = deploy.Deployment("server", env_path, root)
    calls = []
    workspace = root / "fixture-workspace"
    workspace.mkdir()
    (workspace / "evidence.txt").write_text("exact fixture bytes\n")
    state = {"running": "db\napi\nworker\nweb\n", "tables": "0", "fail_dump": False, "schema_ready": True}
    monkeypatch.setattr(instance, "api_revision", lambda: ("a" * 40, "sha256:fixture"))
    monkeypatch.setattr(instance, "writers", lambda: ["api", "worker", "web"])
    def compose(*args, **kwargs):
        calls.append(args)
        output = ""
        if args[0] == "ps" and "--services" in args:
            output = "".join(state.get(args[i + 1], "") for i, arg in enumerate(args) if arg == "--status")
        elif "pg_dump" in args:
            if state["fail_dump"]:
                raise subprocess.CalledProcessError(1, "fixture pg_dump")
            kwargs["stdout"].write(b"PGDMPfixture-bytes")
        elif args[-2:] == ("archive", "backup"):
            create_archive(workspace, kwargs["stdout"])
        elif "psql" in args:
            if "input_text" in kwargs:
                state["restore_authority_sql"] = kwargs["input_text"]
            output = state["tables"] if "count(*)" in args[-1] else "phase5_identity"
        return SimpleNamespace(stdout=output, returncode=int(args[-1] == "schema" and not state["schema_ready"]))
    monkeypatch.setattr(instance, "compose", compose)
    return instance, root, state, calls


def test_quiesced_backup_manifest_and_real_workspace_roundtrip(fake_deployment):
    instance, root, _, calls = fake_deployment
    directory = instance.backup(root / "snapshot")
    manifest = deploy.validate_backup(directory)
    assert manifest["runtime_revision"] == "a" * 40
    assert manifest["database_revision"] == "phase5_identity"
    assert calls.index(("stop", "api", "worker", "web")) < next(i for i, call in enumerate(calls) if "pg_dump" in call)
    assert calls[-1] == ("start", "api", "worker", "web")
    assert stat.S_IMODE((directory / "database.dump").stat().st_mode) == 0o600
    target = root / "restored-workspace"
    target.mkdir()
    restore_archive(directory / "workspaces.tar.gz", target)
    assert (target / "evidence.txt").read_bytes() == (root / "fixture-workspace/evidence.txt").read_bytes()


def test_backup_failure_has_no_completion_manifest_and_resumes_original_services(fake_deployment):
    instance, root, state, calls = fake_deployment
    state["fail_dump"] = True
    with pytest.raises(subprocess.CalledProcessError):
        instance.backup(root / "failed")
    assert not (root / "failed/manifest.json").exists()
    assert calls[-1] == ("start", "api", "worker", "web")


def test_backup_stops_restartable_writers_and_preserves_a_paused_service(fake_deployment):
    instance, root, state, calls = fake_deployment
    state["running"] = "db\napi\nweb\n"
    state["restarting"] = "worker\n"
    state["paused"] = "worker\n"
    with pytest.raises(ValueError, match="paused application services"):
        instance.backup(root / "paused")
    assert not (root / "paused").exists()
    assert not any("pg_dump" in call for call in calls)
    state["paused"] = ""
    instance.backup(root / "snapshot")
    assert calls.index(("stop", "api", "web", "worker")) < next(i for i, call in enumerate(calls) if "pg_dump" in call)


def test_tampered_backup_is_rejected_before_restore_commands(fake_deployment):
    instance, root, _, calls = fake_deployment
    directory = instance.backup(root / "snapshot")
    (directory / "database.dump").write_bytes(b"changed")
    before = len(calls)
    with pytest.raises(ValueError, match="checksum"):
        instance.restore(directory, "RESTORE_EMPTY")
    assert len(calls) == before


@pytest.mark.parametrize("condition", ["missing-confirm", "running-app", "restarting-app", "paused-app", "nonempty-db", "wrong-revision"])
def test_restore_requires_explicit_matching_empty_destination(fake_deployment, condition):
    instance, root, state, calls = fake_deployment
    directory = instance.backup(root / "snapshot")
    state["running"] = "db\n"
    confirm = "RESTORE_EMPTY"
    if condition == "missing-confirm": confirm = ""
    if condition == "running-app": state["running"] += "api\n"
    if condition == "restarting-app": state["restarting"] = "api\n"
    if condition == "paused-app": state["paused"] = "api\n"
    if condition == "nonempty-db": state["tables"] = "1"
    if condition == "wrong-revision": instance.values["AGENTIC_COMPANY_RELEASE"] = "b" * 40
    before = len(calls)
    with pytest.raises(ValueError):
        instance.restore(directory, confirm)
    assert not any("pg_restore" in call for call in calls[before:])


def test_restore_leaves_services_stopped_and_revokes_sessions(fake_deployment):
    instance, root, state, calls = fake_deployment
    directory = instance.backup(root / "snapshot")
    state["running"] = "db\n"
    before = len(calls)
    instance.restore(directory, "RESTORE_EMPTY")
    operations = calls[before:]
    assert any("pg_restore" in call for call in operations)
    authority = next(call for call in operations if "psql" in call and call[-2:] == ("-f", "-"))
    assert "ON_ERROR_STOP=1" in authority
    assert "DELETE FROM public.security_sessions;" in state["restore_authority_sql"]
    assert "DELETE FROM public.security_login_flows;" in state["restore_authority_sql"]
    assert state["restore_authority_sql"].startswith("BEGIN;")
    assert state["restore_authority_sql"].endswith("COMMIT;\n")
    marker = deploy.read_marker(root, instance.project)
    assert marker["state"] == "awaiting_review"
    assert marker["database_revision"] == "phase5_identity"
    assert not any(call[0] == "start" or call[:2] == ("up", "api") for call in operations)
    assert any(call[-2:] == ("archive", "restore-stdin") for call in operations)
    assert not any("--volume" in call for call in operations)


def test_first_install_stops_on_failed_preflight(fake_deployment, monkeypatch):
    instance, _, _, calls = fake_deployment
    monkeypatch.setattr(instance, "build", lambda: None)
    def blocked(): raise ValueError("Invalid identity configuration")
    monkeypatch.setattr(instance, "up", blocked)
    with pytest.raises(ValueError, match="identity"):
        instance.install()
    assert calls == [("run", "--rm", "--no-deps", "-T", "secrets-init")]


@pytest.mark.parametrize("healthy,queue_age,lease_count,reservation_count", [
    (True, 299, 0, 0), (True, 300, 0, 0), (False, 0, 0, 0),
    (True, 0, 1, 0), (True, 0, 0, 1),
])
def test_runtime_report_checks_live_sources_and_never_certifies_release(
    fake_deployment, monkeypatch, healthy, queue_age, lease_count, reservation_count,
):
    from agentic_company.worker_inventory import KINDS, WORKER_SERVICES
    instance, root, _, _ = fake_deployment
    monkeypatch.setattr(instance, "require_local_context", lambda: None)
    monkeypatch.setattr(deploy.shutil, "disk_usage", lambda _: SimpleNamespace(free=deploy.MIN_WORKSPACE_BYTES))
    services = ["api", "web", "db", *WORKER_SERVICES]
    monkeypatch.setattr(instance, "runtime_services", lambda: services)
    monkeypatch.setattr(instance, "smoke", lambda **kwargs: None)
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs:
        json.dumps({"image": "sha256:" + "1" * 64, "revision": ("a" if healthy else "b") * 40}))
    leases = [{"kind": "file_execution", "expired_count": 1, "missing_count": 0,
               "oldest_overdue_seconds": 13}] if lease_count else []
    def compose(*args, **kwargs):
        if args[:2] == ("ps", "--all"):
            output = "\n".join(json.dumps({"Service": name, "State": "running", "Health": "healthy", "ID": "ci-fixture"})
                                   for name in services)
        elif "agentic_company.runtime_work_status" in args:
            output = json.dumps({"queues": [{"kind": "model_requests", "queued_count": 1,
                                               "oldest_age_seconds": queue_age}], "stalled_leases": leases,
                                     "unknown_runs_with_reservation": 2,
                                     "reservation_health": {"active_missing_reservation": reservation_count,
                                                            "terminal_with_reservation": 0,
                                                            "active_invalid_reservation": 0, "invalid_settlement": 0,
                                                            "workspace_counter_drift": 0,
                                                            "project_counter_drift": 0}})
        elif "-c" in args:
            output = json.dumps([{"kind": kind, "state": "observed_recently", "model_configuration": "missing"} for kind in KINDS])
        else: output = "Deployment ready: PASS"
        return SimpleNamespace(stdout=output)
    monkeypatch.setattr(instance, "compose", compose)
    path = root / "runtime.json"
    runtime_healthy = healthy and queue_age < 300 and not lease_count and not reservation_count
    if runtime_healthy: instance.runtime_report(path)
    else:
        with pytest.raises(ValueError, match="Runtime checks blocked"):
            instance.runtime_report(path)
    report = json.loads(path.read_text())
    assert report["status"] == ("RUNTIME_CHECKS_PASS" if runtime_healthy else "BLOCKED")
    assert report["schema_probe"]["outcome"] == "PASS"
    assert report["schema_probe"]["elapsed_ms"] >= 0
    assert report["work"]["stalled_queues"] == (["model_requests"] if queue_age >= 300 else [])
    assert report["work"]["stalled_leases"] == leases
    assert {"name": "lease_progress", "status": "BLOCKED" if lease_count else "PASS"} in report["checks"]
    assert report["work"]["unknown_runs_with_reservation"] == 2
    assert {"name": "reservation_integrity", "status": "BLOCKED" if reservation_count else "PASS"} in report["checks"]
    assert report["release_ready"] is False and report["real_model_uat"] == "NOT_RUN"
    assert report["real_identity_acceptance"] == "NOT_RUN"
    assert path.stat().st_mode & 0o777 == 0o600
    assert "DATABASE_URL" not in path.read_text() and "password" not in path.read_text()


def test_monitor_still_reports_disk_and_docker_context_failure(fake_deployment, monkeypatch):
    instance, root, _, calls = fake_deployment
    monkeypatch.setattr(deploy.shutil, "disk_usage", lambda _: SimpleNamespace(free=1024))
    def blocked():
        raise ValueError("Unusable Docker context")
    monkeypatch.setattr(instance, "require_local_context", blocked)
    path = root / "runtime.json"
    with pytest.raises(ValueError, match="Runtime checks blocked"):
        instance.runtime_report(path)
    assert calls == []
    report = json.loads(path.read_text())
    assert {row["name"] for row in report["checks"] if row["status"] == "BLOCKED"} == {
        "workspace_disk_headroom", "local_docker_context",
    }
    assert report["resources"]["workspace_free_bytes"] == 1024


def test_runtime_watch_reports_one_alert_and_recovery(fake_deployment, monkeypatch, capsys):
    instance, root, _, _ = fake_deployment
    status = ["PASS"]
    monkeypatch.setattr(instance, "runtime_snapshot", lambda: {
        "checks": [{"name": "schema_parity", "status": status[0]}], "created_at": "fixture"})
    assert instance.watch() is True
    status[0] = "BLOCKED"
    assert instance.watch() is False and instance.watch() is False
    status[0] = "PASS"
    assert instance.watch() is True
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [event["event"] for event in events] == ["AGENTIC_COMPANY_RUNTIME_ALERT", "AGENTIC_COMPANY_RUNTIME_RECOVERED"]
    assert events[0]["blocked_checks"] == ["schema_parity"] and events[1]["blocked_checks"] == []
    latest = root / ".local" / "acceptance" / ("watch-" + instance.project) / "latest.json"
    assert list(latest.parent.iterdir()) == [latest]
    assert latest.stat().st_mode & 0o777 == 0o600


def test_reservation_alert_persists_across_missing_observations(fake_deployment, monkeypatch, capsys):
    instance, _, _, _ = fake_deployment
    count = [2]
    monkeypatch.setattr(instance, "runtime_snapshot", lambda: {
        "checks": [], "created_at": "fixture", "work": {} if count[0] is None else {
            "unknown_runs_with_reservation": count[0]}})
    assert instance.watch() and instance.watch()
    count[0] = None
    assert instance.watch()
    count[0] = 1
    assert instance.watch()
    count[0] = 0
    assert instance.watch()
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [event["event"] for event in events] == ["AGENTIC_COMPANY_MODEL_RESERVATIONS_NEED_REVIEW",
                                                     "AGENTIC_COMPANY_MODEL_RESERVATIONS_RECONCILED"]
    assert [event["unknown_runs_with_reservation"] for event in events] == [2, 0]


@pytest.fixture
def https_alert_receiver(tmp_path, monkeypatch):
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("openssl is required for the HTTPS receiver fixture")
    cert, key = tmp_path / "receiver.pem", tmp_path / "receiver-key.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True, timeout=10)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    received, status = [], [503]

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers["Idempotency-Key"], payload))
            self.send_response(status[0])
            if status[0] == 307:
                self.send_header("Location", "/unexpected")
            self.end_headers()

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"https://127.0.0.1:{server.server_port}", received, status
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_watch_delivers_current_state_and_retries_across_invocations(
    fake_deployment, https_alert_receiver, monkeypatch, capsys
):
    instance, root, _, _ = fake_deployment
    url, received, receiver_status = https_alert_receiver
    current = {"blocked": True, "reservations": 2, "created_at": "2026-11-24T18:00:00+00:00"}
    instance.values["AGENTIC_COMPANY_ALERT_WEBHOOK_URL"] = url + "/webhook?signature=fixture-private"
    latest = root / ".local/acceptance" / ("watch-" + instance.project) / "latest.json"

    def snapshot():
        return {"checks": [{"name": "schema_parity", "status": "BLOCKED" if current["blocked"] else "PASS"}],
                "source_revision": "a" * 40, "created_at": current["created_at"],
                "work": {"unknown_runs_with_reservation": current["reservations"], "private": "raw-run-detail"}}

    monkeypatch.setattr(instance, "runtime_snapshot", snapshot)
    assert instance.watch() is False
    first = received[0][2]
    assert json.loads(latest.read_text())["watch_delivery"]["delivered"] is False
    receiver_status[0] = 204
    current["created_at"] = "2026-11-24T18:01:00+00:00"
    assert instance.watch() is False
    assert received[0] == received[1]
    assert instance.watch() is False
    assert len(received) == 2

    current.update(blocked=False, reservations=None)
    assert instance.watch() is True
    recovered = received[-1][2]
    assert recovered["blocked_checks"] == []
    assert recovered["model_reservations_pending"] is None
    assert recovered["event_id"] != first["event_id"]
    assert first["model_reservations_pending"] is True
    assert first["source_revision"] == "a" * 40
    assert received[0][1] == first["event_id"]
    assert json.loads(latest.read_text())["watch_delivery"]["delivered"] is True

    output = capsys.readouterr()
    assert "AGENTIC_COMPANY_RUNTIME_RECOVERED" in output.out
    assert "AGENTIC_COMPANY_ALERT_DELIVERY_PENDING" in output.err
    assert "raw-run-detail" not in json.dumps(received)
    assert "fixture-private" not in latest.read_text() + output.out + output.err


def test_watch_delivery_keeps_local_alert_and_rejects_redirects(
    fake_deployment, https_alert_receiver, monkeypatch, capsys
):
    instance, _, _, _ = fake_deployment
    url, received, receiver_status = https_alert_receiver
    health = ["BLOCKED"]
    monkeypatch.setattr(instance, "runtime_snapshot", lambda: {
        "checks": [{"name": "schema_parity", "status": health[0]}],
        "created_at": "2026-11-24T18:00:00+00:00",
    })
    instance.values["AGENTIC_COMPANY_ALERT_WEBHOOK_URL"] = url.replace("https:", "http:") + "/fixture-private"
    with pytest.raises(ValueError, match="valid HTTPS alert receiver URL") as error:
        instance.watch()
    assert "fixture-private" not in str(error.value)
    assert received == []
    assert "AGENTIC_COMPANY_RUNTIME_ALERT" in capsys.readouterr().out
    instance.values["AGENTIC_COMPANY_ALERT_WEBHOOK_URL"] = url + "/redirect"
    receiver_status[0] = 307
    assert instance.watch() is False
    assert [target for target, _, _ in received] == ["/redirect"]
    receiver_status[0] = 204
    health[0] = "PASS"
    assert instance.watch() is True
    assert received[0][1] != received[1][1]
    assert received[1][2]["blocked_checks"] == []


def test_prebuilt_install_checks_both_image_ids_before_mutating(fake_deployment, monkeypatch):
    instance, _, _, calls = fake_deployment
    revision = instance.values["AGENTIC_COMPANY_RELEASE"]
    ids = {service: "sha256:" + char * 64 for service, char in (("api", "a"), ("web", "b"))}
    instance.values.update({f"AGENTIC_COMPANY_PREBUILT_{service.upper()}_IMAGE_ID": digest for service, digest in ids.items()})
    monkeypatch.setattr(instance, "basic_checks", lambda **kwargs: None)
    monkeypatch.setattr(instance, "configuration", lambda: {"services": {service: {"image": service} for service in ids}})
    monkeypatch.setattr(subprocess, "check_output", lambda cmd, **kwargs:
        json.dumps({"image": ids[cmd[-1]], "revision": revision if cmd[-1] == "api" else "c" * 40}))
    with pytest.raises(ValueError, match="Prebuilt web image does not match"):
        instance.install(prebuilt=True)
    assert calls == []


def test_upgrade_failure_keeps_writers_stopped(fake_deployment, monkeypatch):
    instance, root, _, calls = fake_deployment
    monkeypatch.setattr(instance, "build", lambda: None)
    monkeypatch.setattr(instance, "doctor", lambda: None)
    def failed(**kwargs):
        raise RuntimeError("fixture migration failed")
    monkeypatch.setattr(instance, "up", failed)
    with pytest.raises(RuntimeError):
        instance.upgrade("UPGRADE_PRIVATE_SERVER", root / "upgrade-snapshot")
    assert (root / "upgrade-snapshot/manifest.json").exists()
    assert calls[-1] == ("stop", "api", "worker", "web")
    assert not any(call[0] == "start" for call in calls)


def test_down_never_deletes_volumes():
    source = (ROOT / "scripts/deploy.py").read_text()
    assert 'deployment.compose("down", "--remove-orphans")' in source
    assert '"down", "--volumes"' not in source


def test_deployment_lock_prevents_overlapping_mutations(tmp_path):
    with deploy.operation_lock(tmp_path, "fixture"):
        with pytest.raises(ValueError, match="Another operation"):
            with deploy.operation_lock(tmp_path, "fixture"):
                raise AssertionError("Overlapping restore must not start")
    with deploy.operation_lock(tmp_path, "fixture"):
        pass


def test_secret_replacement_is_atomic_private_and_rejects_links(tmp_path):
    path = tmp_path / "secret"
    deploy.write_private(path, "original\n")
    deploy.replace_private_secret(path, "new-fixture-value")
    assert path.read_text() == "new-fixture-value\n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    link = tmp_path / "symlink"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        deploy.replace_private_secret(link, "must-not-write")
    assert path.read_text() == "new-fixture-value\n"
    assert not list(tmp_path.glob('.secret-update-*'))


def test_volume_operations_reject_remote_context(configured, monkeypatch):
    root, env_path = configured
    instance = deploy.Deployment('server', env_path, root)
    monkeypatch.delenv('DOCKER_HOST', raising=False)
    monkeypatch.setattr(subprocess, 'check_output', lambda *args, **kwargs: 'ssh://remote-host\n')
    with pytest.raises(ValueError, match='local Docker context'):
        instance.require_local_context()


def test_standalone_migration_refuses_running_writers(fake_deployment, monkeypatch):
    instance, _, state, calls = fake_deployment
    monkeypatch.setattr(instance, 'doctor', lambda: None)
    with pytest.raises(ValueError, match='Stop application'):
        instance.standalone_migrate()
    assert not any('migrate' in call for call in calls)
    state['running'] = 'db\n'
    instance.standalone_migrate()
    assert calls[-1][-1] == 'migrate'


def test_server_up_blocks_pending_migration_when_api_is_absent_and_worker_is_restarting(fake_deployment, monkeypatch):
    instance, _, state, calls = fake_deployment
    monkeypatch.setattr(instance, "doctor", lambda: None)
    monkeypatch.setattr(instance, "api_revision", lambda: (instance.values["AGENTIC_COMPANY_RELEASE"], None))
    monkeypatch.setattr(instance, "runtime_services", lambda: ["db", "api", "worker", "web"])
    state.update(running="db\n", restarting="worker\n", schema_ready=False)
    with pytest.raises(ValueError, match="pending server migration"):
        instance.up()
    assert not any(call[-1] == "migrate" for call in calls)
    state["schema_ready"] = True
    instance.up()
    assert calls[-1] == ("up", "-d", "--no-build", "--wait", "db", "api", "worker", "web")


@pytest.mark.parametrize('status,returncode', [('PRECHECKS_PASS',0),('BLOCKED',2)])
def test_identity_report_is_saved_privately_without_acceptance_claim(fake_deployment, monkeypatch, status, returncode):
    instance, root, _, _ = fake_deployment
    monkeypatch.setattr(instance,'doctor',lambda:None)
    report={'format':1,'status':status,'full_identity_acceptance':False,'checks':[]}
    monkeypatch.setattr(instance,'compose',lambda *args,**kwargs:SimpleNamespace(stdout=json.dumps(report),returncode=returncode))
    path=root/'identity-report.json'
    if returncode:
        with pytest.raises(ValueError,match='preflight blocked'):instance.identity_check(path)
    else:instance.identity_check(path)
    assert json.loads(path.read_text())['full_identity_acceptance'] is False
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):instance.identity_check(path)


def test_identity_preflight_rejects_wrong_running_revision(fake_deployment, monkeypatch):
    instance, root, _, _=fake_deployment
    monkeypatch.setattr(instance,'doctor',lambda:None)
    monkeypatch.setattr(instance,'api_revision',lambda:('b'*40,'sha256:other'))
    with pytest.raises(ValueError,match='exact deployed revision'):instance.identity_check(root/'no-report.json')
    assert not (root/'no-report.json').exists()


def test_paid_probe_requires_explicit_consent_and_worker_before_any_call(fake_deployment):
    instance, root, _, calls = fake_deployment
    for service, confirm in [("planner-worker", ""), ("api", "SEND_MODEL_PROBE")]:
        with pytest.raises(ValueError):
            instance.model_check(root / "unused.json", service, confirm)
    assert not calls and not (root / "unused.json").exists()


def test_paid_probe_refuses_existing_report_before_any_call(fake_deployment):
    instance, root, _, calls = fake_deployment
    report = root / "existing.json"
    report.write_text("preserve existing evidence")
    with pytest.raises(ValueError, match="new private report"):
        instance.model_check(report, "planner-worker", "SEND_MODEL_PROBE")
    assert not calls and report.read_text() == "preserve existing evidence"


@pytest.mark.parametrize("status,code", [("PROBE_PASS", 0), ("BLOCKED", 2)])
def test_probe_report_is_private_and_scoped_to_one_worker(fake_deployment, monkeypatch, status, code):
    instance, root, _, _ = fake_deployment
    monkeypatch.setattr(instance, "doctor", lambda: None)
    calls = []
    def compose(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=code, stdout=json.dumps({"format": 1, "kind": "planner", "status": status,
            "release_ready": False, "workspace_data_sent": False, "full_model_uat": False}))
    monkeypatch.setattr(instance, "compose", compose)
    path = root / "probe.json"
    if code:
        with pytest.raises(ValueError, match="Model probe blocked"):
            instance.model_check(path, "planner-worker", "SEND_MODEL_PROBE")
    else: instance.model_check(path, "planner-worker", "SEND_MODEL_PROBE")
    assert len(calls) == 1 and "planner-worker" in calls[0]
    assert "advisory-worker" not in calls[0] and "patch-model-worker" not in calls[0]
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text())["source_revision"] == "a" * 40


@pytest.mark.parametrize("contradictory_exit", [False, True])
def test_paid_probe_reserves_report_and_records_unknown_without_raw_output(fake_deployment, monkeypatch, contradictory_exit):
    instance, root, _, _ = fake_deployment
    monkeypatch.setattr(instance, "doctor", lambda: None)
    path = root / "unknown.json"
    def compose(*args, **kwargs):
        assert json.loads(path.read_text())["status"] == "PROBE_STARTED"
        if contradictory_exit:
            return SimpleNamespace(returncode=2, stdout=json.dumps({"format": 1, "kind": "planner", "status": "PROBE_PASS",
                "release_ready": False, "workspace_data_sent": False, "full_model_uat": False}))
        return SimpleNamespace(returncode=1, stdout="private-test-key in invalid transport output")
    monkeypatch.setattr(instance, "compose", compose)
    with pytest.raises(ValueError, match="outcome unknown"):
        instance.model_check(path, "planner-worker", "SEND_MODEL_PROBE")
    report = json.loads(path.read_text())
    assert report["status"] == "OUTCOME_UNKNOWN"
    assert "private-test-key" not in path.read_text()


def test_server_roles_prepare_separately_and_block_drift(tmp_path, monkeypatch):
    source = tmp_path / "roles"
    env = tmp_path / "server.env"
    deploy.write_private(env, f"COMPOSE_PROJECT_NAME=role-test\nAGENTIC_COMPANY_DB_ROLE_SECRETS_DIR={source}\n")
    for name, role in deploy.DB_ROLE_FILES.items():
        deploy.write_private(source / name, f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
    calls = []
    monkeypatch.setattr(deploy.Deployment, "require_local_context", lambda self: calls.append("context"))
    monkeypatch.setattr(deploy, "prepare_runtime_copy", lambda src, dst: calls.append((src, dst)))
    monkeypatch.setattr(deploy.Deployment, "compose", lambda self, *args: calls.append(args[-1]))
    deploy.Deployment("server", env, tmp_path).provision_permissions()
    assert calls == ["context", (source, source / "runtime"), "secrets-init"]
    fresh = deploy.Deployment("server", env, tmp_path)
    with pytest.raises(ValueError, match="runtime directory"):
        fresh.server_roles()
    (source / "api_url").unlink()
    with pytest.raises(ValueError, match="private regular"):
        deploy.Deployment("server", env, tmp_path)
    observed = deploy.Deployment("server", env, tmp_path, observe_only=True)
    assert observed.argv == fresh.argv


@pytest.mark.parametrize("outcome,error", [
    ("TIMEOUT", subprocess.TimeoutExpired("private-marker", 15, output=b"private-marker")),
    ("NONZERO_EXIT", subprocess.CalledProcessError(2, "private-marker", stderr=b"private-marker")),
    ("OS_ERROR", OSError("private-marker")),
    ("CHECK_ERROR", ValueError("private-marker")),
    ("NOT_RUN", None),
])
def test_private_schema_diagnostics_do_not_retry_or_expose_errors(fake_deployment, monkeypatch, outcome, error):
    instance, root, _, _ = fake_deployment
    calls = []

    def context():
        if error is None:
            raise ValueError("private-marker")

    def compose(*args, **kwargs):
        if "agentic_company.deploy_check" in args:
            calls.append((args[-1], kwargs))
            raise error
        raise ValueError("unrelated fixture")

    monkeypatch.setattr(instance, "require_local_context", context)
    monkeypatch.setattr(instance, "compose", compose)
    monkeypatch.setattr(instance, "smoke", lambda **kwargs: None)
    path = root / "probe.json"
    with pytest.raises(ValueError, match="Runtime checks blocked"):
        instance.runtime_report(path)
    assert "private-marker" not in path.read_text()
    report = json.loads(path.read_text())
    probe = report["schema_probe"]
    assert report["status"] == "BLOCKED" and not report["release_ready"]
    assert probe["outcome"] == outcome and probe["deadline_seconds"] == 15
    if error is None:
        assert not calls and "elapsed_ms" not in probe
        assert all(row["name"] != "schema_parity" for row in report["checks"])
    else:
        assert calls == [("ready", {"capture": True, "timeout": 15})]
        assert probe["elapsed_ms"] >= 0
        assert {"name": "schema_parity", "status": "BLOCKED"} in report["checks"]
    assert probe.get("exit_code") == (2 if outcome == "NONZERO_EXIT" else None)
