"""Bounded, deterministic, quarantined native Skill archive interchange.

The native manifest is an integrity description, not a signature or trust
assertion. Import never extracts to disk, executes scripts or grants access.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import json
import re
import stat
import zipfile
import zlib
from typing import Mapping

from agentic_company.m6_registry_contracts import DIGEST, NAME, VERSION


MAX_ARCHIVE = 4 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024
MAX_FILE = 512 * 1024
MAX_MANIFEST = 32 * 1024
MAX_FILES = 32
MANIFEST = "manifest.json"
SKILL = "SKILL.md"
DIRECTORIES = frozenset({"references", "assets", "scripts"})
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
DENIED_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx")
DENIED_NAMES = frozenset({"credentials", "credentials.json", "secrets", "secrets.json", "id_rsa", "id_ed25519"})
WINDOWS_DEVICES = frozenset({"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                             *(f"lpt{i}" for i in range(1, 10))})


class SkillArchiveError(ValueError):
    """An archive does not satisfy the supported quarantine profile."""


@dataclass(frozen=True, slots=True)
class QuarantinedSkill:
    name: str
    version: str
    license: str
    provenance: str
    content_sha256: str
    files: tuple[tuple[str, bytes], ...]


def _hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _metadata(name: str, version: str, license: str, provenance: str) -> dict[str, str]:
    if not isinstance(name, str) or NAME.fullmatch(name) is None:
        raise SkillArchiveError("Invalid Skill name")
    if not isinstance(version, str) or VERSION.fullmatch(version) is None:
        raise SkillArchiveError("Invalid Skill version")
    for value, maximum in ((license, 120), (provenance, 500)):
        if (not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum
                or len(value) > maximum or any(ord(ch) < 32 or ord(ch) == 127 or 0xD800 <= ord(ch) <= 0xDFFF for ch in value)):
            raise SkillArchiveError("Invalid package metadata")
    return {"name": name, "version": version, "license": license, "provenance": provenance}


def _path(path: str) -> None:
    if path == SKILL:
        return
    if not isinstance(path, str) or len(path) > 240:
        raise SkillArchiveError("Invalid package path")
    parts = path.split("/")
    if not 2 <= len(parts) <= 6 or parts[0] not in DIRECTORIES:
        raise SkillArchiveError("Unsupported package path")
    if any(PART.fullmatch(part) is None or part.endswith(".") or part.lower() in DENIED_NAMES
           or part.lower().endswith(DENIED_SUFFIXES)
           or part.split(".", 1)[0].lower() in WINDOWS_DEVICES for part in parts):
        raise SkillArchiveError("Unsafe package path")


def _validate_files(files: Mapping[str, bytes]) -> None:
    if not 1 <= len(files) <= MAX_FILES or SKILL not in files:
        raise SkillArchiveError("Missing Skill instructions or file limit")
    names: set[str] = set()
    casing: dict[str, str] = {}
    total = 0
    for path, content in files.items():
        _path(path)
        folded = path.lower()
        if folded in names:
            raise SkillArchiveError("Duplicate package path")
        names.add(folded)
        for i in range(1, len(path.split("/")) + 1):
            prefix = "/".join(path.split("/")[:i])
            if casing.setdefault(prefix.lower(), prefix) != prefix:
                raise SkillArchiveError("Case-colliding archive path")
        if not isinstance(content, bytes) or len(content) > MAX_FILE:
            raise SkillArchiveError("Package file limit")
        total += len(content)
        if total > MAX_TOTAL:
            raise SkillArchiveError("Package content limit")
    for name in names:
        parts = name.split("/")
        if any("/".join(parts[:i]) in names for i in range(1, len(parts))):
            raise SkillArchiveError("Package file and directory conflict")
    try:
        instructions = files[SKILL].decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise SkillArchiveError("Skill instructions must be UTF-8") from exc
    if not instructions.strip() or "\x00" in instructions:
        raise SkillArchiveError("Invalid Skill instructions")


def _manifest(metadata: dict[str, str], files: Mapping[str, bytes]) -> bytes:
    return _canonical({
        "format": "agentic-company.skill.v1",
        **metadata,
        "files": [{"path": path, "size": len(content), "sha256": _hash(content)}
                  for path, content in sorted(files.items())],
    })


def export_skill_archive(*, name: str, version: str, license: str,
                         provenance: str, files: Mapping[str, bytes]) -> bytes:
    """Serialize only explicitly selected bytes, with no filesystem access.

    Native export authorization and secret/content review must precede this
    function. It cannot guarantee that arbitrary user content is secret-free.
    """
    if len(files) > MAX_FILES:
        raise SkillArchiveError("Package file limit")
    snapshot: dict[str, bytes] = {}
    for path, content in files.items():
        if len(snapshot) >= MAX_FILES:
            raise SkillArchiveError("Package file limit")
        _path(path)
        if path in snapshot:
            raise SkillArchiveError("Duplicate package path")
        snapshot[path] = content
    metadata = _metadata(name, version, license, provenance)
    _validate_files(snapshot)
    manifest = _manifest(metadata, snapshot)
    if len(manifest) > MAX_MANIFEST:
        raise SkillArchiveError("Package manifest limit")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for path, content in sorted({**snapshot, MANIFEST: manifest}.items()):
            entry = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o600) << 16
            archive.writestr(entry, content)
    raw = stream.getvalue()
    if len(raw) > MAX_ARCHIVE:
        raise SkillArchiveError("Package archive limit")
    return raw


def _strict_object(pairs: list[tuple[str, object]]) -> dict:
    obj: dict = {}
    for key, value in pairs:
        if key in obj:
            raise SkillArchiveError("Duplicate manifest key")
        obj[key] = value
    return obj


def import_skill_archive(raw: bytes, *, expected_sha256: str | None = None) -> QuarantinedSkill:
    """Read and verify a native archive in memory; always return quarantine.

    The optional expected digest pins the exact canonical manifest, whose file
    entries pin each member. Without a trusted external pin, matching hashes
    establish internal consistency only. No action or activation is performed.
    """
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_ARCHIVE:
        raise SkillArchiveError("Package archive limit")
    if expected_sha256 is not None and (not isinstance(expected_sha256, str) or not DIGEST.fullmatch(expected_sha256)):
        raise SkillArchiveError("Invalid expected package digest")
    files: dict[str, bytes] = {}
    manifest: bytes | None = None
    total = 0
    seen: set[str] = set()
    try:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
            entries = archive.infolist()
            if archive.comment:
                raise SkillArchiveError("Unsupported archive comment")
            if not 2 <= len(entries) <= MAX_FILES + 1:
                raise SkillArchiveError("Package entry limit")
            for entry in entries:
                path = entry.filename
                if path != entry.orig_filename or path.lower() in seen:
                    raise SkillArchiveError("Duplicate or truncated package path")
                seen.add(path.lower())
                if path != MANIFEST:
                    _path(path)
                file_type = stat.S_IFMT(entry.external_attr >> 16)
                if (entry.is_dir() or file_type not in (0, stat.S_IFREG)
                        or entry.external_attr & 0x10 or entry.flag_bits & (1 | 0x40 | 0x2000)
                        or entry.comment or entry.extra
                        or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise SkillArchiveError("Unsupported package entry")
                limit = MAX_MANIFEST if path == MANIFEST else MAX_FILE
                if entry.file_size > limit or entry.file_size < 0:
                    raise SkillArchiveError("Package file limit")
                if path != MANIFEST and total + entry.file_size > MAX_TOTAL:
                    raise SkillArchiveError("Package content limit")
                with archive.open(entry) as member:
                    content = member.read(limit + 1)
                if len(content) != entry.file_size or len(content) > limit:
                    raise SkillArchiveError("Package content size mismatch")
                if path == MANIFEST:
                    manifest = content
                else:
                    total += len(content)
                    files[path] = content
    except SkillArchiveError:
        raise
    except (zipfile.BadZipFile, OSError, EOFError, RuntimeError, NotImplementedError, ValueError, zlib.error) as exc:
        raise SkillArchiveError("Invalid package archive") from exc
    _validate_files(files)
    if manifest is None:
        raise SkillArchiveError("Missing package manifest")
    try:
        parsed = json.loads(manifest.decode("utf-8"), object_pairs_hook=_strict_object)
        if not isinstance(parsed, dict):
            raise SkillArchiveError("Invalid package manifest")
        metadata = _metadata(parsed["name"], parsed["version"], parsed["license"], parsed["provenance"])
        canonical = _manifest(metadata, files)
    except SkillArchiveError:
        raise
    except (KeyError, ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise SkillArchiveError("Invalid package manifest") from exc
    if manifest != canonical:
        raise SkillArchiveError("Package manifest or content digest mismatch")
    digest = _hash(canonical)
    if expected_sha256 is not None and digest != expected_sha256:
        raise SkillArchiveError("Unexpected package digest")
    return QuarantinedSkill(**metadata, content_sha256=digest, files=tuple(sorted(files.items())))
