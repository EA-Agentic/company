"""Admin-only protocol inventory and non-executing exact read probe.

Source support, current configuration and conformance evidence are distinct.
No token, downstream request, provider result or hidden runtime payload is
returned by this surface.
"""
from __future__ import annotations

from fastapi import HTTPException, Request, Response
from sqlalchemy import func, select

from agentic_company.a2a_observation_models import A2AObservationRow
from agentic_company.db import McpServerRow, WorkspaceRow
from agentic_company.interop_provenance import configured_consumers
from agentic_company.m6_a2a_client import _peers
from agentic_company.m6_a2a_server import _publications
from agentic_company.m6_acp_api import _bindings
from agentic_company.mcp_registry import PROTOCOL, approved_endpoints
from agentic_company.m6_mcp_session import stateful_endpoint
from agentic_company.mcp_read_invocation import McpReadTarget, current_mcp_target

BASE = "/api/workspaces/{workspace_id}/interop/studio"


def _workspace(session, wid):
    row = session.get(WorkspaceRow, wid, populate_existing=True)
    if row is None or row.archived_at is not None:
        raise HTTPException(404, "Workspace unavailable")


def _configured_count(loader, wid):
    # Invalid deployment configuration is visible without returning the
    # binding, peer endpoint, secret reference or credentials.
    try:
        count = sum(key[0] == wid for key in loader())
    except HTTPException:
        return {"configuration_state": "invalid", "configured_count": None}
    return {"configuration_state": "configured" if count else "unconfigured",
            "configured_count": count}


def register_protocol_studio_routes(app, factory):
    @app.get(BASE)
    def studio(workspace_id: str, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        security = request.app.state.security
        service_enabled = bool(security.enabled and security.settings.service_audience)
        with factory() as session:
            _workspace(session, workspace_id)
            rows = session.scalars(select(McpServerRow).where(
                McpServerRow.workspace_id == workspace_id).order_by(McpServerRow.id).limit(51)).all()
            approved = approved_endpoints()
            servers = [{
                "id": row.id, "version": row.version, "enabled": row.enabled,
                "operator_approved": row.endpoint in approved,
                "transport": "one_use_json_session" if stateful_endpoint(row.endpoint) else "stateless_json",
                "catalog_sha256": row.catalog_sha256,
            } for row in rows[:50]]
            observations = session.scalar(select(func.count()).select_from(A2AObservationRow).where(
                A2AObservationRow.workspace_id == workspace_id))
            last_observed = session.scalar(select(func.max(A2AObservationRow.created_at)).where(
                A2AObservationRow.workspace_id == workspace_id))
        configuration = {
            "A2A server": _configured_count(_publications, workspace_id),
            "A2A peer": _configured_count(_peers, workspace_id),
            "ACP": _configured_count(_bindings, workspace_id),
            "CloudEvents": _configured_count(configured_consumers, workspace_id),
        }
        profiles = [
            ("MCP client", PROTOCOL, "bounded_json_read", "explicit_endpoint_and_read_grant"),
            ("MCP server", PROTOCOL, "exact_native_service_read_with_oauth_discovery", "service_audience_required"),
            ("Virtual MCP", PROTOCOL, "filtered_native_read", "operator_binding_and_service_grant"),
            ("MCP staged proposal", PROTOCOL, "proposal_only", "current_human_project_authority"),
            ("AG-UI", "STATE_SNAPSHOT", "read_only_sse_observer", "current_private_run_access"),
            ("CloudEvents", "1.0", "signed_ingress_and_durable_operator_pull", "operator_source_binding"),
            ("OpenAPI", "3.1.0 / 3.1.1", "reviewed_static_get_import_and_native_grant_provenance", "exact_public_read_url"),
            ("A2A server", "0.3.0", "exact_grant_status", "reviewed_release_and_service_grant"),
            ("A2A peer", "0.3.0", "quarantined_status_observation", "operator_peer_and_distinct_service_audience"),
            ("ACP", "1", "scoped_stdio_proposal", "human_oidc_exact_task_contract_and_checkout"),
            ("A2UI", "v0.9.1", "fixed_staging_review_surface", "current_independent_native_review"),
            ("MCP Apps", "2026-01-26", "sandboxed_staging_review_app_shared_session", "human_oidc_current_review_and_mime_session"),
        ]
        return {"workspace_id": workspace_id, "service_audience_configured": service_enabled,
                "profiles": [{"protocol": name, "version": version, "source_profile": profile,
                              "configuration_requirement": requirement,
                              "conformance": "not_verified", **configuration.get(name, {})}
                             for name, version, profile, requirement in profiles],
                "observations": {"a2a_peer": {"quarantined_count": observations,
                                               "last_observed_at": last_observed,
                                               "native_completion_verified": False}},
                "mcp_servers": servers, "truncated": len(rows) > 50,
                "probe_mode": "non_executing", "execution_authority": False}

    @app.post(BASE + "/mcp-read-preview")
    def read_preview(workspace_id: str, payload: McpReadTarget, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, workspace_id)
            row = current_mcp_target(session, workspace_id, payload)
            if row is None:
                raise HTTPException(409, "Exact catalog or read classification unavailable")
            return {"target": payload.model_dump(mode="json"),
                    "transport": "one_use_json_session" if stateful_endpoint(row.endpoint) else "stateless_json",
                    "method": "tools/call", "arguments": {}, "operator_classified_read": True,
                    "requires_native_agent_grant": True, "requires_native_run_admission": True,
                    "network_performed": False, "conformance": "not_verified",
                    "execution_authority": False}
