# M4 implementation status

## 2026-12-20 verification

[Scoped checks and remaining gates](../acceptance/m4-results.md) cover the fourteen independent cards. 12/15 (80.0%) accepted. GATE-04 still requires GATE-03 and its other dependencies. Earlier entries below preserve their original dates.

## 2026-12-03 — Native Routine contract and schedule preview

Base develop: `51b9d4d7a3761de0845a8a97f4d96de0c89b537f`.
Branch `feat/m4-native-routine-contract`; [PR #62](https://github.com/ehsanasadi72/agentic-company/pull/62); source commits `5a54dc6198e7ac21d06ee9b63dae1c1fda2d658b` and `35508d1d21b5e4b94ac88c7f2e2e5e452865f0c4`.

M4 contains 15 canonical cards. Three have partial implementation work, 11 are not started, one is untracked; zero accepted. Development coverage 20.0% is not code completion.

| Card | Source scope | Remaining |
|---|---|---|
| AUTO-01 | Workspace-only, text-only, tool-free Routine version, append-only owner/reviewer events, request replay and generation/hash CAS, owner revise/pause/archive, live owner and independent reviewer checks, exact model configuration/confirmed price/capacity and finite budget envelope. | Project scopes, existing grant bundle, active version/occurrence admission, budget settlement and verification. |
| AUTO-02 | Bounded daily/weekly schedule preview, IANA zone, local/UTC values, skip DST gaps, earliest UTC on repeated wall time, skip-old and overlap-one policy metadata. | Durable occurrence identity, cursor and dispatch intent, scheduler worker, overlap/allowance enforcement, restart and transaction recovery. |
| AUTO-04 | Contextual Goals builder, preview, version inspection, decision history, exact review, pause/archive and authorization invalidation. | Activation, actual occurrences and real run/output links, full workflow and visual/browser acceptance. |

### Frozen scopes

- `routine_models.py`, migration 0122, `migrations/env.py`: db-schema/routine-schema.
- `routines.py`: routine-version-contract, current workspace authorization, model/budget contract.
- `routine_scheduler.py`: bounded schedule preview only; not a worker.
- `main.py`, `authorized_routes.py`, `db_role_policy.py`, `scripts/db_role_grants.sql`: auth-route-registry and db-role-policy.
- `apps/web/src/api.ts`, `RoutinePanel.tsx`, `WorkspaceView.tsx`: api-client, routine-ui-contract, existing Work/Goal navigation.
- Test source and actual execution are Codex-owned. No tests, builds, validators or deployment initiated.

### Decisions and limits

The initial v1 format deliberately accepts no project, private context, tools, event payloads, scripts or external targets. Model preset is explicit; configured model identity and current confirmed price/capacity pins are server-resolved; user selects a matching USD/Codex credit unit and integer millionths. The aggregate cap must cover the maximum number of occurrences times the per-occurrence cap. No budget is reserved by creating or reviewing a routine; this is a finite reviewed definition, not an execution admission. Existing Goal schedules are unchanged. Daily/weekly preview scans at most 366 days and returns at most 5 forthcoming slots by default. Local confirmation is not independent OIDC review. Pause/archive affect the template only because there are no occurrences. Revisions never silently inherit a review. All records visibly indicate `ROUTINE_DISPATCH_NOT_IMPLEMENTED`. No automatic execution or approval bypass is introduced.

AUTO-03/05/06, CAP-01..04, TOOL-03..05, A-12 and GATE-04 remain open. No M4 gate or phase is declared complete.

## 2026-12-03 — Occurrence intents and bounded execution capabilities

[PR #65](https://github.com/ehsanasadi72/agentic-company/pull/65), base `c60e9b3c00ccc792429f08c2420eba19128fbb88`, source `ad5bf9241733c5330126a004a5c4fab520eef809`. Nine additional canonical cards started. Coverage: 12/15 (80.0%) canonical; 12/13 (92.3%) excluding the two verification-only cards. No new accepted evidence.

| Card | Source checkpoint |
|---|---|
| AUTO-03 | Signed event ingress with operator-bound source, timestamp/HMAC and bounded body validation, replay/conflict detection, current reviewed routine/owner/model checks and durable blocked occurrence intent. Event-source administration and real dispatch remain open. |
| AUTO-05 | Per-principal attention preferences, routine decision cues and exact read receipts persisted via scoped APIs. Delivery surfaces, complete lifecycle notification coverage and visual verification remain open. |
| CAP-01 | Bounded immutable multi-file snapshots and exact replacement proposal schemas, source byte/hash verification, file-set fencing and per-file review diff. Native model/job integration and persistent review workflow remain open. |
| CAP-02 | Private worker-owned candidate overlay stages exact reviewed bytes, rechecks source and caller authority, fsyncs and publishes with one rename; inspect verifies receipt and file set. No source mutation, live worktree application or native lease integration yet. |
| CAP-03 | Operator-approved HTTPS HTML capture through existing public egress policy followed by isolated offline rendering, with unique attempt and source identity. Not a live interactive browser; navigation, network policy integration and native run admission remain open. |
| CAP-04 | Deterministic bounded Markdown/text PDF and DOCX bytes in fixed offline export image, exact host reproduction and artifact digest. PDF ASCII-only, DOCX text/heading scope; managed delivery integration and richer formats remain open. |
| TOOL-03 | Fixed offline document-outline profile with bounded UTF-8/heading parser, explicit image label and exact host-verified result. Native admission and real container validation remain open. |
| TOOL-04 | Optional operator-classified no-argument MCP read tool, exact server/version/catalog and input schema pin, fresh catalog/grant revalidation, bounded text and existing native receipt path. Preserves pinned 2025-11-25 JSON-only stateless subset; wider schemas, admin UI and protocol acceptance remain open. |
| A-12 | New screenshot receipt binds source, manifest, sandbox image, viewport, run/workspace and image bytes; status revalidates the identity and PNG. Legacy receipt does not fabricate a snapshot identity. Full visual comparison, revision acceptance and real browser evidence remain open. |

Migration 0124, scoped APIs and append-only occurrence/attention records; operator-only Workbench helpers and fixed offline profiles. No scheduler loop, allowance settlement, provider dispatch, live browser navigation, release activation, managed download workflow, or native multi-file job integration is claimed. TOOL-05 remains unstarted. The earlier 20% snapshot above is historical. See Codex handoff.

## 2026-12-03 — TOOL-05 second external effect

[PR #66](https://github.com/ehsanasadi72/agentic-company/pull/66), base `938ab23a545310a204b9fe27066a3c816048c248`, source `89567f13c861468795032c5fe82d09188c2c6537`. Second concrete Staging operation draft.summary.set integrated through the existing proposal, exact tool/payload/target digest, independent review, committed dispatch fence and GET-only recovery. Separate summary credential and receipt namespace, conditional PUT with If-Match/Idempotency-Key, exact field digest/readback, and explicit UI effect selection. Opt-in provider contract requires implementation by the Staging endpoint; compatibility, live transport and acceptance are unverified. No writes or deployment performed.

The existing label request and receipt digest remain compatible. The legacy storage field `label` carries the single-line proposed field value; `tool_key` is part of the existing digest and distinguishes the two effects. No schema migration. No arbitrary remote write or draft publication. See [provider contract](DRAFT_SUMMARY_PROVIDER.md) and Codex handoff. M4 source coverage is 13/13; canonical coverage is 13/15. This is not implementation completion.

## 2026-12-06 — [PR #108](https://github.com/ehsanasadi72/agentic-company/pull/108)

Migration 0138 implements exact owner-consented output inspection, withdrawal and independent text publication for the existing tool-free Workspace routine occurrence. One terminal decision, no model invocation, functional QA claim, or broader Project/tool profile. See [source audit](SOURCE_COMPLETION_AUDIT_20261206.md) and [Codex handoff](CODEX_PR108_HANDOFF.md). No new acceptance.

AUTO-05 now exposes owner-scoped decision updates from Goals. Owners can open
the corresponding routine and acknowledge its exact cue. The list selects
current decisions before applying its page limit and supports keyset paging.
Optional updates respect presentation preferences. Broader lifecycle and
notification-channel delivery remain open.

Routine occurrence history in Goals supports stable paging through older receipts.
The API validates each cursor against the requested workspace and routine and
uses the receipt ID to disambiguate equal timestamps. The focused SQLite test
passed with 52 equal-timestamp receipts. Two real-API browser cases passed
against the production build at desktop and mobile widths (16.33 seconds).
The tested changes are in commit 4ac46c48. This extends history inspection
without changing a canonical card's acceptance.

Repeated creation and schedule materialization had returned the same receipt
ID with different timestamps on SQLite: the reloaded timestamp lacked its
UTC offset. Both serializers now normalize persisted UTC times. The signed
owner/reviewer test covers exact replay, rejection of changed request content,
one occurrence per slot, immutable version-one history after a budget change,
stale approval and reviewer withdrawal. The final focused run passed two SQLite
tests and one restricted-PostgreSQL test. The regression included one
unconfigured-capability profile (no tools); broader AUTO-01 scenarios remain open.
