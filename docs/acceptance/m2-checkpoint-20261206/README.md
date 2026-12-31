# M2 checkpoint validation and milestone acceptance

> Historical evidence from [draft PR #117](https://github.com/EA-Agentic/company/pull/117) at `ecc7d517fae08892eb20c6d812348a8fea236da0`. The figures below describe the earlier source and proposed decisions. The [canonical program roadmap](../../plan/PROGRAM_ROADMAP.md) tracks current acceptance.

The SQLite settlement repair in PR #119 passed all 32 enhanced two-worker races. The #112 checkpoint change passed its scoped continuation checks on both databases. RUN-02 through RUN-06 retain their dependency gates. The remaining M2 work concerns delegated authority, Task-version binding and the cumulative limit for a legacy continuation.

The integrated ledger contains 23 accepted cards. This evidence PR proposes eight additions, bringing it to 31/171 (18.1%). All 23 integrated records and every historical evidence entry were compared with the proposed ledgers. The earlier 22 accepted cards and the separate #110/#111 regressions retain their evidence. PR #116 records the owner's later scoped Work visual acceptance for FND-05. Final product approval belongs to the owner.

## Exact revisions

| Checkout | Tested SHA |
| --- | --- |
| Merged develop, including #116 and #119 | `0ef9934dd7acb22d64ab78d2839b4c839901c499` |
| PR #112 source head | `a6cb551dcca94756e6e9586c1696a21eeb99ba93` |
| Original GitHub #112 merge preview, parent integration `c43fbe3` | `190ba2796c99610b04fa9c418f11891467dda3e6` |
| Exact validation-only merge of #112 and integrated #119 | `73bb845240e1d27a56d43eeb8ca80b8da251d8f2` |
| Earlier integrated develop for independent card validation | `a221f2e8b33d71bd89ed8f66eada140bcf5b3ac9` |

PR #112 was still open at the checkpoint. The combined checkout includes changes to call-context inspection, staged admission and continuation verification. Each receipt records its own source. [Full source and tree identities](receipts/source.json) · [Source PR #112](https://github.com/ehsanasadi72/agentic-company/pull/112) · [Repair #119](https://github.com/ehsanasadi72/agentic-company/pull/119) · [Evidence PR #117](https://github.com/ehsanasadi72/agentic-company/pull/117)

## M2 gates

| Gate | Actual execution | Acceptance |
| --- | --- | --- |
| RUN-02 | Reviewed finite admission, changed scope and cost, revoked authority, concurrent review and budget tests passed. | Open. Demonstrate that delegated Task-origin native admission cannot widen the reviewed rights. |
| RUN-03 | Two distinct reads, exact provider-call usage and supported legacy chat passed. The original contention failure was repaired and rechecked. | Held by RUN-02. |
| RUN-04 | Missing-input state, repeated question limit, malformed decisions, artifact and output authenticity, and ordinary text passed. | Open. Task-bound origin and stale Task input denial remain missing. |
| RUN-05 | Stop/claim interleavings, process exits, late completion and unknown outcomes were exercised on SQLite and PostgreSQL. | Held by RUN-04. |
| RUN-06 | Exact replay, rollback, reduced modern allowances, forged hashes, changed actor/Turn/conversation/Project, revoked executor, duplicate or orphan child and uncertain sends were exercised. | Held by RUN-05. Task revalidation and the explicitly reconfirmed legacy budget exception remain open. |

The full [criterion-to-case mapping](M2.md) distinguishes a source observation from an executed denial. The [reproduction guide](REPRODUCE.md) identifies fixture revisions and database roles.

## Results and source handoff

- **SQLite terminal settlement.** Original #112 hosted and local runs both surfaced `BUDGET_CHANGED` after the last read had already been consumed. The #119 repair passed eight enhanced races per SHA/backend, on two SHAs and two backends. Both terminal Runs, both Turns, exactly one tool receipt, individual charges, both reservations, cumulative Workspace and Project counters, and absence of an outbound replay were checked. The repair workflow passed **176/176 case executions** across its four jobs, including exact/conflicting settlement, rollback and checkpoint fencing. [Original failure](https://github.com/ehsanasadi72/agentic-company/actions/runs/47654360536/job/146097380315) · [Repair matrix](https://github.com/ehsanasadi72/agentic-company/actions/runs/47658903490)
- **RUN-02, RUN-04 and RUN-06.** The current typed decision writer persists null Task identity/version and its reader requires those fields to be null. The normal conversation fixtures pass. The implementation owner still needs Task-origin admission, a reviewed ceiling on delegated rights, and an exact version check when answering or resuming Task-bound work. [Origin writer](https://github.com/ehsanasadi72/agentic-company/blob/190ba2796c99610b04fa9c418f11891467dda3e6/apps/api/agentic_company/native_decisions.py#L268) · [Reader](https://github.com/ehsanasadi72/agentic-company/blob/190ba2796c99610b04fa9c418f11891467dda3e6/apps/api/agentic_company/native_decisions.py#L299) · [Task implementation inventory](../../plan/M2_IMPLEMENTATION_STATUS.md)
- **RUN-06 legacy budget.** Pause an unbundled Run after spending 2 µUSD against its 40 µUSD ceiling, then explicitly reconfirm a 40 µUSD child. Both backends showed 42 µUSD spent-plus-reserved across the lineage. The modern bundle checks reduced both remaining sends and cost limits in USD and credits. Decide whether legacy reconfirmation starts a new independent ceiling or whether the child must share the original one. [Budget comparison](https://github.com/ehsanasadi72/agentic-company/blob/190ba2796c99610b04fa9c418f11891467dda3e6/apps/api/agentic_company/native_continuations.py#L241) · [Measured SQLite case](receipts/sqlite-RUN-06.json)
- **E-VER-05 SQLite idempotency.** Commit an Agent and Skill to one branch with two callers at the same generation. Replay the winning request ID and compare the event. On both tested develop revisions the original timestamp included `+00:00` and the replay dropped the UTC offset. The independent integrated check verified identical other fields, one effective head move, the two expected tree entries, their exact dependency lock and rejection of partial/foreign/private inputs before comparing timestamps. Restricted PostgreSQL passed. Normalize the newly created and reloaded event timestamp and rerun the same selector. [Source](https://github.com/ehsanasadi72/agentic-company/blob/0ef9934dd7acb22d64ab78d2839b4c839901c499/apps/api/agentic_company/config_repository.py#L251) · [SQLite](receipts/integrated-sqlite-commit-replay.json) · [PostgreSQL](receipts/integrated-postgres-commit-replay.json)

The local single-worker series produced **518 passes, 9 failed case executions and 3 skips** across 46 groups and multiple exact source revisions. The failures comprise one original budget race, three initial checkpoint fixture errors repeated on both databases, and two SQLite timestamp replays. The six checkpoint cases passed after fixing the verification fixture. The three local skips were a restricted-PostgreSQL-only tool case, an optional isolated PostgreSQL plan-revision fixture, and a Docker-only Local role-copy fixture. Only the relevant executed jobs contribute to each ledger decision. The separate hosted benchmark negative control initially expected stable tie ordering and failed. Its corrected membership and empty-workload cases both passed. [Local inventory](receipts/groups.json) · [Original CI inventory](receipts/candidate-ci.json) · [Reproduction and corrections](REPRODUCE.md)

Merged develop's standard CI passed all six jobs. The API job reported 1,099 passes and 178 skips. Script tests reported 300 passes, one skip and 98 passing subtests. Web tests and build, the production React browser fixture, isolated PostgreSQL roles, clean installation and recovery passed. Separate 0118-to-0119 populated database migrations and unsafe rollback refusals passed on both backends. The production database and external model providers were never exercised. [Integrated CI and artifacts](receipts/develop-ci.json) · [Hosted run](https://github.com/ehsanasadi72/agentic-company/actions/runs/47657976632)

## Acceptance percentages

| Milestone | Integrated develop | Proposed evidence PR |
| --- | ---: | ---: |
| M0 Foundation | 10/14 · 71.4% | 12/14 · 85.7% |
| M1 Workspace UX | 3/11 · 27.3% | 3/11 · 27.3% |
| M2 Verified Execution | 4/36 · 11.1% | 4/36 · 11.1% |
| M3 Team & Identity | 2/19 · 10.5% | 5/19 · 26.3% |
| M4 Automation | 0/15 · 0% | 0/15 · 0% |
| M5 Workspace GitOps | 0/18 · 0% | 3/18 · 16.7% |
| M6 Protocols & Ecosystem | 0/18 · 0% | 0/18 · 0% |
| M7 Evaluation & Memory | 0/12 · 0% | 0/12 · 0% |
| M8 Production Readiness | 4/23 · 17.4% | 4/23 · 17.4% |
| M9 Release & Adoption | 0/5 · 0% | 0/5 · 0% |
| **Program** | **23/171 · 13.5%** | **31/171 · 18.1%** |

The proposed additions are GATE-00, A-02, KNW-01, E-IDN-01, E-IDN-02 and E-VER-01/02/03. [Per-card results and remaining work](MILESTONES.md) · [Machine-readable ledger comparison](receipts/ledgers.json) · [Environment and resource limits](receipts/environment.json) · [Command inventory](receipts/commands.json)
