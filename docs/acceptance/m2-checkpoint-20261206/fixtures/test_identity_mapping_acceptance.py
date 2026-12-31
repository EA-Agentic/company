"""Reviewed OIDC mapping, signed login claims, and separately held manual membership."""
from uuid import uuid4

from test_security import grant, signing_key  # noqa: F401
from test_workspace_invitations import browser_member, oidc_workspace  # noqa: F401


def test_preview_is_exact_and_conflicts_cannot_grant(oidc_workspace):
    c = oidc_workspace
    issuer = c.app.state.security.settings.issuer
    group = {"kind": "group", "value": "/Review", "role": "viewer"}
    client_role = {"kind": "client_role", "value": "review", "client_id": "workspace", "role": "editor"}
    with browser_member(c, "admin") as admin:
        path = c.url + "/identity/mapping-preview"
        base = {"issuer": issuer, "version": 1, "rules": [group, client_role]}
        assert admin.post(path, json={**base, "issuer": issuer + "/different"}).status_code == 422
        for groups, roles, outcome in [(["/review"], {"wrong": ["review"]}, "unmapped"),
                                       (["/Review"], {}, "matched"),
                                       (["/Review"], {"workspace": ["review"]}, "conflict")]:
            result = admin.post(path, json={**base, "groups": groups, "client_roles": roles})
            assert result.status_code == 200 and result.json()["outcome"] == outcome
            assert not result.json()["applied"]


def test_signed_membership_reconciliation_requires_review_and_preserves_manual_role(oidc_workspace):
    c = oidc_workspace
    manual = "manual-" + uuid4().hex
    grant(c.admin, c.token, c.wid, manual, "editor")
    rules = [{"kind": "group", "value": "/Analysts", "role": "viewer"},
             {"kind": "client_role", "client_id": "workspace", "value": "suspended", "effect": "deny"}]
    proposal = {"issuer": c.app.state.security.settings.issuer, "version": 1, "rules": rules}
    route = c.url + "/identity/managed-mapping"
    with browser_member(c, "admin") as admin:
        preview = admin.post(c.url + "/identity/mapping-preview", json=proposal).json()
        reviewed = {**proposal, "expected_proposal_sha256": preview["proposal_sha256"], "enabled": True}
        assert admin.put(route, json={**reviewed, "expected_proposal_sha256": "0"*64}).status_code == 409
        assert admin.put(route, json=reviewed).status_code == 200
        assert admin.put(route, json=reviewed).status_code == 409
        for groups, roles, allowed in [(["/Analysts"], {}, True), (["/analysts"], {}, False),
                                       (["/Analysts"], {"workspace": {"roles": ["suspended"]}}, False)]:
            c.identity["override"] = {"groups": groups, "resource_access": roles}
            with browser_member(c, "managed-" + uuid4().hex) as member:
                response = member.get(c.url)
                assert (response.status_code == 200) is allowed
                if allowed:
                    managed = admin.get(route + "/members").json()["items"]
                    assert any(m["source"] == "managed" and m["policy_version"] == 1 and m["eligible_lease"] for m in managed)
        with browser_member(c, manual) as member:
            assert member.get(c.url).status_code == 200
        with c.factory() as session:
            from agentic_company.security_models import WorkspaceMemberRow
            assert session.query(WorkspaceMemberRow).filter_by(workspace_id=c.wid, role="editor").count() == 1
