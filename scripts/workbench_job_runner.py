#!/usr/bin/env python3
"""Separate trusted operator runner for exact native Workbench input bundles.

No API credentials or DB access. The sandbox receives no signing key. Run on
an operator-managed host with the API package and scripts on PYTHONPATH.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from agentic_company.agent_revision_codec import canonical_json, _strict_pairs, _invalid_constant
from agentic_company.workbench_contract import (
    CAPABILITIES, ARTIFACT_NAMES, MAX_SOURCE, MAX_OUTPUT, RunnerReceipt, SignedResult,
    sha, b64, unb64, verify_signed_result,
)
from workbench_sandbox import Manifest, WorkbenchError, _private_directory, _read_bounded, _read_receipt, run, status


def signing_key(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise WorkbenchError("PRIVATE_RUNNER_KEY_REQUIRED")
        raw = stream.read(33)
    if len(raw) != 32:
        raise WorkbenchError("INVALID_RUNNER_KEY")
    return Ed25519PrivateKey.from_private_bytes(raw)


def checked_bundle(bundle, reviewed_sha, approved_image, key):
    if not isinstance(bundle, dict) or set(bundle) != {"manifest", "manifest_sha256", "source_b64"}:
        raise WorkbenchError("INVALID_JOB_BUNDLE")
    manifest = bundle["manifest"]
    if (not isinstance(manifest, dict) or set(manifest) - {"delivery", "browser_observation"} != {"version", "workspace_id", "job_id",
            "native_run_id", "grant_id", "grant_version", "artifact_id", "runner_key_sha256",
            "sandbox_manifest", "sandbox_manifest_sha256"}
            or type(manifest["version"]) is not int or manifest["version"] != 1
            or sha(canonical_json(manifest)) != reviewed_sha or bundle["manifest_sha256"] != reviewed_sha):
        raise WorkbenchError("JOB_REVIEW_MISMATCH")
    for field in ("workspace_id", "job_id", "native_run_id", "grant_id", "artifact_id"):
        if str(UUID(manifest[field])) != manifest[field]:
            raise WorkbenchError("INVALID_JOB_ID")
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    if sha(pub) != manifest["runner_key_sha256"]:
        raise WorkbenchError("RUNNER_KEY_MISMATCH")
    sandbox_raw = canonical_json(manifest["sandbox_manifest"])
    sandbox = Manifest.review(sandbox_raw, manifest["sandbox_manifest_sha256"], approved_image)
    if (sandbox.workspace_id != manifest["workspace_id"] or sandbox.run_id != manifest["job_id"]
            or sandbox.capability not in CAPABILITIES
            or sandbox.source_path != ("source.html" if sandbox.capability == "browser.screenshot" else "source.txt")):
        raise WorkbenchError("INVALID_FIXED_JOB_SCOPE")
    if sandbox.capability in ("document.pdf", "document.docx"):
        delivery = manifest.get("delivery")
        if (not isinstance(delivery, dict) or set(delivery) != {
                "profile", "document_id", "revision", "source_manifest_sha256"}
                or delivery["profile"] != "workbench-export-v2"
                or type(delivery["revision"]) is not int or delivery["revision"] < 1
                or not isinstance(delivery["document_id"], str)
                or str(UUID(delivery["document_id"])) != delivery["document_id"]
                or not isinstance(delivery["source_manifest_sha256"], str)
                or not re.fullmatch(r"[a-f0-9]{64}", delivery["source_manifest_sha256"])):
            raise WorkbenchError("INVALID_DELIVERY_PIN")
    elif "delivery" in manifest:
        raise WorkbenchError("UNEXPECTED_DELIVERY_PIN")
    if "browser_observation" in manifest:
        pin = manifest["browser_observation"]
        if (sandbox.capability != "browser.screenshot" or not isinstance(pin, dict)
                or set(pin) != {"id", "sha256"} or not isinstance(pin["id"], str)
                or not re.fullmatch(r"[a-f0-9-]{36}", pin["id"]) or str(UUID(pin["id"])) != pin["id"]
                or not isinstance(pin["sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", pin["sha256"])):
            raise WorkbenchError("INVALID_BROWSER_PIN")
    source = unb64(bundle["source_b64"], MAX_SOURCE)
    if not source or b"\0" in source or sha(source) != sandbox.source_sha256:
        raise WorkbenchError("SOURCE_REVIEW_MISMATCH")
    source.decode("utf-8")
    return manifest, sandbox, source


def execute(bundle, *, reviewed_sha, approved_image, key, output_root, socket):
    manifest, sandbox, source = checked_bundle(bundle, reviewed_sha, approved_image, key)
    root = _private_directory(output_root.resolve(strict=True))
    destination = root / f"{sandbox.workspace_id}.{sandbox.run_id}"
    expected = {"workspace_id": sandbox.workspace_id, "run_id": sandbox.run_id,
                "capability": sandbox.capability, "manifest_sha256": manifest["sandbox_manifest_sha256"],
                "source_sha256": sandbox.source_sha256, "sandbox_image_id": sandbox.image_id}
    if not destination.exists():
        with tempfile.TemporaryDirectory(prefix="agentic-workbench-input-") as directory:
            tree = Path(directory)
            (tree / sandbox.source_path).write_bytes(source)
            report = run(sandbox, manifest_sha=manifest["sandbox_manifest_sha256"],
                         worktree=tree, output_root=root, socket=socket)
    else:
        # Never launch another container for an existing local job. Reconcile
        # only recorded output; partial or missing evidence remains unknown.
        report = None
    blob = b""
    if destination.exists():
        attempt = _read_receipt(_private_directory(destination) / "attempt.json")
        if any(attempt.get(k) != val for k, val in expected.items()):
            raise WorkbenchError("EXISTING_JOB_IDENTITY_MISMATCH")
        observed = status(output_root=root, workspace_id=sandbox.workspace_id, run_id=sandbox.run_id)
        state = observed["status"]
        if state == "completed":
            blob = _read_bounded(destination / ARTIFACT_NAMES[sandbox.capability], MAX_OUTPUT)
    else:
        if not report or any(report.get(k) != val for k, val in expected.items()) or report.get("status") != "blocked":
            raise WorkbenchError("JOB_ATTEMPT_UNAVAILABLE")
        state = "blocked"
    artifact = ({"name": ARTIFACT_NAMES[sandbox.capability], "sha256": sha(blob), "size_bytes": len(blob)}
                if state == "completed" else None)
    if state == "completed" and (not blob or artifact != observed.get("artifact")):
        raise WorkbenchError("ARTIFACT_READBACK_MISMATCH")
    if state == "completed" and sandbox.capability in ("document.pdf", "document.docx"):
        # Reconciliation must also reproduce bytes when no container was launched.
        from workbench_payload import deterministic_result
        if blob != deterministic_result(sandbox.capability, source):
            raise WorkbenchError("EXPORT_REPRODUCTION_MISMATCH")
    receipt = RunnerReceipt(version=1, job_manifest_sha256=reviewed_sha,
        sandbox_manifest_sha256=manifest["sandbox_manifest_sha256"], job_id=sandbox.run_id,
        workspace_id=sandbox.workspace_id, native_run_id=manifest["native_run_id"],
        capability=sandbox.capability, source_sha256=sandbox.source_sha256, image_id=sandbox.image_id,
        runner_key_sha256=manifest["runner_key_sha256"], status=state,
        error_code=None if state == "completed" else "WORKBENCH_" + state.upper(),
        artifact=artifact)
    signed = SignedResult(receipt=receipt, signature_b64=b64(key.sign(canonical_json(receipt.model_dump(mode="json")))),
                          artifact_b64=b64(blob))
    verify_signed_result(signed, manifest, reviewed_sha, source, key.public_key())
    return signed.model_dump(mode="json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--approved-image", required=True)
    parser.add_argument("--signing-key", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--socket", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = _read_bounded(args.bundle, 512 * 1024)
        bundle = json.loads(raw, object_pairs_hook=_strict_pairs, parse_constant=_invalid_constant)
        result = execute(bundle, reviewed_sha=args.expected_manifest_sha256, approved_image=args.approved_image,
                         key=signing_key(args.signing_key), output_root=args.output_root, socket=args.socket)
        sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
        return 0
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        print("Workbench job rejected or incomplete; inspect local attempt before any new job", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
