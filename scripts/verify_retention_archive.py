"""Verify private copies against the reviewed native retention manifest offline."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from uuid import UUID

from store_audit_export import read_private, unique_pairs
from agentic_company.agent_revision_codec import canonical_json


def verify(directory, workspace, expected):
    if str(UUID(workspace)) != workspace:
        raise ValueError("Invalid workspace")
    raw = read_private(directory / "manifest.json", 128 * 1024)
    manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
    if (not isinstance(manifest, dict) or hashlib.sha256(canonical_json(manifest)).hexdigest() != expected
            or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1
            or manifest.get("scope") != "current_owner_in_workspace" or manifest.get("workspace_id") != workspace):
        raise ValueError("Manifest mismatch")
    items = manifest.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 16:
        raise ValueError("Invalid archive count")
    seen = set()
    total = 0
    for entry in items:
        if not isinstance(entry, dict):
            raise ValueError("Invalid entry")
        key = entry.get("artifact_id")
        size = entry.get("size_bytes")
        if (not isinstance(key, str) or str(UUID(key)) != key or key in seen
                or type(size) is not int or not 0 <= size <= 2 * 1024 * 1024
                or entry.get("download_href") != f"/api/workspaces/{workspace}/artifacts/{key}/content"):
            raise ValueError("Invalid artifact reference")
        seen.add(key)
        # User filenames and download references are never opened or executed.
        data = read_private(directory / key, size)
        if len(data) != size or hashlib.sha256(data).hexdigest() != entry.get("sha256"):
            raise ValueError("Artifact mismatch")
        total += size
    if type(manifest.get("size_bytes")) is not int or total != manifest["size_bytes"]:
        raise ValueError("Total mismatch")
    return {"verified_items": len(seen), "verified_bytes": total, "manifest_sha256": expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--expected-sha256", required=True)
    args = parser.parse_args()
    try:
        result = verify(args.directory, args.workspace_id, args.expected_sha256)
    except (OSError, ValueError, RecursionError, OverflowError):
        print("Archive verification failed", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
