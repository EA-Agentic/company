"""Verify publication reads use the current workspace role and cursor scope."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from agentic_company.config_publications import Publication, _review
from test_security import grant, secured, signing_key, workspace


def test_published_history_read_access_changes(secured):
    client, app, token, _ = secured
    wid = workspace(client, token)
    other = workspace(client, token, "Other synthetic workspace")
    subject = "history-viewer"
    pid = grant(client, token, wid, subject, "viewer")
    owner = {"Authorization": "Bearer " + token()}
    viewer = {"Authorization": "Bearer " + token(subject)}
    target = f"/api/workspaces/{wid}/version-control/contract-publications"
    comparison = f"/api/workspaces/{other}/version-control/contract-publications"
    date, resource = datetime.now(timezone.utc), str(uuid4())
    refs = []
    with app.state.security.factory.begin() as session:
        for version in (1, 2):
            review = _review(wid, "model_contract", resource, version, {})
            ref = review["revision"]
            refs.append(ref)
            session.add(Publication(id=ref["revision_id"], workspace_id=wid, kind="model_contract",
                                    version=version, resource_id=resource, author="synthetic",
                                    definition_json="{}", content_sha256=ref["content_sha256"],
                                    created_at=date + timedelta(seconds=version)))
    params = {"before": refs[1]["revision_id"]}
    visible = client.get(target, headers=viewer, params=params).raise_for_status().json()
    assert [row["revision"] for row in visible["items"]] == [refs[0]]
    assert client.get(comparison, headers=owner, params=params).status_code == 404
    assert client.delete(f"/api/workspaces/{wid}/members/{pid}", headers=owner).is_success
    assert client.get(target, headers=viewer, params=params).status_code == 403
