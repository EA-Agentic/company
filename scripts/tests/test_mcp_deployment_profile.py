"""Ensure approved MCP discovery and native worker dispatch share policy inputs."""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("filename", ["compose.yml", "compose.server.yml"])
def test_mcp_endpoint_approval_environment_is_consistent(filename):
    services = yaml.safe_load((ROOT / filename).read_text())["services"]
    names = ("AGENTIC_COMPANY_APPROVED_MCP_URLS",
             "AGENTIC_COMPANY_APPROVED_MCP_READ_TOOLS",
             "AGENTIC_COMPANY_MCP_STATEFUL_URLS",
             "AGENTIC_COMPANY_MCP_SSE_URLS")
    for key in names:
        assert services["api"]["environment"][key] == services["chat-model-worker"]["environment"][key]
        assert services["api"]["environment"][key] == "${" + key + ":-[]}"
        assert all(key not in (v.get("environment") or {}) for k, v in services.items()
                   if k not in ("api", "chat-model-worker"))
    if filename == "compose.server.yml":
        assert services["api"]["environment"]["AGENTIC_COMPANY_OIDC_SERVICE_AUDIENCE"].endswith(":-}")
        assert services["api"]["environment"]["AGENTIC_COMPANY_MCP_VIRTUAL_SERVERS"].endswith(":-[]}")
