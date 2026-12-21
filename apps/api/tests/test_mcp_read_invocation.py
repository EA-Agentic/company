"""One classified catalog read through the normal conversation worker."""
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.main import create_app
from agentic_company.mcp_registry import PROTOCOL
from agentic_company.provider_egress import ProviderEgressError
from agentic_company.tool_models import ToolGrantRow, ToolInvocationRow
from test_chat_execution_path import start_body
from test_chat_tool_dispatch import answer
from test_model_connections import master_key  # noqa: F401
from test_model_run_results import prepared_turn
from test_provider_results import tool_response
from test_run_references import configured
from test_tool_grants import grant_body


@pytest.mark.parametrize("outcome", ["valid", "catalog_changed", "oversize", "timeout", "revoked", "control", "blank", "session", "transport"])
def test_native_worker_uses_one_operator_classified_catalog_read(tmp_path, master_key, monkeypatch, outcome):
    url = f"sqlite:///{tmp_path}/catalog.db"
    endpoint = "https://tools.example.invalid/mcp"
    tool = "packing_status"
    calls = []
    sends = []

    def transport(host, path, method, body, headers, timeout, limit, types, *, metadata):
        assert (host, path, method) == ("tools.example.invalid", "/mcp", "POST")
        assert "Authorization" not in headers
        request = json.loads(body)
        method = request["method"]
        metadata["status"] = 200
        if method == "notifications/initialized":
            metadata["status"] = 202
            return b"", ""
        if method == "initialize":
            response = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}}
        elif method == "tools/list":
            response = {"tools": [{"name": tool, "description": "Revised" if sends and outcome == "catalog_changed" else "Status", "annotations": {"readOnlyHint": True},
                "inputSchema": {"type": "object", "additionalProperties": False}}]}
        else:
            assert method == "tools/call"
            assert request["params"] == {"name": tool, "arguments": {}}
            calls.append(method)
            if outcome == "revoked":
                monkeypatch.delenv("AGENTIC_COMPANY_APPROVED_MCP_READ_TOOLS")
            if outcome == "transport":
                monkeypatch.setattr("agentic_company.mcp_read_invocation.stateful_endpoint", lambda url: True)
            if outcome == "session":
                metadata["session_id"] = "unexpected"
            if outcome == "timeout":
                raise ProviderEgressError("TIMEOUT", outcome_unknown=True)
            payload = {"oversize": "x" * 5001, "control": "Packed\x1b[2J", "blank": "  \n"}.get(outcome, "Packed")
            response = {"content": [{"type": "text", "text": payload}]}
        return json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": response}).encode(), "application/json"

    monkeypatch.setattr("agentic_company.mcp_registry._request_https", transport)
    monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_MCP_URLS", json.dumps([endpoint]))
    with TestClient(create_app(url)) as client:
        wid, agent, model = configured(client)
        base = f"/api/workspaces/{wid}"
        registered = client.post(base + "/mcp-servers", json={"name": "Packing", "endpoint": endpoint})
        assert registered.status_code == 201
        sid = registered.json()["id"]
        catalog = client.post(f"{base}/mcp-servers/{sid}/discover", json={"expected_version": 1})
        assert catalog.is_success
        target = {"server_id": sid, "server_version": catalog.json()["version"],
                  "catalog_sha256": catalog.json()["catalog_sha256"], "tool_name": tool}
        grants = f"{base}/organization/agents/{agent}/tool-grants"
        body = {**grant_body(calls=1), "tool_key": "mcp.read", "mcp_target": target}
        assert client.post(grants, json=body).status_code == 409
        monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_MCP_READ_TOOLS", json.dumps([{"endpoint": endpoint, "tool_name": tool}]))
        granted = client.post(grants, json=body)
        assert granted.status_code == 201, granted.text
        gid = granted.json()["id"]
        conv, turns, turn, _ = prepared_turn(client, wid, agent)
        quote = client.get(f"{base}/conversations/{conv['id']}/readiness", params={"tool_grant_id": gid}).json()
        assert quote["ready"], quote
        started = client.post(f"{turns}/{turn['id']}/start", json={**start_body(quote),
            "tool_grant_id": gid, "confirm_workspace_read": True})
        assert started.status_code == 202, started.text

        def send(_url, _key, payload, **kwargs):
            sends.append(payload["messages"][-1]["role"])
            if sends[-1] == "tool":
                assert "Packed" in payload["messages"][-1]["content"]
                return answer(model["model_id"])
            proposed = tool_response()
            proposed["model"] = model["model_id"]
            proposed["choices"][0]["message"]["tool_calls"][0]["function"] = {"name": "mcp_read", "arguments": "{}"}
            return proposed

        worker = ChatModelWorker(url, ConversationAuthoritySettings("local"), send=send)
        try:
            assert worker.run_once()
            assert not worker.run_once()
            latest = client.get(turns).json()["items"][0]
            if outcome != "valid":
                # The first model response incurred known usage even when the tool failed.
                assert latest["state"] == "completed" and latest["blocked_reason"] == "TOOL_CONTINUATION_STOPPED"
                assert latest["response_text"] is None
                assert len(sends) == 1
                assert len(calls) == (0 if outcome == "catalog_changed" else 1)
                with worker.factory() as session:
                    assert session.query(ToolInvocationRow).count() == 0
                return
            assert latest["state"] == "completed"
            with worker.factory() as session:
                receipt = session.query(ToolInvocationRow).one()
                assert receipt.run_id == started.json()["run_id"] and receipt.grant_id == gid
                assert hashlib.sha256(receipt.result_json.encode()).hexdigest() == receipt.result_sha256
                assert json.loads(receipt.result_json)["mcp_target"] == target
                assert session.get(ToolGrantRow, gid).used_calls == 1
            assert calls == ["tools/call"]
        finally:
            worker.engine.dispose()
