"""Exact native profile checks. No external model, IdP or peer is contacted."""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agentic_company import m6_a2a_client as peer_api, m6_ag_ui
from agentic_company.a2a_observation_models import A2AObservationRow
from agentic_company.agent_revision_codec import canonical_json
from agentic_company.db import ConversationTurnRow
from agentic_company.m6_cloudevents import strict_json
from agentic_company.m6_review_app import APP_HTML, APP_SHA256, MIME, PROTOCOL
from agentic_company.main import create_app
from agentic_company.model_runs import claim_model_dispatch, mark_model_outcome_unknown, prepare_model_run
from agentic_company.project_scope_models import ProjectExecutorRow
from agentic_company.security import SESSION_COOKIE
from agentic_company.security_models import SecurityAuditRow
from test_external_operations import project_target
from test_m4_routine_boundaries import reviewed  # noqa: F401
from test_model_connections import master_key  # noqa: F401
from test_model_runs import setup
from test_security import login, secured, secured_client, signing_key  # noqa: F401


def checked(response):
    assert response.is_success, response.text
    return response.json()


@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"x":1e999}', b'{"x":NaN}',
    b'{"x":"\\ud800"}', b'{"\\ud800":1}', '{"x":1}'.encode("utf-16"),
    "[" * 33 + "1" + "]" * 33])
def test_interoperability_json_rejects_ambiguous_values(raw):
    with pytest.raises((ValueError, UnicodeError)):
        strict_json(raw)


def test_openapi_exact_preview_import_replay_and_operator_revocation(tmp_path, monkeypatch):
    endpoint = "https://fixture.example/status"
    monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_READ_URLS", json.dumps([endpoint]))
    with TestClient(create_app(f"sqlite:///{tmp_path / 'openapi.db'}")) as c:
        wid = checked(c.post("/api/workspaces", json={"name":"Interop import", "blueprint_id":"blank"}))["id"]
        root = f"/api/workspaces/{wid}/interop/openapi"
        doc = {"openapi":"3.1.1", "info":{"title":"fixture","version":"1"},
               "servers":[{"url":"https://fixture.example"}],
               "paths":{"/status":{"get":{"operationId":"status",
                    "responses":{"200":{"description":"OK","content":{"text/plain":{}}}}}}}}
        good = checked(c.post(root + "/preview", params={"path":"/status"}, json=doc))
        assert good["url"] == endpoint and good["execution_authority"] is False
        for changes in ({"webhooks":{}}, {"security":[{"key":[]}]},
                        {"paths":{**doc["paths"], "/duplicate":{"get":{"operationId":"status"}}}}):
            assert c.post(root + "/preview", params={"path":"/status"},
                          json={**doc, **changes}).status_code == 422
        params = {"path":"/status", "request_id":str(uuid4()),
                  "expected_preview_sha256":good["preview_sha256"], "confirm":True}
        wrong = c.post(root + "/operations", params={**params, "expected_preview_sha256":"0"*64}, json=doc)
        assert wrong.status_code == 409
        receipt = checked(c.post(root + "/operations", params=params, json=doc))
        replay = checked(c.post(root + "/operations", params=params, json=doc))
        assert receipt == replay
        assert receipt["execution_authority"] is False
        monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_READ_URLS", "[]")
        assert c.post(root + "/operations", params=params, json=doc).status_code == 422
        assert checked(c.get(root + "/operations"))["items"][0]["current_url_approved"] is False


def test_signed_cloudevent_dedup_and_exact_outbox_ack(reviewed, monkeypatch):
    c, token, wid, route, owner, _, accepted = reviewed
    secret, name = uuid4().hex, "cloudevent-" + uuid4().hex
    source = "urn:fixture:source"
    monkeypatch.setenv("AGENTIC_ROUTINE_SECRET_TEST", secret)
    monkeypatch.setenv("AGENTIC_ROUTINE_EVENT_SOURCES", json.dumps({name: {
        "workspace_id":wid, "routine_id":accepted["routine_id"], "generation":accepted["generation"],
        "version_sha256":accepted["version_sha256"], "secret_env":"AGENTIC_ROUTINE_SECRET_TEST",
        "event_kind":"inventory", "cloud_event_source":source}}))
    monkeypatch.setenv("AGENTIC_COMPANY_CLOUDEVENT_CONSUMERS", json.dumps([
        {"workspace_id":wid,"consumer":"fixture-receiver"}, {"workspace_id":wid,"consumer":"second-receiver"}]))
    doc = {"specversion":"1.0", "id":"event-1", "source":source, "type":"inventory",
           "datacontenttype":"application/json","data":{"private":"DO_NOT_EXPORT"}}

    def send(value):
        raw = json.dumps(value, separators=(",", ":")).encode()
        timestamp = str(int(time.time()))
        signature = hmac.new(secret.encode(), f"v1\n{name}\n{timestamp}\n".encode() + raw, hashlib.sha256).hexdigest()
        return c.post("/api/routine-events/" + name, content=raw, headers={
            "X-Agentic-Timestamp":timestamp, "X-Agentic-Signature":signature,
            "Content-Type":"application/cloudevents+json"})

    assert send({**doc, "source":"urn:different"}).status_code == 422
    assert send({**doc, "type":"wrong"}).status_code == 422
    first = checked(send(doc)); second = checked(send(doc))
    assert first["id"] == second["id"]
    root = f"/api/workspaces/{wid}/interop/cloudevents/outbox"
    admin = {"Authorization":"Bearer " + token()}
    out = checked(c.get(root, params={"consumer":"fixture-receiver"}, headers=admin))
    assert out["scan_cursor_only"] and not out["external_delivery_proven"]
    assert len(out["items"]) == 1
    event = out["items"][0]
    assert event["event"]["id"] == first["id"]
    assert event["event"]["data"]["execution_admitted"] is False
    assert "DO_NOT_EXPORT" not in json.dumps(event)
    ack = {"consumer":"fixture-receiver","event_sha256":event["event_sha256"],"confirm_receipt_observed":True}
    url = f"{root}/{first['id']}/ack"
    assert c.post(url, json={**ack,"event_sha256":"0"*64}, headers=admin).status_code == 409
    checked(c.post(url, json=ack, headers=admin)); checked(c.post(url, json=ack, headers=admin))
    assert checked(c.get(root, params={"consumer":"fixture-receiver"}, headers=admin))["items"] == []
    assert len(checked(c.get(root, params={"consumer":"second-receiver"}, headers=admin))["items"]) == 1


def test_ag_ui_committed_events_reconnect_exact_cursor_and_revoke(tmp_path, master_key, monkeypatch):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'events.db'}")) as c:
        wid, agent, _, _, _ = setup(c)
        workspace = f"/api/workspaces/{wid}"
        project = checked(c.post(workspace + "/projects", json={"request_id":str(uuid4()), "name":"Stream fixture"}))
        executor = f"{workspace}/projects/{project['id']}/execution/executors/local-operator"
        checked(c.put(executor, json={"enabled":True, "expected_version":0}))
        root = workspace + "/conversations"
        conv = checked(c.post(root, json={"request_id":str(uuid4()), "title":"Private stream",
            "agent_id":agent, "project_id":project["id"]}))
        route = f"{root}/{conv['id']}"
        message = checked(c.post(route + "/messages", json={"request_id":str(uuid4()), "content":"DO_NOT_EXPORT"}))
        turn = checked(c.post(route + "/turns", json={"request_id":str(uuid4()), "message_id":message["id"]}))
        factory = c.app.state.security.factory
        with factory.begin() as session:
            run = prepare_model_run(session, wid, str(uuid4()), agent, 40)
            run_id = run.id
            row = session.get(ConversationTurnRow, turn["id"])
            row.run_id, row.state, row.blocked_reason = run_id, "queued", ""
        with factory.begin() as session:
            assert claim_model_dispatch(session, wid, run_id)
        with factory.begin() as session:
            assert mark_model_outcome_unknown(session, wid, run_id)
        path = f"{route}/turns/{turn['id']}/run/ag-ui/events"

        def frames(response):
            assert response.status_code == 200 and "text/event-stream" in response.headers["content-type"]
            assert "DO_NOT_EXPORT" not in response.text
            return [(line.split(": ",1)[1], json.loads(data.split(": ",1)[1]))
                    for frame in response.text.strip().split("\n\n")
                    for line, data in [frame.splitlines()] if line.startswith("id: ")]

        all_frames = frames(c.get(path))
        assert [event["snapshot"]["state"] for _, event in all_frames] == ["queued","dispatching","unknown"]
        assert all(event["snapshot"]["occurredAt"].endswith("+00:00") for _, event in all_frames)
        assert frames(c.get(path, headers={"Last-Event-ID":all_frames[0][0]})) == all_frames[1:]
        assert c.get(path, headers={"Last-Event-ID":"-"*36 + ":1"}).status_code == 400
        assert c.get(path, headers={"Last-Event-ID":str(uuid4()) + ":1"}).status_code == 409
        terminal = c.get(path, headers={"Last-Event-ID": all_frames[-1][0]})
        assert terminal.status_code == 200 and terminal.content == b""
        assert c.get(path, headers={"Last-Event-ID": f"{run_id}:2147483648"}).status_code == 400
        assert c.get(path, headers=[("Last-Event-ID", all_frames[0][0]),
                                    ("Last-Event-ID", all_frames[1][0])]).status_code == 400
        real_access = m6_ag_ui._access
        calls = 0

        def guard(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 3:
                # A revoke/regrant committed between frames must end this
                # lease even though the actor again has access. Preserve the
                # native policy check rather than mocking its result.
                with factory.begin() as session:
                    membership = session.get(ProjectExecutorRow, (wid, project["id"], "local-operator"))
                    membership.version += 2
            return real_access(*args, **kwargs)

        monkeypatch.setattr(m6_ag_ui, "_access", guard)
        assert frames(c.get(path)) == all_frames[:1]
        monkeypatch.setattr(m6_ag_ui, "_access", real_access)
        assert frames(c.get(path, headers={"Last-Event-ID":all_frames[0][0]})) == all_frames[1:]
        checked(c.put(executor, json={"enabled":False, "expected_version":3}))
        assert c.get(path).status_code == 404


def test_a2ui_and_mcp_app_exact_surface_is_prepare_only(secured):
    c, app, token, state = secured
    c.headers["Authorization"] = "Bearer " + token()
    wid = checked(c.post("/api/workspaces", json={"name":"Review fixture","blueprint_id":"blank"}))["id"]
    root = f"/api/workspaces/{wid}"
    operator = checked(c.put(root+"/members", json={"subject":"operator","role":"admin"}))["principal_id"]
    reviewer = checked(c.put(root+"/members", json={"subject":"reviewer","role":"reviewer"}))["principal_id"]
    route, _, body = project_target(c, root, (operator, reviewer))
    c.headers["Authorization"] = "Bearer " + token("operator")
    proposal = checked(c.post(route, json=body))
    base = f"{route}/{proposal['id']}"
    assert c.get(base + "/a2ui").status_code == 409
    c.headers["Authorization"] = "Bearer " + token("reviewer")
    rendered = checked(c.get(base + "/a2ui"))
    surface = rendered["messages"][0]["createSurface"]["surfaceId"]
    action = {"version":"v0.9.1", "action":{"name":"prepare_native_review","surfaceId":surface,
        "sourceComponentId":"prepare", "timestamp":datetime.now(timezone.utc).isoformat(),
        "context":{key:rendered["snapshot"][key] for key in ("operation_id","expected_version","proposal_sha256")}}}
    assert checked(c.post(base + "/a2ui/action", json=action))["approved_or_dispatched"] is False
    assert c.post(base + "/a2ui/action", json={**action, "action":{**action["action"],
        "timestamp":str(time.time())}}).status_code == 422
    denied = {**action, "action":{**action["action"],"surfaceId":"review-"+"0"*64}}
    assert c.post(base+"/a2ui/action", json=denied).status_code == 409
    for changes in ({"expected_version":rendered["snapshot"]["expected_version"] + 1},
                    {"proposal_sha256":"0"*64}, {"operation_id":str(uuid4())}):
        stale = {**action, "action":{**action["action"], "context":{**action["action"]["context"], **changes}}}
        assert c.post(base+"/a2ui/action", json=stale).status_code == 409
    expired = {**action, "action":{**action["action"],
        "timestamp":(datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat()}}
    assert c.post(base+"/a2ui/action", json=expired).status_code == 409
    resource = checked(c.get(base+"/review-app-resource"))
    assert resource["sha256"] == APP_SHA256 == hashlib.sha256(APP_HTML.encode()).hexdigest()
    assert resource["surface_id"] == surface and "connect-src 'none'" in APP_HTML
    url = base+"/mcp-apps"
    headers = {"Accept":"application/json, text/event-stream"}

    def rpc(method, params=None, *, ident=1, session=None):
        value={"jsonrpc":"2.0","method":method,"params":params or {}}
        if ident is not None:value["id"]=ident
        more = {"Mcp-Protocol-Version":PROTOCOL,"Mcp-Session-Id":session} if session else {}
        return c.post(url, json=value, headers={**headers, **more})

    def init(types):
        return rpc("initialize", {"protocolVersion":PROTOCOL,"clientInfo":{"name":"fixture","version":"1"},
            "capabilities":{"extensions":{"io.modelcontextprotocol/ui":{"mimeTypes":types}}}})
    assert checked(init([MIME, MIME]))["error"]["code"] == -32602
    handshake = init([MIME])
    session = handshake.headers["Mcp-Session-Id"]
    assert handshake.json()["result"]["protocolVersion"] == PROTOCOL
    assert rpc("tools/list",session=session).status_code == 400
    assert rpc("notifications/initialized",ident=None,session=session).status_code == 202
    tools = checked(rpc("tools/list",session=session))["result"]["tools"]
    assert {tool["name"] for tool in tools} == {"native.preview_staging_review","native.prepare_staging_review"}
    assert checked(rpc("tools/call", {"name":"native.approve"}, session=session))["error"]["code"] == -32602
    result = checked(rpc("tools/call", {"name":"native.prepare_staging_review","arguments":action["action"]["context"]},
                        session=session))["result"]["structuredContent"]
    assert result["native_confirmation_required"] and not result["approved_or_dispatched"]
    assert c.delete(url,headers={**headers,"Mcp-Session-Id":session}).status_code == 204
    assert rpc("tools/list",session=session).status_code == 404
    assert checked(c.get(base))["state"] == "proposed"

    # Two real native browser sessions for the same synthetic OIDC reviewer.
    # A surface from one must not authorize even prepare in another.
    c.headers.pop("Authorization")
    def browser_session():
        c.cookies.clear()
        state["subject"] = "reviewer"
        flow = login(c, state)
        assert c.get("/api/auth/callback", params={"state":flow, "code":"trusted-code"}).status_code == 302
        cookie = c.cookies.get(SESSION_COOKIE)
        csrf = checked(c.get("/api/auth/session"))["csrf_token"]
        return cookie, {"Origin":app.state.security.settings.public_url, "X-CSRF-Token":csrf}

    first_cookie, first_headers = browser_session()
    first = checked(c.get(base+"/a2ui"))
    first_surface = first["messages"][0]["createSurface"]["surfaceId"]
    first_action = {**action, "action":{**action["action"], "surfaceId":first_surface}}
    assert checked(c.post(base+"/a2ui/action", json=first_action, headers=first_headers))["review_ready"]
    second_cookie, second_headers = browser_session()
    second_surface = checked(c.get(base+"/a2ui"))["messages"][0]["createSurface"]["surfaceId"]
    assert first_cookie != second_cookie and first_surface != second_surface
    assert c.post(base+"/a2ui/action", json=first_action, headers=second_headers).status_code == 409
    second_action = {**action, "action":{**action["action"], "surfaceId":second_surface}}
    assert checked(c.post(base+"/a2ui/action", json=second_action, headers=second_headers))["review_ready"]
    c.cookies.clear()
    c.headers["Authorization"] = "Bearer " + token()
    executor = route.removesuffix("/external-operations") + "/execution/executors/" + reviewer
    checked(c.put(executor, json={"enabled":False, "expected_version":1}))
    c.headers.pop("Authorization")
    c.cookies.set(SESSION_COOKIE, second_cookie)
    assert c.post(base+"/a2ui/action", json=second_action, headers=second_headers).status_code == 403
    c.cookies.clear()
    c.headers["Authorization"] = "Bearer " + token("operator")
    assert checked(c.get(base))["state"] == "proposed"


def test_a2a_pinned_status_and_peer_quarantine_with_live_scope(tmp_path, signing_key, monkeypatch):
    url = f"sqlite:///{tmp_path / 'a2a.db'}"
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP","false")
    with secured_client(url, signing_key, bootstrap=True, service_audience="fixture-service") as (c, app, token, state):
        admin={"Authorization":"Bearer "+token(azp="agentic-company-browser")}
        reviewer={"Authorization":"Bearer "+token("reviewer",azp="agentic-company-browser")}
        publisher={"Authorization":"Bearer "+token("publisher",azp="agentic-company-browser")}
        wid=checked(c.post("/api/workspaces",headers=admin,json={"name":"A2A fixture","blueprint_id":"blank"}))["id"]
        root=f"/api/workspaces/{wid}"
        admin_id=checked(c.put(root+"/members",headers=admin,json={"subject":"admin","role":"admin"}))["principal_id"]
        checked(c.put(root+"/members",headers=admin,json={"subject":"reviewer","role":"reviewer"}))
        checked(c.put(root+"/members",headers=admin,json={"subject":"publisher","role":"reviewer"}))
        aid=checked(c.post(root+"/organization/agents",headers=admin,json={"name":"Fixture Agent","role":"Triage"}))["id"]
        pid=checked(c.post(root+"/projects",headers=admin,json={"request_id":str(uuid4()),"name":"Reviewed Project"}))["id"]
        project=f"{root}/projects/{pid}"
        checked(c.put(project+"/execution/executors/"+admin_id,headers=admin,json={"enabled":True,"expected_version":0}))
        task=checked(c.post(root+"/manual-tasks",headers=admin,json={"request_id":str(uuid4()),"title":"Bounded status",
            "expected_result":"Inspect exact status only", "owner_agent_id":aid}))
        assert c.put(project+"/tasks/"+task["id"],headers=admin).status_code==200
        repo=root+"/version-control"
        def post(path, headers=admin, **body):
            return checked(c.post(repo+path,headers=headers,json={"request_id":str(uuid4()),**body}))
        post("/initialize")
        ref=checked(c.get(root+f"/organization/agents/{aid}/revisions/1",headers=admin))
        ref={key:ref[key] for key in ("schema_version","workspace_id","resource_kind","resource_id","revision_id","revision_number","content_sha256")}
        post("/branches",name="publish-fixture",source="main",expected_source_generation=1,expected_source_head=None)
        post("/branches/publish-fixture/commits",entries=[ref],expected_generation=1,expected_head=None,message="Publish exact revision")
        preview=checked(c.get(repo+"/merge-preview",headers=admin,params={"source":"publish-fixture","target":"main"}))
        change=post("/changes",source="publish-fixture",target="main",expected_preview_sha256=preview["preview_sha256"],
                    reason="Review the exact Agent revision")
        pins={"expected_preview_sha256":change["preview_sha256"],"expected_candidate_tree_sha256":change["candidate_tree_sha256"]}
        base="/changes/"+change["id"]
        post(base+"/review",headers=reviewer,expected_version=1,decision="accepted",note="Reviewed exact revision",**pins)
        merged=post(base+"/merge",expected_version=2,confirm=True,**pins)
        commit=checked(c.get(repo+"/commits/"+merged["head_commit_id"],headers=admin))
        release=post("/releases",headers=publisher,tag="published-fixture",change_id=change["id"],commit_id=commit["id"],
                     expected_commit_sha256=commit["commit_sha256"])
        path=root+"/identity/service-grants"
        from agentic_company.service_identity import ADMIN, SERVICE_A2A, SERVICE_SCOPE
        path=ADMIN.format(workspace_id=wid)
        # Native OIDC service credential is scoped to one task read.
        flow=login(c,state)
        assert c.get("/api/auth/callback",params={"state":flow,"code":"trusted-code"}).status_code==302
        browser={"X-CSRF-Token":checked(c.get("/api/auth/session"))["csrf_token"],"Origin":app.state.security.settings.public_url}
        grant=checked(c.post(path,headers=browser,json={"request_id":str(uuid4()),"client_id":"fixture-peer","subject":"service-fixture",
            "operation":"project.task.read","project_id":pid,"task_id":task["id"],"purpose":"Observe exact native status",
            "expires_in_seconds":600}))
        gid=grant["id"]
        cookies=dict(c.cookies)
        c.cookies.clear()
        monkeypatch.setenv("AGENTIC_COMPANY_A2A_PUBLICATIONS",json.dumps([{"workspace_id":wid,"grant_id":gid,"release_id":release["id"],
            "manifest_sha256":release["manifest_sha256"],"agent_id":aid}]))
        service={"Authorization":"Bearer "+token("service-fixture",audience="fixture-service",azp="fixture-peer",
            scope=SERVICE_SCOPE,agentic_principal_type="service",exp=int(time.time())+240)}
        path=SERVICE_A2A.format(workspace_id=wid,grant_id=gid)
        assert c.get(path+"/agent-card",headers=admin).status_code in {401,403}
        card=checked(c.get(path+"/agent-card",headers=service))
        req={"jsonrpc":"2.0","method":"tasks/get","id":"fixture","params":{"id":task["id"],"historyLength":0}}
        remote=checked(c.post(path,headers=service,json=req))["result"]
        assert remote["id"]==task["id"] and remote["status"]["state"]=="submitted"
        assert not remote["artifacts"][0]["parts"][0]["data"]["completion_verified"]
        assert checked(c.post(path,headers=service,json={**req,"method":"tasks/cancel"}))["error"]["code"]==-32002
        assert checked(c.post(path,headers=service,json={**req,"params":{"id":str(uuid4())}}))["error"]["code"]==-32001
        # A distinct synthetic remote peer response, isolated at the HTTPS boundary.
        peer={ "workspace_id":wid,"name":"remote-fixture","project_id":pid,"task_id":task["id"],
               "endpoint":"https://peer.example/api/a2a","remote_task_id":remote["id"],"remote_context_id":remote["contextId"],
               "audience":"remote-service","client_id":"remote-client","subject":"remote-subject",
               "token_secret":"AGENTIC_A2A_TOKEN_TEST"}
        peer_card={**card,"url":peer["endpoint"]}
        peer["card_sha256"]=hashlib.sha256(canonical_json(peer_card)).hexdigest()
        monkeypatch.setenv("AGENTIC_COMPANY_A2A_PEERS", json.dumps([peer]))
        monkeypatch.setenv("AGENTIC_A2A_TOKEN_TEST",token("remote-subject",audience="remote-service",azp="remote-client",
            scope=SERVICE_SCOPE,agentic_principal_type="service",exp=int(time.time())+240))
        calls=[]
        def exchange(p,t,method,suffix,payload=None):
            calls.append(method)
            assert p.endpoint==peer["endpoint"] and t!=service["Authorization"].removeprefix("Bearer ")
            return canonical_json(peer_card if method=="GET" else {"jsonrpc":"2.0","id":payload["id"],"result":remote})
        monkeypatch.setattr(peer_api,"_exchange",exchange)
        peers=root+"/interop/a2a/peers"
        item=checked(c.get(peers,headers=admin))["items"][0]
        request={"request_id":str(uuid4()),"expected_peer_sha256":item["peer_sha256"],"expected_task_version":item["task_version"]}
        observe=peers+"/remote-fixture/observe"
        receipt=checked(c.post(observe,headers=admin,json=request))
        assert receipt==checked(c.post(observe,headers=admin,json=request)) and calls==["GET","POST"]
        assert receipt["quarantined"] and not receipt["native_completion_verified"]
        with app.state.security.factory() as session:
            assert session.scalar(select(A2AObservationRow).where(A2AObservationRow.id==receipt["id"])).response_sha256==receipt["response_sha256"]
            assert session.scalar(select(SecurityAuditRow).where(SecurityAuditRow.action=="a2a_peer_observation")) is not None
        studio=checked(c.get(root+"/interop/studio",headers=admin))
        assert studio["observations"]["a2a_peer"]["quarantined_count"]==1
        assert all(p["conformance"]=="not_verified" for p in studio["profiles"])
        assert "AGENTIC_A2A_TOKEN" not in json.dumps(studio)
        c.cookies.update(cookies)
        checked(c.post(ADMIN.format(workspace_id=wid)+f"/{gid}/revoke",headers=browser,json={"expected_version":1}))
        c.cookies.clear()
        assert c.get(path+"/agent-card",headers=service).status_code==404
