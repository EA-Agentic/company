#!/usr/bin/env python3
"""Store one already-authorized redacted audit page in a private local spool.

This is an operator-pull sink. It does not authenticate to the API, send data
to an external service or change the database. A checksum is not a signature.
"""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))
from agentic_company.audit_sink import HEX64, MAX_EXPORT_BYTES, canonical, verify_export


def read_private(path, maximum):
    if os.path.realpath(path) != os.path.abspath(path):
        raise ValueError("Private file must not contain symlinks")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise ValueError("Private file ownership or mode is invalid")
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Private file exceeds limit")
    return data


def unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate key in audit export")
        result[key] = value
    return result


def verified_page(path: Path, workspace_id: str):
    envelope = json.loads(read_private(path, MAX_EXPORT_BYTES + 1024), object_pairs_hook=unique_pairs)
    return envelope, verify_export(envelope, workspace_id)


def private_destination(destination: Path):
    destination = destination.absolute()
    if os.path.realpath(destination) != str(destination):
        raise ValueError("Sink directory must not contain symlinks")
    info = destination.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Sink requires an existing owner-only directory")
    return destination


@contextmanager
def locked_spool(destination: Path):
    # Cooperating writers serialize publication. The owner-only directory
    # remains a real host trust boundary; this is not a multi-user shared spool.
    lock_path = destination / ".audit.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise ValueError("Invalid private audit spool lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def checkpoint(envelope, digest):
    page = envelope["export"]
    return {"stored_sha256": digest, "event_count": len(page["items"]),
            "truncated": page["truncated"], "database_events_removed": False,
            "cursor_bound": page["schema_version"] == 2,
            "action": page["action"], "after": page.get("after"),
            "next_cursor": page.get("next_cursor")}


def resume(destination: Path, workspace_id: str, digest: str):
    """Recover continuation exclusively from the verified durable local page."""
    if not isinstance(digest, str) or not HEX64.fullmatch(digest):
        raise ValueError("Invalid stored digest")
    destination = private_destination(destination)
    envelope, verified_digest = verified_page(destination / (digest + ".json"), workspace_id)
    if verified_digest != digest or envelope["export"]["schema_version"] != 2:
        raise ValueError("Stored page is not a cursor-bound checkpoint")
    return checkpoint(envelope, digest)


def store(source: Path, destination: Path, workspace_id: str) -> dict:
    envelope, digest = verified_page(source, workspace_id)
    destination = private_destination(destination)
    data = canonical(envelope) + b"\n"
    target = destination / (digest + ".json")
    # Rename a flushed private page under the spool lock. Unlike hardlink
    # publication, a crash cannot leave the accepted page sharing its inode
    # with a staging name that would make secure recovery impossible.
    with locked_spool(destination):
        if target.exists() or target.is_symlink():
            if read_private(target, MAX_EXPORT_BYTES + 1024) != data:
                raise ValueError("Existing sink page has different bytes")
        else:
            fd, temp = tempfile.mkstemp(prefix=".audit-", dir=destination)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.rename(temp, target)
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)
        directory_fd = os.open(destination, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    return checkpoint(envelope, digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--source", type=Path)
    operation.add_argument("--resume-digest")
    parser.add_argument("--destination", required=True, type=Path)
    parser.add_argument("--workspace-id", required=True)
    args = parser.parse_args()
    try:
        report = (store(args.source, args.destination, args.workspace_id)
                  if args.source is not None else resume(args.destination, args.workspace_id, args.resume_digest))
        print(json.dumps(report, sort_keys=True))
        return 0
    except Exception:
        print("Audit sink write failed; retain the original authorized export for retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
