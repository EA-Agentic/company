"""Verify the bounded Git object chain for one canonical portable manifest.

The caller supplies object bytes, not a repository path, URL, claimed signer,
or executable Git arguments. Git object identity is distinct from authorization.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FILENAME = "agentic-company-config.json"
MAX_COMMIT = 32768
MAX_TREE = 4096
MAX_MANIFEST = 300000
HEX = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")


class GitProof(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["agentic-company/git-proof-v1"]
    object_format: Literal["sha1", "sha256"]
    commit_sha: str = Field(pattern=r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
    tree_sha: str = Field(pattern=r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
    blob_sha: str = Field(pattern=r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
    commit_b64: str = Field(max_length=4 * ((MAX_COMMIT + 2) // 3))
    tree_b64: str = Field(max_length=4 * ((MAX_TREE + 2) // 3))
    manifest_b64: str = Field(max_length=4 * ((MAX_MANIFEST + 2) // 3))


def decode(value: str, limit: int) -> bytes:
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, TypeError, binascii.Error):
        raise ValueError("Invalid object encoding") from None
    if not raw or len(raw) > limit or base64.b64encode(raw).decode("ascii") != value:
        raise ValueError("Object size or encoding mismatch")
    return raw


def object_hash(kind: str, data: bytes, algorithm: str) -> str:
    if kind not in {"commit", "tree", "blob"} or algorithm not in {"sha1", "sha256"}:
        raise ValueError("Invalid Git object type or hash format")
    return hashlib.new(algorithm, f"{kind} {len(data)}\0".encode("ascii") + data).hexdigest()


def verify_git_proof(value: dict) -> tuple[bytes, dict]:
    proof = GitProof.model_validate(value)
    width = 40 if proof.object_format == "sha1" else 64
    if any(len(oid) != width or not HEX.fullmatch(oid)
           for oid in (proof.commit_sha, proof.tree_sha, proof.blob_sha)):
        raise ValueError("Git object format mismatch")
    commit = decode(proof.commit_b64, MAX_COMMIT)
    tree = decode(proof.tree_b64, MAX_TREE)
    blob = decode(proof.manifest_b64, MAX_MANIFEST)
    if (object_hash("commit", commit, proof.object_format) != proof.commit_sha
            or object_hash("tree", tree, proof.object_format) != proof.tree_sha
            or object_hash("blob", blob, proof.object_format) != proof.blob_sha):
        raise ValueError("Git object digest mismatch")
    header, separator, _ = commit.partition(b"\n\n")
    lines = header.split(b"\n")
    if (not separator or not lines or lines[0] != b"tree " + proof.tree_sha.encode("ascii")
            or sum(line.startswith(b"tree ") for line in lines) != 1):
        raise ValueError("Commit tree mismatch")
    # Require a normal Git commit object, not just self-consistent bytes with
    # a tree-like first line. No signer or author is trusted by this proof.
    index = 1
    parents = set()
    while index < len(lines) and lines[index].startswith(b"parent "):
        parent = lines[index][7:]
        if (len(parent) != width or re.fullmatch(rb"[0-9a-f]+", parent) is None
                or parent in parents or len(parents) >= 16):
            raise ValueError("Invalid commit ancestry header")
        parents.add(parent)
        index += 1
    identity = rb"[^\x00<>\n]* <[^\x00<>\n]+> -?[0-9]+ [+-][0-9]{4}"
    if (b"\x00" in header or index + 2 > len(lines)
            or re.fullmatch(b"author " + identity, lines[index]) is None
            or re.fullmatch(b"committer " + identity, lines[index + 1]) is None
            or any(line.startswith((b"tree ", b"parent ", b"author ", b"committer "))
                   for line in lines[index+2:])):
        raise ValueError("Invalid commit identity headers")
    # Dedicated bridge branch: exactly one plain root file. No extra entries,
    # links, executable modes, submodules, tree recursion or archive extraction.
    expected_tree = b"100644 " + FILENAME.encode("ascii") + b"\0" + bytes.fromhex(proof.blob_sha)
    if tree != expected_tree:
        raise ValueError("Unsupported Git configuration tree")
    return blob, {"object_format": proof.object_format, "commit_sha": proof.commit_sha,
                  "tree_sha": proof.tree_sha, "blob_sha": proof.blob_sha,
                  "manifest_sha256": hashlib.sha256(blob).hexdigest(),
                  "path": FILENAME, "verification": "git_object_identity_only"}
