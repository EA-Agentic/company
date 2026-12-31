"""Native configuration CAS and currently supported browser and admission fences."""
from uuid import uuid4

from test_model_connections import master_key  # noqa: F401
from test_run_capabilities import bundle, parallel, queue  # noqa: F401
from test_security import signing_key  # noqa: F401
from test_skills import propose
from test_workspace_invitations import browser_member, oidc_workspace  # noqa: F401


def test_atomic_agent_and_skill_commit_and_branch_compare_and_swap(bundle):
    client, wid = bundle["client"], bundle["wid"]
    root = "/api/workspaces/" + wid
    repo = root + "/version-control"
    skill = propose(client,root+"/skills").json()
    agent = client.post(root+"/organization/agents", json={"name":"Policy editor","role":"Writer","skills":[skill["slug"]]}).json()["id"]
    def ref(view):
        return {k:view[k] for k in ("schema_version","workspace_id","resource_kind","resource_id","revision_id","revision_number","content_sha256")}
    a = ref(client.get(root+"/organization/agents/"+agent+"/revisions/1").json())
    s = ref(client.get(repo+"/skills/"+skill["slug"]+"/revisions").json()["items"][0])
    assert client.post(repo+"/initialize",json={"request_id":str(uuid4())}).status_code == 201
    assert client.post(repo+"/branches",json={"request_id":str(uuid4()),"name":"acceptance","source":"main",
                       "expected_source_generation":1,"expected_source_head":None}).status_code == 201
    branch = repo+"/branches/acceptance"
    def commit(entries,message):
        return {"request_id":str(uuid4()),"expected_generation":1,"expected_head":None,"message":message,"entries":entries}
    for entries,code in [([a],409),([s,{**a,"workspace_id":str(uuid4())}],404),([s,{**a,"resource_kind":"private_artifact"}],422)]:
        assert client.post(branch+"/commits",json=commit(entries,"Incomplete candidate")).status_code == code
    assert len(client.get(branch+"/history").json()["items"]) == 1
    bodies = [commit([s,a],"First exact snapshot"),commit([a,s],"Second exact snapshot")]
    results = parallel(lambda:client.post(branch+"/commits",json=bodies[0]),lambda:client.post(branch+"/commits",json=bodies[1]))
    assert sorted(x.status_code for x in results) == [201,409]
    idx = next(i for i,x in enumerate(results) if x.status_code==201)
    event = results[idx].json()
    replay = client.post(branch+"/commits",json=bodies[idx]).json()
    assert len(client.get(branch+"/history").json()["items"]) == 2
    tree = client.get(repo+"/commits/"+event["head_commit_id"]).json()["tree"]
    assert {v["revision"]["revision_id"] for v in tree["entries"]} == {a["revision_id"],s["revision_id"]}
    assert tree["dependency_lock"] == [{"agent_id":agent,"skill_revision":s}]
    assert {k:v for k,v in replay.items() if k != "created_at"} == {k:v for k,v in event.items() if k != "created_at"}
    assert replay["created_at"] == event["created_at"]


def test_queued_run_keeps_admission_profile_after_live_edit(bundle):
    client = bundle["client"]
    run = queue(bundle,bundle["grants"])
    route = bundle["path"]+"/run"
    first = client.get(route).json()["configuration_pin"]
    assert first["identity"]["run_id"] == run
    profile = first["identity"]["agent"]
    agent = "/api/workspaces/"+bundle["wid"]+"/organization/agents/"+bundle["agent"]
    assert client.put(agent,json={"expected_version":profile["revision_number"],"role":"Changed after admission"}).status_code == 200
    assert client.get(route).json()["configuration_pin"] == first
    latest = client.get(agent+"/revisions").json()["items"][0]
    assert latest["content_sha256"] != profile["content_sha256"]


def test_local_managed_block_ends_existing_browser_access_on_next_read(oidc_workspace):
    c = oidc_workspace
    rule = {"kind":"group","value":"/Readers","role":"viewer"}
    proposal = {"issuer":c.app.state.security.settings.issuer,"version":1,"rules":[rule]}
    route = c.url+"/identity/managed-mapping"
    with browser_member(c,"admin") as admin:
        digest = admin.post(c.url+"/identity/mapping-preview",json=proposal).json()["proposal_sha256"]
        assert admin.put(route,json={**proposal,"expected_proposal_sha256":digest,"enabled":True}).status_code == 200
        c.identity["override"] = {"groups":["/Readers"]}
        with browser_member(c,"directory-"+uuid4().hex) as member:
            assert member.get(c.url).status_code == 200
            target = admin.get(route+"/members").json()["items"][0]
            assert target["eligible_lease"]
            blocked = admin.put(route+"/members/"+target["principal_id"],json={"expected_version":0,"blocked":True})
            assert blocked.status_code == 200
            assert member.get(c.url).status_code in (403,404)
