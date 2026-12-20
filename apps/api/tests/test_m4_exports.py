"""CAP-04. Signed workspace exports, parser checks and stale-link rejection."""
from io import BytesIO
import json
import os
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pypdf import PdfReader
import pytest

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.db import ModelRunRow
from agentic_company.delivery_exports import MEDIA_TYPES, PROFILE, validate_export
from agentic_company.workbench_contract import IMAGE_ENV, b64, sha
from test_model_connections import master_key  # noqa: F401
from test_native_task_text_delivery import checked, dispatch_final
from test_task_document_returns import attachment
from test_task_native_execution import native_task, start_task  # noqa: F401
from test_tool_grants import grant_body
from test_workbench_jobs import completed_attempt  # noqa: F401

SAMPLE = "# Caf\u00e9\n- First\n| Date | Size |\n| --- | --- |\n| May | 32 |\n```\nx < 2\n```\n"


@pytest.fixture
def renderer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts"))
    from workbench_payload import deterministic_result
    return deterministic_result


@pytest.mark.parametrize("kind", MEDIA_TYPES)
def test_offline_export(native_task, kind, renderer, monkeypatch, tmp_path):
    import workbench_job_runner as runner
    api, factory, _, wid, task_url, task, documents, _ = native_task
    _, run = start_task(api, factory, wid, task_url + "/native-run", task)
    dispatch_final(native_task, run, {"text_deliverable": SAMPLE})
    body = attachment({"child": checked(api.get(task_url), 200), "turn_id": run["turn_id"], "content": SAMPLE})
    doc = checked(api.post(documents, json=body), 201)
    image = os.environ.get("M4_EXPORT_TEST_IMAGE", "sha256:" + "a" * 64)
    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv("AGENTIC_COMPANY_WORKBENCH_RUNNER_PUBLIC_KEY", b64(key.public_key().public_bytes_raw()))
    monkeypatch.setenv(IMAGE_ENV[kind], image)
    with factory() as session:
        agent = session.get(ModelRunRow, run["run_id"]).agent_id
    base = f"/api/workspaces/{wid}"
    grants = base + f"/organization/agents/{agent}/tool-grants"
    target = {"capability": kind, "source_sha256": doc["content_sha256"],
              "artifact_id": doc["artifact_id"], "image_id": image}
    grant = checked(api.post(grants, json={**grant_body(calls=1),
                    "tool_key": "workbench.fixed", "workbench_target": target}), 201)
    jobs = base + f"/conversations/{run['conversation_id']}/turns/{run['turn_id']}/run/workbench-jobs"
    request = {"request_id": str(uuid4()), "grant_id": grant["id"], "expected_grant_version": 1,
               "expected_run_id": run["run_id"], "confirm_offline_runner_transfer": True}
    job = checked(api.post(jobs, json=request), 201)
    assert job["delivery"] == {"document_id": doc["id"], "revision": doc["revision"],
                               "source_manifest_sha256": doc["source_manifest_sha256"], "profile": PROFILE}
    assert checked(api.post(jobs, json=request), 201)["id"] == job["id"]
    path = base + "/workbench-jobs/" + job["id"]
    bundle = checked(api.get(path + "/bundle"), 200)
    manifest = bundle["manifest"]
    digest = job["manifest_sha256"]
    _, _, source = runner.checked_bundle(bundle, digest, image, key)
    blob = renderer(kind, source)
    assert renderer(kind, source) == blob

    def sign(data):
        receipt = {k: manifest[k] for k in ("version", "job_id", "workspace_id", "native_run_id",
                                            "runner_key_sha256", "sandbox_manifest_sha256")}
        receipt.update(job_manifest_sha256=digest, source_sha256=sha(source), capability=kind,
                       image_id=image, status="completed", error_code=None,
                       artifact={"name": kind, "size_bytes": len(data), "sha256": sha(data)})
        return {"receipt": receipt, "artifact_b64": b64(data),
                "signature_b64": b64(key.sign(canonical_json(receipt)))}

    assert api.post(path + "/result", json=sign(blob[:-18])).status_code == 422
    if "M4_EXPORT_TEST_IMAGE" in os.environ:
        root = tmp_path / "output"
        root.mkdir(mode=0o700)
        signed = runner.execute(bundle, reviewed_sha=digest, approved_image=image, key=key,
                                output_root=root, socket=Path("/var/run/docker.sock"))
        report = json.loads(next(root.glob("*/result.json")).read_text())
        assert report["status"] == "completed", report
        assert report["verified_controls"]["network"] == "none"
    else:
        # Simulate the operator reconciling local evidence after a restart.
        # This branch exercises signing, not container isolation.
        root = tmp_path / "output"
        root.mkdir(mode=0o700)
        directory = root / f"{wid}.{job['id']}"
        directory.mkdir(mode=0o700)
        attempt = {"workspace_id": wid, "run_id": job["id"], "capability": kind,
                   "manifest_sha256": manifest["sandbox_manifest_sha256"],
                   "source_sha256": sha(source), "sandbox_image_id": image}
        monkeypatch.setattr(runner, "_read_receipt", lambda _: attempt)

        def observed(**kwargs):
            current = (directory / kind).read_bytes()
            return {"status": "completed", "artifact": {
                "name": kind, "sha256": sha(current), "size_bytes": len(current)}}

        monkeypatch.setattr(runner, "status", observed)
        options = dict(reviewed_sha=digest, approved_image=image, key=key, output_root=root, socket=None)
        (directory / kind).write_bytes(renderer(kind, b"different content"))
        with pytest.raises(runner.WorkbenchError, match="EXPORT_REPRODUCTION_MISMATCH"):
            runner.execute(bundle, **options)
        (directory / kind).write_bytes(blob)
        signed = runner.execute(bundle, **options)
        assert signed == sign(blob)
    received = checked(api.post(path + "/result", json=signed), 200)
    assert checked(api.post(path + "/result", json=signed), 200) == received
    downloaded = api.get(path + "/artifact")
    assert downloaded.status_code == 200 and downloaded.content == blob
    assert downloaded.headers["content-type"] == MEDIA_TYPES[kind]
    assert downloaded.headers["cache-control"] == "no-store"
    assert checked(api.get(documents + "/" + doc["id"]), 200)["review_version"] == 0
    assert api.get(path.replace(wid, str(uuid4())) + "/artifact").status_code == 404
    if kind == "document.pdf":
        assert api.delete(base + "/artifacts/" + doc["artifact_id"]).status_code == 204
        assert api.get(path + "/artifact").status_code == 404
        assert api.post(path + "/result", json=signed).status_code == 404
        assert api.get(path).status_code == 404
    else:
        assert api.post(grants + "/" + grant["id"] + "/revoke", json={"expected_version": 1}).status_code == 200
        assert api.get(path + "/artifact").status_code == 409


@pytest.mark.parametrize("kind", MEDIA_TYPES)
def test_long_export_structure(kind, renderer, monkeypatch):
    monkeypatch.setattr("socket.socket.connect", lambda *args: pytest.fail("No network allowed"))
    content = SAMPLE + '<script>x</script>\n![asset](https://example.invalid/a)\n' + "wrapped text\n" * 100
    blob = renderer(kind, content.encode())
    validate_export(blob, kind)
    if kind == "document.pdf":
        parsed = PdfReader(BytesIO(blob), strict=True)
        assert len(parsed.pages) >= 3
        text = "".join(page.extract_text() for page in parsed.pages)
    else:
        with ZipFile(BytesIO(blob)) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
            assert len(root.findall(".//{*}tr")) == 2
            assert not root.findall(".//{*}script")
            text = "".join(root.itertext())
    assert "Caf\u00e9" in text and "x < 2" in text and text.count("wrapped text") == 100
    assert "<script>x</script>" in text and "example.invalid" in text
    with pytest.raises(ValueError, match="DOCUMENT_TABLE_LIMIT"):
        renderer(kind, b"|1|2|3|4|5|6|7|")
    with pytest.raises(ValueError, match="DOCUMENT_TOO_LARGE"):
        renderer(kind, b"a" * 262145)

def test_export_fails_closed_for_unsupported_or_missing_fonts(renderer, monkeypatch):
    import reportlab

    with pytest.raises(ValueError, match="EXPORT_FONT_UNSUPPORTED"):
        renderer("document.pdf", "\U0001f34e".encode())
    monkeypatch.setattr(reportlab, "__file__", "/unavailable/__init__.py")
    with pytest.raises(ValueError, match="EXPORT_FONT_MISSING"):
        renderer("document.pdf", b"no substitutions")


def test_export_managed_upload_is_not_a_delivery(completed_attempt, monkeypatch):
    from test_managed_artifacts import upload

    client, wid, agent, *_ = completed_attempt
    image = "sha256:" + "b" * 64
    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv("AGENTIC_COMPANY_WORKBENCH_RUNNER_PUBLIC_KEY", b64(key.public_key().public_bytes_raw()))
    monkeypatch.setenv(IMAGE_ENV["document.docx"], image)
    artifact = upload(client, wid, b"example", visibility="workspace").json()
    target = {"capability": "document.docx", "source_sha256": sha(b"example"),
              "artifact_id": artifact["id"], "image_id": image}
    grants = f"/api/workspaces/{wid}/organization/agents/{agent}/tool-grants"
    denied = client.post(grants, json={**grant_body(), "tool_key": "workbench.fixed", "workbench_target": target})
    assert denied.status_code == 409 and denied.json()["detail"] == "EXPORT_REQUIRES_MARKDOWN_DELIVERY"
