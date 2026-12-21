# GATE-02 provider response contract

[Issue #269](https://github.com/EA-Agentic/company/issues/269) · [Earlier GATE-02 evidence](https://github.com/EA-Agentic/company/pull/265)

## Verified failure

The Mission planning endpoint admits a priced native Run and commits a call fence.
The chat model worker resolves the pinned connection and model, builds a payload
with `stream: false`, and serializes that payload once for the configured
`/v1/chat/completions` endpoint. The adapter sends `Accept: application/json`.
Synthetic transport and Mission tests assert the serialized flag, endpoint,
header, model, and payload hash linked to the persisted call.

The [previous isolated attempt](https://github.com/EA-Agentic/company/blob/54f23c54e3a18b6fc78f319bbf7f73850752b777/docs/acceptance/assets/gate-02-c531232/live-plan-attempt-02.json)
received HTTP 200 with a 2,139-byte `text/event-stream` body. The JSON reader
classified it as `RESPONSE_INVALID`, leaving one call with an unknown outcome.
The available evidence establishes a mismatch at the configured 9Router route.
It gives no response bytes or attribution to a specific upstream component.

## Implementation and scope

Implementation commit `19af09c6f2ab21eba4e5d5d1fcff930c59d918f2` is based on
`c531232829863ba414f62041ea35c1e0439061c2`.

- `provider_egress.py` retains one HTTPS send, the JSON path, and the transport
  bounds. The SSE path is eligible for an explicitly non-streaming request and
  an opted-in connection.
- `provider_sse.py` assembles a complete text response from OpenAI completion
  chunks or a single full completion event. It preserves the response ID,
  model, and supplied usage. Stable identities, an explicit finish, one
  terminal marker, and valid usage are required. The normal Run path checks
  the configured model and token bounds before settlement.
- `chat_model_worker.py` and `chat_dispatch.py` apply the operator's connection
  allowlist to the already pinned Run. Compose and the example environments
  expose [the opt-in](../MODEL_CONNECTIONS.md#opt-in-to-sse-responses-for-one-connection).
- Provider egress and Mission regression tests exercise success, transport
  faults, ambiguous completions, scope, accounting, and duplicate protection.

The supported stream format here is OpenAI chat text. Tool-call deltas,
provider-specific event schemas, and a bare JSON document followed by SSE
markers fail closed. The historical diagnostic identifies the media class
only, so compatibility with the deployed route still needs owner-approved
live verification. The existing unknown reservation and GATE-02 acceptance
record are unchanged. This work used synthetic responses only.

## Verification

Run the following from the repository root with its API development dependencies.

```bash
export PYTHONPATH=apps/api:apps/api/tests:scripts
python -m pytest -q apps/api/tests/test_provider_egress.py
python -m pytest -q apps/api/tests/test_mission_plan_model.py
python -m pytest -n 2 -q apps/api/tests/test_{provider_egress,provider_results,chat_dispatch,chat_execution_path,chat_tool_dispatch,mission_plan_model,model_connections,model_runtime_config,model_unknown_close,advisory_model_bridge,native_recovery_faults}.py
python docs/acceptance/assets/contract-input-20261207/rehearse_postgres.py planner.xml apps/api/tests/test_mission_plan_model.py -k postgres
python docs/acceptance/assets/contract-input-20261207/rehearse_postgres.py faults.xml apps/api/tests/test_native_recovery_faults.py
python -m pytest -q scripts/tests
make check
python scripts/check_public_language.py
python scripts/implementation_plan.py validate
python scripts/program_plan.py validate
python -m mkdocs build --strict
```

- The expanded API regression selection passed 141 tests and skipped six
  environment-gated cases.
- Provider egress separately passed 43 tests. Mission planning passed 11,
  with the PostgreSQL-only test skipped in the SQLite invocation. That
  selected case passed in a disposable restricted-role PostgreSQL cluster.
  The three controlled worker-exit cases passed in a separate PostgreSQL cluster.
- All source, plan, program and strict documentation checks passed.
- The full local API invocation was stopped after 328 passes and 59 skips to
  limit workstation load. Remaining cases in that invocation are unverified.
- The scripts suite reported 338 passes, two skips, 101 passing subtests,
  and one timeout from `npm config get userconfig`. The same test passed
  when rerun individually.
