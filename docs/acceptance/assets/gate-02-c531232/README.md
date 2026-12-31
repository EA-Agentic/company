# GATE-02 follow-up and engineering handoff

> Historical evidence from [PR #265](https://github.com/EA-Agentic/company/pull/265). For current status, see [GATE-02](../../gate-02.md). The historical spending instructions no longer convey authorization.

The exact tested [develop commit](https://github.com/EA-Agentic/company/commit/c531232829863ba414f62041ea35c1e0439061c2) is `c531232829863ba414f62041ea35c1e0439061c2`, tree `c392371baf6ef5c0d6dbd4127e4aac399308c052`. All 28 direct prerequisites remain accepted. The [six hosted CI jobs](https://github.com/EA-Agentic/company/actions/runs/50592826336) passed on this tree. The plan validators, deterministic render and public-language check passed locally.

## Local checks

Use `PYTHONPATH=apps/api:apps/api/tests:scripts` and the API development dependencies. The [sanitized case receipt](follow-up.json) includes the commands and exact cases. The SQLite/local selection passed 33 tests and skipped one requiring separate PostgreSQL roles. That skipped planner case passed on a new migrated PostgreSQL 17 cluster using the restricted API, Model and Planner roles. The three controlled worker-exit cases passed on a separate PostgreSQL cluster with an empty model queue. The planner and recovery fixture transports were deterministic. The three tests of reviewed usage, closure scope and charge accounting also passed separately. Schema head was `0148_native_dependency_inputs`.

## Observed live blocker

The [original attempt receipt](../gate-02-292d2a9/live-plan-attempt-01.json) is bound to `292d2a9e9eac27ce7a69250bceacc2bb8d990290`. On December 20, 2026 at 05:42:12 UTC, the isolated native Researcher sent one non-streaming chat completion to the configured router through `POST /api/workspaces/{workspace_id}/missions/{mission_id}/plan`. The model route was `openai/gpt-4o-mini`. The HTTP request reached the application JSON decoder, which rejected the response. The exact upstream HTTP status, media type, response bytes, dispatch count and usage are unknown. The Mission projected `PLAN_MODEL_OUTCOME_UNKNOWN` and its readiness API returned 409.

A read-only query joined the exact synthetic Mission, plan Run, reservation and call fence in the original disposable PostgreSQL database on December 21. It returned one started call, unknown Run, blocked Mission, USD 0.019815 reserved and null usage and actual charge. The browser check of the router Usage Details redirected to sign-in. The original Local OIDC API recheck stopped at the local entry point before authentication. The database readback was collected separately. No additional inference was sent.

## Authenticated router follow-up

With authorized dashboard access, Usage Details returned no records for the December 20 request window or full day in Asia/Tehran. The seven-day summary displayed zero recorded requests, and the visible Console Log contained no matching entry. This covers the router UI's retained data only. It does not settle the earlier provider outcome or charge.

The original isolated API authenticated to the configured connection and discovered 50 advertised models, including the original route. An intentionally malformed JSON body with no model returned HTTP 400 with a structured JSON error under the bound test credential. The same malformed POST without authentication returned HTTP 401. These [read-only and invalid-input observations](router-readback.json) validate present access and response framing for a rejected request. The original model response remains unavailable. No additional inference was sent and the reservation was retained.

## Second live attempt and correction scope

The operator-approved conservative closure used `POST /api/workspaces/{workspace_id}/model-runs/{run_id}/close-unknown` with the exact current Run version. It recorded USD 0.019815 as `conservative_declared_max` and did not release an unresolved provider outcome. A disposable rebuild from `c531232` served the pinned web bundle and ran the API and native workers on one recorded image. The new plan used a fresh request key on the same Researcher binding and approved budget.

The [new receipt](live-plan-attempt-02.json) shows `POST /v1/chat/completions` with `stream: false` and `Accept: application/json` receiving HTTP 200 and `text/event-stream`. The parser classified 2,139 bytes as invalid JSON. It retained the second reservation and emitted no accepted proposal. This proves the configured route's response-format mismatch on this attempt. It does not identify which gateway component emitted the SSE body or establish the original attempt's exact response. [Issue #269](https://github.com/EA-Agentic/company/issues/269) tracks the current reproduction.

The engineering correction should make the configured non-streaming route return a complete JSON Chat Completion with verifiable usage. If Company explicitly supports a streaming-only route, bound parsing to the existing egress deadline and size, require explicit terminal completion and valid usage, and keep partial, malformed and ambiguous streams fail-closed. Add deterministic coverage for the exact response format and prove successful live settlement on an isolated candidate before resuming the document and human-review journey. Keep changes scoped to the test route until reviewed.

## Copyable assignment for ChatGPT

> Review [PR #265](https://github.com/EA-Agentic/company/pull/265) and this receipt on the latest `develop`. [Commit `154f36a`](https://github.com/EA-Agentic/company/commit/154f36a17d9cc1768564f3829cafc4153933237a) already added redacted response diagnostics in `apps/api/agentic_company/provider_egress.py`. Existing regression cases exercise a successful HTTP status with HTML, an event stream, an empty body, a non-object response, duplicate JSON members and non-finite numbers. They verify an unknown outcome, one request, and no response text or credentials in logs. The original response predates these diagnostics. Its body class and cause are unverified.
>
> Start with [Issue #269](https://github.com/EA-Agentic/company/issues/269) and the [second exact-source receipt](live-plan-attempt-02.json). The reproduced response is HTTP 200 with a `text/event-stream` body despite `stream: false` and JSON Accept. Reproduce the mismatch with a synthetic known SSE response. Correct the non-streaming route or explicitly implement bounded and complete streaming response handling without changing reservation or duplicate-send protections. Keep the second native reservation held unless a matching authoritative receipt is reviewed or the owner explicitly approves conservative closure. Verify readiness after reconciliation. Treat a subsequent plan as a distinct, expressly bounded attempt with a fresh request key on a frozen candidate.
>
> Codex owns the isolated verification and evidence. If a redacted diagnostic identifies an application defect, implement the smallest production correction and hand back its exact SHA and reproduction. Completion still requires actual Researcher/Writer delivery, settlement, a genuine independent change request and human acceptance of the corrected immutable document hash. Keep GATE-02 in progress until those receipts exist.
