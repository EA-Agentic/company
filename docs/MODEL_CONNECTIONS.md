# Connect your first model

The Local sample works without a model. Set up an optional model connection when you want replies from the Workspace Assistant or a specialist. Use a key and HTTPS endpoint controlled by your organization.

## Prepare credential storage

The API encrypts saved provider keys. Before adding the first connection, provision a dedicated Fernet key file for the installation. On a Linux host with the default Docker UID mapping, use the checkout's private `.local` directory.

```sh
make local-init
python3 - <<'PY'
import base64
import os
import secrets
from pathlib import Path

path = Path(".local/provider-master.key")
try:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    raise SystemExit("A key file already exists. Keep it and use its current path.")
with os.fdopen(descriptor, "wb") as key:
    key.write(base64.urlsafe_b64encode(secrets.token_bytes(32)) + b"\n")
PY
sudo chown 10001:10001 .local/provider-master.key
```

Set `AGENTIC_COMPANY_PROVIDER_MASTER_KEY_PATH` in `.local/local.env` to the file's absolute path. Use a regular file with owner-only permissions, readable by UID 10001 in the API and Chat Model Worker containers. For Docker with user namespaces, use the host UID that maps to container UID 10001. Run `make local-up` again to apply the mount. On an OIDC installation use the selected private server env file. Retain the key securely for recovery.

## Configure an Agent

1. As Workspace admin, open **Settings → Model connections → Add connection**. Select the provider type. Enter the public HTTPS base URL and provider key in separate fields, then select **Save connection**. The URL uses port 443 and contains no credentials, query or fragment. Loopback and private network endpoints are rejected. Saving records the configuration.
2. Open **Models for this connection → Add model**. Register the model ID documented by the provider. **Find provider models** can query the configured endpoint, and the list shows provider-reported information.
3. Open **Confirm model limits** and enter the documented context and output limits. Under **Configure token pricing**, enter the expected input and output rates per million tokens for the same model. Confirm the declared source of the limits.
4. Expand **Budget and unresolved model requests** and save a Workspace limit in the same currency as the rates. The app reserves the maximum for an admitted Run.
5. In the model profile, open **Assign to an Agent** and select **Assign model**. For a Workspace Assistant reply, use the Agent selected under **Assistant → Workspace context → Setup**.

For a model with verified image support or an alternate response ID, see **Edit model → Model compatibility**. Image input requires consent for the current attachment manifest. Reconfirming a changed connection clears compatibility and requires current pricing and limits.

## Request and inspect one reply

1. In **Assistant**, send a small synthetic prompt such as “Give me two questions to ask before a fictional workshop.” For a reply-only check, choose **Reply only** if the after-reply control appears.
2. Review the provider, the information to be sent, and the maximum reservation. Check any suggested Knowledge excerpts before including them. Select **Confirm model request** when ready.
3. Open **Run details** in the reply. Treat the business Task and the model Run as separate records.

- **Completed.** The app received a response and recorded usage. Its cost is calculated from your declared rate for the pinned revision.
- **Queued or dispatching.** The reservation is held while the worker prepares or sends the request. Review worker health if the state remains unchanged.
- **Unknown.** The provider outcome could not be confirmed. Check the provider-side record before requesting another response. An administrator can reconcile usage from evidence under **Settings → Model connections → Budget and unresolved model requests → Unknown model requests**.

If setup is incomplete, open the readiness details for the request and follow the missing model, limits, rate, or budget status. See [Operations and recovery](OPERATIONS.md) for worker diagnostics.


## Opt in to SSE responses for one connection

Leave the native chat worker on its JSON path when the provider honors non-streaming requests.
For an OpenAI-compatible connection that returns `text/event-stream` to an explicit
non-streaming request, set `AGENTIC_COMPANY_OPENAI_SSE_CONNECTION_IDS` to its exact
connection UUID in the worker environment. The variable accepts a comma-separated
list of UUIDs and defaults to empty. Restart the `chat-model-worker` for it to
take effect. The Local and server Compose profiles pass through this variable.

The worker still posts to the configured connection's Chat Completions endpoint
with `stream: false` and `Accept: application/json`. For an opted-in connection
it can also accept one complete OpenAI text completion framed as SSE. It accepts
text deltas or a single full completion event, with a final `stop`, valid usage,
and one `[DONE]` marker. The HTTP size and time limits still apply and parsing
allows at most 4,096 event frames. Model identity, usage bounds, and settlement
use the usual Run checks. Unsupported events, malformed or partial responses,
and missing usage keep the Run outcome unknown for reconciliation. Model
discovery and the advisory worker path continue to require JSON.

[Issue #269](https://github.com/EA-Agentic/company/issues/269) documents the
observed 9Router response and the synthetic verification boundary.

## Credential replacement and revocation

Use the existing Workspace-admin connection replace (PUT), enable and disable operations with the exact current `expected_version`. Inspect the current version and enabled state after an uncertain response before issuing another operation. Replacement invalidates the old connection version and requires current model limits/pricing and binding review. Disable the connection to prevent new sends, then independently revoke the provider-side credential. An already dispatched request cannot be unsent; preserve unknown outcome and its reservation until authoritative evidence permits reconciliation. Never retry a paid unknown outcome merely because a key changed. Reject cross-Workspace, connection or endpoint envelope substitutions; do not export provider keys.

## Offline provider master-key rotation

This is a distinct maintenance operation, not a provider-key replacement. Keep every application writer stopped and preserve a validated encrypted backup plus both owner-only Fernet key files. Use the matching PostgreSQL source revision and authorized maintenance DB credentials via private configuration. The command checks exact schema, key ownership/mode, distinct canonical key material, connection count and all bound envelopes under an exclusive table lock. It fails on mixed or invalid key state. No plaintext or key material is output.

```sh
python3 scripts/rotate_provider_master_key.py preflight \
  --old-key-file /private/old.key --new-key-file /private/new.key \
  --expected-db-revision 0137_signed_skill_packages
```

Inspect the sanitized count and all-old/all-new/empty state. In a reviewed maintenance window, repeat with action `rotate`, the exact preflight count via `--expected-count` and `--confirm ROTATE_STOPPED_WRITERS`. The update is one DB transaction; connection identity, versions and bound envelope contents are preserved. The command does not change mounts or restart services. After the commit, preflight again with both keys, confirm all-new or empty, select the new private mounted path and recreate affected API/model services. Verify decryptability and authorization on an isolated recovery installation before reopening traffic. If interrupted, keep writers stopped and re-run preflight: all-old means no committed cutover, all-new means the DB cutover committed and the mount still needs coordination; mixed/invalid blocks recovery. Restore matching backup and key if recovery cannot be verified. Keep the old key for old encrypted backups according to the reviewed recovery policy; old-key retirement is a separate approved step. Do not retire a key solely because the DB transaction committed.

The development owner did not execute this maintenance operation. Codex owns interruption, wrong-key, concurrent writer and restore rehearsals.
