"""Opt-in, one-use outbound MCP session lifecycle for approved read endpoints.

Only the pinned JSON and approved finite POST SSE subset is supported. Session IDs are memory-only,
never sent to another endpoint, and never enter model or receipt payloads.
A failure does not retry, renegotiate, or fall back to another transport.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
from urllib.parse import urlsplit

from agentic_company.mcp_registry import (
    PROTOCOL, RESPONSE_LIMIT, approved_endpoints, read_catalog_pages,
    parse_rpc_response, response_types, sse_endpoint,
)
from agentic_company.provider_egress import ProviderEgressError, _request_https
from agentic_company.release import API_VERSION
from agentic_company.tool_registry import approved_https_urls

MAX_SESSION_ID = 256


def approved_stateful_endpoints():
    return approved_endpoints() & approved_https_urls("AGENTIC_COMPANY_MCP_STATEFUL_URLS")


def stateful_endpoint(endpoint):
    return endpoint in approved_stateful_endpoints()


def _valid_session_id(value):
    # A stricter bounded subset of visible ASCII avoids ambiguous combined
    # duplicate HTTP headers. It is an opaque remote session capability.
    return (isinstance(value, str) and 1 <= len(value) <= MAX_SESSION_ID
            and all(33 <= ord(ch) <= 126 and ch != "," for ch in value))



class ScopedMcpSession:
    def __init__(self, endpoint):
        if not stateful_endpoint(endpoint):
            raise ValueError("MCP_STATEFUL_ENDPOINT_UNAPPROVED")
        self.endpoint = endpoint
        self._allow_sse = sse_endpoint(endpoint)
        self._session_id = None
        self._ready = False
        self._closed = False
        self._called = False

    def _headers(self):
        if not stateful_endpoint(self.endpoint) or sse_endpoint(self.endpoint) != self._allow_sse:
            raise ValueError("MCP_STATEFUL_APPROVAL_CHANGED")
        headers = {"Accept": "application/json, text/event-stream",
                   "Content-Type": "application/json", "Accept-Encoding": "identity"}
        if self._session_id is not None:
            headers["Mcp-Session-Id"] = self._session_id
            headers["MCP-Protocol-Version"] = PROTOCOL
        return headers

    def _request(self, method, params, request_id):
        if self._closed:
            raise ValueError("MCP_SESSION_CLOSED")
        initial = method == "initialize"
        if initial != (self._session_id is None):
            raise ValueError("MCP_SESSION_STATE_INVALID")
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            payload["id"] = request_id
        endpoint = urlsplit(self.endpoint)
        metadata = {}
        raw, media_type = _request_https(endpoint.hostname, endpoint.path or "/", "POST",
            json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("utf-8"),
            self._headers(), 5, RESPONSE_LIMIT,
            None if request_id is None else response_types(self._allow_sse), metadata=metadata)
        if not stateful_endpoint(self.endpoint) or sse_endpoint(self.endpoint) != self._allow_sse:
            raise ValueError("MCP_TRANSPORT_APPROVAL_CHANGED")
        returned_id = metadata.get("session_id")
        if initial:
            if not _valid_session_id(returned_id):
                raise ValueError("MCP_SESSION_ID_UNAVAILABLE")
            self._session_id = returned_id
        elif returned_id is not None and returned_id != self._session_id:
            raise ValueError("MCP_SESSION_ID_CHANGED")
        if request_id is None:
            if raw or metadata.get("status") != 202:
                raise ValueError("MCP_NOTIFICATION_REJECTED")
            return None
        return parse_rpc_response(raw, media_type, metadata.get("status"), request_id,
                                  allow_sse=self._allow_sse)

    def initialize_catalog(self):
        if self._session_id is not None or self._ready or self._closed:
            raise ValueError("MCP_SESSION_STATE_INVALID")
        result = self._request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "Agentic Company", "version": API_VERSION}}, 1)
        if (result.get("protocolVersion") != PROTOCOL
                or not isinstance(result.get("capabilities"), dict)
                or not isinstance(result["capabilities"].get("tools"), dict)):
            raise ValueError("MCP_CAPABILITIES_UNSUPPORTED")
        self._request("notifications/initialized", {}, None)
        catalog = read_catalog_pages(lambda params, request_id: self._request("tools/list", params, request_id))
        self._ready = True
        return catalog

    def call_empty_read(self, tool_name):
        if not self._ready or self._closed or self._called:
            raise ValueError("MCP_SESSION_STATE_INVALID")
        self._called = True
        return self._request("tools/call", {"name": tool_name, "arguments": {}}, 3)

    def close(self):
        # Best effort protocol teardown. An unavailable or revoked endpoint is
        # never retried. Cleanup failure cannot turn a verified tool result into
        # a second execution, nor can it authorize reusing the remote session.
        if self._closed:
            return
        try:
            if self._session_id is not None and stateful_endpoint(self.endpoint):
                endpoint = urlsplit(self.endpoint)
                _request_https(endpoint.hostname, endpoint.path or "/", "DELETE", None,
                    self._headers(), 5, RESPONSE_LIMIT, None, metadata={})
        except (ProviderEgressError, ValueError, TypeError):
            pass
        finally:
            self._closed = True
            self._ready = False
            self._session_id = None


@contextmanager
def stateful_catalog(endpoint):
    client = ScopedMcpSession(endpoint)
    try:
        yield client.initialize_catalog(), client
    finally:
        client.close()
