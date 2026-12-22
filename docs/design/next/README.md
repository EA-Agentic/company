# Product design program

[Early P07 source, captures and remaining validation](P07-IMPLEMENTATION.md). The following describes the original planning baseline.

Status: **owner-requested redesign planning, 2026-12-07**. The design skills and this specification are authored deliverables. The proposed product UI, reference compositions and future implementation cards are not deployed or accepted. Source baseline: `d204b06d15038c7e1f758fe3faacf9e3827002fd` on `develop`.

The owner identifies understandable, simple, attractive and professional UI/UX as a top product and brand priority and remains dissatisfied with the previous overall result. This program turns that direction into implementable decisions for bounded agents. It refines the entire product experience, not only its colors or Home screen.

## Start here

1. Read [authority and scope](AUTHORITY.md) and [baseline findings](BASELINE_AUDIT.md).
2. Read the selected phase in [the roadmap](ROADMAP.md), then its card in [the catalog](design-program.json) or [the backlog reading view](BACKLOG.md).
3. Use [information architecture](INFORMATION_ARCHITECTURE.md), the relevant [journey](JOURNEYS.md) and [screen contract](SCREEN_CONTRACTS.md).
4. Apply [visual foundations](DESIGN_SYSTEM.md), [component contracts](COMPONENT_CONTRACTS.md), [content and AI-state rules](CONTENT_AND_AI_STATES.md) and the [proposed token data](tokens.proposed.json).
5. Assign one bounded work packet using [the execution guide](AGENT_EXECUTION_GUIDE.md). Use the repository journey, build and review skills for their respective roles.
6. Hand the exact source to Codex using [validation requirements](ACCESSIBILITY_AND_VALIDATION.md) and [the Codex handoff](CODEX_HANDOFF.md).

## The product we are designing

A person can state an outcome, understand the proposed work and cost, follow real progress, inspect the result, make an exact decision and return to the next useful action. A returning user should not have to reconstruct the company's internal data model. An administrator can still inspect scope, configuration, receipts and recovery without exposing that complexity as the default daily workflow.

The recommended visual direction keeps recognizable deep teal, warm neutral light surfaces and a graphite dark theme, with stronger typography and calmer content hierarchy. Stable visual roles, clear alignment, deliberate density and recognizable task/decision patterns establish the brand. Geometry and individual values are proposed in the design system and must be reviewed on realistic populated screens; this is not a blanket acceptance of a palette or a new logo.

## Program map

The supplemental program contains **12 phases, 64 source-development cards and 12 separate Codex gates**. All future cards start `planned`, with `NOT_RUN` acceptance. Phase identifiers are `DSN-P00` through `DSN-P11`; gate identifiers are `DSN-G00` through `DSN-G11`.

| Phase | Result | Source cards |
| --- | --- | ---: |
| DSN-P00 | Evidence and design decisions | 4 |
| DSN-P01 | Brand and visual foundations | 5 |
| DSN-P02 | Shared components and interaction states | 8 |
| DSN-P03 | Shell, navigation and first use | 5 |
| DSN-P04 | Home and Assistant | 5 |
| DSN-P05 | Work, Mission and review | 7 |
| DSN-P06 | Team, Agent Studio and Skills | 5 |
| DSN-P07 | Knowledge and Memory | 4 |
| DSN-P08 | Routines and Workbench | 4 |
| DSN-P09 | Settings, models and access | 5 |
| DSN-P10 | Protocols, GitOps, evaluation and Operations | 6 |
| DSN-P11 | Integrated product quality and rollout | 6 |

The catalog is the authoritative supplemental specification; `design-progress.json` is its evidence ledger. The original 171 M0–M9 cards and historical acceptance remain unchanged. Source preparation, integrated UI, Codex verification and owner visual acceptance are separate states. The existing program validators do not automatically consume this supplemental catalog. Never add 76 to 171 as if every requirement were new; [the mapping](BASELINE_AUDIT.md#canonical-program-mapping) identifies overlap.

## Concrete design references

[Visual blueprints](VISUAL_BLUEPRINTS.md) show the proposed hierarchy for Work desktop/mobile, Assistant and exact-result review using synthetic content. They are static explanatory references, not working screens, measured layouts or acceptance evidence. The historical prototype and screenshots remain available under `docs/design/`; their evidence is not replaced.

## Ownership

ChatGPT owns product/design decisions, repository skill updates, production source development when assigned, integration and Git records. Codex owns test-source implementation, validators, browser inspection, accessibility checks, builds, isolated deployment/recovery and recorded acceptance evidence. The owner judges product/brand satisfaction and usable journeys against concrete results. No test, build, validator, browser run, deployment or provider call is performed by this planning package.

Memory implementation remains paused under its existing owner instruction. Its future UI is specified as capability-gated integration; planning a Memory screen does not activate Memory features. Existing source work such as RUN-06 continues under its own concrete contract. The design program does not publish releases or promote `main`.

## Plan quality and change control

Use the [reference research](REFERENCE_RESEARCH.md) for cited accessibility and interaction principles. Use observed source/screenshots for current findings, and mark new usability or performance targets as proposed until measured. Record a precise contract conflict or unsupported capability instead of filling the interface with invented outputs. Keep scope-wide rules in shared documents and task-specific detail in the work packet, so smaller models can load the relevant slice rather than the whole program.
