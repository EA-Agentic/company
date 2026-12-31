"""Integration checks for live policy intersections and native revision history."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from agentic_company.db import AgentProfileRow, ManagedArtifactRow, SkillRevisionRow
from agentic_company.project_scope import require_project_executor, ProjectScopeError
from test_managed_artifacts import upload
from test_model_connections import master_key  # noqa: F401
from test_native_scope_matrix import secured, signing_key, sqlite_security  # noqa: F401
from test_run_capabilities import bundle  # noqa: F401
from test_security import grant, workspace
from test_skills import activate, evaluate, propose
from test_workspace_invitations import parallel


def test_project_executor_revalidates_current_membership_and_archive(secured):
    client, app, token, _ = secured
    wid = workspace(client,token)
    subject = "operator-" + uuid4().hex
    actor = grant(client,token,wid,subject,"editor")
    headers = {"Authorization":"Bearer "+token()}
    root = f"/api/workspaces/{wid}"
    created = client.post(root+"/projects",headers=headers,json={"request_id":str(uuid4()),"name":"Approved scope"})
    assert created.status_code == 201
    project = created.json()["id"]
    route = root+"/projects/"+project+"/execution/executors/"+actor
    approved = client.put(route,headers=headers,json={"enabled":True,"expected_version":0})
    assert approved.status_code == 200
    with app.state.security.factory() as s:
        version = require_project_executor(s,wid,project,actor).version
    grant(client,token,wid,subject,"viewer")
    with app.state.security.factory() as s, pytest.raises(ProjectScopeError):
        require_project_executor(s,wid,project,actor)
    grant(client,token,wid,subject,"editor")
    assert client.put(route,headers=headers,json={"enabled":False,"expected_version":version}).status_code == 200
    assert client.put(route,headers=headers,json={"enabled":True,"expected_version":0}).status_code == 409
    with app.state.security.factory() as s, pytest.raises(ProjectScopeError):
        require_project_executor(s,wid,project,actor)

    restored = client.put(route,headers=headers,json={"enabled":True,"expected_version":version+1})
    assert restored.status_code == 200
    archived = client.put(root+"/projects/"+project,headers=headers,json={
        "name":"Approved scope","status":"archived","expected_version":created.json()["version"]})
    assert archived.status_code == 200
    with app.state.security.factory() as s, pytest.raises(ProjectScopeError,match="PROJECT_ARCHIVED"):
        require_project_executor(s,wid,project,actor)


def test_concurrent_profile_edits_preserve_exact_original_revision(bundle):
    client = bundle["client"]
    wid = bundle["wid"]
    created = client.post(f"/api/workspaces/{wid}/organization/agents",json={"name":"History fixture","role":"Research"})
    assert created.status_code == 201
    aid = created.json()["id"]
    base = f"/api/workspaces/{wid}/organization/agents/{aid}"
    current = client.get(base+"/revisions").json()
    v = current["current_profile_version"]
    original = client.get(base+f"/revisions/{v}").json()
    def change(role):
        return client.put(base,json={"expected_version":v,"role":role,"enabled":True})
    results = parallel(lambda:change("Revision A"),lambda:change("Revision B"))
    assert sorted(x.status_code for x in results) == [200,409]
    historic = client.get(base+f"/revisions/{v}").json()
    assert historic == {**original,"current":False}
    latest = client.get(base+f"/revisions/{v+1}").json()
    assert latest["resource_id"] == historic["resource_id"] == aid
    assert latest["content_sha256"] != historic["content_sha256"]
    assert latest["definition"]["role"] in {"Revision A","Revision B"}
    other = client.post("/api/workspaces",json={"name":"Independent directory","blueprint_id":"blank"}).json()["id"]
    assert client.get(base.replace(wid,other)+f"/revisions/{v}").status_code == 404


def test_skill_typed_reference_tracks_activation_without_rewriting_history(bundle):
    client = bundle["client"]
    root = f"/api/workspaces/{bundle['wid']}"
    base = root+"/skills"
    rev = propose(client,base)
    assert rev.status_code == 201
    rev = rev.json()
    endpoint = root+"/version-control/skills/"+rev["slug"]+"/revisions"
    def reference():
        response = client.get(endpoint)
        assert response.status_code == 200
        return response.json()["items"][0]
    draft = reference()
    assert draft["revision_id"] == rev["id"] and draft["available"] and not draft["active"]
    assert evaluate(client,base,rev).status_code == 200
    active = activate(client,base,rev)
    assert active.status_code == 200
    assert reference()["active"] and reference()["content_sha256"] == draft["content_sha256"]
    stop = client.post(base+"/"+rev["slug"]+"/deactivate",json={"expected_generation":1,"confirm":True})
    assert stop.status_code == 200
    former = reference()
    assert not former["active"] and former["content_sha256"] == draft["content_sha256"]
    assert activate(client,base,rev,generation=0).status_code == 409


    diff = endpoint.rsplit("/",1)[0]+"/revision-diff"
    params = {"from_revision":rev["id"],"to_revision":rev["id"]}
    assert client.get(diff,params=params).status_code == 200
    other = client.post("/api/workspaces",json={"name":"Separate Skill workspace","blueprint_id":"blank"}).json()["id"]
    assert client.get(diff.replace(bundle["wid"],other),params=params).status_code == 404
    with client.app.state.security.factory.begin() as s:
        row = s.get(SkillRevisionRow,rev["id"])
        row.manifest_json = "{}"
    assert client.get(diff,params=params).status_code == 409
    assert reference()["available"] is False
    assert activate(client,base,rev,generation=2).status_code == 409

def test_seeded_agent_has_no_invented_history_and_first_edit_records_baseline(bundle):
    client = bundle["client"]
    wid = bundle["wid"]
    with client.app.state.security.factory.begin() as s:
        row = AgentProfileRow(workspace_id=wid,name="Imported agent",role="Research",version=9)
        s.add(row)
        s.flush()
        aid = row.id
    route = f"/api/workspaces/{wid}/organization/agents/{aid}"
    before = client.get(route+"/revisions").json()
    assert before["items"] == [] and not before["current_recorded"]
    assert client.put(route,json={"expected_version":9,"role":"Research lead"}).status_code == 200
    view = client.get(route+"/revisions").json()
    assert [r["revision_number"] for r in view["items"]] == [10,9]
    assert view["items"][1]["reason"] == "baseline"
    with client.app.state.security.factory.begin() as s:
        s.get(AgentProfileRow,aid).role = "Unrecorded fixture change"
    assert client.get(route+"/revisions").status_code == 409
    assert client.put(route,json={"expected_version":10,"role":"Further edit"}).status_code == 409

def test_retention_inventory_is_read_only_and_owner_scoped(bundle):
    client, wid = bundle["client"], bundle["wid"]
    root = f"/api/workspaces/{wid}"
    foreign = client.post("/api/workspaces",json={"name":"Separate archive","blueprint_id":"blank"}).json()["id"]
    older = datetime.now(timezone.utc)-timedelta(days=4)
    ids = []
    for target,owner,data in [(wid,"local-operator",b"own"),(wid,"other-fixture-owner",b"another"),
                              (foreign,"local-operator",b"separate")]:
        result = upload(client,target,data=data)
        assert result.status_code == 201
        key = result.json()["id"]
        ids.append(key)
        with client.app.state.security.factory.begin() as s:
            row = s.get(ManagedArtifactRow,key)
            row.created_at, row.owner_principal_id = older,owner
    for _ in range(2):
        result = client.get(root+"/operations/retention-preview",params={"older_than_days":2})
        assert result.status_code == 200
        view = result.json()
        assert view["dry_run"] and not view["physical_purge_available"]
        assert view["artifacts"]["active"] == {"count":1,"bytes":3}
        assert all(key not in result.text for key in ids)
    with client.app.state.security.factory() as s:
        assert [s.get(ManagedArtifactRow,key).content for key in ids] == [b"own",b"another",b"separate"]


def test_template_application_and_upgrade_keep_original_agent_snapshots(bundle):
    from sqlalchemy import text
    from test_organization import prepare_team_upgrade

    client = bundle["client"]
    org, templates, _first, team, new = prepare_team_upgrade(client)
    lead = team["agent_ids"]["lead"]
    history = org + "/agents/" + lead + "/revisions"
    original = client.get(history + "/1").json()
    assert original["reason"] == "template_created" and original["current"]
    apply = templates + "/" + new["id"] + "/apply"
    request = {"upgrade_team_id": team["team_id"]}
    preview = client.post(apply, json={**request, "dry_run": True}).json()
    confirmed = {**request, "expected_plan_sha256": preview["plan_sha256"]}
    upgraded = client.post(apply, json=confirmed)
    assert upgraded.status_code == 200 and upgraded.json()["agent_ids"]["lead"] == lead
    assert client.post(apply, json=confirmed).json() == upgraded.json()
    assert client.get(history + "/1").json() == {**original, "current": False}
    newest = client.get(history + "/2").json()
    assert newest["reason"] == "template_upgrade" and newest["definition"]["role"] == "Support lead"
    helper = upgraded.json()["agent_ids"]["helper"]
    assert client.get(org + "/agents/" + helper + "/revisions/1").json()["reason"] == "template_created"
    with client.app.state.security.factory() as session:
        if session.bind.dialect.name == "postgresql":
            for privilege, expected in [("SELECT", True), ("INSERT", True), ("UPDATE", False), ("DELETE", False)]:
                assert session.scalar(text("select has_table_privilege(current_user, 'agent_profile_revisions', :p)"),
                                      {"p": privilege}) is expected


def test_invalid_agent_history_codec_refuses_noncanonical_unscoped_or_oversized_bytes():
    from agentic_company.agent_revision_codec import profile_snapshot, verified_snapshot

    raw, digest = profile_snapshot("workspace", "agent", 1, "Cafe\u0301", "Research", "[]", "[]", None, True)
    assert verified_snapshot(raw, digest, "workspace", "agent", 1)["definition"]["name"] == "Caf\u00e9"
    for payload, scope, revision in [(raw, "other", 1), (raw, "workspace", 2),
                                     (raw + " ", "workspace", 1), ('{"definition":{},"definition":{}}', "workspace", 1),
                                     ("x" * 65537, "workspace", 1)]:
        with pytest.raises(ValueError):
            verified_snapshot(payload, digest, scope, "agent", revision)
