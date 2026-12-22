# Master program checkpoint · 20 December 2026

[Integrated candidate 5a0db1a](../../acceptance/integrated-5a0db1a.md) records the M0–M9 retest, pending work and current historical reservation state. P00 remains open and later phases remain paused.

[20 December M5–M8 source checkpoint](../../acceptance/m5-m8-independent.md) · [Integrated Local verification assignment](../CODEX_M5_M8_INTEGRATED_HANDOFF.md). Source extends the earlier records below. Canonical acceptance is unchanged.

**P00 remains active.** The application is on develop. Release qualification, promotion and independent visual approval remain open.

M1 passed on [b38fbaa6](../../acceptance/gate-01.md) with all eleven cards accepted. M2 has [35 of 36 accepted](../../acceptance/m2-delivery.md). GATE-02 needs a real model delivery and review on a single qualified revision.

M3 has [17 of 19 accepted](../../acceptance/m3-studio.md). UX-22 is in progress. GATE-03 requires UX-22 and GATE-02.

M4 has [12/15 (80.0%) accepted](../../acceptance/m4-results.md). GATE-04 still depends on GATE-03. No release decision has been made.

## First M2 checkpoint

- [UX-08](../../acceptance/ux-08.md)
- [UX-11](../../acceptance/ux-11.md)
- [UX-10](../../acceptance/ux-10.md)
- [UX-12](../../acceptance/ux-12.md)

The four changes were integrated at [dda9c51b1823](https://github.com/EA-Agentic/company/commit/dda9c51b1823dc9ee168ca4e4202e85a6298c4a7). The combined regression also checks an active filter change during inspection, an unavailable initial run read and archived controls. These decisions apply to the individual tested trees. GATE-02 still requires its own integrated evidence.

## Earlier checkpoint

Reviewed integration commit `0c3c80ed8eb7d3e742c332fc19c22bc521b1d947`, tree `352944f3a41dbeb36904084c74165d6de1efb0ec`. The table identifies each PR head and its GitHub Actions run. Pull request workflows test a temporary merge revision. Use the run's actual checkout when reproducing a result. The subsequent discussion message change and ledger update require a fresh integrated run.

## What changed

| Review | Head | Merge | Hosted evidence |
| --- | --- | --- | --- |
| [#245](https://github.com/EA-Agentic/company/pull/245) | `1c79adef0f4930696b7fa648599a90c3e00e4cef` | `b8b911a9118592c25f0ddcafb672ba31f535cb35` | [9 browser tests including 3 workshop cases](https://github.com/EA-Agentic/company/actions/runs/50457414683) |
| [#246](https://github.com/EA-Agentic/company/pull/246) | `338cb827b454233e61e6690001e82b6dd31bf89a` | `0c3c80ed8eb7d3e742c332fc19c22bc521b1d947` | [150 browser checks across five widths and two themes](https://github.com/EA-Agentic/company/actions/runs/50457707360) |
| [#247](https://github.com/EA-Agentic/company/pull/247) | `a6cdfed337b0eb4077e93c162d17ff490e7c4e56` | `92a963f8f0322327e45933f68085633cbbc8cc00` | [21 Local journeys with a deterministic provider where needed](https://github.com/EA-Agentic/company/actions/runs/50457818234) |
| [#248](https://github.com/EA-Agentic/company/pull/248) | `3859e7601c1acf16ad937e8bc74c8bb20c83a68c` | `ef1aac8233fc62f390fc65d0ad09cc9d05879249` | [2 SQLite and 2 restricted PostgreSQL approval cases](https://github.com/EA-Agentic/company/actions/runs/50457489973) |

### Child checks

- **GATE-01** · In the seeded workshop, starting the review keeps its dependent task blocked. Reporting completion unlocks it. Reseeding and reloading preserve both tasks, the link and one completion report. The screenshots also showed a misleading task lookup error when discussion access was unavailable. The follow-up scopes the error to discussion, preserves the denied state and checks that no posting form appears.
- **UX-11 / [#114](https://github.com/EA-Agentic/company/issues/114)** · Check unapplied filters, empty results, pagination, list and board identity and keyboard access to workspace search. In the 390 × 900 light Work captures from [the first revision](https://github.com/EA-Agentic/company/commit/773ad81cd6ad55e8b94bbb20cbb7f6bd4216ff40) and #246, the first row starts 90 CSS pixels higher after moving secondary search into the toolbar and removing the redundant count. Visual review remains open.
- **UX-08** · Return to the draft from a long reply without resubmitting. Chromium measured Save request contrast at 9.84 in dark mode and 7.11 in light mode, rising to 11.23 and 9.15 on hover. These values apply to the sampled control only.
- **[#145](https://github.com/EA-Agentic/company/issues/145)** · The conflicting attachment requirements and valid control pass on both engines. The change adds regression coverage. Review issue disposition independently.

No API, schema, role, SDK, execution, migration or application contract change. Reverting the presentation changes restores the previous controls without migrating state.

## Draft #117 reconciliation

[Draft ecc7d51](https://github.com/EA-Agentic/company/pull/117) proposed eight additions against [0ef9934](https://github.com/EA-Agentic/company/commit/0ef9934dd7acb22d64ab78d2839b4c839901c499). Comparing the core and program ledgers shows GATE-00, KNW-01, A-02, E-IDN-01, E-IDN-02, E-VER-01, E-VER-02, E-VER-03 already accepted at different revisions. The [current role test](https://github.com/EA-Agentic/company/blob/0c3c80ed8eb7d3e742c332fc19c22bc521b1d947/apps/api/tests/test_database_process_role.py) covers the draft dispatcher checks for both project link tables and adds two roles, more columns and extra grant cases. Keep the historical evidence available for review. Importing the old ledger would misrepresent current decisions.

## Progress and dependencies

The [core matrix](../FINAL_DEVELOPMENT_COMPLETION_REPORT.md) and [milestones](../PRODUCT_READINESS_P0.md#product-readiness-canonical-p00) retain the original card mapping. AUTO-06 verification brings starts to 160/171. The 154/154 source starts do not establish implementation completion. M1 has 11/11 accepted. Of 71 outstanding cards, 60 are in progress and 11 have no recorded start. The planner currently offers no new eligible card. Continue active work.

| Phase | Scope | Source completion | Acceptance |
| --- | --- | --- | --- |
| P00 · Original Agentic Company Core | 154 source cards | Unverified | 100/171 (58.5%) |
| P01 · Native Memory Engine | 80 cards + 14 gates | Unverified | 0/94 |
| P02 · SuperAgent Harness | 6 planned packages | Unverified | Child scope pending |
| P03 · Advanced Multi-Agent Orchestration | 6 planned packages | Unverified | Child scope pending |
| P04 · Advanced Workbench and Computer Use | 6 planned packages | Unverified | Child scope pending |
| P05 · Advanced Workflow and Automation | 6 planned packages | Unverified | Child scope pending |
| P06 · Agent Arena and Intelligent Model Routing | 6 planned packages | Unverified | Child scope pending |
| P07 · UI/UX and Product Redesign | 64 cards + 12 gates | Unverified | 0/76 |
| P08 · Messaging Gateway | 5 planned packages | Unverified | Child scope pending |
| P09 · Agentic Application Platform and SDK | 7 planned packages | Unverified | Child scope pending |
| P10 · Studio Framework and Builder | 6 planned packages | Unverified | Child scope pending |
| P11 · Specialized Studios and Marketplace | 7 planned packages | Unverified | Child scope pending |

P01–P11 remain inactive. See the [package inventory](master-program.json) and [phase states](master-progress.json). Expansion acceptance denominators require reviewed child requirements.

## Independent review queue

1. Recheck the [M1 evidence](../../acceptance/gate-01.md) before broadening the M2 decision.
2. Check the restricted discussion state alongside a permitted discussion. Review #114, #145 and the historical evidence on #117 before disposition.
3. Reconcile open execution and recovery work against the original ledgers. Keep live provider, release and deployment checks separate. No live model or production verification is claimed here.
