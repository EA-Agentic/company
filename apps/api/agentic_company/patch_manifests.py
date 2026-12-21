"""Bounded multi-file proposal preparation. Does not authorize execution."""
from __future__ import annotations

import hashlib
import json
from difflib import unified_diff
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agentic_company.mission_delivery import validate_target

MAX_FILES = 8
MAX_BYTES = 65536


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(model: BaseModel) -> bytes:
    return json.dumps(model.model_dump(mode="json"), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    workspace_id: UUID
    source_id: UUID
    checkout_id: UUID | None = None
    worktree_id: UUID
    revision: str = Field(pattern=r"^[a-f0-9]{40}([a-f0-9]{24})?$")


# The existing patch and execution tables have one immutable target key. A
# leading slash can never be a user-supplied validate_target() file path.
MANIFEST_PREFIX = "/manifest-v1/"


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: Scope
    paths: tuple[str, ...] = Field(min_length=2, max_length=MAX_FILES)

    @field_validator("paths")
    @classmethod
    def safe_paths(cls, value):
        validate_paths(list(value))
        for path in value:
            validate_target(path)
        return value

    @property
    def target(self):
        return MANIFEST_PREFIX + sha(canonical(self))


class SourceFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    path: str
    original: str
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("path")
    @classmethod
    def safe_path(cls, value: str) -> str:
        return validate_target(value)

    @model_validator(mode="after")
    def verify_bytes(self):
        blob = self.original.encode("utf-8")
        if b"\x00" in blob or len(blob) > 24576 or sha(blob) != self.source_sha256:
            raise ValueError("Invalid source bytes")
        return self


def validate_paths(paths: list[str]) -> None:
    if not 2 <= len(paths) <= MAX_FILES or paths != sorted(set(paths)):
        raise ValueError("Expected a sorted unique set of two to eight files")
    if any(other.startswith(path + "/") for path in paths for other in paths if path != other):
        raise ValueError("Overlapping file paths")


class PatchSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: Literal[1] = 1
    scope: Scope
    files: tuple[SourceFile, ...]

    @model_validator(mode="after")
    def bound(self):
        validate_paths([item.path for item in self.files])
        if sum(len(item.original.encode("utf-8")) for item in self.files) > MAX_BYTES:
            raise ValueError("Snapshot limit exceeded")
        return self

    @property
    def digest(self) -> str:
        return sha(canonical(self))


class Replacement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    path: str
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    replacement: str = Field(min_length=1, max_length=20000)

    @field_validator("path")
    @classmethod
    def safe_path(cls, value):
        return validate_target(value)

    @field_validator("replacement")
    @classmethod
    def safe_bytes(cls, value):
        if "\x00" in value or len(value.encode("utf-8")) > MAX_BYTES:
            raise ValueError("Invalid replacement")
        return value


class MultiFileProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: Literal[1] = 1
    snapshot_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    rationale: str = Field(min_length=1, max_length=4000)
    files: tuple[Replacement, ...]

    @model_validator(mode="after")
    def bound(self):
        validate_paths([item.path for item in self.files])
        if sum(len(item.replacement.encode("utf-8")) for item in self.files) > MAX_BYTES:
            raise ValueError("Replacement limit exceeded")
        return self

    @property
    def digest(self) -> str:
        return sha(canonical(self))


def capture_snapshot(root: Path, scope: Scope, paths: list[str]) -> PatchSnapshot:
    """Caller must already hold the scoped revision authorization."""
    from agentic_company.patch_snapshot_worker import read_scoped_file
    Selection(scope=scope, paths=paths)
    files = []
    remaining = MAX_BYTES
    for path in paths:
        original, digest = read_scoped_file(root, str(scope.workspace_id), str(scope.source_id),
                                            str(scope.worktree_id), path)
        remaining -= len(original.encode("utf-8"))
        if remaining < 0:
            raise ValueError("Snapshot limit exceeded")
        files.append(SourceFile(path=path, original=original, source_sha256=digest))
    for item in files:
        _, current = read_scoped_file(root, str(scope.workspace_id), str(scope.source_id),
                                      str(scope.worktree_id), item.path)
        if current != item.source_sha256:
            raise ValueError("Source changed during capture")
    return PatchSnapshot(scope=scope, files=tuple(files))


def checked_snapshot(target: str, text: str, expected: str) -> PatchSnapshot:
    snapshot = PatchSnapshot.model_validate_json(text)
    selection = Selection(scope=snapshot.scope, paths=[f.path for f in snapshot.files])
    if selection.target != target or snapshot.digest != expected or sha(text.encode()) != expected:
        raise ValueError("Snapshot selection or identity changed")
    return snapshot


def reviewed_draft(row, *, source_id: str, checkout_id: str, revision: str):
    snapshot = checked_snapshot(row.file_path, row.snapshot_text, row.snapshot_sha256)
    if snapshot.scope != Scope(workspace_id=row.workspace_id, worktree_id=row.worktree_id,
                               source_id=source_id, checkout_id=checkout_id, revision=revision):
        raise ValueError("Source identity changed")
    proposal = MultiFileProposal.model_validate_json(row.replacement)
    if proposal.digest != row.replacement_sha256 or sha(row.replacement.encode()) != proposal.digest:
        raise ValueError("Proposal digest changed")
    review_proposal(snapshot, proposal)
    return snapshot, proposal


def _diff(source: SourceFile, replacement: Replacement) -> str:
    lines = unified_diff(source.original.splitlines(keepends=True),
                         replacement.replacement.splitlines(keepends=True),
                         fromfile="a/" + source.path, tofile="b/" + source.path)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in lines)


def review_proposal(snapshot: PatchSnapshot, proposal: MultiFileProposal) -> dict:
    if proposal.snapshot_sha256 != snapshot.digest:
        raise ValueError("Snapshot mismatch")
    if [(f.path, f.source_sha256) for f in snapshot.files] != [
            (f.path, f.expected_sha256) for f in proposal.files]:
        raise ValueError("Proposal must replace exactly the reviewed files")
    changes = []
    for source, replacement in zip(snapshot.files, proposal.files):
        data = replacement.replacement.encode("utf-8")
        if data == source.original.encode("utf-8"):
            raise ValueError("Each selected file must change")
        changes.append({"path": source.path, "before_sha256": source.source_sha256,
                        "after_sha256": sha(data), "size_bytes": len(data),
                        "diff": _diff(source, replacement)})
    return {"version": 1, "scope": snapshot.scope.model_dump(mode="json"),
            "snapshot_sha256": snapshot.digest, "proposal_sha256": proposal.digest,
            "changes": changes}
