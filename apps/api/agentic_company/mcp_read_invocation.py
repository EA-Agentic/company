"""Explicitly operator-classified, argument-free MCP read subset.

The 2025-11-25 stateless JSON contract is preserved. An explicit operator
allowlist enables isolated one-use sessions for selected approved endpoints.
Annotations do not establish read safety; no credential forwarding or
remote business mutation is enabled.
"""
import hashlib
import json
import os
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from agentic_company.db import McpServerRow
from agentic_company.mcp_registry import approved_endpoints, discover_catalog, mcp_request, sse_endpoint
from agentic_company.provider_egress import ProviderEgressError
from agentic_company.m6_mcp_session import stateful_endpoint, stateful_catalog


class McpReadError(ValueError):
    pass


class McpReadTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    server_id: UUID
    server_version: int = Field(strict=True, ge=1)
    catalog_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    tool_name: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")


def approved_read_tools():
    try:
        raw = os.getenv("AGENTIC_COMPANY_APPROVED_MCP_READ_TOOLS", "[]")
        items = json.loads(raw) if len(raw) <= 32768 else None
        if not isinstance(items, list) or len(items) > 32:
            return frozenset()
        result = set()
        for item in items:
            if not isinstance(item, dict) or set(item) != {"endpoint", "tool_name"} or not isinstance(item["tool_name"], str):
                return frozenset()
            if item["endpoint"] not in approved_endpoints() or not 1 <= len(item["tool_name"]) <= 128:
                return frozenset()
            result.add((item["endpoint"], item["tool_name"]))
        return frozenset(result)
    except (ValueError, TypeError, RecursionError):
        return frozenset()


def granted_mcp_target(raw):
    try:
        return McpReadTarget.model_validate_json(raw) if isinstance(raw, str) and len(raw) <= 1024 else None
    except ValueError:
        return None


def current_mcp_target(session, wid, target):
    row = session.get(McpServerRow, str(target.server_id), populate_existing=True)
    if (not row or row.workspace_id != wid or not row.enabled or row.version != target.server_version
        or row.catalog_sha256 != target.catalog_sha256 or (row.endpoint, target.tool_name) not in approved_read_tools()
        or not row.catalog_json or hashlib.sha256(row.catalog_json.encode()).hexdigest() != row.catalog_sha256):
        return None
    try:
        tool = next(item for item in json.loads(row.catalog_json) if item["name"] == target.tool_name)
        schema = tool["input_schema"]
        # Deliberately support only a closed empty-object input contract.
        if (not isinstance(schema, dict) or set(schema) - {"type", "properties", "required", "additionalProperties", "$schema"}
            or schema.get("type") != "object" or schema.get("properties", {}) != {}
            or schema.get("required", []) != [] or schema.get("additionalProperties") is not False):
            return None
    except (ValueError, TypeError, KeyError, StopIteration):
        return None
    return row


def call_mcp_read(session, wid, target):
    row = current_mcp_target(session, wid, target)
    if not row:
        raise McpReadError("MCP_READ_APPROVAL_CHANGED")
    endpoint = row.endpoint
    stateful, allow_sse = stateful_endpoint(endpoint), sse_endpoint(endpoint)
    try:
        def check_catalog(fresh):
            if hashlib.sha256(fresh.encode()).hexdigest() != target.catalog_sha256:
                raise McpReadError("MCP_CATALOG_CHANGED")
            current = current_mcp_target(session, wid, target)
            if (not current or current.endpoint != endpoint or stateful_endpoint(endpoint) != stateful
                    or sse_endpoint(endpoint) != allow_sse):
                raise McpReadError("MCP_READ_APPROVAL_CHANGED")

        if stateful:
            with stateful_catalog(endpoint) as (fresh, client):
                check_catalog(fresh)
                result = client.call_empty_read(target.tool_name)
        else:
            fresh = discover_catalog(endpoint)
            check_catalog(fresh)
            result = mcp_request(endpoint, "tools/call", {"name": target.tool_name, "arguments": {}}, 3, initialized=True)
        current = current_mcp_target(session, wid, target)
        if (not current or current.endpoint != endpoint or stateful_endpoint(endpoint) != stateful
                    or sse_endpoint(endpoint) != allow_sse):
            raise McpReadError("MCP_READ_APPROVAL_CHANGED")
        if result.get("isError", False) is not False or set(result) - {"content", "isError", "_meta"}:
            raise McpReadError("MCP_READ_RESULT_UNSUPPORTED")
        content = result.get("content")
        if not isinstance(content, list) or not 1 <= len(content) <= 8:
            raise McpReadError("MCP_READ_RESULT_UNSUPPORTED")
        if any(not isinstance(item, dict) or set(item) != {"type", "text"} or item["type"] != "text"
               or not isinstance(item["text"], str) for item in content):
            raise McpReadError("MCP_READ_RESULT_UNSUPPORTED")
        text = "\n".join(item["text"] for item in content)
        if (not text.strip() or len(text.encode("utf-8")) > 5000
                or any(ord(char) < 32 and char not in "\n\r\t" for char in text)):
            raise McpReadError("MCP_READ_RESULT_UNSUPPORTED")
    except McpReadError:
        raise
    except (ProviderEgressError, ValueError, TypeError, KeyError, RecursionError):
        raise McpReadError("MCP_READ_UNAVAILABLE") from None
    return {"mcp_target": target.model_dump(mode="json"), "text": text,
            "basis": "operator_classified_remote_read"}
