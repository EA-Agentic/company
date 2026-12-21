"""Synthetic Ed25519 trust policy verification (no archive activation or live I/O)."""
import json
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from agentic_company.signed_skill_packages import (
    SkillTrustError, TRUST_SECRET, require_trust, sign, trust_for, verify,
)


@pytest.fixture
def trust_file(tmp_path, monkeypatch):
    path = tmp_path / "synthetic-trust.json"
    path.touch(mode=0o600)
    monkeypatch.delenv(TRUST_SECRET, raising=False)
    monkeypatch.setenv(TRUST_SECRET + "_FILE", str(path))
    return path


def configure(path, workspace, *signatures, required=True):
    path.write_text(json.dumps({
        "schema_version": 1,
        "workspaces": {
            workspace: {"require_signed": required,
                        "keys": {v["signer_key_id"]: v["public_key"] for v in signatures}}
        },
    }))


@pytest.mark.parametrize("kind", ["native", "agent_skills"])
def test_detached_identity_and_live_trust_rotation(trust_file, kind):
    workspace, other = str(uuid4()), str(uuid4())
    archive, manifest = "a" * 64, "b" * 64
    key, rotated = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    exact = (workspace, kind, archive, manifest)
    old = sign(key, *exact)
    new = sign(rotated, *exact)

    def verify_current(identity, signed):
        return require_trust(*identity, signed["signer_key_id"], signed["signature"])

    configure(trust_file, workspace, old)
    assert verify_current(exact, old) is True
    assert verify_current(exact, old) is True  # verification has no activation effect
    with pytest.raises(SkillTrustError):
        require_trust(*exact)
    assert require_trust(other, kind, archive, manifest) is False
    for identity in (
        (other, kind, archive, manifest),
        (workspace, "agent_skills" if kind == "native" else "native", archive, manifest),
        (workspace, kind, "c" * 64, manifest),
        (workspace, kind, archive, "c" * 64),
    ):
        with pytest.raises(SkillTrustError):
            verify_current(identity, old)
    with pytest.raises(SkillTrustError):
        verify_current(exact, new)
    for forged in ({**old, "signature": new["signature"]}, {**old, "signature": "!" * 88},
                   {**old, "signature": old["signature"] + "\n"}):
        with pytest.raises(SkillTrustError):
            verify_current(exact, forged)
    with pytest.raises(SkillTrustError):
        verify(rotated.public_key().public_bytes_raw(), *exact, old["signer_key_id"], old["signature"])
    # Overlap both explicit keys, then remove old; trust is re-read per admission.
    configure(trust_file, workspace, old, new)
    assert verify_current(exact, old) and verify_current(exact, new)
    configure(trust_file, workspace, new)
    with pytest.raises(SkillTrustError):
        verify_current(exact, old)
    assert verify_current(exact, new)
    configure(trust_file, workspace, new, required=False)
    assert require_trust(*exact) is False
    with pytest.raises(SkillTrustError):
        verify_current(exact, old)


def test_trust_file_fails_closed_on_missing_duplicate_and_bad_mode(trust_file, monkeypatch):
    workspace = str(uuid4())
    for malformed in ("", "{}", '{"schema_version":1,"schema_version":1,"workspaces":{}}',
                      '{"schema_version":true,"workspaces":{}}', '{"schema_version":1,"workspaces":[]}'):
        trust_file.write_text(malformed)
        with pytest.raises(SkillTrustError):
            trust_for(workspace)
    configure(trust_file, workspace)
    assert trust_for(workspace) == (True, {})
    trust_file.chmod(0o644)
    with pytest.raises(SkillTrustError):
        trust_for(workspace)
    trust_file.chmod(0o600)
    monkeypatch.setenv(TRUST_SECRET, "{}")
    with pytest.raises(SkillTrustError):
        trust_for(workspace)
    monkeypatch.delenv(TRUST_SECRET)
    trust_file.unlink()
    with pytest.raises(SkillTrustError):
        trust_for(workspace)
    monkeypatch.delenv(TRUST_SECRET + "_FILE")
    assert trust_for(workspace) == (False, {})
