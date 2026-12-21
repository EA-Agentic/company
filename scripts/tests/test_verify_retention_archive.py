import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_retention_archive import canonical_json, verify


class RetentionArchive(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.directory = Path(root.name)
        self.workspace, self.key = str(uuid4()), str(uuid4())
        data = b"synthetic content"
        self.file = self.directory / self.key
        self.file.write_bytes(data)
        self.file.chmod(0o600)
        self.item = {"artifact_id": self.key, "filename": "../unused", "size_bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest(),
                     "download_href": f"/api/workspaces/{self.workspace}/artifacts/{self.key}/content"}
        self.manifest = {"schema_version": 1, "workspace_id": self.workspace,
                         "scope": "current_owner_in_workspace", "items": [self.item], "size_bytes": len(data)}

    def write(self):
        raw = canonical_json(self.manifest)
        path = self.directory / "manifest.json"
        path.write_bytes(raw)
        path.chmod(0o600)
        return hashlib.sha256(raw).hexdigest()

    def test_scope_integrity_and_permissions(self):
        pin = self.write()
        self.assertEqual(verify(self.directory, self.workspace, pin)["verified_items"], 1)
        with self.assertRaises(ValueError):
            verify(self.directory, str(uuid4()), pin)
        with self.assertRaises(ValueError):
            verify(self.directory, self.workspace, "0" * 64)
        self.file.chmod(0o644)
        with self.assertRaises(ValueError):
            verify(self.directory, self.workspace, pin)
        self.file.chmod(0o600)
        self.file.write_bytes(b"x" * self.item["size_bytes"])
        with self.assertRaises(ValueError):
            verify(self.directory, self.workspace, pin)

    def test_duplicate_and_path_substitution(self):
        self.manifest["items"].append(self.item)
        self.manifest["size_bytes"] *= 2
        with self.assertRaises(ValueError):
            verify(self.directory, self.workspace, self.write())
        self.manifest["items"].pop()
        self.manifest["size_bytes"] //= 2
        self.item["artifact_id"] = "../other"
        with self.assertRaises(ValueError):
            verify(self.directory, self.workspace, self.write())
