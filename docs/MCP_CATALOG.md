# Manage MCP catalogs

Workspace administrators can register an approved endpoint, discover its tools and inspect the saved schema. The Alpha supports a constrained subset of Streamable HTTP discovery for MCP protocol `2025-11-25`. Discovery accepts bounded JSON catalogs over stateless HTTP or an explicitly approved one-use session. Exact endpoints may additionally opt in to finite POST server-sent event responses. [MCP transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

## Approve and register

The host operator first reviews the endpoint and sets `AGENTIC_COMPANY_APPROVED_MCP_URLS` in the private environment for the installation. For example, an allowlist containing one placeholder endpoint looks like this.

```dotenv
AGENTIC_COMPANY_APPROVED_MCP_URLS='["https://tools.example.invalid/mcp"]'
```

Use the exact endpoint URL, including its path. Apply the updated environment using the corresponding Local or Server procedure. Then open **Settings → MCP servers**, enter that endpoint and a name, and select **Register server**. Registration records the reference. The explicit **Discover tools** action fetches the catalog.

Both the API and chat-model worker use the same operator-owned non-secret
allowlists in the Local and Server Docker profiles. To authorize one-use
sessions and finite POST SSE for an already approved endpoint, set the exact
URL in the two optional lists. The defaults are empty.

```dotenv
AGENTIC_COMPANY_MCP_STATEFUL_URLS='["https://tools.example.invalid/mcp"]'
AGENTIC_COMPANY_MCP_SSE_URLS='["https://tools.example.invalid/mcp"]'
```

A finite SSE response must close within the existing request deadline and
contain exactly one complete JSON-RPC response event. Unsupported framing,
events, incomplete bodies and conflicting response members fail closed.

## Review or pause discovery

- Open **Saved catalog** to inspect the tool names, descriptions, input schemas and catalog hash. The registration revision changes when its enabled state or saved catalog changes. The hash identifies the catalog contents.
- Use **Refresh catalog** to read a new catalog. When a revision conflict occurs, refresh the list to see the current registration before retrying.
- Use **Disable server** to pause discovery within the workspace. The last saved catalog remains available for inspection. Removing the endpoint from the private allowlist also prevents discovery once the changed environment is applied.
- An unsupported catalog leaves the last saved one available. Check the protocol version and that the endpoint returns JSON or an explicitly approved finite POST SSE response. Discovery follows at most four pages on the same endpoint, with at most 32 tools and a 64 KiB normalized catalog in total. Invalid or repeated cursors, duplicate tools and oversized catalogs reject the whole refresh.

Catalog discovery does not grant tool execution. The active development candidate includes a separately operator-classified, catalog-pinned, argument-free native MCP read capability with scoped grants and receipts. See the [scoped read operation](MCP_READ_OPERATION.md) for the exact limits and synthetic evidence. General remote arguments, credentials, long-lived GET streams, resume/retry, remote writes and full protocol compatibility are not established.

## Private inbound service catalog

On the isolated OIDC Server profile, set
`AGENTIC_COMPANY_OIDC_SERVICE_AUDIENCE` to a distinct service audience and
provision the actual short-lived service token through the identity provider.
The API advertises protected-resource metadata by exact route without
enumerating resources. Keep all tokens outside Git. Optional virtual gateway
bindings use `AGENTIC_COMPANY_MCP_VIRTUAL_SERVERS`, a bounded array of
workspace/name/alias/grant objects reviewed by the installation operator.
The default is empty. Virtual aliases aggregate current native service read
grants only and cannot propagate credentials to downstream remote servers.
See [private registry and interchange](REGISTRY.md) for the adjacent release
and package workflows.
