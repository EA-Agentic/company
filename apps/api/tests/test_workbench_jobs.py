"""Exercise the actual Run API with a signed test receipt or a separate Docker runner."""
import json
import os
from pathlib import Path
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
import pytest

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.conversation_runs import link_queued_run
from agentic_company.db import make_session_factory
from agentic_company.main import create_app
from agentic_company.model_run_results import finalize_conversation_run
from agentic_company.model_runs import claim_model_dispatch, prepare_priced_model_run
from agentic_company.oidc import SecuritySettings
from agentic_company.workbench_contract import IMAGE_ENV, b64, sha
from test_managed_artifacts import upload
from test_model_connections import master_key  # noqa: F401
from test_model_run_results import prepared_turn, price
from test_model_runs import setup
from test_tool_grants import grant_body


@pytest.fixture
def completed_attempt(tmp_path, master_key):
    url = f"sqlite:///{tmp_path / 'recorded.db'}"
    with TestClient(create_app(url)) as client:
        wid, agent, _, provider, model = setup(client)
        conv, turns, turn, key = prepared_turn(client, wid, agent)
        price(client, wid, provider, model, 0, 1_000_000)
        engine, factory = make_session_factory(url)
        try:
            with factory.begin() as session:
                rid = prepare_priced_model_run(session, wid, key, agent, 20, 20).id
                link_queued_run(session, SecuritySettings(), "local-operator", wid, conv["id"], turn["id"], rid)
            with factory.begin() as session:
                assert claim_model_dispatch(session, wid, rid)
            with factory.begin() as session:
                finalize_conversation_run(session, wid, rid, turn["id"], "Private result", 3, 4)
            yield client, wid, agent, rid, f"{turns}/{turn['id']}/run", url
        finally:
            engine.dispose()


@pytest.mark.parametrize("capability,image_env,filename", [
    ("terminal.inspect", "M2_WORKBENCH_TEST_IMAGE", "command.json"),
    ("document.outline", "M4_OUTLINE_TEST_IMAGE", "outline.json"),
])
def test_offline_transfer(completed_attempt, monkeypatch, tmp_path, capability, image_env, filename):
    client, wid, agent, rid, path, url = completed_attempt
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts"))
    import workbench_job_runner as runner
    from workbench_payload import document_outline, inspect_text
    from workbench_sandbox import WorkbenchError

    outline = capability == "document.outline"
    inspect = document_outline if outline else inspect_text
    source = ("# Café\r\n```\n# ignored\n```\n## $(echo literal)" if outline else "First line\nCafé").encode()
    base = f"/api/workspaces/{wid}"
    jobs = path + "/workbench-jobs"
    grants = base + f"/organization/agents/{agent}/tool-grants"
    image = os.getenv(image_env, "sha256:" + "a" * 64)
    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv("AGENTIC_COMPANY_WORKBENCH_RUNNER_PUBLIC_KEY", b64(key.public_key().public_bytes_raw()))
    for variable in IMAGE_ENV.values():
        monkeypatch.delenv(variable, raising=False)
    artifact = upload(client, wid, source, visibility="workspace").json()
    target = {"capability": capability, "source_sha256": sha(source),
              "artifact_id": artifact["id"], "image_id": image}
    body = {**grant_body(calls=1), "tool_key": "workbench.fixed", "workbench_target": target}
    assert client.get(jobs).json()["blocker"] == "WORKBENCH_RUNNER_OR_IMAGE_UNCONFIGURED"
    assert client.post(grants, json=body).status_code == 409
    variable = IMAGE_ENV[capability]
    monkeypatch.setenv(variable, image)
    created = client.post(grants, json=body)
    assert created.status_code == 201, created.text
    gid = created.json()["id"]
    request = {"request_id": str(uuid4()), "grant_id": gid, "expected_grant_version": 1,
               "expected_run_id": rid, "confirm_offline_runner_transfer": True}
    assert client.post(jobs, json={**request, "expected_run_id": str(uuid4())}).status_code == 409
    job = client.post(jobs, json=request)
    assert job.status_code == 201, job.text
    job_path = base + "/workbench-jobs/" + job.json()["id"]
    bundle = client.get(job_path + "/bundle").json()
    manifest = bundle["manifest"]
    digest = job.json()["manifest_sha256"]
    assert manifest["native_run_id"] == rid and manifest["grant_id"] == gid
    with pytest.raises(WorkbenchError, match="SOURCE_REVIEW_MISMATCH"):
        runner.checked_bundle({**bundle, "source_b64": b64(b"changed")}, digest, image, key)
    with pytest.raises(WorkbenchError):
        runner.checked_bundle(bundle, digest, "sha256:" + "0" * 64, key)
    if image_env in os.environ:
        root = tmp_path / "output"
        root.mkdir(mode=0o700)
        options = dict(reviewed_sha=digest, approved_image=image, key=key, output_root=root,
                       socket=Path("/var/run/docker.sock"))
        signed = runner.execute(bundle, **options)
        report = json.loads(next(root.glob("*/result.json")).read_text())
        assert signed["receipt"]["status"] == "completed", report
        assert report["verified_controls"]["network"] == "none"
        monkeypatch.setattr(runner, "run", lambda *a, **k: pytest.fail("Job launched twice"))
        assert runner.execute(bundle, **options) == signed
    else:
        # Only the Docker-enabled lane is proof of container execution.
        runner.checked_bundle(bundle, digest, image, key)
        blob = canonical_json(inspect(source))
        receipt = {k: manifest[k] for k in ("version", "job_id", "workspace_id", "native_run_id",
                                            "runner_key_sha256", "sandbox_manifest_sha256")}
        receipt.update(job_manifest_sha256=digest, source_sha256=sha(source), capability=capability,
                       image_id=image, status="completed", error_code=None,
                       artifact={"name": filename, "size_bytes": len(blob), "sha256": sha(blob)})
        signed = {"receipt": receipt, "artifact_b64": b64(blob),
                  "signature_b64": b64(key.sign(canonical_json(receipt)))}
    result = job_path + "/result"
    assert client.post(result, json={**signed, "artifact_b64": b64(b"wrong")}).status_code == 422
    assert client.get(job_path + "/artifact").status_code == 404
    if outline:
        assert inspect(source)["headings"] == [
            {"line": 1, "level": 1, "title": "Café"},
            {"line": 5, "level": 2, "title": "$(echo literal)"},
        ]
        altered = canonical_json({"source_sha256": sha(source), "headings": []})
        forged = {**signed["receipt"], "artifact": {
            "name": filename, "size_bytes": len(altered), "sha256": sha(altered)}}
        assert client.post(result, json={"receipt": forged, "artifact_b64": b64(altered),
            "signature_b64": b64(key.sign(canonical_json(forged)))}).status_code == 422
    received = client.post(result, json=signed)
    assert received.status_code == 200 and received.json()["state"] == "completed", received.text
    with TestClient(create_app(url)) as restarted:
        assert restarted.post(jobs, json=request).json()["id"] == job.json()["id"]
        assert restarted.post(jobs, json={**request, "request_id": str(uuid4())}).status_code == 409
        assert restarted.post(result, json=signed).json() == received.json()
        assert restarted.get(job_path + "/bundle").status_code == 409
        assert restarted.get(jobs).json()["items"][0]["receipt"] == signed["receipt"]
        assert restarted.get(job_path + "/artifact").json() == inspect(source)
        assert restarted.post(f"{grants}/{gid}/revoke", json={"expected_version": 1}).status_code == 200
        assert restarted.get(job_path + "/artifact").status_code == 409
        assert "receipt" not in restarted.get(jobs).json()["items"][0]
