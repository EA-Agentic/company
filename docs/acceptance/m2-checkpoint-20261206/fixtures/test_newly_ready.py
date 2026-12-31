"""Dependency-ready Mission, Knowledge import and version-control checks."""
import os
from uuid import uuid4

import pytest

from agentic_company.artifact_parsers import extract_artifact
from agentic_company.knowledge_import_jobs import _claim, _finish, process_one_import
from test_managed_artifacts import upload
from test_model_connections import master_key  # noqa: F401
from test_mission_tasks import approve, close, setup
from test_run_capabilities import bundle  # noqa: F401
from test_security import signing_key  # noqa: F401
from test_workspace_invitations import browser_member, oidc_workspace  # noqa: F401


def test_mission_draft_revision_is_scoped_and_preserves_original_request(tmp_path, monkeypatch):
    url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL")
    if url:
        monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    client, engine, _, wid, mid, tasks, _org = setup(tmp_path, database_url=url)
    try:
        approve(client, tasks)
        path = tasks.rsplit("/", 1)[0]
        mission = client.get(path).json()
        plan_sha = client.get(path + "/questions").json()["plan_sha256"]
        route = path + "/contracts"
        assert client.get(route).json()["items"] == []
        document = {"original_request": mission["objective"], "objective": "Review the documentation",
                    "requirements": [{"id": "REQ_A", "statement": "Keep the original request"}],
                    "criteria": [{"id": "CRIT_A", "requirement_id": "REQ_A", "check_id": "CHECK_A",
                                  "description": "Review the approved output", "evidence_class": "human_review"}]}
        body = {"request_id": str(uuid4()), "expected_revision": 0, "source_plan_sha256": plan_sha,
                "change_summary": "First reviewed scope", "contract": document}
        assert client.post(route, json={**body, "contract": {**document, "original_request": "Changed request"}}).status_code == 409
        first = client.post(route, json=body)
        assert first.status_code == 201
        assert client.post(route, json=body).json() == first.json()
        assert client.post(route, json={**body, "request_id": str(uuid4())}).status_code == 409
        saved = client.get(route).json()["items"]
        assert len(saved) == 1 and saved[0]["contract"]["original_request"] == mission["objective"]
        assert saved[0]["contract_sha256"] == first.json()["contract_sha256"]
        other = client.post("/api/workspaces", json={"name":"Separate", "blueprint_id":"blank"}).json()["id"]
        assert client.get(route.replace(wid,other)).status_code == 404
    finally:
        close(client,engine)


def test_failed_replacement_preserves_published_source_and_cancelled_claim_stays_closed(request, monkeypatch):
    async def manual(_factory, _settings, stop):
        await stop.wait()
    monkeypatch.setattr("agentic_company.main.run_knowledge_imports", manual)
    fixture = request.getfixturevalue("bundle")
    client, wid = fixture["client"], fixture["wid"]
    security = client.app.state.security
    base = "/api/workspaces/" + wid + "/knowledge"
    jobs = base + "/import-jobs"
    def queue(data, **updates):
        artifact = upload(client, wid, data=data).json()
        body = {"request_id":str(uuid4()), "artifact_id":artifact["id"], "title":"Versioned stock", **updates}
        row = client.post(jobs,json=body)
        assert row.status_code == 202
        assert client.post(jobs,json=body).json()["id"] == row.json()["id"]
        return row.json()["id"]
    def read(job):
        return next(x for x in client.get(jobs).json()["items"] if x["id"] == job)
    publish = queue(b"VERIFIEDSTOCK27 inventory")
    assert process_one_import(security.factory, security.settings)
    original = read(publish)
    assert original["state"] == "completed" and original["source_id"]
    for cancel in (False, True):
        pending = queue(b"REPLACESTOCK99 inventory", target_source_id=original["source_id"], expected_source_version=1)
        job, token, content, media = _claim(security.factory,security.settings)
        assert job == pending and read(job)["state"] == "processing"
        if cancel:
            assert client.post(jobs + "/" + job + "/cancel").json()["state"] == "cancelled"
            _finish(security.factory,security.settings,job,token,extract_artifact(content,media),None)
        else:
            _finish(security.factory,security.settings,job,token,None,"IMPORT_PARSE_FAILED")
        assert read(job)["state"] == ("cancelled" if cancel else "failed")
        assert [x["source_id"] for x in client.get(base+"/search",params={"q":"VERIFIEDSTOCK27"}).json()["items"]] == [original["source_id"]]
        assert not client.get(base+"/search",params={"q":"REPLACESTOCK99"}).json()["items"]


def test_agent_diff_and_dependency_metadata_require_current_workspace_membership(oidc_workspace):
    c = oidc_workspace
    base = c.url + "/organization/agents"
    agent = c.admin.post(base, headers=c.bearer, json={"name":"Product editor","role":"Writer"}).json()["id"]
    path = base + "/" + agent
    assert c.admin.put(path, headers=c.bearer, json={"expected_version":1,"role":"Editor"}).status_code == 200
    diff = c.admin.get(path+"/revision-diff", headers=c.bearer, params={"from_version":1,"to_version":2})
    assert diff.status_code == 200 and diff.json()["changes"] == [{"field":"role","before":"Writer","after":"Editor"}]
    with browser_member(c,"outsider-"+uuid4().hex) as stranger:
        for route,params in [("/revisions",{}),("/revision-diff",{"from_version":1,"to_version":2}),("/revision-dependencies",{"version":1})]:
            denied = stranger.get(path+route,params=params)
            assert denied.status_code in (403,404) and "Product editor" not in denied.text


def test_two_skill_revisions_diff_and_current_dependency_resolution(bundle):
    from test_skills import MANIFEST, activate, evaluate, propose

    client = bundle["client"]
    root = "/api/workspaces/" + bundle["wid"]
    skills = root + "/skills"
    first = propose(client, skills).json()
    assert evaluate(client, skills, first).status_code == 200
    assert activate(client, skills, first).status_code == 200
    updated = {**MANIFEST, "title": "Revised incident guide"}
    second = propose(client, skills, updated, version=1).json()
    history = root + "/version-control/skills/" + first["slug"]
    params = {"from_revision":first["id"], "to_revision":second["id"]}
    view = client.get(history + "/revision-diff", params=params)
    assert view.status_code == 200
    assert view.json()["changes"] == [{"field":"title","before":MANIFEST["title"],"after":updated["title"]}]
    assert view.json()["to"]["revision_id"] == second["id"]
    page = client.get(history + "/revisions", params={"limit":1}).json()
    assert len(page["items"]) == 1 and page["next_before_version"] == 2
    assert client.get(history + "/revisions", params={"limit":51}).status_code == 422
    agent = client.post(root + "/organization/agents", json={"name":"Triage","role":"Diagnosis","skills":[first["slug"]]}).json()["id"]
    deps = root + "/organization/agents/" + agent + "/revision-dependencies"
    packet = client.get(deps,params={"version":1}).json()
    assert packet["resolution"] == "current_not_historical_lock"
    assert packet["items"][0]["revision"]["revision_id"] == first["id"]
    assert client.post(skills+"/"+first["slug"]+"/deactivate",json={"expected_generation":1,"confirm":True}).status_code == 200
    later = client.get(deps,params={"version":1}).json()
    assert later["agent_revision"] == packet["agent_revision"]
    assert later["items"] == [{"slug":first["slug"],"state":"unavailable","revision":None}]
