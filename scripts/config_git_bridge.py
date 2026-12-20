#!/usr/bin/env python3
"""Explicit offline Git bridge for native same-workspace reference manifests.

Requires the API package on PYTHONPATH. Uses a trusted local bare repository
and one dedicated branch. Never fetches, pushes, checks out or executes code.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from agentic_company.agent_revision_codec import canonical_json, _strict_pairs, _invalid_constant
from agentic_company.config_git_bridge import (
    FILENAME, MAX_COMMIT, MAX_TREE, MAX_MANIFEST, HEX, verify_git_proof, object_hash,
)

REF = "refs/heads/agentic-config"


class BridgeError(ValueError):
    pass


class Repository:
    def __init__(self, path: Path, home: str):
        self.path = path.resolve(strict=True)
        if not self.path.is_dir():
            raise BridgeError("Bare repository directory required")
        self.env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": home,
                    "XDG_CONFIG_HOME": home, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_NO_REPLACE_OBJECTS": "1",
                    "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "",
                    "GIT_AUTHOR_NAME": "Agentic Company config bridge",
                    "GIT_AUTHOR_EMAIL": "bridge@localhost",
                    "GIT_COMMITTER_NAME": "Agentic Company config bridge",
                    "GIT_COMMITTER_EMAIL": "bridge@localhost"}
        if self.call("rev-parse", "--is-bare-repository").strip() != b"true":
            raise BridgeError("Use a trusted local bare repository")
        self.algorithm = self.call("rev-parse", "--show-object-format").decode("ascii").strip()
        if self.algorithm not in ("sha1", "sha256"):
            raise BridgeError("Unsupported object format")
        self.width = 40 if self.algorithm == "sha1" else 64

    def call(self, *args, data=None, allow_missing=False):
        command = ["git", "--no-replace-objects", "--git-dir=" + str(self.path),
                   "-c", "core.hooksPath=" + os.devnull, "-c", "credential.helper=",
                   "-c", "submodule.recurse=false", *args]
        try:
            result = subprocess.run(command, env=self.env, cwd=self.path,
                                    input=data, capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise BridgeError("Git operation unavailable") from None
        if result.returncode:
            if allow_missing and result.returncode == 1:
                return None
            raise BridgeError("Git operation rejected")
        return result.stdout

    def oid(self, value):
        if not isinstance(value, str) or len(value) != self.width or not HEX.fullmatch(value):
            raise BridgeError("Exact full Git object ID required")
        return value

    def object(self, kind, oid, maximum):
        self.oid(oid)
        actual_type = self.call("cat-file", "-t", oid).strip()
        size = int(self.call("cat-file", "-s", oid))
        if actual_type != kind.encode("ascii") or not 1 <= size <= maximum:
            raise BridgeError("Unexpected Git object type or size")
        raw = self.call("cat-file", kind, oid)
        if len(raw) != size or object_hash(kind, raw, self.algorithm) != oid:
            raise BridgeError("Git object integrity failed")
        return raw

    def proof(self, commit_sha):
        commit = self.object("commit", self.oid(commit_sha), MAX_COMMIT)
        first = commit.split(b"\n", 1)[0]
        if not first.startswith(b"tree "):
            raise BridgeError("Missing tree identity")
        tree_sha = self.oid(first[5:].decode("ascii"))
        tree = self.object("tree", tree_sha, MAX_TREE)
        prefix = b"100644 " + FILENAME.encode("ascii") + b"\0"
        if not tree.startswith(prefix) or len(tree) != len(prefix) + self.width // 2:
            raise BridgeError("Bridge requires exactly one plain manifest file")
        blob_sha = self.oid(tree[len(prefix):].hex())
        manifest = self.object("blob", blob_sha, MAX_MANIFEST)
        encoded = lambda raw: base64.b64encode(raw).decode("ascii")
        proof = {"format": "agentic-company/git-proof-v1", "object_format": self.algorithm,
                 "commit_sha": commit_sha, "tree_sha": tree_sha, "blob_sha": blob_sha,
                 "commit_b64": encoded(commit), "tree_b64": encoded(tree),
                 "manifest_b64": encoded(manifest)}
        verify_git_proof(proof)
        return proof

    def export(self, manifest: bytes, expected_head: str, expected_sha: str):
        if hashlib.sha256(manifest).hexdigest() != expected_sha:
            raise BridgeError("Manifest review digest mismatch")
        if expected_head == "empty":
            previous = "0" * self.width
        else:
            previous = self.oid(expected_head)
            self.proof(previous)  # Never discard unrelated Git files.
        # A symbolic bridge branch would redirect a normal update-ref to
        # another branch. Refuse it and use non-dereferencing CAS on update.
        if self.call("symbolic-ref", "--quiet", REF, allow_missing=True):
            raise BridgeError("Bridge ref must not be symbolic")
        refs = self.call("for-each-ref", "--format=%(refname) %(objectname)", REF).decode("ascii").splitlines()
        exact = [line.split(" ", 1)[1] for line in refs if line.startswith(REF + " ")]
        if len(exact) > 1 or (exact[0] if exact else "0" * self.width) != previous:
            raise BridgeError("Bridge ref diverged; inspect current head")
        blob = self.oid(self.call("hash-object", "-w", "--stdin", data=manifest).decode("ascii").strip())
        tree = self.oid(self.call("mktree", data=f"100644 blob {blob}\t{FILENAME}\n".encode()).decode("ascii").strip())
        args = ["commit-tree", tree]
        if expected_head != "empty":
            args.extend(["-p", previous])
        commit = self.oid(self.call(*args, "-m", "Export reviewed native configuration references").decode("ascii").strip())
        proof = self.proof(commit)
        if verify_git_proof(proof)[0] != manifest:
            raise BridgeError("Export readback mismatch")
        # Atomic compare-and-swap; never rewrite a diverged ref.
        self.call("update-ref", "--no-deref", REF, commit, previous)
        return proof


def read_manifest(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_MANIFEST + 1)
    if not raw or len(raw) > MAX_MANIFEST:
        raise BridgeError("Manifest size limit exceeded")
    obj = json.loads(raw, object_pairs_hook=_strict_pairs, parse_constant=_invalid_constant)
    if not isinstance(obj, dict) or set(obj) != {"format", "workspace_id", "tree", "tree_sha256"} or obj["format"] != "agentic-company/config-refs-v1":
        raise BridgeError("Expected portable reference manifest (not API wrapper)")
    tree = obj["tree"]
    if not isinstance(tree, dict) or tree.get("workspace_id") != obj["workspace_id"]:
        raise BridgeError("Manifest scope mismatch")
    if hashlib.sha256(canonical_json(tree)).hexdigest() != obj["tree_sha256"]:
        raise BridgeError("Manifest tree hash mismatch")
    # Native API verifies every referenced resource and dependency on import.
    return canonical_json(obj)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-dir", required=True, type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    incoming = actions.add_parser("import-proof")
    incoming.add_argument("--commit", required=True)
    outgoing = actions.add_parser("export")
    outgoing.add_argument("--manifest", type=Path, required=True)
    outgoing.add_argument("--expected-manifest-sha256", required=True)
    outgoing.add_argument("--expected-head", required=True, help="Full prior head or empty")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="agentic-config-git-") as home:
            repo = Repository(args.git_dir, home)
            if args.action == "import-proof":
                proof = repo.proof(args.commit)
            else:
                manifest = read_manifest(args.manifest)
                proof = repo.export(manifest, args.expected_head, args.expected_manifest_sha256)
            sys.stdout.write(json.dumps(proof, sort_keys=True, separators=(",", ":")) + "\n")
        return 0
    except (ValueError, OSError, UnicodeError, RecursionError) as exc:
        # Keep local paths, private manifest bytes and Git stderr out of logs.
        print("Configuration Git bridge rejected: " + (str(exc) if isinstance(exc, BridgeError) else "invalid data"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
