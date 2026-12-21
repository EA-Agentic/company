"""Fixed offline job contract shared by API and operator runner."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import struct
import zlib
from typing import Literal
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from agentic_company.agent_revision_codec import canonical_json

MAX_SOURCE = 256 * 1024
MAX_OUTPUT = 8 * 1024 * 1024
CAPABILITIES = ("terminal.inspect", "browser.screenshot", "document.outline", "document.pdf", "document.docx")
IMAGE_PATTERN = r"^sha256:[a-f0-9]{64}$"
SHA_PATTERN = r"^[a-f0-9]{64}$"
IMAGE_ENV = {
    "terminal.inspect": "AGENTIC_COMPANY_WORKBENCH_TERMINAL_IMAGE_ID",
    "browser.screenshot": "AGENTIC_COMPANY_WORKBENCH_BROWSER_IMAGE_ID",
    "document.outline": "AGENTIC_COMPANY_WORKBENCH_OUTLINE_IMAGE_ID",
    "document.pdf": "AGENTIC_COMPANY_WORKBENCH_EXPORT_IMAGE_ID",
    "document.docx": "AGENTIC_COMPANY_WORKBENCH_EXPORT_IMAGE_ID",
}
ARTIFACT_NAMES = {"terminal.inspect": "command.json", "browser.screenshot": "screenshot.png",
                  "document.outline": "outline.json", "document.pdf": "document.pdf", "document.docx": "document.docx"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(value: str, limit: int) -> bytes:
    if len(value) > 4 * ((limit + 2) // 3):
        raise ValueError("Encoded byte limit")
    data = base64.b64decode(value, validate=True)
    if len(data) > limit or b64(data) != value:
        raise ValueError("Byte limit or encoding mismatch")
    return data


class WorkbenchTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    capability: Literal["terminal.inspect", "browser.screenshot", "document.outline", "document.pdf", "document.docx"]
    artifact_id: UUID
    source_sha256: str = Field(pattern=SHA_PATTERN)
    image_id: str = Field(pattern=IMAGE_PATTERN)


def configured_key():
    try:
        raw = unb64(os.getenv("AGENTIC_COMPANY_WORKBENCH_RUNNER_PUBLIC_KEY", ""), 32)
        if len(raw) != 32:
            return None
        return Ed25519PublicKey.from_public_bytes(raw), sha(raw)
    except (ValueError, TypeError):
        return None


def checked_runner(target):
    key = configured_key()
    if not key or os.getenv(IMAGE_ENV[target.capability]) != target.image_id:
        raise HTTPException(409, "WORKBENCH_RUNNER_OR_IMAGE_UNCONFIGURED")
    return key


def checked_source(session, wid, actor, target, *, lock=False):
    from agentic_company.managed_artifacts import visible_artifact, verified_content
    from agentic_company.mission_documents import authorize_document_artifact
    row = visible_artifact(session, wid, str(target.artifact_id), actor, lock=lock)
    authorize_document_artifact(session, row, actor)
    # V1 grants reference workspace-visible text, never arbitrary host paths or
    # another user's private attachment. Grant records are workspace metadata.
    media = {"text/plain", "text/markdown", "text/csv", "text/html"}
    if (row.visibility != "workspace" or row.sha256 != target.source_sha256
            or row.media_type not in media
            or (target.capability == "browser.screenshot" and row.media_type != "text/html")):
        raise HTTPException(409, "WORKBENCH_SOURCE_SCOPE_CHANGED")
    if target.capability in ("document.pdf", "document.docx"):
        from agentic_company.delivery_exports import delivery_pin
        delivery_pin(session, wid, row.id, actor)
    data = verified_content(row)
    try:
        text = data.decode("utf-8")
        if not data or len(data) > MAX_SOURCE or "\0" in text:
            raise ValueError("Source bounds")
    except (ValueError, UnicodeError):
        raise HTTPException(422, "WORKBENCH_SOURCE_REQUIRES_BOUNDED_UTF8") from None
    return data


class ArtifactReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Literal["command.json", "screenshot.png", "outline.json", "document.pdf", "document.docx"]
    sha256: str = Field(pattern=SHA_PATTERN)
    size_bytes: int = Field(ge=1, le=MAX_OUTPUT)


class RunnerReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    job_manifest_sha256: str = Field(pattern=SHA_PATTERN)
    sandbox_manifest_sha256: str = Field(pattern=SHA_PATTERN)
    job_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    workspace_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    native_run_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    capability: Literal["terminal.inspect", "browser.screenshot", "document.outline", "document.pdf", "document.docx"]
    source_sha256: str = Field(pattern=SHA_PATTERN)
    image_id: str = Field(pattern=IMAGE_PATTERN)
    runner_key_sha256: str = Field(pattern=SHA_PATTERN)
    status: Literal["completed", "failed", "blocked", "unknown"]
    error_code: str | None = Field(default=None, pattern=r"^[A-Z0-9_]{1,80}$")
    artifact: ArtifactReceipt | None = None


class SignedResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt: RunnerReceipt
    signature_b64: str = Field(min_length=88, max_length=88)
    artifact_b64: str = Field(max_length=4 * ((MAX_OUTPUT + 2) // 3))


def validate_png(data: bytes) -> bool:
    # Validate framing, bounds, CRC and exact static viewport. The isolated
    # runner also validates the output. This is not a functional browser test.
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    offset, count, saw_data = 8, 0, False
    while offset + 12 <= len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        if length > MAX_OUTPUT or offset + 12 + length > len(data):
            return False
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        crc = struct.unpack_from(">I", data, offset + 8 + length)[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != crc:
            return False
        if count == 0:
            if kind != b"IHDR" or length != 13 or struct.unpack_from(">II", payload) != (1280, 900):
                return False
        elif kind == b"IHDR":
            return False
        if kind == b"IDAT":
            saw_data = saw_data or bool(payload)
        offset += 12 + length
        count += 1
        if count > 10000:
            return False
        if kind == b"IEND":
            return length == 0 and saw_data and offset == len(data)
    return False


def verify_signed_result(payload, manifest, manifest_sha, source, public_key):
    receipt = payload.receipt.model_dump(mode="json")
    sandbox = manifest["sandbox_manifest"]
    expected = {
        "version": 1, "job_manifest_sha256": manifest_sha,
        "sandbox_manifest_sha256": manifest["sandbox_manifest_sha256"],
        "job_id": manifest["job_id"], "workspace_id": manifest["workspace_id"],
        "native_run_id": manifest["native_run_id"], "capability": sandbox["capability"],
        "source_sha256": sandbox["source_sha256"], "image_id": sandbox["image_id"],
        "runner_key_sha256": manifest["runner_key_sha256"],
    }
    if any(receipt.get(k) != val for k, val in expected.items()):
        raise ValueError("Receipt scope mismatch")
    raw = canonical_json(receipt)
    try:
        public_key.verify(unb64(payload.signature_b64, 64), raw)
    except (InvalidSignature, ValueError):
        raise ValueError("Untrusted runner receipt") from None
    artifact = unb64(payload.artifact_b64, MAX_OUTPUT)
    if receipt["status"] != "completed":
        if artifact or receipt["artifact"] is not None or not receipt["error_code"]:
            raise ValueError("Non-completed receipt must not carry an artifact")
        return raw, artifact
    metadata = receipt["artifact"]
    if (not metadata or receipt["error_code"] is not None or not artifact
            or metadata["name"] != ARTIFACT_NAMES[receipt["capability"]]
            or metadata["size_bytes"] != len(artifact) or metadata["sha256"] != sha(artifact)):
        raise ValueError("Artifact digest mismatch")
    if receipt["capability"] == "terminal.inspect":
        if len(artifact) > 1024:
            raise ValueError("Metadata limit")
        from agentic_company.agent_revision_codec import _strict_pairs, _invalid_constant
        observed = json.loads(artifact, object_pairs_hook=_strict_pairs, parse_constant=_invalid_constant)
        text = source.decode("utf-8")
        expected_metadata = {"command": "inspect_text_v1", "source_sha256": sha(source),
                             "bytes": len(source),
                             "lines": text.count("\n") + int(bool(text and not text.endswith("\n")))}
        if (observed != expected_metadata or type(observed["bytes"]) is not int
                or type(observed["lines"]) is not int):
            raise ValueError("Text metadata mismatch")
    elif receipt["capability"] in ("document.pdf", "document.docx"):
        from agentic_company.delivery_exports import validate_export
        validate_export(artifact, receipt["capability"])
    elif receipt["capability"] == "document.outline":
        # Reconstruct the bounded profile independently of the untrusted runner output.
        text = source.decode("utf-8")
        if any(ord(c) < 32 and c not in "\t\r\n" for c in text):
            raise ValueError("Invalid outline input")
        headings = []
        fenced = False
        for line_no, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
            if line.lstrip().startswith(chr(96) * 3):
                fenced = not fenced
                continue
            match = re.fullmatch(r"(#{1,6})[ \t]+(.+?)\s*", line)
            if match and not fenced:
                headings.append({"line": line_no, "level": len(match[1]), "title": match[2][:256]})
                if len(headings) > 512:
                    raise ValueError("Too many headings")
        expected = json.dumps({"source_sha256": sha(source), "headings": headings},
                              sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        if artifact != expected:
            raise ValueError("Document outline mismatch")
    elif not validate_png(artifact):
        raise ValueError("Static screenshot integrity failed")
    return raw, artifact
