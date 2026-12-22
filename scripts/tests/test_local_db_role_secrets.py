"""Local role files stay private and cannot silently drift from their source."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "apps/api"))
from agentic_company.db_role_config import DB_ROLE_FILES
import local_db_role_secrets
from local_db_role_secrets import prepare_runtime_copy, verify_runtime_copy


def _source(tmp_path):
    source = tmp_path / "source"
    source.mkdir(mode=0o700)
    for name, role in DB_ROLE_FILES.items():
        path = source / name
        path.write_text(f"postgresql+psycopg://{role}:fixture-{role}@db:5432/agentic_company\n")
        path.chmod(0o600)
    return source


@pytest.mark.skipif(
    os.environ.get("AGENTIC_COMPANY_TEST_DOCKER") != "1",
    reason="Run the Docker integration with AGENTIC_COMPANY_TEST_DOCKER=1 after Local install",
)
def test_runtime_copy_is_private_idempotent_and_detects_drift(tmp_path):
    source = _source(tmp_path)
    runtime = tmp_path / "runtime"
    prepare_runtime_copy(source, runtime)
    verify_runtime_copy(source, runtime)
    prepare_runtime_copy(source, runtime)
    assert runtime.stat().st_mode & 0o777 == 0o711
    assert all((runtime / name).stat().st_mode & 0o777 == 0o600 for name in DB_ROLE_FILES)
    changed = source / "api_url"
    changed.write_text("postgresql+psycopg://agentic_company_api:changed-fixture@db:5432/agentic_company\n")
    changed.chmod(0o600)
    with pytest.raises(ValueError, match="differs"):
        verify_runtime_copy(source, runtime)
    with pytest.raises(ValueError, match="differs"):
        prepare_runtime_copy(source, runtime)


def test_runtime_copy_rejects_source_as_target_and_public_source(tmp_path):
    source = _source(tmp_path)
    with pytest.raises(ValueError, match="separate"):
        prepare_runtime_copy(source, source)
    (source / "model_url").chmod(0o644)
    with pytest.raises(ValueError, match="private regular file"):
        prepare_runtime_copy(source, tmp_path / "runtime")


def test_missing_helper_image_is_pulled_before_any_secret_mount(tmp_path, monkeypatch):
    source = _source(tmp_path)
    runtime = tmp_path / "runtime"
    calls = []

    def run(argv, **_kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(local_db_role_secrets.subprocess, "run", run)
    delays = []
    monkeypatch.setattr(local_db_role_secrets.time, "sleep", delays.append)
    with pytest.raises(ValueError, match="Pull the pinned"):
        prepare_runtime_copy(source, runtime)
    image = local_db_role_secrets.IMAGE
    assert calls == [["docker", "image", "inspect", image]] + [["docker", "pull", image]] * 3
    assert delays == [2, 5]
    assert not runtime.exists()


def test_copy_failure_does_not_publish_an_incomplete_directory(tmp_path, monkeypatch):
    source = _source(tmp_path)
    runtime = tmp_path / "runtime"

    def copy(*args):
        staged = Path(next(arg.removesuffix(":/runtime:rw") for arg in args if arg.endswith(":/runtime:rw")))
        (staged / "api_url").write_text("partial fixture copy")
        raise ValueError("Local DB role secret container check failed")

    monkeypatch.setattr(local_db_role_secrets, "_ensure_helper_image", lambda **_kwargs: None)
    monkeypatch.setattr(local_db_role_secrets, "_docker", copy)
    with pytest.raises(ValueError, match="container check failed"):
        prepare_runtime_copy(source, runtime)
    assert not runtime.exists()
    assert [path.name for path in tmp_path.iterdir()] == ["source"]


def test_unexpected_role_is_rejected_before_mount(tmp_path, monkeypatch):
    source = _source(tmp_path)
    runtime = tmp_path / "roles"
    runtime.mkdir()
    runtime.chmod(0o711)
    for name in DB_ROLE_FILES:
        (runtime / name).touch(mode=0o600)
    (runtime / ".retired-owner").touch(mode=0o600)
    monkeypatch.setattr(local_db_role_secrets, "_ensure_helper_image",
                        lambda **kwargs: pytest.fail("Unexpected helper invocation"))
    with pytest.raises(ValueError, match="inventory differs"):
        verify_runtime_copy(source, runtime)


def test_transient_pull_failure_retries_only_identical_digest(monkeypatch):
    calls = []
    image = local_db_role_secrets.IMAGE

    def run(argv, **kwargs):
        calls.append(argv)
        if len(calls) == 2:
            raise local_db_role_secrets.subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return SimpleNamespace(returncode=int(len(calls) == 1))

    monkeypatch.setattr(local_db_role_secrets.subprocess, "run", run)
    monkeypatch.setattr(local_db_role_secrets.time, "sleep", lambda _: None)
    local_db_role_secrets._ensure_helper_image(pull=True)
    assert calls == [["docker", "image", "inspect", image]] + [["docker", "pull", image]] * 2
    calls.clear()
    with pytest.raises(ValueError, match="Pull the pinned"):
        local_db_role_secrets._ensure_helper_image(pull=False)
    assert calls == [["docker", "image", "inspect", image]]
