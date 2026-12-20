"""Scoped native MCP, virtual gateway metadata and staged review through API."""
import json
from datetime import timedelta
from uuid import uuid4

import pytest

from agentic_company import service_identity as identity
from agentic_company.external_operation_models import utcnow
from agentic_company.external_operation_worker import process_one
from agentic_company.m6_mcp_oauth import PREFIX
from agentic_company.m6_staged_mcp import TOOL
from agentic_company.mcp_registry import PROTOCOL
from test_external_operations import ORIGIN, TOKEN, decision, project_target, target_service
from test_security import secured, signing_key, grant  # noqa: F401
from test_service_identity import service  # noqa: F401


def rpc(client, path, headers, method, params=None, *, version=PROTOCOL, identifier=7):
    envelope = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if identifier is not None:
        envelope["id"] = identifier
    hdrs = {**headers, "Accept": "application/json, text/event-stream"}
    if version is not None:
        hdrs["MCP-Protocol-Version"] = version
    return client.post(path, headers=hdrs, json=envelope)


def result(response):
    assert response.status_code == 200 and "error" not in response.json(), response.text
    return response.json()["result"]


def test_native_mcp_exact_service_scope_and_virtual_gateway_filters_revoked_grants(service, monkeypatch):
    s = service
    base = f"/api/workspaces/{s.wid}"
    project = s.api.post(base + "/projects", headers=s.admin, json={
        "request_id": str(uuid4()), "name": "Review project"}).json()["id"]
    task = s.api.post(base + "/manual-tasks", headers=s.admin, json={
        "request_id": str(uuid4()), "title": "Check delivery", "expected_result": "Inspect the draft"}).json()["id"]
    link = f"/projects/{project}/tasks/{task}"
    assert s.api.put(base + link, headers=s.admin).status_code == 200
    grant_response = s.api.post(s.path, headers=s.admin, json={**s.request, "request_id": str(uuid4()),
        "operation": "project.task.read", "project_id": project, "task_id": task})
    assert grant_response.status_code == 201
    second_grant = grant_response.json()["id"]
    config = [{"workspace_id": s.wid, "name": "inventory", "bindings": [
        {"alias": "warehouse", "grant_id": s.gid}, {"alias": "delivery", "grant_id": second_grant}]}]
    monkeypatch.setenv("AGENTIC_COMPANY_MCP_VIRTUAL_SERVERS", json.dumps(config))
    single = identity.SERVICE_MCP.format(workspace_id=s.wid, grant_id=s.gid)
    virtual = identity.SERVICE_VIRTUAL_MCP.format(workspace_id=s.wid, server_name="inventory")

    cookies = dict(s.api.cookies)
    s.api.cookies.clear()
    headers = {"Authorization": "Bearer " + s.signed()}
    for path in (single, virtual):
        metadata = s.api.get(PREFIX + path, headers={"Host": "spoof.invalid"})
        assert metadata.status_code == 200 and metadata.json()["resource"] == s.security.settings.public_url + path
        assert metadata.json()["scopes_supported"] == [identity.SERVICE_SCOPE]
        nonexistent = path.replace(s.wid, str(uuid4()))
        assert s.api.get(PREFIX + nonexistent).status_code == 200  # Do not enumerate IDs.
        unauthorized = s.api.get(path)
        assert unauthorized.status_code == 401 and PREFIX + path in unauthorized.headers["www-authenticate"]
        assert s.api.get(path, headers=headers).status_code == 405
        assert s.api.get(path, headers={**headers, "Origin": "https://spoof.invalid"}).status_code == 403
        assert s.api.get(nonexistent, headers=headers).status_code == 404
        assert rpc(s.api, path, headers, "tools/list", version="2025-03-26").status_code == 400
        assert rpc(s.api, path, {**headers, "Mcp-Session-Id": "foreign"}, "tools/list").status_code == 400
        init = result(rpc(s.api, path, headers, "initialize", {
            "protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "fixture", "version": "1"}},
            version=None))
        assert init["protocolVersion"] == PROTOCOL
        assert rpc(s.api, path, headers, "notifications/initialized", identifier=None).status_code == 202
        tools = result(rpc(s.api, path, headers, "tools/list"))["tools"]
        resources = result(rpc(s.api, path, headers, "resources/list"))["resources"]
        prompts = result(rpc(s.api, path, headers, "prompts/list"))["prompts"]
        assert len(tools) == len(resources) == len(prompts) == (2 if path == virtual else 1)
        for tool, resource in zip(tools, resources):
            snapshot = result(rpc(s.api, path, headers, "tools/call", {"name": tool["name"]}))
            value = json.loads(snapshot["content"][0]["text"])
            target = task if "delivery" in tool["name"] else s.wid
            assert value["id"] == target
            exact = result(rpc(s.api, path, headers, "resources/read", {"uri": resource["uri"]}))
            assert json.loads(exact["contents"][0]["text"]) == value
            invalid = rpc(s.api, path, headers, "tools/call", {"name": tool["name"], "arguments": {"unsafe": True}})
            assert invalid.json()["error"]["code"] == -32602
        assert result(rpc(s.api, path, headers, "prompts/get", {"name": prompts[0]["name"]}))["messages"]
        assert rpc(s.api, path, headers, "write", {}).json()["error"]["code"] == -32601
    s.api.cookies.update(cookies)
    assert s.api.post(f"{s.path}/{second_grant}/revoke", headers=s.admin,
                     json={"expected_version": 1}).status_code == 200
    s.api.cookies.clear()
    assert [t["name"] for t in result(rpc(s.api, virtual, headers, "tools/list"))["tools"]] == [
        "native.warehouse.workspace.metadata.read"]
    assert rpc(s.api, virtual, headers, "tools/call", {
        "name": "native.delivery.project.task.read"}).json()["error"]["code"] == -32602
    # Aliases must not be ambiguous even when current grants would filter one.
    config[0]["bindings"][1]["alias"] = "warehouse"
    monkeypatch.setenv("AGENTIC_COMPANY_MCP_VIRTUAL_SERVERS", json.dumps(config))
    assert rpc(s.api, virtual, headers, "tools/list").status_code == 503
    s.api.cookies.update(cookies)
    assert s.api.post(f"{s.path}/{s.gid}/revoke", headers=s.admin,
                     json={"expected_version": 1}).status_code == 200
    s.api.cookies.clear()
    assert rpc(s.api, single, headers, "tools/list").status_code in (403, 404)


@pytest.mark.parametrize("scenario", ["success", "disconnect"])
def test_staged_mcp_proposal_to_independent_approval_and_single_verified_effect(secured, tmp_path, monkeypatch, scenario):
    client, app, token, _ = secured
    monkeypatch.setenv("AGENTIC_COMPANY_EXTERNAL_OPERATION_SECRETS_DIR", str(tmp_path))
    client.headers["Authorization"] = "Bearer " + token()
    response = client.post("/api/workspaces", json={"blueprint_id": "blank", "name": "MCP stage fixture"})
    assert response.status_code == 201
    wid = response.json()["id"]
    root = "/api/workspaces/" + wid
    operator = grant(client, token, wid, "operator", "admin")
    reviewer = grant(client, token, wid, "reviewer", "reviewer")
    route, _, arguments = project_target(client, root, actors=(operator, reviewer))
    mcp = route.removesuffix("/external-operations") + "/mcp-staged"
    vault = tmp_path / (wid + "." + arguments["environment_id"] + ".json")
    vault.write_text(json.dumps({"origin": ORIGIN, "resource_id": arguments["resource_id"], "token": TOKEN}))
    vault.chmod(0o600)
    human = {"Authorization": "Bearer " + token("operator")}
    review = {"Authorization": "Bearer " + token("reviewer")}
    factory = app.state.security.factory
    with target_service(tmp_path, monkeypatch, arguments["resource_id"], mode=scenario) as (calls, remote):
        assert rpc(client, mcp, review, "tools/list").status_code == 403
        assert [t["name"] for t in result(rpc(client, mcp, human, "tools/list"))["tools"]] == [TOOL]
        proposed = result(rpc(client, mcp, human, "tools/call", {"name": TOOL, "arguments": arguments}))
        output = json.loads(proposed["content"][0]["text"])
        assert output["state"] == "proposed" and not output["approved_or_dispatched_by_this_call"]
        assert result(rpc(client, mcp, human, "tools/call", {"name": TOOL, "arguments": arguments})) == proposed
        conflict = rpc(client, mcp, human, "tools/call", {"name": TOOL, "arguments": {**arguments, "label": "Changed"}})
        assert conflict.status_code == 409
        invalid = rpc(client, mcp, human, "tools/call", {"name": TOOL, "arguments": {
            **arguments, "tool_key": "draft.summary.set"}})
        assert invalid.json()["error"]["code"] == -32602
        assert not process_one(factory, secured=True) and not calls
        native = route + "/" + output["operation_id"]
        row = client.get(native, headers=human).json()
        assert client.post(native + "/approve", headers=human, json=decision(row)).status_code == 409
        assert client.post(native + "/approve", headers=review, json=decision(row)).status_code == 202
        assert process_one(factory, secured=True)
        after = client.get(native, headers=review).json()
        if after["state"] != "verified":
            assert scenario == "disconnect" and after["state"] == "unknown"
            assert process_one(factory, secured=True, now=lambda: utcnow() + timedelta(minutes=2))
            after = client.get(native, headers=review).json()
        assert after["state"] == "verified" and after["receipt_sha256"]
        assert after["observed_revision"] == after["applied_revision"] == 8
        assert json.loads(remote.read_text())["draft"]["label"] == arguments["label"]
        assert sum(method == "PUT" for method, _ in calls) == 1
        replay = result(rpc(client, mcp, human, "tools/call", {"name": TOOL, "arguments": arguments}))
        assert json.loads(replay["content"][0]["text"])["state"] == "verified"
        assert not process_one(factory, secured=True)
        assert sum(method == "PUT" for method, _ in calls) == 1
