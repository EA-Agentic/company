"""Synthetic IdP changeover with fresh application settings and private files."""
import secrets
from pathlib import Path

from test_security import login, secured_client, signing_key  # noqa: F401


def test_browser_client_rotation_and_rollback(tmp_path, monkeypatch, caplog, signing_key):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts"))
    from deploy import replace_private_secret, write_private

    old, new = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    path = tmp_path / "oidc_client_secret"
    write_private(path, old + "\n")
    monkeypatch.delenv("AGENTIC_COMPANY_OIDC_CLIENT_SECRET", raising=False)
    for key, value in {
        "DB_BOOTSTRAP": "false", "SECURITY_MODE": "oidc", "PUBLIC_URL": "https://agentic-company.example",
        "OIDC_ISSUER": "https://identity.example/realms/agentic_company",
        "OIDC_CLIENT_ID": "agentic-company-browser", "OIDC_AUDIENCE": "agentic-company-api",
        "OIDC_CLIENT_SECRET_FILE": str(path), "OIDC_ADMIN_SUBJECTS": "admin",
    }.items():
        monkeypatch.setenv("AGENTIC_COMPANY_" + key, value)

    def exchange(client, app, state, active, success):
        state["active_secret"] = active
        response = client.get("/api/auth/callback", params={"state": login(client, state), "code": "fixture-code"})
        assert response.status_code == (302 if success else 503)
        assert old not in response.text and new not in response.text
        status = client.get("/api/auth/session").json()
        assert status["authenticated"] is success
        if success:
            headers = {"X-CSRF-Token": status["csrf_token"], "Origin": app.state.security.settings.public_url}
            assert client.post("/api/auth/logout", headers=headers).status_code == 204
            assert not client.get("/api/auth/session").json()["authenticated"]

    url = f"sqlite:///{tmp_path}/rotation.db"
    with secured_client(url, signing_key, bootstrap=True, rotation=True) as (client, app, _, state):
        exchange(client, app, state, old, True)
        replace_private_secret(path, new)
        exchange(client, app, state, new, False)
    with secured_client(url, signing_key, rotation=True) as (client, app, _, state):
        exchange(client, app, state, new, True)
        replace_private_secret(path, old)
        exchange(client, app, state, old, False)
    with secured_client(url, signing_key, rotation=True) as (client, app, _, state):
        exchange(client, app, state, old, True)
    assert path.stat().st_mode & 0o777 == 0o600
    assert all(value not in caplog.text for value in (old, new))
