# Codex Local verification after the integrated review

Use this prompt as the entry point for one isolated verification run in EA-Agentic/company. Follow AGENTS.md, the [integrated handoff](CODEX_M5_M8_INTEGRATED_HANDOFF.md) and the [reported gaps](../acceptance/integrated-5a0db1a.md). The limits below apply to every step. Never deploy, promote main, mutate production or send a paid request. Use no real user content. Do not change an acceptance threshold or bypass a failed assertion.

## Candidate and evidence

Fetch origin/develop. Use a new clean detached worktree containing the operator copy fix, the published contracts migration and the network and trace tests. Record commit, Git tree, pinned dependencies, image IDs and clean status. If a change is missing, record the missing ref and test only the integrated features. Put every log, screenshot and report under a separate private output directory outside the checkout. Keep the candidate clean until all startup, recovery and final health checks have returned. Only then prepare an evidence branch.

Read the live queue with `python scripts/program_plan.py pending --json`. Reconcile the 171 dispositions with this exact tree. Process dependency-ready items first, then any newly unlocked checks. A blocked live gate does not stop independent work. Record unimplemented product scope separately from missing environment prerequisites.

## Targeted regressions

1. Follow [the OPS-04 operator procedure](OPS04_RECHECK.md). Rerun fresh non-root config, status, stop, restart, restricted PostgreSQL install, backup and empty restore on two synthetic projects. Retain the full receipt, including final startup. Preserve all earlier failed receipts.
2. Run the following selections in the repository environment. Repeat database cases on isolated migrated PostgreSQL fixtures using restricted roles. Keep the three process-exit cases on separate empty queues as specified by their fixture. Never point a fault fixture at a shared database.

```bash
python -m pytest -q apps/api/tests/test_config_publications.py apps/api/tests/test_config_repository_replay.py apps/api/tests/test_config_runtime_activation.py apps/api/tests/test_mcp_registry.py apps/api/tests/test_m7_native_evaluation.py
python -m pytest -q apps/api/tests/test_ag_ui_network.py apps/api/tests/test_m6_interoperability.py apps/api/tests/test_telemetry.py apps/api/tests/test_operational_reservations.py
python -m pytest -q apps/api/tests/test_database_process_role.py apps/api/tests/test_db_role_provision.py
(cd apps/web && npm ci && npm test && npm run build)
```

3. Check migration 0148 to 0149 on fresh and populated fixtures, schema consistency, empty downgrade and refusal to discard published history. Apply the repository role grants. The API role has select and insert only on published_config_contracts. Workers must have no access.
4. In Settings, initialize configuration history and open an unprotected branch. As administrator, preview a synthetic model profile and a discovered synthetic MCP catalog. Publish an exact version, replay, edit the source, reject the old preview, publish the next version and inspect the two definitions and diff. Stage an exact historical pin. Verify branch generation conflicts, portable references, role revocation, viewer and cross-workspace denials. Inspect persisted definitions, UI and exports for endpoint, provider ID, source label, credentials, schema text or grants. None belong in the published snapshot. Reject runtime activation of these references. Exercise keyboard, narrow 320/390 px, light/dark and permission refresh. Record J14/S22 review separately.
5. Preserve v1 and v2 evaluation digests. Verify v3 selects both published contract cases and binds the exact candidate. Structural checks alone cannot establish quality or authorize promotion. Exercise AG-UI from an independent client against packaged processes, revoke while streaming, reconnect under current permission and check exact cursor replay without private fields. Correlate the authorized trace with the original activation through rollback. Simulate a failed HTTP observation sink, verify one tool receipt and count provider sends using synthetic transport only.
6. Run the remaining plan, API, web, browser, Docker, PostgreSQL, migration and recovery matrix from the integrated handoff. Retry CAP-03 on a supported user-namespace host and use the pinned Keycloak image. Keep failures and environment skips distinct. Continue offline M3 through M8 investigations even when a prerequisite prevents formal acceptance. Never mark an unimplemented producer, external peer, archive recovery or live review as passed.

## GATE-02 and report

Offline only. Rerun JSON and explicit opt-in SSE, usage, ambiguity, recovery and budget-fence checks. Read the existing ledger without mutations. Attempt one already had a conservative closure. Attempt two last held USD 0.019815 with no authoritative usage. Do not release, settle, resend or infer zero usage. Return any verified receipt for owner review. A new live attempt requires separate approval, an isolated authorized workspace, dynamic connection and agent bindings, current rates and a reservation-aware spending cap. Delivery, a requested correction and independent acceptance of its exact final hash remain required.

Submit a sanitized evidence-only PR to develop and return the link, exact SHA and tree, per-gate counts with skips and retries, CI URLs, changed dispositions, remaining dependencies and minimal reproductions. Do not merge evidence into the tested worktree. Never commit credentials, raw provider payloads or private URLs.
