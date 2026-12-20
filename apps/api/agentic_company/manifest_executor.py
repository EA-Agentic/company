"""Private multi-file candidate overlay, not a live worktree mutation.

Internal worker entry point. The caller must enforce lease and approval authority;
this module never approves a proposal, launches a process, or commits Git changes.
Incomplete claims are preserved for reconciliation and never retried automatically.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
from typing import Callable
from uuid import UUID

from agentic_company.patch_manifests import (
    MultiFileProposal, PatchSnapshot, capture_snapshot, review_proposal, sha,
)


def _private_root(root: Path) -> Path:
    if root.is_symlink():
        raise ValueError("Candidate root must not be a symlink")
    resolved = root.resolve(strict=True)
    info = resolved.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Private worker-owned candidate root required")
    return resolved


def _write(path: Path, data: bytes) -> None:
    with path.open("xb") as handle:
        os.chmod(path, 0o600)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _sync(directory: Path) -> None:
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def stage_overlay(*, source_root: Path, candidate_root: Path, claim_id: UUID,
                  snapshot: PatchSnapshot, proposal: MultiFileProposal,
                  approved_sha256: str, assert_current: Callable[[], None]) -> Path:
    """Publish a complete overlay in a private claim directory with one rename.

    assert_current must raise on lost lease, approval, or revision authority.
    Downstream worktree materialization and database state transitions are separate.
    """
    if proposal.digest != approved_sha256:
        raise ValueError("Approval digest mismatch")
    review = review_proposal(snapshot, proposal)
    assert_current()
    paths = [item.path for item in snapshot.files]
    if capture_snapshot(source_root, snapshot.scope, paths).digest != snapshot.digest:
        raise ValueError("Source changed")
    root = _private_root(candidate_root)
    claim = root / str(claim_id)
    claim.mkdir(mode=0o700)
    _sync(root)
    stage = claim / "staging"
    stage.mkdir(mode=0o700)
    files = stage / "files"
    files.mkdir(mode=0o700)
    for replacement, change in zip(proposal.files, review["changes"]):
        destination = files / replacement.path
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        data = replacement.replacement.encode("utf-8")
        _write(destination, data)
        if sha(destination.read_bytes()) != change["after_sha256"]:
            raise ValueError("Candidate verification failed")
    receipt = {key: value for key, value in review.items() if key != "changes"}
    receipt["claim_id"] = str(claim_id)
    receipt["files"] = [{key: value for key, value in change.items() if key != "diff"}
                        for change in review["changes"]]
    _write(stage / "manifest.json", json.dumps(receipt, sort_keys=True,
           separators=(",", ":")).encode("utf-8"))
    for directory, _, _ in os.walk(stage, topdown=False):
        _sync(Path(directory))
    assert_current()
    if capture_snapshot(source_root, snapshot.scope, paths).digest != snapshot.digest:
        raise ValueError("Source changed before publication")
    _verify_contents(stage, claim_id, review)
    assert_current()
    published = claim / "published"
    os.rename(stage, published)
    _sync(claim)
    return published


def inspect_overlay(*, candidate_root: Path, claim_id: UUID,
                    snapshot: PatchSnapshot, proposal: MultiFileProposal) -> dict:
    """Return verified publication metadata; no claim of execution or acceptance."""
    review = review_proposal(snapshot, proposal)
    root = _private_root(candidate_root)
    claim = root / str(claim_id)
    published = claim / "published"
    if claim.is_symlink() or published.is_symlink() or not published.is_dir():
        raise ValueError("Candidate publication unavailable")
    return _verify_contents(published, claim_id, review)


def _verify_contents(published: Path, claim_id: UUID, review: dict) -> dict:
    if published.is_symlink() or {p.name for p in published.iterdir()} != {"manifest.json", "files"}:
        raise ValueError("Unexpected candidate entries")
    expected = {key: value for key, value in review.items() if key != "changes"}
    expected["claim_id"] = str(claim_id)
    expected["files"] = [{key: value for key, value in change.items() if key != "diff"}
                         for change in review["changes"]]
    manifest = published / "manifest.json"
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_nlink != 1 or manifest.stat().st_size > 32768:
        raise ValueError("Invalid candidate receipt")
    if manifest.read_bytes() != json.dumps(expected, sort_keys=True, separators=(",", ":")).encode():
        raise ValueError("Candidate receipt mismatch")
    files = published / "files"
    if files.is_symlink() or not files.is_dir():
        raise ValueError("Invalid candidate files")
    expected_dirs = {str(d) for item in expected["files"] for d in Path(item["path"]).parents}
    actual_paths = []
    for directory, dirs, names in os.walk(files, followlinks=False):
        if str(Path(directory).relative_to(files)) not in expected_dirs:
            raise ValueError("Unexpected candidate directory")
        for name in dirs + names:
            if (Path(directory) / name).is_symlink():
                raise ValueError("Unexpected candidate symlink")
        actual_paths.extend(str((Path(directory) / name).relative_to(files)) for name in names)
    if sorted(actual_paths) != [change["path"] for change in review["changes"]]:
        raise ValueError("Unexpected candidate file set")
    for change in expected["files"]:
        path = files / change["path"]
        if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size != change["size_bytes"] or sha(path.read_bytes()) != change["after_sha256"]:
            raise ValueError("Candidate content mismatch")
    return {"status": "published_overlay", **expected}

def candidate_root(root: Path) -> Path:
    return root.resolve(strict=True) / "manifest-candidates"
