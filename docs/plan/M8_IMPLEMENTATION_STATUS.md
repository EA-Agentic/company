# M8 — Production Readiness: development checkpoint

[20 December M5–M8 source checkpoint](../acceptance/m5-m8-independent.md) · [Integrated Local verification assignment](CODEX_M5_M8_INTEGRATED_HANDOFF.md). Source extends the earlier records below. Canonical acceptance is unchanged.

Date: 2026-12-05. Integration: [PR #94](https://github.com/ehsanasadi72/agentic-company/pull/94) into `develop`. Base `b23e899ad8fd0a714b2c3d7d85d062f0333bf4bd`.

## Ownership and evidence

Development owner: source changes, static inspection, documentation, Git integration.
Codex: all test-source changes, test execution, builds, migration execution, deployments, live-provider/identity/restore/sandbox rehearsals, evidence registration and gates.
No acceptance evidence is added. No runtime operation was performed by the development owner.

The canonical M8 count is 23 cards: **14 in progress, 9 not started, 0 accepted**. All 14 source/runbook-bearing cards now have a concrete checkpoint; the other 9 are acceptance/rehearsal/release-verification cards. This is 60.9% canonical started coverage, not 60.9% implementation completion. The 14/14 count is source coverage, not a declaration that all required behavior is finished.

| Card | Source checkpoint and remaining boundary |
|---|---|
| OPS-01 | Reservation ownership and state checks at native send fence, bounded usage shape and settlement against reserved amount. Full dispatch inventory and concurrency evidence pending. [Source](https://github.com/ehsanasadi72/agentic-company/commit/3fbe96f7819a8c0e204fb151f79070645a998263) |
| OPS-02 | Versioned replace/disable/enable operational procedure, explicit unknown-outcome handling and current dispatch revalidation mapped to existing connection contract. Disposable lifecycle tests and provider rehearsal pending. [Source](https://github.com/ehsanasadi72/agentic-company/commit/e5e2f12174e3f9000691c3aaecd1b50f0eed3188) |
| OPS-03 | Bounded atomic PostgreSQL envelope rotation and old/new key preflight; operator cutover and recovery runbook. No rotation or recovery rehearsal executed. [Source](https://github.com/ehsanasadi72/agentic-company/commit/3fbe96f7819a8c0e204fb151f79070645a998263) |
| OPS-04 | Scoped DB-role and OIDC secret maintenance runbook; keeps owner credential private and defines interruption/rollback. Disposable rehearsals pending. [Source](https://github.com/ehsanasadi72/agentic-company/commit/e5e2f12174e3f9000691c3aaecd1b50f0eed3188) |
| OPS-05 | Native Run/attempt/model/tool trace inspection and opt-in redacted HTTP observations. Cross-process request propagation and broader trace integration remain incomplete. [Source](https://github.com/ehsanasadi72/agentic-company/commit/c53507e3c21a8326de289bdc155296ad66efbdc5) |
| OPS-06 | Shared worker inventory and reservation diagnostics with queue and lease observations; watch thresholds, request metrics and deployment evidence pending. [Source](https://github.com/ehsanasadi72/agentic-company/commit/3fbe96f7819a8c0e204fb151f79070645a998263) |
| OPS-07 | Atomic outstanding model-reservation quota and single-owner worker fair selection. Other native work/resource quotas and multi-worker fairness remain open. [Source](https://github.com/ehsanasadi72/agentic-company/commit/3fbe96f7819a8c0e204fb151f79070645a998263) |
| OPS-08 | Sandbox operational boundary inventory and local-only Docker capacity observation. Actual containment/independent QA denial rehearsal remains Codex-owned. [Source](https://github.com/ehsanasadi72/agentic-company/commit/c252f0922a144468fd55e46c8196dcb95ca77e67) |
| OPS-09 | Owner-scoped count/byte retention preview and conservative retention policy. Reference-safe bounded cleanup/export expansion remains open; physical purge disabled. [Source](https://github.com/ehsanasadi72/agentic-company/commit/c53507e3c21a8326de289bdc155296ad66efbdc5) |
| OPS-10 | Redacted bounded audit export, integrity envelope, private atomic operator-pull sink; authoritative audit is never deleted. Outage, durable cursor and automated delivery expansion remain open. [Source](https://github.com/ehsanasadi72/agentic-company/commit/c53507e3c21a8326de289bdc155296ad66efbdc5) |
| QA-06 | Explicit critical PostgreSQL scope foreign-key/unique/index/nullability readiness checks and restored-state inspection. Supported-version upgrade, data-preservation and negative tests pending. [Source](https://github.com/ehsanasadi72/agentic-company/commit/e5e2f12174e3f9000691c3aaecd1b50f0eed3188) |
| E-OPS-01 | Scoped Run trace and audit correlation aliases plus bounded redacted export. Full protocol/registry/release durable receipt correlation remains open. [Source](https://github.com/ehsanasadi72/agentic-company/commit/c53507e3c21a8326de289bdc155296ad66efbdc5) |
| E-OPS-02 | Offline bounded read-only restored typed ref, release, artifact, Skill, provider envelope and identity inventory checks; live identity reconciliation and automatic prevention of authority resurrection not completed. [Source](https://github.com/ehsanasadi72/agentic-company/commit/c252f0922a144468fd55e46c8196dcb95ca77e67) |
| E-OPS-03 | Detached Ed25519 Skill package signature, explicit workspace trust allow-set and current-policy quarantine/review/import guards; native packaging remains default; external OCI distribution deferred pending separate review. Live trust rotation and deployment evidence pending. [Source](https://github.com/ehsanasadi72/agentic-company/commit/db8ac7642702b70283884c2de3101e556650b0fd) |

## Codex role verification — 2026-12-06

QA-02 passed on `2deaf4d36d52b7d0078b8a98737c00302773f88f`. The branch records seven focused harness checks, 27 real PostgreSQL process-role cases with zero skips, a same-tree hosted receipt, and all 13 PostgreSQL identities in the packaged role-enabled deployment. See the [actual integration evidence](../acceptance/m9-integration-evidence.md).

QA-03 passed on `01a2495011ba59442535325e7076019cf40f2a3c`. Both Local and hosted recovery verified a fresh restricted-role server, backup and restore, and bounded capacity. The Local report retains the restored Workspace and artifact fingerprints, recovery timing and exact image IDs. See the [recovery evidence](../acceptance/m8-private-recovery.md).

QA-04 passed at `b9f4c226173eb9c6a72ec0f700cd777382ec0b95`. The integrated evidence includes the complete route-denial inventory, restricted-role replay and peer Project scope, plus browser failure and stale-detail recovery. See the [authorization evidence](../acceptance/m8-native-scope.md).

QA-05 passed on a pinned Keycloak container over trusted HTTPS. The 16 checks include real browser sign-in, API token scope, Workspace roles, signing-key rotation, session expiry and identity outage. Current M8 acceptance is 4 of 23 cards. See the [identity evidence](../acceptance/IDENTITY.md).

## Open verification-only cards

- GATE-05: integrated dependable private installation, after all prerequisite cards and actual evidence.
- QA-07: three model worker exit windows, exact budget and reply readback, and packaged effect recovery were exercised. Resume, tool cancellation and packaged model-worker ownership remain open. See [native interruption evidence](../acceptance/m8-native-recovery.md).
- QA-08: two bounded server runs and two browser throttle settings were measured. Supported-host and native queue capacity remain open. See [local capacity observations](../acceptance/CAPACITY.md).
- REL-01: actual native model compatibility and user acceptance.
- REL-02: candidate provenance, dependency and licensing checks.

## Implementation still open

The model quota presently applies to outstanding model reservations, not every resource class. Fair dispatch is a bounded single-owner cursor, not a distributed fairness proof. Retention preview does not authorize bulk cleanup or purge. The first-party trace covers native Run state and model/tool receipts but does not yet provide every protocol and release receipt correlation. Restore inspection detects unsafe historical state; it does not automatically reconcile live IdP authorities. Current package trust is a verification gate for quarantine/review/import, not retroactive runtime authorization. Optional external distribution is deferred; the native offline format is supported by design without mandatory OCI infrastructure. These boundaries prevent a false implementation-complete claim.

See [Codex handoff](CODEX_M8_HANDOFF.md), [operations](../OPERATIONS.md), [credential lifecycle](../MODEL_CONNECTIONS.md), [retention policy](../retention-policy.md) and [signed Skill packages](../SIGNED_SKILL_PACKAGES.md).

## Source revisions

- `3fbe96f7819a8c0e204fb151f79070645a998263`: accounting, quota, inventory, recovery-key tool.
- `c53507e3c21a8326de289bdc155296ad66efbdc5`: trace, audit export/spool and retention inventory.
- `db8ac7642702b70283884c2de3101e556650b0fd`: signed package contract, trust policy, additive migration 0137.
- `c252f0922a144468fd55e46c8196dcb95ca77e67`: restore integrity and local runner boundary.
- `e5e2f12174e3f9000691c3aaecd1b50f0eed3188`: PostgreSQL critical schema readiness.

Documentation and ledger are part of the same PR. No test/build/deploy status has been manufactured.

## 2026-12-06 — [PR #108](https://github.com/ehsanasadi72/agentic-company/pull/108)

Restore now revokes transient authority and disables service grants before supported server startup. Exact-backup private review marker requires explicit offline review acknowledgement. Historical manual memberships, unknown effects and current keys remain operator review responsibilities. Signed archive download preserves detached envelope. Migration 0138 adds scoped routine output constraints. See [source audit](SOURCE_COMPLETION_AUDIT_20261206.md) and [Codex handoff](CODEX_PR108_HANDOFF.md). No new acceptance.

## 2026-12-06 — Scoped native model quota follow-up

Added per-Agent (16) and per-Project (32) outstanding native model reservation ceilings within the existing Workspace limit (64), exact replay and settlement behavior, read-only readiness blockers and aggregate operations diagnostics. See [Codex handoff](CODEX_SCOPED_QUOTA_COVERAGE_HANDOFF_20261206.md). The defaults are installation policy choices; no actual resource tuning or runtime validation has occurred. General resource quotas and multi-worker fairness remain open. No new acceptance is claimed.

The Task dispatcher rotates among currently claimable Workspaces and retains FIFO
within each Workspace, including when a blocked owner consumes a scheduling
turn. The worker cursor is local to the process. Mission capacity, authorization
and Task locks still apply at claim time. The SQLite dispatcher suite passed
five tests, including two competing Workspace queues. Multi-worker fairness and
quotas for other resource classes still require separate evidence.
