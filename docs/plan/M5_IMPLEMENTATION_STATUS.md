# M5 implementation status

[Post-review contract, network and trace verification](CODEX_POST_272.md) covers explicit administrator publication, historical comparison and v3 evaluation. Runtime activation remains limited to its existing supported kinds.

[20 December M5–M8 source checkpoint](../acceptance/m5-m8-independent.md) · [Integrated Local verification assignment](CODEX_M5_M8_INTEGRATED_HANDOFF.md). Source extends the earlier records below. Canonical acceptance is unchanged.

## 2026-12-03 — Native Agent and Skill revision history

Base develop: `b87a5d8011126f2c0ca405f28b86c9c2b5bb3281`.
Branch `feat/m5-native-resource-history`; [PR #60](https://github.com/ehsanasadi72/agentic-company/pull/60); source commits `fc0a526e7aaf74187157ac352f7a0d8d08ceaa52` and `69baa60af83e3bc8d4f40da6ae0d3dc173b2dbda`.

M5 contains 18 canonical cards. Four now have implementation work; 14 are untracked, none accepted. Coverage is 22.2%, not code completion. This source checkpoint continues E-FND-02/03 design contracts while their Codex acceptance is outstanding. It does not bypass dependencies for accepted cards.

| Card | Implemented source scope | Remaining |
| --- | --- | --- |
| E-VER-01 | Migration 0119, workspace/Agent-scoped immutable current-profile snapshots, exact canonical v1 NFC JSON/SHA-256, same-transaction profile creation/edit/template changes, historical read integrity, API insert/read only in PostgreSQL. | Verify migration and concurrency, explicit treatment of out-of-band Local seeded rows, all production creation/edit paths and role isolation. No historical reconstruction. |
| E-VER-02 | Reuse existing SkillRevisionRow, integrity checks and activation pointer. Typed references distinguish draft/inactive/active; invalid/rejected exact refs are unavailable. | Acceptance and future candidate lock/activation consumers. |
| E-VER-03 | Bounded authorized Agent and Skill pages; exact two-revision diff, Agent detail, current Skill pointer resolution. | Full transitive dependency and repository integration; actual historical pin belongs to E-VER-04. |
| E-UX-01 | Contextual Agent History tab and Skill Builder comparison; exact scope/hash checks and session/permission clearing. | Full Version Control area, commit/branch/review/release journeys and visual acceptance. |

### Frozen paths and locks

- E-VER-01: `agent_revision_codec.py`, `version_control_models.py`, `organization.py`, migration `0119_agent_profile_revisions.py`, `migrations/env.py`; locks: db-schema, agent-profile-write, resource-revision-v1.
- E-VER-02/03: `resource_history.py`, `authorized_routes.py`, `main.py`; locks: resource-revision-v1, typed-reference-contract, auth-route-registry. Existing Skill rows and activation are not duplicated.
- E-UX-01: `apps/web/src/api.ts`, `AgentDetail.tsx`, `SkillBuilderPanel.tsx`, `ResourceHistory.tsx/.css`; locks: resource-history-ui, web-api-contract. Preserve current shell and native configuration authority.
- Role grants and policy: `scripts/db_role_grants.sql`, `db_role_policy.py`; lock: db-role-policy.
- Test source and actual execution are Codex-owned; see [handoff](CODEX_M5_HANDOFF.md). No test/build/validator/deployment performed.

### Deliberate implementation limits

The v1 snapshot contains only the existing workspace-visible Agent profile fields and stable scoped identity, not live model bindings, credentials, tool grants, Knowledge policy or worker state. Free-text fields must not contain credentials; this is not a secret-scanning/export implementation. The canonical size ceiling is 64 KiB, lists are capped at the existing 15-item contract, and malformed or oversized existing rows fail the migration with a redacted error; Codex must check the actual data and migration before deployment. Migration records only the actual current generation with no fabricated author or old edit date. Downgrade refuses to discard recorded history. Local bootstrap of a pre-existing DB without Alembic may have unrecorded current profiles; first ordinary edit records the actual previous state. No arbitrary inferred revision is created by a read.

Remaining E-VER-04/05/06/07/08, E-MR-01/02, E-REL-01/02, E-UX-02, E-GIT-01/02 and gates are open. M5 is not code-complete, accepted or release-ready.

## 2026-12-03 — Native repository and reviewed merge

Base develop: `d1d50f2d321b79213ba918a742e7b2f75845ae8b`. Branch `feat/m5-native-config-repository`; [PR #61](https://github.com/ehsanasadi72/agentic-company/pull/61); final source `95b4b8e2592a71e3b431034d350f175a486794df`.

Nine of 18 M5 cards now have source work (50.0% coverage; 0 accepted). E-VER-05 implements atomic scoped Agent/Skill commit trees, exact Skill dependency references, branch CAS, and append-only ref history. E-VER-08, E-MR-01/02 and E-UX-02 are partial: deterministic bounded three-way preview, protected main, exact immutable change request and review, current reviewer checks, atomic merge and Settings UI. All activity remains configuration history, never execution or activation. No external Git dependency.

Migration 0120 creates repository commit/branch/ref-event tables; 0121 creates exact candidate/review tables. New API writes are scoped, membership/archive serialized, request-bound and optimistic. PostgreSQL API UPDATE is restricted to branch head/generation and change state/version/merge result; immutable records cannot be updated/deleted by the API role. Limits: 64 branches, 64 tree entries, 256 ancestry nodes, 256 KiB canonical tree; branch names use lowercase letters/digits/hyphens, no slash. Explicit Skill revision required for every Agent-declared Skill. Merged changes do not activate any configuration. Local confirmation is not independent OIDC review. UI currently selects recent exact revisions and shows conflicts rather than resolving all conflict classes. Author checks cover the change creator and source-head author, not every contributing resource author. Independent publisher and resource-owner rules, run admission pins, other resource kinds, release/activation/rollback, portability and gates remain open.

Source locks: `version_control_models.py`, `config_repository.py`, `config_changes.py`, migrations 0120/0121, `main.py`, `authorized_routes.py`, `db_role_policy.py`, `scripts/db_role_grants.sql`; web `api.ts`, `WorkspaceView.tsx`, `WorkspaceVersionControl.tsx`. See Codex handoff for required validation. No tests/build/validation/deployment were initiated.

## 2026-12-03 — Release candidates, portable trees and admission provenance

[PR #64](https://github.com/ehsanasadi72/agentic-company/pull/64), base `89bfbfe5f7c1c09ea288807c9742be2db0c34133`, source `9c31ca6f73d8e57313c5559d62866ccec2526b6e`. Six additional cards have substantive source work. Official coverage 15/18 (83.3%); development-only card-start coverage 15/16 (93.8%), excluding E-GATE-01/02. Neither measure is implementation completion.

| Card | Source checkpoint |
|---|---|
| E-VER-04 | New private native Run admission records actual immutable Agent revision and selected exact Skill revisions, bound to the Run configuration/prompt-pin hashes; owner-scoped inspection returns provenance. Existing live admission/dispatch checks remain authoritative. Legacy runs are not backfilled. Release-bound dispatch and verification remain open. |
| E-VER-06 | Native repository now resolves exact immutable Routine versions with stable typed identity and server-verified Agent revision dependency; existing domain version remains authoritative. Broader model/tool/policy adapters and execution binding remain open. |
| E-VER-07 | Custom organization Blueprint revisions resolve from the existing template domain with stable resource identity, scoped canonical digest, and exact Skill dependency locks. Existing Agent/Skill tree encoding remains compatible. Other declared resource kinds remain open. |
| E-REL-01 | Immutable release candidate bound to exact current protected main commit, accepted merged change and current reviewer authority. Unique tag, manifest digest, request replay and scoped inspection. Evaluation-backed publishing and production certification remain open. |
| E-REL-02 | Sandbox/staging validation channel selection and restoration are append-only, generation-CAS and exact release hash/reviewer-bound. Explicitly no runtime activation, live domain mutation or permission resurrection. Actual runtime release binding and activation rollback remain open. |
| E-GIT-01 | Deterministic same-workspace reference-only manifest export, exact scope/hash/dependency import preview, and idempotent CAS commit into unprotected branch; reviewed merge remains mandatory for main. Full content portability, cross-workspace mapping and external Git transport remain open. |

Migration 0123 creates immutable release, selection-event and admission-pin tables. Updated PostgreSQL API grants and privilege policy require append-only data. Existing live model admission remains authoritative; a selected validation candidate never activates a runtime or modifies grants. Portable manifests contain references, not private artifact bytes. No external Git operations are performed by the application. New UI is in WorkspaceVersionControl. Historical agent profile capture is at actual admission only. No tests, builds, migration execution or deployment performed. See Codex handoff.

## 2026-12-03 — E-GIT-02 explicit offline Git bridge

[PR #67](https://github.com/ehsanasadi72/agentic-company/pull/67), base `075d0863e4cd98494aee4817a04c937985350270`, source `2842e227b59bfa790311062354f37af4c0c29840`. Optional actual offline Git bridge: trusted local bare repository, explicit export/import-proof, dedicated single-file ref and fast-forward CAS, exact commit/tree/blob digest verification for SHA-1/SHA-256, native import preview and unprotected-branch CAS commit carrying external source identity. Same-workspace reference-only manifest; no remote fetching/pushing, automatic activation, credentials in API or signature/remote-origin trust inferred. External Git transport is operator-owned; UI integration and Codex acceptance remain open.

No database migration. Exact object proof is separate from native content digest, current workspace authorization, author identity and review. Dedicated protected main still requires normal reviewed merge; release/activation are separate. See [Git bridge guide](CONFIG_GIT_BRIDGE.md). M5 source coverage 16/16; canonical coverage 16/18. No acceptance or implementation completion is inferred.


## 2026-12-13 — Explicit native Task release matching

Added a quote-bound, opt-in bridge from the current reviewed Sandbox/Staging validation selection to matching live native text Task admission and exact continuation provenance. [Source contract](TASK_RELEASE_BINDING_20261213.md). Existing selection remains non-activating. No live configuration mutations, new worker grants or full activation/rollback are claimed. Acceptance remains unchanged.

## 2026-12-14 — Protected workspace advisory Skill activation

[Runtime setup and boundaries](RUNTIME_SKILL_ACTIVATION.md) and [implementation verification](../acceptance/RUNTIME_SKILL_ACTIVATION.md) cover PR #163. A scoped administrator can preview and atomically activate a compatible Skill release, examine the Run's contributing Skill release pin, and restore an earlier compatible release. Migration 0143 preserves append-only activation events. Scope is limited to already-active advisory Skills on a designated isolated workspace. Agent changes and unsupported resource kinds fail closed. E-REL-02 and E-GATE-02 remain open.

## Release dependency inspection

The workspace release inspector displays the protected source commit digest, full resource digests and recorded dependency links from the selected immutable release. The keyboard-accessible disclosure uses the release's Agent–Skill lock and extended resource dependency entries. The API remains responsible for authorization and manifest integrity. A real SQLite/API browser rehearsal opened the disclosure on both 390px and 1280px screens and matched its Agent–Skill dependency, version and digest to the published fixture. The production web build and 140 frontend tests passed. The first browser rehearsal found an ambiguous selector matching the outer Settings disclosure as well as the release disclosure. The rerun targets the selected disclosure and all four browser groups passed. Broader native GitOps acceptance remains subject to each card's prerequisites.

## December 14 configuration history gate

E-GATE-01 combines verified Agent history and immutable native Run pins with the accepted managed membership boundary. Five SQLite and five restricted PostgreSQL tests, four browser groups and both plan and documentation gates passed. [Integrated evidence](../acceptance/CONFIGURATION_HISTORY_GATE.md).
