# M7 native evaluation follow-up

Scope: E-CI-01, E-CI-02, E-CI-03, E-CI-04, E-CI-05, E-UX-03 and A-16.
Implementation base: `e45edc6146bf08ee21a2306020a16f7f0534e491`.

## Exact supported profile

New suites record `native-config-evaluation/v2`. The current profile selects
mandatory security, tree/scope/dependency and bounded native Mission DAG
validation cases. Impact includes the reverse closure of changed dependency
edges. Resource checks cover the typed native configuration families, including
configuration references for evaluation suites, shared knowledge and memory
metadata and versioned public tool contracts when present. The old v1 suite
definition and case matrix remain verifiable under their original identity;
creating a v2 suite does not modify a v1 suite or receipt.

The native evaluator still operates only on the exact candidate and its
recorded baseline using bounded structural and synthetic policy observations.
The synthetic Mission cases exercise the real PlanDraft validation for a valid
plan, an unknown prerequisite and a dependency cycle. Neither trees nor cases
give the evaluator live provider, tool, deployment or write privileges. The
stable synthetic optional cohort is selected under the recorded suite digest;
all required checks execute, or an external check is recorded `not_run`.
External model-quality, browser, runtime and functional-QA claims remain
blocked in this profile.

Successful receipt review and protected merge/release require deterministic
reconstruction of the current original case matrix, including expected results,
scope metadata and coverage. Timing is excluded from result identity since the
clock measurement belongs to each execution. Reconstructing results prevents
a stored digest with a false passing outcome from becoming accepted evidence.
The exact independent human reviewer and suite must still be authorized.
Required unavailable cases, regressions, candidate drift, invalid source
identity and stopped suites fail closed.

Staged Skill improvements maintain their separate existing source and evaluated
proposal provenance. Native preview, recheck, review and merge verify that
private provenance is current without publishing private text. The existing
ordinary Skill activation contract remains separate.

## Recheck and normal UI journey

Settings → Native configuration version control → Inspect exact candidate →
Candidate evaluation and isolated Arena. Review the suite, run the exact
candidate and inspect the receipt, then choose **Recheck recorded cases**.
The edit-scoped action requires the exact receipt, candidate version, preview
and tree digests. It reconstructs the bounded check matrix without recording
another result or review. If the suite or reviewer is revoked, the unmerged
candidate changed, the merged candidate is historical, or its source becomes
unavailable, the recheck fails. If the deterministic results drift, the
comparison is explicitly different and an independent fresh candidate may
be needed. Stored receipt bytes and authority are unchanged.

The UI exposes baseline and candidate tree identities, suite identity, required
case matrix, optional case exclusions, blockers, current reviewer state, and
ephemeral recheck result. A matching recheck of a blocked evaluation remains
blocked. Local confirmation does not establish independent OIDC acceptance.

## Reproducible verification

From a clean disposable checkout with API development dependencies, installed
web dependencies and local Chromium:

```bash
PYTHONPATH=apps/api python -m pytest -q apps/api/tests/test_m7_native_evaluation.py
PYTHONPATH=apps/api python -m pytest -q apps/api/tests/test_skill_improvements.py
PYTHONPATH=apps/api python -m pytest -q apps/api/tests/test_config_runtime_activation.py
PYTHONPATH=apps/api python -m pytest -q apps/api/tests/test_security.py -k 'test_every_registered_business_route_requires_identity or test_workspace_routes_have_explicit_inventory_and_unknown_paths_are_denied'
npm --prefix apps/web run build
npm --prefix apps/web test
PYTHONPATH=apps/api:apps/api/tests:scripts python scripts/smoke_m7_evaluation.py --chrome /path/to/authorized/chromium --output /tmp/m7-evaluation
```

For PostgreSQL role verification, run the same evaluation API tests using the
repository [disposable restricted role harness](assets/contract-input-20261207/rehearse_postgres.py)
and explicit test selection. The fixture-provided `secured` tests use a
separate disposable SQLite signed-user profile. No real identity provider or
live model is called by these tests.

## Remaining verification and product boundaries

- E-CI-01/02: independent integrated evidence against all referenced resource
  kinds and restricted roles on the actual merged source; native integration
  of externally executed functional/provider/browsing evidence remains open.
- E-CI-03/04: the bounded structural/synthetic profile and current validation
  channel are supported; provider-backed candidate preview and live shadow,
  cost reservation, cleanup and tested rollback remain separate.
- E-CI-05: existing exact staged Skill improvement path is exercised through
  native review, merge and explicit activation. More general Agent-authored
  resource changes are not established by this check.
- E-UX-03: verify exact UI journey, scope change, stale and blocked state,
  keyboard/reflow on the integrated build. Recheck is diagnostic, not a new
  approval or sandbox deployment.
- A-16: synthetic dependency validation does not measure live model quality,
  inference latency, actual cost or production Mission execution. The
  live-model acceptance criteria remain open.

Record actual results against the integrated commit and tree. This packet does
not change the canonical task acceptance ledgers.
