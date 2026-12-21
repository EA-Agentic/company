# Scoped native MCP read

The active development candidate implements a deliberately narrow, classified outbound MCP read path; it is not a general MCP client. The earlier prospective arbitrary issue-number connector is **not** the current contract. Read the [catalog administration guide](MCP_CATALOG.md) and the [pinned native-read acceptance record](acceptance/assets/mcp-sdk/native-read.md).

## Scope and operator setup

The host operator first reviews the exact remote HTTPS endpoint and the specific read-only tool. The remote annotations do not confer permission. In an isolated private environment, set both allowlists, using placeholder values until a real service is authorized:

```dotenv
AGENTIC_COMPANY_APPROVED_MCP_URLS='["https://tools.example.invalid/mcp"]'
AGENTIC_COMPANY_APPROVED_MCP_READ_TOOLS='[{"endpoint":"https://tools.example.invalid/mcp","tool_name":"status"}]'
```

Discovery saves the catalog and its hash. The current native grant is pinned to server ID, registration version, catalog SHA-256 and one tool name. The selected tool must have a closed empty-object input schema (no properties or required fields and `additionalProperties: false`). The native capability is `mcp.read`; it sends empty arguments only. Use the existing scoped native read-admission path and reviewed Workspace grants; no automatic enablement follows catalog discovery.

The JSON response subset for protocol 2025-11-25 permits the existing stateless request path. Explicitly allowlisted endpoints may use an isolated one-use session via `AGENTIC_COMPANY_MCP_STATEFUL_URLS`. Session IDs stay in memory, are endpoint-bound, and do not enter model or receipt payloads. An explicitly approved finite POST SSE profile uses
`AGENTIC_COMPANY_MCP_SSE_URLS`, also intersected with approved endpoint
URLs, and may be used on both stateless and one-use session paths. Its
single complete response event must match the request ID under the same byte
and time limits. Long-lived GET streams, event resume, server-initiated work,
automatic retry, credential forwarding, arbitrary arguments and remote
business mutation remain unsupported. A changed transport approval before
or after the response stops continuation. The four non-secret MCP allowlists
are passed consistently to API and chat-model worker by the Docker profiles.

## Dispatch and failure

At dispatch, the worker verifies the current Workspace, server registration/version, catalog hash, operator classification, selected tool and native grant. A fresh catalog must match the pinned digest before the remote read; the current registration is checked again after response. The bounded result accepts one to eight text content entries with no additional fields, totals at most 5,000 UTF-8 bytes and rejects null bytes, unsupported content and reported errors. A tool response is untrusted data, not authority to execute further actions.

The existing native tool receipt records the approved call and bounded result provenance. Changed catalog or approval, malformed/oversize response and uncertain timeout must stop continuation rather than silently retry or pretend a successful response occurred.

## Recorded checks and remaining boundary

The [native classified read evidence](acceptance/assets/mcp-sdk/native-read.md) records eight original cases and a later 32-case revalidation covering the read, catalog, standalone research and delivery, and provider egress in disposable SQLite. Test data and remote responses were synthetic. The [MCP SDK evidence](acceptance/assets/mcp-sdk/README.md) concerns separate inbound service and virtual gateway routes. Independent external-host/IdP/session and full protocol qualification remain open; TOOL-04 is governed by the existing program ledger.

Source inspected at [b20741919581](https://github.com/EA-Agentic/company/blob/b207419195811dc0871a9f05f49e8ba86ac37a39/apps/api/agentic_company/mcp_read_invocation.py); see also [native capability registration](https://github.com/EA-Agentic/company/blob/b207419195811dc0871a9f05f49e8ba86ac37a39/apps/api/agentic_company/tool_registry.py) and [one-use session contract](https://github.com/EA-Agentic/company/blob/b207419195811dc0871a9f05f49e8ba86ac37a39/apps/api/agentic_company/m6_mcp_session.py). No new acceptance is asserted.
