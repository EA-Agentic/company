"""Exercise bounded MCP response framing and exact operator transport profiles."""
import json

import pytest

from agentic_company import m6_mcp_session, mcp_registry
from agentic_company.mcp_registry import PROTOCOL, parse_rpc_response

RPC = b'{"jsonrpc":"2.0","id":3,"result":{"content":[]}}'
SSE = b": keepalive\r\nevent: message\r\nid: response-1\r\ndata: " + RPC + b"\r\n\r\n"


@pytest.mark.parametrize("raw,media", [
    (RPC, "application/json"),
    (SSE, "text/event-stream"),
    (b"data: " + RPC.replace(b'"result":', b'\n data: "result":').replace(b'\n data:', b'\ndata:') + b"\n\n",
     "text/event-stream"),
])
def test_rpc_response_has_one_exact_request_binding(raw, media):
    assert parse_rpc_response(raw, media, 200, 3, allow_sse=True) == {"content": []}


@pytest.mark.parametrize("raw,media,status,allow_sse", [
    (RPC, "application/json", 201, False),
    (SSE, "text/event-stream", 200, False),
    (SSE[:-2], "text/event-stream", 200, True),
    (SSE + SSE, "text/event-stream", 200, True),
    (b"retry: 100\n" + SSE, "text/event-stream", 200, True),
    (b"event: notification\ndata: " + RPC + b"\n\n", "text/event-stream", 200, True),
    (RPC.replace(b'"id":3', b'"id":4,"id":3'), "application/json", 200, False),
    (RPC.replace(b'"id":3', b'"id":true'), "application/json", 200, False),
    (RPC.replace(b'[]', b'[{"duplicate":1,"duplicate":2}]'), "application/json", 200, False),
    (RPC.replace(b'[]', b'[NaN]'), "application/json", 200, False),
    (RPC.replace(b'[]', b'[1e999]'), "application/json", 200, False),
    (RPC.replace(b'[]', b'["\\ud800"]'), "application/json", 200, False),
    (RPC.replace(b'"id":3', b'"id":5'), "application/json", 200, False),
    (RPC.replace(b'"result":', b'"error":{},"result":'), "application/json", 200, False),
])
def test_rpc_response_rejects_malformed_or_unapproved_transport(raw, media, status, allow_sse):
    with pytest.raises(ValueError):
        parse_rpc_response(raw, media, status, 3, allow_sse=allow_sse)


@pytest.mark.parametrize("stateful", [False, True])
def test_approved_finite_sse_catalog_and_call_follow_same_transport_without_retry(monkeypatch, stateful):
    endpoint = "https://tools.example.invalid/mcp"
    monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_MCP_URLS", json.dumps([endpoint]))
    monkeypatch.setenv("AGENTIC_COMPANY_MCP_SSE_URLS", json.dumps([endpoint]))
    monkeypatch.setenv("AGENTIC_COMPANY_MCP_STATEFUL_URLS", json.dumps([endpoint] if stateful else []))
    calls = []

    def transport(host, path, method, raw, headers, timeout, limit, content_types, *, metadata):
        assert (host, path) == ("tools.example.invalid", "/mcp")
        assert "Authorization" not in headers and timeout == 5 and limit == 64 * 1024
        if method == "DELETE":
            assert stateful and headers["Mcp-Session-Id"] == "approved-session"
            calls.append("delete")
            return b"", ""
        request = json.loads(raw)
        name = request["method"]
        calls.append(name)
        if name != "initialize":
            assert headers.get("Mcp-Session-Id") == ("approved-session" if stateful else None)
        if name == "notifications/initialized":
            metadata["status"] = 202
            return b"", ""
        metadata["status"] = 200
        assert content_types == {"application/json", "text/event-stream"}
        if name == "initialize":
            if stateful:
                metadata["session_id"] = "approved-session"
            result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}}
        elif name == "tools/list":
            result = {"tools": [{"name": "lookup", "inputSchema": {"type": "object", "additionalProperties": False}}]}
        elif name == "tools/call":
            assert request["params"] == {"name": "lookup", "arguments": {}}
            result = {"content": [{"type": "text", "text": "Verified fixture"}]}
        else:
            raise AssertionError(name)
        body = json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}).encode()
        return b"data: " + body + b"\n\n", "text/event-stream"

    module = m6_mcp_session if stateful else mcp_registry
    monkeypatch.setattr(module, "_request_https", transport)
    if stateful:
        with m6_mcp_session.stateful_catalog(endpoint) as (catalog, client):
            assert json.loads(catalog)[0]["name"] == "lookup"
            assert client.call_empty_read("lookup")["content"][0]["text"] == "Verified fixture"
            with pytest.raises(ValueError, match="SESSION_STATE"):
                client.call_empty_read("lookup")
    else:
        catalog = mcp_registry.discover_catalog(endpoint)
        assert json.loads(catalog)[0]["name"] == "lookup"
        result = mcp_registry.mcp_request(endpoint, "tools/call", {"name": "lookup", "arguments": {}}, 3,
                                          initialized=True)
        assert result["content"][0]["text"] == "Verified fixture"
    assert calls == ["initialize", "notifications/initialized", "tools/list", "tools/call"] + (
        ["delete"] if stateful else [])


@pytest.mark.parametrize("stateful", [False, True])
def test_sse_approval_revoked_at_response_boundary(monkeypatch, stateful):
    endpoint = "https://tools.example.invalid/mcp"
    monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_MCP_URLS", json.dumps([endpoint]))
    monkeypatch.setenv("AGENTIC_COMPANY_MCP_SSE_URLS", json.dumps([endpoint]))
    monkeypatch.setenv("AGENTIC_COMPANY_MCP_STATEFUL_URLS", json.dumps([endpoint] if stateful else []))
    calls = []

    def transport(host, path, method, raw, headers, timeout, limit, content_types, *, metadata):
        calls.append(method)
        metadata["status"] = 200
        if stateful:
            metadata["session_id"] = "unused-session"
        monkeypatch.delenv("AGENTIC_COMPANY_MCP_SSE_URLS")
        return b"data: " + RPC + b"\n\n", "text/event-stream"

    monkeypatch.setattr(m6_mcp_session if stateful else mcp_registry, "_request_https", transport)
    with pytest.raises(ValueError, match="APPROVAL_CHANGED"):
        mcp_registry.discover_catalog(endpoint)
    assert calls == ["POST"]
