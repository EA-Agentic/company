"""Exercise the external write against a disposable, stateful HTTPS target."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import socket
import ssl
from threading import Thread
from types import SimpleNamespace
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from agentic_company import provider_egress
from agentic_company.db import make_session_factory
from agentic_company.draft_label_target import DraftTarget, sha256
from agentic_company.external_operation_models import utcnow
from agentic_company.external_target_contract import DraftSummaryTarget
from agentic_company.external_operation_worker import process_one
from agentic_company.main import create_app
from test_security import grant, secured, signing_key  # noqa: F401
from test_store_sites import create_environment, create_site

HOST = "staging.example.com"
ORIGIN = "https://" + HOST
TOKEN = "fixture-" + "x" * 32


@contextmanager
def target_service(tmp_path, monkeypatch, resource_id, *, mode, field="label"):
    namespace = "summary-operations" if field == "summary" else "operations"
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
            .sign(key, hashes.SHA256()))
    certificate, secret = tmp_path / "server.pem", tmp_path / "tls.key"
    certificate.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    secret.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    secret.chmod(0o600)
    persisted = tmp_path / "target.json"
    persisted.write_text(json.dumps({"draft":{"resource_id":resource_id, "revision":7, field:"Original"},
                                     "receipts":{}}))
    calls = []
    base = f"/agentic_company/v1/drafts/{resource_id}/{field}"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def receive(self):
            calls.append((self.command, self.path))
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                self.answer(403, {})
                return None
            return json.loads(persisted.read_text())

        def answer(self, status, value):
            content = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            data = self.receive()
            if data is None:
                return
            if self.path == base:
                self.answer(200, data["draft"])
            else:
                operation = self.path.removeprefix(f"/agentic_company/v1/{namespace}/")
                receipt = data["receipts"].get(operation)
                self.answer(200 if receipt else 404, receipt or {})

        def do_PUT(self):
            data = self.receive()
            if data is None:
                return
            operation = self.headers.get("Idempotency-Key")
            if self.path != base or not operation:
                self.answer(400, {})
                return
            if operation in data["receipts"]:
                self.answer(200, {})
                return
            revision = data["draft"]["revision"]
            if self.headers.get("If-Match") != f'"{revision}"' or mode == "conflict":
                self.answer(412, {})
                return
            label = json.loads(self.rfile.read(int(self.headers["Content-Length"])))[field]
            data["draft"].update({"revision": revision+1, field: label})
            data["receipts"][operation] = {"operation_id":operation, "resource_id":resource_id,
                "previous_revision":revision, "revision":revision+1, field + "_sha256":sha256(label)}
            if field == "summary":
                data["receipts"][operation]["operation_kind"] = "draft.summary.set"
            persisted.write_text(json.dumps(data))
            if mode == "disconnect":
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            self.answer(200, {})

    server = HTTPServer(("127.0.0.1", 0), Handler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate, secret)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    port = server.server_port

    class TestDial(socket.socket):
        def connect(self, address):
            assert address == ("8.8.8.8", 443)
            return super().connect(("127.0.0.1", port))

    def resolve(host, _timeout):
        assert host == HOST
        return [(socket.AF_INET, "8.8.8.8")]

    monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
    monkeypatch.setattr(provider_egress, "_resolve", resolve)
    monkeypatch.setattr(provider_egress, "socket", SimpleNamespace(
        socket=TestDial, SOCK_STREAM=socket.SOCK_STREAM, SHUT_RDWR=socket.SHUT_RDWR))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield calls, persisted
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def project_target(client, root, actors=("local-operator",)):
    created = client.post(root + "/projects", json={"request_id":str(uuid4()), "name":"Staging operations"})
    assert created.status_code == 201, created.text
    project = root + "/projects/" + created.json()["id"]
    for actor in actors:
        assert client.put(project + "/execution/executors/" + actor,
            json={"enabled":True, "expected_version":0}).status_code == 200
    site = create_site(client, root)
    assert client.put(project + "/sites/" + site.rsplit("/", 1)[1]).status_code == 200
    env = create_environment(client, site, origin=ORIGIN)
    body = {"request_id":str(uuid4()), "site_id":site.rsplit("/", 1)[1],
            "environment_id":env.rsplit("/", 1)[1], "expected_environment_version":1,
            "resource_id":str(uuid4()), "expected_revision":7, "label":"Reviewed draft"}
    return project + "/external-operations", env, body


def decision(row):
    return {"expected_version":row["version"], "proposal_sha256":row["proposal_sha256"]}


@pytest.mark.parametrize("scenario", ["success", "crash", "disconnect", "conflict", "stale", "unconfigured"])
@pytest.mark.parametrize("field", ["label", "summary"])
def test_durable_operation_at_most_once_with_readback(tmp_path, monkeypatch, scenario, field):
    api_url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL")
    worker_url = os.getenv("AGENTIC_COMPANY_TEST_DB_EXECUTOR_URL")
    assert bool(api_url) == bool(worker_url)
    if api_url:
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    url = api_url or f"sqlite:///{tmp_path / 'operations.db'}"
    monkeypatch.setenv("AGENTIC_COMPANY_EXTERNAL_OPERATION_SECRETS_DIR", str(tmp_path))
    app = create_app(url)
    engine, factory = make_session_factory(worker_url or url,
        expected_role="agentic_company_executor" if worker_url else None)
    future = lambda: utcnow() + timedelta(minutes=2)
    try:
        with TestClient(app) as client:
            response = client.post("/api/workspaces", json={"blueprint_id":"blank", "name":"Operation fixture"})
            root = "/api/workspaces/" + response.json()["id"]
            route, env, body = project_target(client, root)
            vault_file = tmp_path / (root.rsplit("/",1)[1] + "." + body["environment_id"] + ".json")
            binding = {}
            target = DraftTarget
            namespace = "operations"
            if field == "summary":
                target = DraftSummaryTarget
                namespace = "summary-operations"
                body["tool_key"] = "draft.summary.set"
                binding["operation_kind"] = body["tool_key"]
                vault_file = vault_file.with_suffix(".summary.json")
            if scenario != "unconfigured":
                vault_file.write_text(json.dumps({"origin":ORIGIN, "resource_id":body["resource_id"], "token":TOKEN, **binding}))
                vault_file.chmod(0o600)
            with target_service(tmp_path, monkeypatch, body["resource_id"], mode=scenario, field=field) as (calls, remote):
                pending = client.post(route, json=body)
                assert pending.status_code == 201, pending.text
                proposal = pending.json()
                assert client.post(route, json=body).json()["id"] == proposal["id"]
                assert client.post(route, json={**body, "label":"Changed payload"}).status_code == 409
                assert not process_one(factory, secured=False) and not calls
                endpoint = route + "/" + proposal["id"]
                assert client.post(endpoint + "/approve", json={**decision(proposal),
                    "proposal_sha256":"a"*64}).status_code == 409
                assert client.post(endpoint + "/approve", json=decision(proposal)).status_code == 202
                assert client.post(endpoint + "/approve", json=decision(proposal)).status_code == 202
                if scenario == "stale":
                    assert client.patch(env, json={"expected_version":1, "status":"active",
                        "platform_version":"changed"}).status_code == 200
                if scenario == "crash":
                    apply = target.apply

                    def crash_after_write(*args):
                        apply(*args)
                        raise SystemExit("lost executor after write")

                    monkeypatch.setattr(target, "apply", crash_after_write)
                    with pytest.raises(SystemExit):
                        process_one(factory, secured=False)
                    assert client.get(endpoint).json()["state"] == "dispatching"
                    assert process_one(factory, secured=False, now=future)
                else:
                    assert process_one(factory, secured=False)
                row = client.get(endpoint).json()
                assert TOKEN not in json.dumps(row)
                remote_data = json.loads(remote.read_text())
                writes = sum(method == "PUT" for method, _ in calls)
                if scenario in {"stale", "unconfigured"}:
                    assert row["state"] == "blocked" and not calls
                elif scenario == "conflict":
                    assert row["state"] == "unknown" and remote_data["draft"]["revision"] == 7 and writes == 1
                    assert process_one(factory, secured=False, now=future)
                    row = client.get(endpoint).json()
                    assert row["state"] == "unknown" and not row["next_check_at"]
                    assert client.post(endpoint+"/reconcile", json=decision(row)).status_code == 202
                    assert process_one(factory, secured=False, now=future)
                    assert sum(method == "PUT" for method, _ in calls) == 1
                else:
                    assert row["state"] == "verified" and row["applied_revision"] == row["observed_revision"] == 8
                    assert row["receipt_sha256"] and writes == 1
                    assert list(remote_data["receipts"]) == [proposal["id"]]
                    assert remote_data["draft"][field] == body["label"]
                    assert calls[-2][1].endswith(f"/{namespace}/" + proposal["id"])
                    assert calls[-1][1].endswith(f"/{field}")
                assert not process_one(factory, secured=False, now=future)
                if worker_url:
                    with engine.connect() as connection, pytest.raises(ProgrammingError):
                        connection.execute(text("UPDATE external_operations SET label = 'forbidden'"))
    finally:
        engine.dispose()


@pytest.mark.parametrize("tool", ["draft.label.set", "draft.summary.set"])
def test_independent_reviewer_and_project_target_are_required(secured, tool):
    client, _, token, _ = secured
    client.headers["Authorization"] = "Bearer " + token()
    response = client.post("/api/workspaces", json={"blueprint_id":"blank", "name":"External review"})
    wid = response.json()["id"]
    root = "/api/workspaces/" + wid
    admin_id = grant(client, token, wid, "operator", "admin")
    reviewer = grant(client, token, wid, "reviewer", "reviewer")
    outsider = grant(client, token, wid, "outsider", "reviewer")
    route, _, body = project_target(client, root, actors=(admin_id, reviewer))
    body["tool_key"] = tool
    production = create_environment(client, root + "/sites/" + body["site_id"],
                                    kind="production", origin="https://production.example.com", slug="production")
    client.headers["Authorization"] = "Bearer " + token("operator")
    assert client.post(route, json={**body, "environment_id":production.rsplit("/",1)[1]}).status_code == 409
    proposal = client.post(route, json=body).json()
    endpoint = route + "/" + proposal["id"]
    assert client.post(endpoint+"/approve", json=decision(proposal)).status_code == 409
    client.headers["Authorization"] = "Bearer " + token("outsider")
    assert client.get(endpoint).status_code == 403
    assert client.post(endpoint+"/approve", json=decision(proposal)).status_code == 403
    client.headers["Authorization"] = "Bearer " + token("reviewer")
    assert client.post(route, json={**body, "request_id":str(uuid4())}).status_code == 403
    assert client.post(endpoint+"/approve", json=decision(proposal)).status_code == 202
