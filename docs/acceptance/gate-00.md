# GATE-00 — Implementation baseline and contract evidence

**Current status** — accepted on the 2026-12-06 candidate recorded below. The original implementation record is historical.

**Purpose:** Verify that the baseline, action-path inventory, supplied visual target, C1–C9 contracts and skip-aware evidence model are ready for bounded implementation. This record does not implement missing product behavior and does not infer acceptance from merged code.

## Historical candidate and scope

| Item | Source |
| --- | --- |
| Integration base before the P0 follow-up | `develop` at `3cfa0c4e2355a39505edb63cc5e3ecca55b30ef4` |
| Implementation branch | `fix/p0-policy-and-summary-compat` (PR #42, merged) |
| Follow-up implementation commits | `70443b170e1fc88284a7e33b261496d678617540`, `f7eceb9cacbd03aa1f59389655cdf0e4afe722d2`; merged develop commit `684ee482d9cdbf319ddf426e5c825f073fa27b23` |
| Current documentation-only integration head | `develop` at `4874f95a56ab9314908ac5ff8022a40d46f64153`; PRs #43–#45 add documentation/branch-history records only, with no product-code change after `684ee48` |
| Contract source | [CONTRACTS.md](../plan/CONTRACTS.md), C1–C9 |
| Baseline and action paths | [BASELINE.md](../plan/BASELINE.md), [ACTION_PATHS.md](../plan/ACTION_PATHS.md) |
| Visual target mapping | [VISUAL_TARGET.md](../plan/VISUAL_TARGET.md) |
| Evidence contract | [VALIDATION.md](../plan/VALIDATION.md), [evidence-schema.json](../plan/evidence-schema.json) |

## Predecessor implementation record

| Card | Implementation state | Acceptance state |
| --- | --- | --- |
| FND-01 | Baseline drift and revision provenance recorded | Existing source-bound evidence retained |
| FND-02 | C1–C9 additive contracts and decisions recorded | Existing source-bound evidence retained |
| FND-03 | Skip-aware evidence schema and evaluator behavior implemented | Existing evidence retained; no new execution claimed |
| FND-04 | Action admission, authority and budget paths inventoried | Existing source-bound evidence retained |
| FND-05 | Supplied design target mapped to production routes and source ownership | Same-fixture visual review, keyboard/zoom review and human acceptance pending |
| QA-01 | Skip-aware fixture evaluation and candidate gate plumbing implemented | Existing evidence retained; no new execution claimed |

## Required gate evidence

| Gate | Required evidence | Current result |
| --- | --- | --- |
| `plan` | Exact-candidate plan/DAG/evidence validation and focused tooling checks | NOT RUN by implementation owner |
| `docs` | Strict documentation build, public-language/link checks and diff whitespace review | NOT RUN by implementation owner |
| Visual review | Same-fixture comparison against the supplied reference, keyboard/zoom review and human acceptance | PENDING |
| Source review | Review the exact integrated diff, compatibility, scope, recovery and migration impact | PENDING for this follow-up |

Codex must execute the required plan and documentation checks against the exact merged candidate, capture executed/failed/skipped counts and artifact/source identities, and update the canonical ledger. Visual acceptance must remain a distinct human review; a source map or automated screenshot is not a substitute.

## Known limitations

- GATE-00 owns no additional product code.
- The P0 follow-up fixes two production-source compatibility issues found while inspecting the previously observed CI failures. Their behavior has not been executed in this pass.
- The current exact-head CI status is not established by this document.
- GATE-00 remains unaccepted until all predecessor gates and required evidence are complete.

## Historical acceptance decision

**NOT ACCEPTED.** No plan validator, documentation build, test suite, browser run, PostgreSQL check, deployment or CI/CD job was executed by the implementation owner. Do not mark this gate complete or promote any predecessor card based on this record alone.

## Codex integration follow-up — 2026-12-05

The original observations above describe their historical checkpoints. See the [current integration record](m9-integration-evidence.md) for executed catalog, strict documentation and public-language checks. The final gate remains open.

## Acceptance decision — 2026-12-06

The accepted integration candidate `5708a9e73750b59d10943275768174869dc973b0` passed the two canonical validators, core and unified plan-tool tests, strict MkDocs build and public-language check. [FND-05](../plan/VISUAL_TARGET.md#december-6-work-comparison) records the owner's approved Work comparison. The other five prerequisites retain their accepted source-bound evidence. The [native gate record](native-gates-20261206.md#accepted-cards) records the completed baseline gate and remaining runtime acceptance separately.

The [draft #117 checkpoint archive](m2-checkpoint-20261206/README.md) preserves the earlier foundation and M2 receipts. The accepted integration candidate is recorded above.
