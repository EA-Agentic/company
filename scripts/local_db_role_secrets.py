"""Prepare an opt-in Local or Server DB-role secret copy readable only by app UID 10001."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import subprocess
import time
from tempfile import TemporaryDirectory

from agentic_company.db_role_config import DB_ROLE_FILES, validated_role_urls


IMAGE = (
    "public.ecr.aws/docker/library/postgres:17-alpine"
    "@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73"
)
ROLE_NAMES = tuple(DB_ROLE_FILES)


def _real_directory_path(path: Path) -> None:
    if not path.is_absolute() or ":" in str(path) or os.path.realpath(path) != str(path):
        raise ValueError("DB role directory must be an absolute real path")


def _docker(*args: str) -> str:
    result = subprocess.run(["docker", "run", "--rm", "--pull=never", "--network=none",
                             "--user", "0:0", *args], capture_output=True, text=True, check=False)
    if result.returncode:
        # Docker/copy errors can include a host path. Never print command or URL bytes.
        raise ValueError("DB role secret container check failed")
    return result.stdout


def _ensure_helper_image(*, pull: bool) -> None:
    available = subprocess.run(["docker", "image", "inspect", IMAGE],
                               capture_output=True, check=False).returncode == 0
    if available:
        return
    if pull:
        for delay in (0, 2, 5):
            if delay:
                time.sleep(delay)
            try:
                result = subprocess.run(["docker", "pull", IMAGE], capture_output=True, timeout=120, check=False)
                if result.returncode == 0:
                    return
            except subprocess.TimeoutExpired:
                pass
    raise ValueError(f"Pull the pinned DB role helper image first: {IMAGE}")


def verify_runtime_copy(source: Path, runtime: Path) -> None:
    validated_role_urls(source)
    _real_directory_path(runtime)
    if (runtime.is_symlink() or not runtime.is_dir() or
            stat.S_IMODE(runtime.stat().st_mode) != 0o711):
        raise ValueError("DB role runtime directory is unavailable")
    # A stale role copy or an accidentally staged owner URL must not travel
    # with the worker secrets, even when every expected digest matches.
    try:
        if {entry.name for entry in runtime.iterdir()} != set(ROLE_NAMES):
            raise ValueError("DB role runtime inventory differs from expected roles")
    except OSError:
        raise ValueError("DB role runtime inventory unavailable") from None
    _ensure_helper_image(pull=False)
    script = "set -eu; for name in " + " ".join(ROLE_NAMES) + "; do " + (
        "test -f /roles/$name; test ! -L /roles/$name; "
        "test \"$(stat -c %u:%g:%a:%h /roles/$name)\" = 10001:10001:600:1; "
        "printf '%s ' \"$name\"; sha256sum /roles/$name | cut -d ' ' -f 1; "
        "done")
    output = _docker("-v", str(runtime) + ":/roles:ro", "--entrypoint", "sh", IMAGE,
                     "-ec", script)
    observed = dict(line.split(" ", 1) for line in output.splitlines())
    expected = {name: hashlib.sha256((source / name).read_bytes()).hexdigest()
                for name in ROLE_NAMES}
    if observed != expected:
        raise ValueError("DB role runtime copy differs from private source")


def prepare_runtime_copy(source: Path, runtime: Path) -> None:
    validated_role_urls(source)
    _real_directory_path(runtime)
    if runtime == source:
        raise ValueError("DB role runtime copy must be separate from its source")
    _ensure_helper_image(pull=True)
    if runtime.exists():
        verify_runtime_copy(source, runtime)
        return
    runtime.parent.mkdir(parents=True, exist_ok=True)
    script = "set -eu; for name in " + " ".join(ROLE_NAMES) + "; do " + (
        "test ! -L /source/$name; "
        "cp /source/$name /runtime/$name; "
        "chown 10001:10001 /runtime/$name; chmod 600 /runtime/$name; "
        "done")
    with TemporaryDirectory(prefix=".role-copy-", dir=runtime.parent) as temp:
        staged = Path(temp) / "roles"
        staged.mkdir(mode=0o700)
        _docker("-v", str(source) + ":/source:ro", "-v", str(staged) + ":/runtime:rw",
                "--entrypoint", "sh", IMAGE, "-ec", script)
        staged.chmod(0o711)
        verify_runtime_copy(source, staged)
        staged.rename(runtime)
