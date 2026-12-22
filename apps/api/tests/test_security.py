"""Signed identity, cross-workspace isolation, browser login and fail-closed tests."""

import base64
import hashlib
import json
import logging
import time
from contextlib import contextmanager
from uuid import UUID, uuid4
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import httpx
import jwt
import pytest
from sqlalchemy import select

from agentic_company.db import Base, RepositoryCheckoutRow, WorkspaceRow
from agentic_company.main import create_app
from agentic_company.oidc import OIDCProvider, SecuritySettings
from agentic_company.security import BROWSER_SESSION_PAGE_SIZE, FLOW_COOKIE, PUBLIC_PATHS, SESSION_COOKIE, allowed, digest
from agentic_company.authorized_routes import KNOWN_WORKSPACE_ROUTES
from agentic_company.security_models import LoginFlowRow, SecurityAuditRow, SessionRow
from agentic_company.secrets import read_secret


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def secured(tmp_path, monkeypatch, signing_key):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    with secured_client(f"sqlite:///{tmp_path / 'security.db'}", signing_key, bootstrap=True) as client:
        yield client


@contextmanager
def secured_client(database_url, signing_key, *, bootstrap=False, service_audience="", rotation=False):
    settings = SecuritySettings(mode="oidc", issuer="https://identity.example/realms/agentic_company",
                                client_id="agentic-company-browser", audience="agentic-company-api",
                                public_url="https://agentic-company.example", client_secret="test-only-secret",
                                admin_subjects=frozenset({"admin"}), service_audience=service_audience)
    if rotation:
        settings = SecuritySettings.from_env()
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key(), as_dict=True)
    jwk.update(kid="test-key", use="sig", alg="RS256")
    state = {"nonce": "", "subject": "admin", "override": {}, "requests": [], "keys": [jwk]}

    def token(subject="admin", audience="agentic-company-api", **changes):
        now = int(time.time())
        claims = {"iss": settings.issuer, "sub": subject, "aud": audience,
                  "iat": now, "exp": now + 600, "scope": "agentic-company-api"}
        claims.update(changes)
        return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "test-key"})

    def handler(request):
        state["requests"].append(request.url.path)
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(200, json={"issuer": settings.issuer,
                "jwks_uri": "https://identity.example/keys", "authorization_endpoint": "https://identity.example/authorize",
                "token_endpoint": "https://identity.example/token", "code_challenge_methods_supported": ["S256"]})
        if request.url.path == "/keys":
            return httpx.Response(200, json={"keys": state["keys"]})
        if request.url.path == "/token":
            body = parse_qs(request.content.decode())
            assert body["redirect_uri"] == [settings.public_url + "/api/auth/callback"]
            challenge = base64.urlsafe_b64encode(hashlib.sha256(body["code_verifier"][0].encode()).digest()).decode().rstrip("=")
            assert challenge == state["challenge"]
            expected = base64.b64encode(b"agentic-company-browser:test-only-secret").decode()
            if rotation:
                current = base64.b64encode((settings.client_id + ":" + state["active_secret"]).encode()).decode()
                if request.headers["authorization"] != "Basic " + current:
                    return httpx.Response(401, json={"error": "invalid_client"})
            else:
                assert request.headers["authorization"] == "Basic " + expected
            claims = {"nonce": state["nonce"], **state["override"]}
            return httpx.Response(200, json={"id_token": token(state["subject"], settings.client_id, **claims)})
        raise AssertionError("Unexpected identity endpoint")

    app = create_app(database_url, security_settings=settings, oidc_transport=httpx.MockTransport(handler))
    if bootstrap:
        Base.metadata.create_all(app.state.security.factory.kw["bind"])
    with TestClient(app, base_url=settings.public_url, follow_redirects=False) as client:
        yield client, app, token, state


def workspace(client, token, name="Private workspace"):
    response = client.post("/api/workspaces", headers={"Authorization": "Bearer " + token()},
                           json={"name": name, "description": "", "blueprint_id": "autonomous-company"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def grant(client, token, wid, subject, role):
    response = client.put(f"/api/workspaces/{wid}/members", headers={"Authorization": "Bearer " + token()},
                          json={"subject": subject, "role": role})
    assert response.status_code == 200, response.text
    return response.json()["principal_id"]


def login(client, state):
    response = client.get("/api/auth/login")
    assert response.status_code == 302
    query = parse_qs(urlsplit(response.headers["location"]).query)
    state["nonce"], state["challenge"] = query["nonce"][0], query["code_challenge"][0]
    assert query["code_challenge_method"] == ["S256"]
    assert "code_verifier" not in query
    return query["state"][0]


def test_every_registered_business_route_requires_identity(secured):
    client, app, _, _ = secured
    for route in app.routes:
        if not isinstance(route, APIRoute) or route.path in PUBLIC_PATHS:
            continue
        path = route.path
        for name in route.param_convertors:
            path = path.replace("{" + name + "}", "11111111-1111-1111-1111-111111111111")
        for method in route.methods:
            response = client.request(method, path, json={})
            # Service routes use separate grants and reject unconfigured callers
            # without exposing a human sign-in challenge.
            if route.path.startswith("/.well-known/oauth-protected-resource/"):
                expected = 404
            elif route.path.startswith("/api/service/"):
                expected = 403
            else:
                expected = 401
            assert response.status_code == expected, (method, route.path, response.text)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/api/health").status_code == 200


def test_workspace_routes_have_explicit_inventory_and_unknown_paths_are_denied(secured):
    _, app, _, _ = secured
    import re
    actual = {(method, re.sub(r"\{[^}]+\}", "{}", route.path)) for route in app.routes
              if isinstance(route, APIRoute) and route.path.startswith("/api/workspaces/")
              for method in route.methods}
    assert actual == KNOWN_WORKSPACE_ROUTES
    assert not allowed("admin", "POST", "/api/workspaces/{workspace_id}/unreviewed-effect")
    assert not allowed("editor", "GET", "/api/workspaces/{wid}/unreviewed-read")


def test_local_operator_does_not_bypass_missing_route_policy(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'local-policy.db'}")
    @app.get("/api/workspaces/{workspace_id}/unreviewed-read")
    def unreviewed_read(workspace_id: str):
        return {"workspace_id": workspace_id}
    with TestClient(app) as client:
        assert client.get("/api/workspaces/00000000-0000-0000-0000-000000000001/unreviewed-read").status_code == 403


@pytest.mark.parametrize("changes", [{"aud": "other"}, {"iss": "https://attacker.example"},
    {"exp": 1}, {"iat": int(time.time()) + 3600}, {"sub": ""}, {"scope": "openid"}])
def test_invalid_signed_tokens_are_rejected(secured, changes):
    client, _, token, _ = secured
    assert client.get("/api/workspaces", headers={"Authorization": "Bearer " + token(**changes)}).status_code == 401


def test_missing_required_claim_and_wrong_algorithm_are_rejected(secured, signing_key):
    client, _, _, _ = secured
    claims = {"iss": "https://identity.example/realms/agentic_company", "sub": "admin", "aud": "agentic-company-api"}
    for encoded in [jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "test-key"}),
                    jwt.encode(claims, "untrusted-secret-at-least-thirty-two-bytes", algorithm="HS256"), "not-a-token"]:
        assert client.get("/api/workspaces", headers={"Authorization": "Bearer " + encoded}).status_code == 401


def test_workspace_rbac_filters_lists_and_both_path_parameter_styles(secured):
    client, _, token, _ = secured
    first, second = workspace(client, token), workspace(client, token, "Second private workspace")
    grant(client, token, first, "editor", "editor")
    headers = {"Authorization": "Bearer " + token("editor")}
    assert [x["id"] for x in client.get("/api/workspaces", headers=headers).json()] == [first]
    assert client.get(f"/api/workspaces/{first}", headers=headers).status_code == 200
    assert client.get(f"/api/workspaces/{second}/missions", headers=headers).status_code == 403
    assert client.get(f"/api/workspaces/{second}/organization/agents", headers=headers).status_code == 403
    assert client.post(f"/api/workspaces/{first}/missions", headers=headers,
                       json={"objective": "Write a reliable task plan"}).status_code == 201
    assert client.put(f"/api/workspaces/{first}/members", headers=headers,
                      json={"subject": "editor", "role": "admin"}).status_code == 403
    assert client.get(f"/api/workspaces/{first}/security-audit", headers=headers).status_code == 403
    assert client.post("/api/workspaces", headers=headers, json={}).status_code == 403


def test_token_role_claims_do_not_create_membership(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    headers = {"Authorization": "Bearer " + token("outsider", realm_access={"roles": ["admin"]})}
    assert client.get("/api/workspaces", headers=headers).json() == []
    assert client.get(f"/api/workspaces/{wid}", headers=headers).status_code == 403


@pytest.mark.parametrize("role,method,route,expected", [
    ("viewer", "GET", "/api/workspaces/{wid}/missions", True),
    ("viewer", "POST", "/api/workspaces/{wid}/missions", False),
    ("editor", "POST", "/api/workspaces/{wid}/missions/{mid}/approve", False),
    ("reviewer", "POST", "/api/workspaces/{wid}/missions/{mid}/approve", True),
    ("reviewer", "POST", "/api/workspaces/{wid}/missions", False),
    ("editor", "POST", "/api/workspaces/{wid}/skills/{slug}/activate", False),
    ("reviewer", "PUT", "/api/workspaces/{wid}/organization/agents/{agent_id}", False),
    ("admin", "PUT", "/api/workspaces/{wid}/members", True),
    ("viewer", "GET", "/api/workspaces/{wid}/knowledge/sources/{source_id}", True),
    ("viewer", "POST", "/api/workspaces/{wid}/knowledge/sources", False),
    ("editor", "DELETE", "/api/workspaces/{wid}/knowledge/sources/{source_id}", True),
    ("editor", "POST", "/api/workspaces/{wid}/model-connections", False),
    ("admin", "POST", "/api/workspaces/{wid}/model-connections", True),
    ("admin", "POST", "/api/workspaces/{wid}/unreviewed", False),
])
def test_role_permissions(role, method, route, expected):
    assert allowed(role, method, route) is expected


def test_membership_revocation_takes_effect_immediately(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    pid = grant(client, token, wid, "viewer", "viewer")
    headers = {"Authorization": "Bearer " + token("viewer")}
    assert client.get(f"/api/workspaces/{wid}", headers=headers).status_code == 200
    assert client.delete(f"/api/workspaces/{wid}/members/{pid}",
                         headers={"Authorization": "Bearer " + token()}).status_code == 204
    assert client.get(f"/api/workspaces/{wid}", headers=headers).status_code == 403


@pytest.mark.parametrize("retry", [False, True])
def test_workspace_editor_cannot_borrow_global_git_credential_profiles(secured, retry):
    client, app, token, _ = secured
    wid = workspace(client, token)
    grant(client, token, wid, "editor", "editor")
    admin = {"Authorization": "Bearer " + token()}
    source = client.post(f"/api/workspaces/{wid}/sources", headers=admin,
                         json={"url": "https://github.com/example/private-repository"}).json()["id"]
    path = f"/api/workspaces/{wid}/sources/{source}/checkout"
    if retry:
        created = client.post(path, headers=admin, json={"credential_profile": "private-profile"})
        assert created.status_code == 202
        with app.state.security.factory() as session:
            row = session.get(RepositoryCheckoutRow, created.json()["id"])
            row.state = "failed"
            session.commit()
        path = f"/api/workspaces/{wid}/checkouts/{created.json()['id']}/retry"
    response = client.post(path, headers={"Authorization": "Bearer " + token("editor")},
                           json={"credential_profile": "private-profile"})
    assert response.status_code == 403
    assert client.post(path, headers=admin, json={"credential_profile": "private-profile"}).status_code == 202


def test_browser_login_pkce_csrf_logout_and_session_hash(secured):
    client, app, _, state = secured
    state_id = login(client, state)
    response = client.get("/api/auth/callback", params={"state": state_id, "code": "trusted-code"})
    assert response.status_code == 302, response.text
    raw = client.cookies.get(SESSION_COOKIE)
    assert raw
    cookie = response.headers.get_list("set-cookie")[-1].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert "domain=" not in cookie and "path=/" in cookie
    with app.state.security.factory() as session:
        assert session.get(SessionRow, digest(raw)) is not None
        assert session.get(SessionRow, raw) is None
    session_info = client.get("/api/auth/session").json()
    assert session_info["authenticated"] and session_info["csrf_token"]
    body = {"name": "Cookie workspace", "blueprint_id": "autonomous-company"}
    assert client.post("/api/workspaces", json=body).status_code == 403
    headers = {"X-CSRF-Token": session_info["csrf_token"], "Origin": "https://attacker.example"}
    assert client.post("/api/workspaces", json=body, headers=headers).status_code == 403
    headers["Origin"] = app.state.security.settings.public_url
    assert client.post("/api/workspaces", json=body, headers=headers).status_code == 201
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    client.cookies.set(SESSION_COOKIE, raw)
    assert client.get("/api/workspaces").status_code == 401
    assert client.get("/api/auth/session").json()["authenticated"] is False


def test_browser_session_inventory_and_targeted_revocation(secured):
    client, app, token, state = secured
    path = "/api/auth/sessions"

    def login_browser(subject):
        client.cookies.clear()
        state["subject"] = subject
        flow = login(client, state)
        assert client.get("/api/auth/callback", params={"state": flow, "code": "trusted-code"}).status_code == 302
        return client.cookies.get(SESSION_COOKIE)

    def use_browser(cookie):
        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE, cookie)

    foreign_cookie = login_browser("other-user")
    foreign_id = client.get(path).json()["current"]["id"]
    other_cookie = login_browser("admin")
    other_id = client.get(path).json()["current"]["id"]
    current_cookie = login_browser("admin")
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    current = response.json()["current"]
    assert set(current) == {"id", "created_at", "expires_at"}
    assert current["created_at"] < current["expires_at"]
    assert current["id"] != other_id
    assert [item["id"] for item in response.json()["other_sessions"]] == [other_id]
    for cookie in (foreign_cookie, other_cookie, current_cookie):
        assert cookie not in response.text and digest(cookie) not in response.text

    csrf = client.get("/api/auth/session").json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf, "Origin": app.state.security.settings.public_url}
    assert client.delete(f"{path}/{other_id}").status_code == 403
    assert client.delete(f"{path}/{other_id}", headers={**headers, "Origin": "https://other.example"}).status_code == 403
    assert client.delete(f"{path}/{current['id']}", headers=headers).status_code == 409
    foreign_revoke = client.delete(f"{path}/{foreign_id}", headers=headers)
    absent_revoke = client.delete(f"{path}/{uuid4()}", headers=headers)
    assert foreign_revoke.status_code == absent_revoke.status_code == 204
    assert foreign_revoke.content == absent_revoke.content == b""
    use_browser(foreign_cookie)
    assert client.get(path).json()["current"]["id"] == foreign_id
    use_browser(current_cookie)
    revoked = client.delete(f"{path}/{other_id}", headers=headers)
    assert revoked.status_code == 204
    assert client.delete(f"{path}/{other_id}", headers=headers).status_code == 204
    assert client.get(path).json()["other_sessions"] == []
    with app.state.security.factory() as session:
        events = session.scalars(select(SecurityAuditRow).where(
            SecurityAuditRow.request_id == revoked.headers["x-request-id"],
        )).all()
        assert {event.action for event in events} == {"authorized_mutation", "mutation_response"}
        assert all(json.loads(event.bindings_json) == {"session_id": other_id} for event in events)
    use_browser(other_cookie)
    assert client.get(path).status_code == 401
    assert client.get("/api/workspaces").status_code == 401
    client.cookies.clear()
    bearer = {"Authorization": "Bearer " + token()}
    assert client.get(path, headers=bearer).status_code == 403
    assert client.delete(f"{path}/{current['id']}", headers=bearer).status_code == 403


def test_browser_session_inventory_pages_active_same_issuer_sessions(secured):
    client, app, _, state = secured
    flow = login(client, state)
    assert client.get("/api/auth/callback", params={"state": flow, "code": "trusted-code"}).status_code == 302
    path = "/api/auth/sessions"
    now = int(time.time())
    ids = sorted(str(uuid4()) for _ in range(BROWSER_SESSION_PAGE_SIZE + 2))
    settings = app.state.security.settings
    with app.state.security.factory() as session:
        for index, (issuer, expiry) in enumerate([
            (settings.issuer, now + 600) for _ in ids
        ] + [(settings.issuer, now - 1), ("https://retired.example", now + 600)]):
            session.add(SessionRow(
                token_hash=digest(f"fixture-{index}"), public_id=ids[index] if index < len(ids) else str(uuid4()),
                issuer=issuer, subject=state["subject"], csrf_token="fixture", display_name="Fixture",
                expires_at=expiry,
            ))
        session.commit()
    first = client.get(path).json()
    assert [item["id"] for item in first["other_sessions"]] == ids[:BROWSER_SESSION_PAGE_SIZE]
    assert first["next_cursor"] == ids[BROWSER_SESSION_PAGE_SIZE - 1]
    second = client.get(path, params={"after": first["next_cursor"]}).json()
    assert [item["id"] for item in second["other_sessions"]] == ids[BROWSER_SESSION_PAGE_SIZE:]
    assert all(item["created_at"] is None for item in second["other_sessions"])
    assert second["current"] == first["current"] and second["next_cursor"] is None
    assert client.get(path, params={"after": "invalid"}).status_code == 422


def test_browser_session_management_is_unavailable_in_local_mode(tmp_path):
    app = create_app(
        f"sqlite:///{tmp_path / 'local-sessions.db'}", security_settings=SecuritySettings(mode="local"),
    )
    with TestClient(app) as client:
        assert client.get("/api/auth/sessions").status_code == 404
        assert client.delete(f"/api/auth/sessions/{uuid4()}").status_code == 404


def test_callback_is_browser_bound_and_one_use(secured):
    client, app, _, state = secured
    state_id = login(client, state)
    browser = client.cookies.get(FLOW_COOKIE)
    client.cookies.clear()
    assert client.get("/api/auth/callback", params={"state": state_id, "code": "code"}).status_code == 400
    client.cookies.set(FLOW_COOKIE, browser)
    assert client.get("/api/auth/callback", params={"state": state_id, "code": "code"}).status_code == 302
    assert client.get("/api/auth/callback", params={"state": state_id, "code": "code"}).status_code == 400
    with app.state.security.factory() as session:
        assert session.get(LoginFlowRow, digest(state_id)) is None


@pytest.mark.parametrize("override", [{"nonce": "wrong"}, {"azp": "other-client"},
                                    {"aud": ["agentic-company-browser", "other"], "azp": None}])
def test_callback_rejects_wrong_nonce_and_authorized_party(secured, override):
    client, _, _, state = secured
    state_id = login(client, state)
    state["override"] = override
    assert client.get("/api/auth/callback", params={"state": state_id, "code": "code"}).status_code == 401
    assert not client.cookies.get(SESSION_COOKIE)


def test_session_expiration_and_ambiguous_credentials_fail_closed(secured):
    client, app, token, state = secured
    state_id = login(client, state)
    assert client.get("/api/auth/callback", params={"state": state_id, "code": "code"}).status_code == 302
    assert client.get("/api/workspaces", headers={"Authorization": "Bearer " + token()}).status_code == 401
    with app.state.security.factory() as session:
        row = session.get(SessionRow, digest(client.cookies.get(SESSION_COOKIE)))
        row.expires_at = 1
        session.commit()
    assert client.get("/api/workspaces").status_code == 401


def test_audit_has_identity_and_no_tokens_or_payload(secured):
    client, app, token, _ = secured
    raw = token()
    wid = workspace(client, token)
    events = client.get(f"/api/workspaces/{wid}/security-audit", headers={"Authorization": "Bearer " + raw})
    assert events.status_code == 200
    with app.state.security.factory() as session:
        rows = session.scalars(select(SecurityAuditRow)).all()
        assert any(row.action == "authorized_mutation" and row.principal_id for row in rows)
        serialized = json.dumps([{k: v for k, v in row.__dict__.items() if k != "_sa_instance_state"} for row in rows])
    assert raw not in serialized and "test-only-secret" not in serialized and "Private workspace" not in serialized


def test_audit_history_filters_past_legacy_limit_and_scopes_cursors(secured):
    client, app, token, _ = secured
    first = workspace(client, token)
    second = workspace(client, token)
    grant(client, token, first, "viewer", "viewer")
    headers = {"Authorization": "Bearer " + token()}
    ordered_ids = [str(UUID(int=index)) for index in range(1, 206)]
    foreign_id = str(uuid4())

    def event(event_id, workspace_id, created_at, action="access_denied"):
        return SecurityAuditRow(id=event_id, request_id=str(uuid4()), workspace_id=workspace_id,
                                action=action, route="/api/workspaces/{workspace_id}/members",
                                method="GET", status_code=403, created_at=created_at)

    with app.state.security.factory() as session:
        session.add_all(event(event_id, first, 2000 if index < 200 else 1000)
                        for index, event_id in enumerate(ordered_ids))
        session.add(event(foreign_id, second, 2000))
        session.commit()

    legacy = client.get(f"/api/workspaces/{first}/security-audit", headers=headers).json()
    assert isinstance(legacy, list)
    assert len(legacy) == 200
    assert ordered_ids[-1] not in {item["id"] for item in legacy}

    path = f"/api/workspaces/{first}/security-audit/events"
    params = {"limit": 100, "action": "access_denied"}
    collected = []
    for _ in range(3):
        response = client.get(path, headers=headers, params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        assert all(item["action"] == "access_denied" for item in page["items"])
        collected.extend(item["id"] for item in page["items"])
        if page["next_cursor"]:
            params["after"] = page["next_cursor"]
    assert page["next_cursor"] is None
    assert collected == ordered_ids
    for invalid in ({"after": foreign_id}, {"after": "invalid"}, {"limit": 101},
                    {"after": ordered_ids[0], "action": "membership_grant"}):
        assert client.get(path, headers=headers, params=invalid).status_code == 422
    assert client.get(path, headers={"Authorization": "Bearer " + token("viewer")}).status_code == 403


def test_audit_export_is_bounded_filtered_scoped_and_recorded(secured, monkeypatch):
    client, app, token, _ = secured
    first = workspace(client, token)
    second = workspace(client, token)
    admin = grant(client, token, first, "workspace-admin", "admin")
    grant(client, token, first, "viewer", "viewer")
    path = f"/api/workspaces/{first}/security-audit/export"
    headers = {"Authorization": "Bearer " + token("workspace-admin")}

    def row(workspace_id, action, timestamp):
        return SecurityAuditRow(request_id=str(uuid4()), workspace_id=workspace_id, action=action,
                                route="/api/workspaces/{workspace_id}/members", method="GET",
                                status_code=403, created_at=timestamp)

    with app.state.security.factory() as session:
        session.add_all(row(first, "access_denied", index) for index in range(502))
        session.add(row(first, "membership_revoke", 1000))
        session.add(row(second, "access_denied", 2000))
        session.commit()
    response = client.post(path, headers=headers, json={"action": "access_denied"})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    exported = response.json()
    assert exported["workspace_id"] == first
    assert exported["request_id"] == response.headers["x-request-id"]
    assert exported["limit"] == 500 and exported["truncated"] is True
    assert {item["action"] for item in exported["items"]} == {"access_denied"}
    assert [item["created_at"] for item in exported["items"]] == list(range(501, 1, -1))
    with app.state.security.factory() as session:
        receipt = session.scalar(select(SecurityAuditRow).where(SecurityAuditRow.action == "audit_export"))
        assert (receipt.workspace_id, receipt.principal_id, receipt.request_id) == (
            first, admin, exported["request_id"],
        )
    assert client.post(path, headers={"Authorization": "Bearer " + token("viewer")}, json={}).status_code == 403
    assert client.post(f"/api/workspaces/{second}/security-audit/export", headers=headers, json={}).status_code == 403

    cursor = exported["items"][-1]["id"]
    older = client.post(path, headers=headers, json={"after": cursor, "action": "access_denied", "redacted": True})
    assert older.status_code == 200, older.text
    from agentic_company.audit_sink import verify_export
    assert verify_export(older.json(), first) == older.json()["export_sha256"]
    page = older.json()["export"]
    assert page["schema_version"] == 2 and page["after"] == cursor
    assert page["next_cursor"] is None
    redacted = client.post(path, headers=headers, json={"action": "access_denied", "redacted": True}).json()
    assert verify_export(redacted, first) == redacted["export_sha256"]
    assert redacted["export"]["after"] is None
    assert redacted["export"]["next_cursor"] == redacted["export"]["items"][-1]["id"]
    assert page["truncated"] is False
    assert [item["created_at"] for item in page["items"]] == [1, 0]
    assert client.post(path, headers=headers, json={"after": cursor, "action": "membership_revoke"}).status_code == 422
    with app.state.security.factory() as session:
        foreign = session.scalar(select(SecurityAuditRow.id).where(SecurityAuditRow.workspace_id == second))
    assert client.post(path, headers=headers, json={"after": foreign}).status_code == 422
    repeated = client.post(path, headers=headers, json={"after": cursor, "action": "access_denied"})
    assert [item["id"] for item in repeated.json()["items"]] == [item["id"] for item in page["items"]]

    record = app.state.security.audit

    def fail_export_audit(request, action, status_code, **kwargs):
        if action == "audit_export":
            raise HTTPException(503, "Security audit unavailable")
        record(request, action, status_code, **kwargs)

    monkeypatch.setattr(app.state.security, "audit", fail_export_audit)
    blocked = client.post(path, headers=headers, json={})
    assert blocked.status_code == 503 and "items" not in blocked.json()


def test_mutation_is_blocked_when_audit_is_unavailable(secured, monkeypatch):
    client, app, token, _ = secured
    def unavailable(*args):
        raise HTTPException(503, "Security audit unavailable")
    monkeypatch.setattr(app.state.security, "audit", unavailable)
    response = client.post("/api/workspaces", headers={"Authorization": "Bearer " + token()},
                           json={"name": "Must not persist", "blueprint_id": "autonomous-company"})
    assert response.status_code == 503
    with app.state.security.factory() as session:
        assert session.scalar(select(WorkspaceRow)) is None


def test_login_rate_limit_is_durable(secured):
    client, _, _, _ = secured
    for _ in range(10):
        assert client.get("/api/auth/login").status_code == 302
    assert client.get("/api/auth/login").status_code == 429


def test_discovery_cannot_redirect_secret_to_other_origin(secured):
    _, app, _, _ = secured
    settings = app.state.security.settings
    def malicious(request):
        return httpx.Response(200, json={"issuer": settings.issuer,
            "jwks_uri": "https://attacker.example/keys", "authorization_endpoint": "https://identity.example/login",
            "token_endpoint": "https://attacker.example/token", "code_challenge_methods_supported": ["S256"]})
    provider = OIDCProvider(settings, httpx.MockTransport(malicious))
    from agentic_company.oidc import OIDCUnavailable
    with pytest.raises(OIDCUnavailable):
        provider.metadata()
    provider.http.close()


def test_secret_files_reject_symlinks_permissions_and_conflicts(tmp_path, monkeypatch):
    path = tmp_path / "oidc-secret"
    path.write_text("private-value\n")
    path.chmod(0o600)
    monkeypatch.setenv("TEST_SECRET_FILE", str(path))
    assert read_secret("TEST_SECRET") == "private-value"
    monkeypatch.setenv("TEST_SECRET", "another")
    with pytest.raises(RuntimeError):
        read_secret("TEST_SECRET")
    monkeypatch.delenv("TEST_SECRET")
    path.chmod(0o644)
    with pytest.raises(RuntimeError):
        read_secret("TEST_SECRET")
    path.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(path)
    monkeypatch.setenv("TEST_SECRET_FILE", str(link))
    with pytest.raises(RuntimeError):
        read_secret("TEST_SECRET")


def test_oidc_startup_rejects_unmigrated_configuration(secured, monkeypatch):
    _, app, _, _ = secured
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "true")
    with pytest.raises(RuntimeError, match="explicit migrations"):
        create_app("sqlite:///:memory:", security_settings=app.state.security.settings)


def test_membership_changes_record_the_target_and_role(secured):
    client, app, token, _ = secured
    wid = workspace(client, token)
    pid = grant(client, token, wid, "audit-target", "reviewer")
    with app.state.security.factory() as session:
        event = session.scalar(select(SecurityAuditRow).where(SecurityAuditRow.action == "membership_grant"))
        assert event.target_principal_id == pid and event.target_role == "reviewer"
        assert event.workspace_id == wid
        created = session.scalar(select(SecurityAuditRow).where(
            SecurityAuditRow.action == "mutation_response", SecurityAuditRow.route == "/api/workspaces"))
        assert created.workspace_id == wid


def test_denied_review_audit_binds_exact_mission_and_task_ids(secured):
    client, app, token, _ = secured
    wid = workspace(client, token)
    grant(client, token, wid, "viewer", "viewer")
    mid, tid = "22222222-2222-2222-2222-222222222222", "33333333-3333-3333-3333-333333333333"
    response = client.post(f"/api/workspaces/{wid}/missions/{mid}/tasks/{tid}/review",
                           headers={"Authorization": "Bearer " + token("viewer")}, json={})
    assert response.status_code == 403
    with app.state.security.factory() as session:
        event = session.scalar(select(SecurityAuditRow).where(SecurityAuditRow.action == "access_denied"))
        bindings = json.loads(event.bindings_json)
        assert bindings["mid"] == mid and bindings["tid"] == tid


def test_unknown_global_resource_is_denied_even_to_admin(secured):
    client, app, token, _ = secured
    @app.get("/api/new-global-resource")
    def unknown():
        return {"secret": "must never be exposed"}
    assert client.get("/api/new-global-resource", headers={"Authorization": "Bearer " + token()}).status_code == 403


def test_query_secrets_are_removed_from_uvicorn_access_log():
    from agentic_company.security_logging import RedactQueryFilter
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("peer", "GET", "/api/auth/callback?code=private&state=private", "1.1", 302), None)
    assert RedactQueryFilter().filter(record)
    assert "private" not in record.getMessage()
    assert "/api/auth/callback" in record.getMessage()


def test_provider_outage_fails_closed_without_exposing_token(secured):
    client, app, token, _ = secured
    raw = token()
    def broken(request):
        raise httpx.ConnectError("sensitive connection details")
    app.state.security.provider.http.close()
    app.state.security.provider.http = httpx.Client(transport=httpx.MockTransport(broken))
    response = client.get("/api/workspaces", headers={"Authorization": "Bearer " + raw})
    assert response.status_code == 503
    assert raw not in response.text and "sensitive" not in response.text


def test_unknown_or_ambiguous_signing_keys_are_rejected(secured):
    client, _, token, state = secured
    state["keys"] = [{**state["keys"][0], "kid": "another-key"}]
    assert client.get("/api/workspaces", headers={"Authorization": "Bearer " + token()}).status_code == 401


def test_secure_settings_reject_bad_origins_and_shared_audience():
    from dataclasses import replace
    settings = SecuritySettings(mode="oidc", issuer="https://identity.example", client_id="browser",
                                audience="api", public_url="https://agentic-company.example", client_secret="private",
                                admin_subjects=frozenset({"admin"}))
    for bad in [replace(settings, issuer="http://identity.example"),
                replace(settings, public_url="https://agentic-company.example/path"),
                replace(settings, audience="browser"), replace(settings, admin_subjects=frozenset())]:
        with pytest.raises(RuntimeError):
            bad.validate()
    assert "private" not in repr(settings)


def test_secret_files_reject_oversized_and_empty_values(tmp_path, monkeypatch):
    path = tmp_path / "secret"
    path.chmod(0o600) if path.exists() else path.touch(mode=0o600)
    monkeypatch.setenv("TEST_SECRET_FILE", str(path))
    for data in ("", "x" * 16385):
        path.write_text(data)
        with pytest.raises(RuntimeError):
            read_secret("TEST_SECRET")


def test_store_inventory_and_catalog_require_scoped_roles(secured):
    client, _, token, _ = secured
    first, second = workspace(client, token), workspace(client, token, "Other company")
    grant(client, token, first, "editor", "editor")
    grant(client, token, first, "viewer", "viewer")
    admin = {"Authorization": "Bearer " + token()}
    editor = {"Authorization": "Bearer " + token("editor")}
    viewer = {"Authorization": "Bearer " + token("viewer")}
    root = f"/api/workspaces/{first}/sites"
    site = client.post(root, headers=admin, json={"slug":"store","name":"Store"}).json()
    stage = client.post(root + f"/{site['id']}/environments", headers=admin,
        json={"slug":"staging","kind":"staging","origin":"https://woo.example.com"}).json()
    path = root + f"/{site['id']}/environments/{stage['id']}/catalog"
    assert client.get(root, headers=viewer).status_code == 200
    assert client.get(f"/api/workspaces/{second}/sites", headers=viewer).status_code == 403
    assert client.post(root, headers=editor, json={"slug":"store","name":"Store"}).status_code == 403
    assert client.get(path, headers=editor).status_code == 403
    assert client.post(path, headers=editor, json={"sku":"A","expected_environment_version":1}).status_code == 403
    assert client.get(path, headers=admin).json()["status"] == "unconfigured"


def test_project_execution_membership_does_not_follow_workspace_editor_role(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    actor = grant(client, token, wid, "editor", "editor")
    admin = {"Authorization": "Bearer " + token()}
    editor = {"Authorization": "Bearer " + token("editor")}
    root = f"/api/workspaces/{wid}"
    project = client.post(root + "/projects", headers=admin,
        json={"request_id": str(uuid4()), "name": "Project access"})
    assert project.status_code == 201
    pid = project.json()["id"]
    execution = f"{root}/projects/{pid}/execution"
    grant_path = execution + "/executors/" + actor
    payload = {"expected_version":0,"enabled":True}
    data = {"request_id":str(uuid4()),"title":"Private Project","project_id":pid}
    assert client.get(execution, headers=editor).json()["can_execute"] is False
    assert client.put(grant_path, json=payload, headers=editor).status_code == 403
    assert client.get(execution + "/budget", headers=editor).status_code == 403
    assert client.post(root + "/conversations", json=data, headers=editor).status_code == 404
    assert client.put(grant_path, json=payload, headers=admin).status_code == 200
    response = client.post(root + "/conversations", json=data, headers=editor)
    assert response.status_code == 201
    path = root + "/conversations/" + response.json()["id"]
    assert client.get(path, headers=editor).status_code == 200
    assert client.get(execution, headers=editor).json()["can_execute"] is True
    assert client.put(grant_path, json={"expected_version":1,"enabled":False}, headers=admin).status_code == 200
    assert client.get(path, headers=editor).status_code == 404
    assert client.get(path + "/turns", headers=editor).status_code == 404
    assert client.get(root + "/conversations", headers=editor).json()["items"] == []
