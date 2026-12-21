# Implementation tasks

Generated from [backlog.json](backlog.json) and [progress.json](progress.json). Edit those files and run `python scripts/implementation_plan.py render`; do not edit generated views.

A suggestion is not a started task. Completion requires recorded evidence for every required gate.

## Phase views

- [P0 — Establish the truth](tasks-P0.md) (7 tasks)
- [P1 — Make current capabilities usable](tasks-P1.md) (11 tasks)
- [P2 — Complete native delivery](tasks-P2.md) (27 tasks)
- [P3 — Complete the daily workspace](tasks-P3.md) (15 tasks)
- [P4 — Add controlled repeatability](tasks-P4.md) (17 tasks)
- [P5 — Operate a dependable installation](tasks-P5.md) (20 tasks)
- [P6 — Release and improve](tasks-P6.md) (3 tasks)

## Task index

| Task | Title | Phase | Priority | Status | Dependencies |
| --- | --- | --- | --- | --- | --- |
| [FND-01](tasks-P0.md#fnd-01) | Record baseline drift and the selected implementation revision | P0 | P0 | done | None |
| [FND-02](tasks-P0.md#fnd-02) | Freeze additive shared contracts against actual services | P0 | P0 | done | [FND-01](tasks-P0.md#fnd-01), [FND-04](tasks-P0.md#fnd-04) |
| [FND-03](tasks-P0.md#fnd-03) | Record skip-aware task and milestone evidence manifests | P0 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [QA-01](tasks-P0.md#qa-01) |
| [FND-04](tasks-P0.md#fnd-04) | Inventory actual action admission runtime and budget paths | P0 | P0 | done | [FND-01](tasks-P0.md#fnd-01) |
| [FND-05](tasks-P0.md#fnd-05) | Align production acceptance with the supplied visual target | P0 | P0 | done | [FND-02](tasks-P0.md#fnd-02) |
| [GATE-00](tasks-P0.md#gate-00) | Verify implementation baseline and contract evidence | P0 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [QA-01](tasks-P0.md#qa-01), [FND-01](tasks-P0.md#fnd-01), [FND-04](tasks-P0.md#fnd-04), [FND-03](tasks-P0.md#fnd-03), [FND-05](tasks-P0.md#fnd-05) |
| [QA-01](tasks-P0.md#qa-01) | Make fixture evaluation skip-aware and candidate gates complete | P0 | P0 | done | [FND-02](tasks-P0.md#fnd-02) |
| [API-01](tasks-P1.md#api-01) | Project action-specific readiness from existing preflight services | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02) |
| [API-02](tasks-P1.md#api-02) | Return truthful scoped Agent and work summaries | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [API-01](tasks-P1.md#api-01) |
| [GATE-01](tasks-P1.md#gate-01) | Verify usability of current native capabilities | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [GATE-00](tasks-P0.md#gate-00), [UX-01](tasks-P1.md#ux-01), [UX-02](tasks-P1.md#ux-02), [UX-03](tasks-P1.md#ux-03), [UX-04](tasks-P1.md#ux-04), [UX-05](tasks-P1.md#ux-05), [UX-06](tasks-P1.md#ux-06), [UX-07](tasks-P1.md#ux-07), [UX-09](tasks-P1.md#ux-09), [API-01](tasks-P1.md#api-01), [API-02](tasks-P1.md#api-02) |
| [UX-01](tasks-P1.md#ux-01) | Capture production journey baseline | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02) |
| [UX-02](tasks-P1.md#ux-02) | Migrate semantic tokens and shared primitives | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-01](tasks-P1.md#ux-01), [FND-05](tasks-P0.md#fnd-05) |
| [UX-03](tasks-P1.md#ux-03) | Make shell readable and navigation persistent | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-02](tasks-P1.md#ux-02) |
| [UX-05](tasks-P1.md#ux-05) | Design first-use Home and starter task | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-02](tasks-P1.md#ux-02), [UX-03](tasks-P1.md#ux-03) |
| [UX-06](tasks-P1.md#ux-06) | Prioritize returning Home decisions and continuation | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-05](tasks-P1.md#ux-05) |
| [UX-07](tasks-P1.md#ux-07) | Preserve request and attachments across entry paths | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-05](tasks-P1.md#ux-05) |
| [UX-09](tasks-P1.md#ux-09) | Compose uniform action readiness from server authority | P1 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-02](tasks-P1.md#ux-02), [API-01](tasks-P1.md#api-01) |
| [UX-04](tasks-P1.md#ux-04) | Add local page and action command menu | P1 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [UX-03](tasks-P1.md#ux-03) |
| [API-03](tasks-P2.md#api-03) | Review an exact immutable document revision | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-01](tasks-P2.md#del-01), [DEL-02](tasks-P2.md#del-02) |
| [CTX-01](tasks-P2.md#ctx-01) | Record an inspectable bounded context manifest | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-01](tasks-P2.md#run-01) |
| [DEL-01](tasks-P2.md#del-01) | Project existing artifacts into versioned work outputs | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-01](tasks-P2.md#run-01) |
| [GATE-02](tasks-P2.md#gate-02) | Verify native request output review and recovery | P2 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [GATE-01](tasks-P1.md#gate-01), [UX-08](tasks-P2.md#ux-08), [UX-10](tasks-P2.md#ux-10), [UX-11](tasks-P2.md#ux-11), [UX-12](tasks-P2.md#ux-12), [UX-13](tasks-P2.md#ux-13), [UX-14](tasks-P2.md#ux-14), [UX-15](tasks-P2.md#ux-15), [UX-16](tasks-P2.md#ux-16), [RUN-01](tasks-P2.md#run-01), [TOOL-01](tasks-P2.md#tool-01), [RUN-02](tasks-P2.md#run-02), [RUN-03](tasks-P2.md#run-03), [RUN-04](tasks-P2.md#run-04), [RUN-05](tasks-P2.md#run-05), [RUN-06](tasks-P2.md#run-06), [RUN-07](tasks-P2.md#run-07), [DEL-01](tasks-P2.md#del-01), [DEL-02](tasks-P2.md#del-02), [DEL-03](tasks-P2.md#del-03), [DEL-04](tasks-P2.md#del-04), [DEL-05](tasks-P2.md#del-05), [DEL-06](tasks-P2.md#del-06), [CTX-01](tasks-P2.md#ctx-01), [TOOL-02](tasks-P2.md#tool-02), [API-03](tasks-P2.md#api-03), [ORG-01](tasks-P2.md#org-01) |
| [RUN-01](tasks-P2.md#run-01) | Expose a versioned native run event projection | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02) |
| [RUN-02](tasks-P2.md#run-02) | Pin one reviewed native work policy to execution admission | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-01](tasks-P2.md#run-01), [TOOL-01](tasks-P2.md#tool-01) |
| [TOOL-01](tasks-P2.md#tool-01) | Resolve a bounded set of native grants for one run | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02) |
| [UX-08](tasks-P2.md#ux-08) | Recompose native Assistant conversation surface | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-07](tasks-P1.md#ux-07) |
| [UX-10](tasks-P2.md#ux-10) | Explain native run progress and recovery | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-08](tasks-P2.md#ux-08), [UX-09](tasks-P1.md#ux-09), [RUN-01](tasks-P2.md#run-01), [RUN-05](tasks-P2.md#run-05), [RUN-06](tasks-P2.md#run-06) |
| [UX-11](tasks-P2.md#ux-11) | Simplify Work filters and preserve shared list-board state | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-03](tasks-P1.md#ux-03), [UX-06](tasks-P1.md#ux-06) |
| [UX-12](tasks-P2.md#ux-12) | Improve task inspector and return context | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-11](tasks-P2.md#ux-11) |
| [UX-14](tasks-P2.md#ux-14) | Recompose Mission around outcome and actual evidence | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-09](tasks-P1.md#ux-09), [UX-12](tasks-P2.md#ux-12) |
| [UX-15](tasks-P2.md#ux-15) | Render real immutable deliverables as primary review surface | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-14](tasks-P2.md#ux-14), [DEL-01](tasks-P2.md#del-01), [DEL-02](tasks-P2.md#del-02) |
| [UX-16](tasks-P2.md#ux-16) | Build precise Inbox review workbench | P2 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-14](tasks-P2.md#ux-14), [UX-15](tasks-P2.md#ux-15), [API-03](tasks-P2.md#api-03) |
| [DEL-02](tasks-P2.md#del-02) | Produce a native document draft as a durable output | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-01](tasks-P2.md#del-01), [RUN-03](tasks-P2.md#run-03), [RUN-04](tasks-P2.md#run-04), [CTX-01](tasks-P2.md#ctx-01) |
| [DEL-03](tasks-P2.md#del-03) | Separate dependency satisfaction by evidence type | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-01](tasks-P2.md#del-01), [RUN-02](tasks-P2.md#run-02) |
| [DEL-04](tasks-P2.md#del-04) | Dispatch ready native tasks under an approved mission policy | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-03](tasks-P2.md#del-03), [RUN-02](tasks-P2.md#run-02), [RUN-05](tasks-P2.md#run-05) |
| [DEL-05](tasks-P2.md#del-05) | Return reviewed document outputs from native delegation | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-02](tasks-P2.md#del-02), [DEL-03](tasks-P2.md#del-03), [API-03](tasks-P2.md#api-03) |
| [DEL-06](tasks-P2.md#del-06) | Close the native software delivery path with truthful QA status | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-01](tasks-P2.md#del-01), [DEL-03](tasks-P2.md#del-03) |
| [ORG-01](tasks-P2.md#org-01) | Offer native role presets through existing team templates | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [API-01](tasks-P1.md#api-01), [RUN-07](tasks-P2.md#run-07) |
| [RUN-03](tasks-P2.md#run-03) | Extend the existing loop to sequential authorized read tools | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-02](tasks-P2.md#run-02) |
| [RUN-04](tasks-P2.md#run-04) | Support typed final results and requests for missing input | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-01](tasks-P2.md#run-01), [RUN-03](tasks-P2.md#run-03) |
| [RUN-05](tasks-P2.md#run-05) | Fence new dispatch after pause or cancellation | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-02](tasks-P2.md#run-02), [RUN-04](tasks-P2.md#run-04) |
| [RUN-06](tasks-P2.md#run-06) | Resume only from a verified native boundary | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-05](tasks-P2.md#run-05), [CTX-01](tasks-P2.md#ctx-01) |
| [RUN-07](tasks-P2.md#run-07) | Choose capability-compatible model presets before dispatch | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-02](tasks-P2.md#run-02) |
| [TOOL-02](tasks-P2.md#tool-02) | Connect fixed offline Workbench capabilities to native work | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [TOOL-01](tasks-P2.md#tool-01), [RUN-02](tasks-P2.md#run-02), [DEL-01](tasks-P2.md#del-01) |
| [UX-13](tasks-P2.md#ux-13) | Standardize task project goal and mission forms | P2 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [UX-02](tasks-P1.md#ux-02), [UX-12](tasks-P2.md#ux-12) |
| [GATE-03](tasks-P3.md#gate-03) | Verify the coherent daily collaborative workspace | P3 | P0 | not_started | [FND-02](tasks-P0.md#fnd-02), [GATE-02](tasks-P2.md#gate-02), [UX-17](tasks-P3.md#ux-17), [UX-18](tasks-P3.md#ux-18), [UX-19](tasks-P3.md#ux-19), [UX-20](tasks-P3.md#ux-20), [UX-21](tasks-P3.md#ux-21), [UX-22](tasks-P3.md#ux-22), [ORG-02](tasks-P3.md#org-02), [ORG-03](tasks-P3.md#org-03), [ORG-04](tasks-P3.md#org-04), [ORG-05](tasks-P3.md#org-05), [ORG-06](tasks-P3.md#org-06), [KNW-01](tasks-P3.md#knw-01), [KNW-02](tasks-P3.md#knw-02), [KNW-03](tasks-P3.md#knw-03) |
| [UX-18](tasks-P3.md#ux-18) | Create native Agent Studio on existing scoped route | P3 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [UX-17](tasks-P3.md#ux-17), [UX-08](tasks-P2.md#ux-08) |
| [UX-22](tasks-P3.md#ux-22) | Verify coherent native journey and visual acceptance | P3 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [UX-03](tasks-P1.md#ux-03), [UX-05](tasks-P1.md#ux-05), [UX-06](tasks-P1.md#ux-06), [UX-07](tasks-P1.md#ux-07), [UX-08](tasks-P2.md#ux-08), [UX-09](tasks-P1.md#ux-09), [UX-10](tasks-P2.md#ux-10), [UX-11](tasks-P2.md#ux-11), [UX-12](tasks-P2.md#ux-12), [UX-13](tasks-P2.md#ux-13), [UX-14](tasks-P2.md#ux-14), [UX-15](tasks-P2.md#ux-15), [UX-16](tasks-P2.md#ux-16), [UX-17](tasks-P3.md#ux-17), [UX-18](tasks-P3.md#ux-18), [UX-19](tasks-P3.md#ux-19), [UX-20](tasks-P3.md#ux-20), [UX-21](tasks-P3.md#ux-21) |
| [KNW-01](tasks-P3.md#knw-01) | Expand the existing retrieval quality benchmark | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [CTX-01](tasks-P2.md#ctx-01) |
| [KNW-02](tasks-P3.md#knw-02) | Complete bounded ingestion and source lifecycle behavior | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [KNW-01](tasks-P3.md#knw-01), [CTX-01](tasks-P2.md#ctx-01) |
| [KNW-03](tasks-P3.md#knw-03) | Search permitted work outputs and knowledge through one bounded query | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [KNW-01](tasks-P3.md#knw-01), [KNW-02](tasks-P3.md#knw-02), [DEL-01](tasks-P2.md#del-01), [API-02](tasks-P1.md#api-02) |
| [ORG-02](tasks-P3.md#org-02) | Add scoped discussion records linked to work | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-01](tasks-P2.md#del-01) |
| [ORG-03](tasks-P3.md#org-03) | Show work discussion beside its task or mission | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [ORG-02](tasks-P3.md#org-02), [UX-12](tasks-P2.md#ux-12), [UX-14](tasks-P2.md#ux-14) |
| [ORG-04](tasks-P3.md#org-04) | Implement an authenticated invitation lifecycle | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02) |
| [ORG-05](tasks-P3.md#org-05) | Present member and invitation management in the current workspace UI | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [ORG-04](tasks-P3.md#org-04), [UX-17](tasks-P3.md#ux-17), [UX-21](tasks-P3.md#ux-21) |
| [ORG-06](tasks-P3.md#org-06) | Run a bounded native Agent test session | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [API-01](tasks-P1.md#api-01), [RUN-02](tasks-P2.md#run-02), [RUN-07](tasks-P2.md#run-07), [CTX-01](tasks-P2.md#ctx-01), [UX-18](tasks-P3.md#ux-18) |
| [UX-17](tasks-P3.md#ux-17) | Make Team directory and template setup understandable | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [UX-09](tasks-P1.md#ux-09) |
| [UX-19](tasks-P3.md#ux-19) | Improve Knowledge browse and exact source inspection | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [UX-02](tasks-P1.md#ux-02), [UX-12](tasks-P2.md#ux-12) |
| [UX-20](tasks-P3.md#ux-20) | Make Memory and Skills discoverable without false evaluation claims | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [UX-18](tasks-P3.md#ux-18), [UX-19](tasks-P3.md#ux-19) |
| [UX-21](tasks-P3.md#ux-21) | Group Settings by purpose and expose native operational recovery | P3 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [UX-09](tasks-P1.md#ux-09), [UX-18](tasks-P3.md#ux-18) |
| [GATE-04](tasks-P4.md#gate-04) | Verify bounded repeatability and additional native capabilities | P4 | P0 | not_started | [FND-02](tasks-P0.md#fnd-02), [GATE-03](tasks-P3.md#gate-03), [CTX-02](tasks-P4.md#ctx-02), [CTX-03](tasks-P4.md#ctx-03), [CTX-04](tasks-P4.md#ctx-04), [TOOL-03](tasks-P4.md#tool-03), [TOOL-04](tasks-P4.md#tool-04), [TOOL-05](tasks-P4.md#tool-05), [AUTO-01](tasks-P4.md#auto-01), [AUTO-02](tasks-P4.md#auto-02), [AUTO-03](tasks-P4.md#auto-03), [AUTO-04](tasks-P4.md#auto-04), [AUTO-05](tasks-P4.md#auto-05), [AUTO-06](tasks-P4.md#auto-06), [CAP-01](tasks-P4.md#cap-01), [CAP-02](tasks-P4.md#cap-02), [CAP-03](tasks-P4.md#cap-03), [CAP-04](tasks-P4.md#cap-04) |
| [CTX-02](tasks-P4.md#ctx-02) | Add opt-in bounded conversation compaction | P4 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [CTX-01](tasks-P2.md#ctx-01), [DEL-01](tasks-P2.md#del-01), [RUN-07](tasks-P2.md#run-07) |
| [CTX-03](tasks-P4.md#ctx-03) | Propose reusable memory with accept edit reject | P4 | P1 | done | [FND-02](tasks-P0.md#fnd-02), [CTX-01](tasks-P2.md#ctx-01), [DEL-01](tasks-P2.md#del-01), [RUN-04](tasks-P2.md#run-04) |
| [CTX-04](tasks-P4.md#ctx-04) | Version and generalize native skill evaluation suites | P4 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [CTX-01](tasks-P2.md#ctx-01), [RUN-07](tasks-P2.md#run-07), [DEL-01](tasks-P2.md#del-01) |
| [AUTO-01](tasks-P4.md#auto-01) | Store and review immutable routine versions | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-02](tasks-P2.md#run-02), [RUN-07](tasks-P2.md#run-07), [DEL-01](tasks-P2.md#del-01) |
| [AUTO-02](tasks-P4.md#auto-02) | Materialize bounded routine occurrences with explicit time semantics | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [AUTO-01](tasks-P4.md#auto-01), [DEL-04](tasks-P2.md#del-04), [RUN-05](tasks-P2.md#run-05) |
| [AUTO-03](tasks-P4.md#auto-03) | Ingest one authenticated deduplicated event trigger | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [AUTO-01](tasks-P4.md#auto-01), [AUTO-02](tasks-P4.md#auto-02), [RUN-02](tasks-P2.md#run-02) |
| [AUTO-04](tasks-P4.md#auto-04) | Add routine builder and occurrence history within existing Work surfaces | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [AUTO-01](tasks-P4.md#auto-01), [AUTO-02](tasks-P4.md#auto-02), [RUN-01](tasks-P2.md#run-01), [DEL-01](tasks-P2.md#del-01) |
| [AUTO-05](tasks-P4.md#auto-05) | Extend in-app attention preferences from recorded native work | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-01](tasks-P2.md#run-01), [DEL-01](tasks-P2.md#del-01), [AUTO-01](tasks-P4.md#auto-01) |
| [AUTO-06](tasks-P4.md#auto-06) | Prove native routine recovery and authorization end to end | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [AUTO-01](tasks-P4.md#auto-01), [AUTO-02](tasks-P4.md#auto-02), [AUTO-04](tasks-P4.md#auto-04), [AUTO-05](tasks-P4.md#auto-05), [RUN-06](tasks-P2.md#run-06), [DEL-02](tasks-P2.md#del-02) |
| [CAP-01](tasks-P4.md#cap-01) | Propose a bounded multi-file patch manifest and review diff | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-02](tasks-P2.md#run-02), [RUN-07](tasks-P2.md#run-07), [DEL-01](tasks-P2.md#del-01), [CTX-01](tasks-P2.md#ctx-01) |
| [CAP-02](tasks-P4.md#cap-02) | Apply and reconcile a reviewed multi-file manifest with atomic publication | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [CAP-01](tasks-P4.md#cap-01), [RUN-05](tasks-P2.md#run-05), [DEL-06](tasks-P2.md#del-06) |
| [CAP-03](tasks-P4.md#cap-03) | Add one native live-browser read capability with explicit isolation | P4 | P2 | in_progress | [FND-02](tasks-P0.md#fnd-02), [TOOL-02](tasks-P2.md#tool-02), [RUN-02](tasks-P2.md#run-02), [RUN-05](tasks-P2.md#run-05), [DEL-01](tasks-P2.md#del-01) |
| [CAP-04](tasks-P4.md#cap-04) | Export native Markdown deliveries to genuine PDF and DOCX | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [DEL-02](tasks-P2.md#del-02), [TOOL-02](tasks-P2.md#tool-02) |
| [TOOL-03](tasks-P4.md#tool-03) | Add one reviewed deterministic execution profile | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [TOOL-02](tasks-P2.md#tool-02), [RUN-05](tasks-P2.md#run-05), [DEL-06](tasks-P2.md#del-06) |
| [TOOL-04](tasks-P4.md#tool-04) | Invoke one optional read-only MCP tool under native grants | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [TOOL-01](tasks-P2.md#tool-01), [RUN-03](tasks-P2.md#run-03) |
| [TOOL-05](tasks-P4.md#tool-05) | Apply the external-operation pattern to a second bounded effect | P4 | P2 | done | [FND-02](tasks-P0.md#fnd-02), [RUN-02](tasks-P2.md#run-02), [RUN-05](tasks-P2.md#run-05), [DEL-01](tasks-P2.md#del-01) |
| [GATE-05](tasks-P5.md#gate-05) | Verify a dependable supported private installation | P5 | P0 | not_started | [FND-02](tasks-P0.md#fnd-02), [GATE-04](tasks-P4.md#gate-04), [QA-02](tasks-P5.md#qa-02), [QA-03](tasks-P5.md#qa-03), [QA-04](tasks-P5.md#qa-04), [QA-05](tasks-P5.md#qa-05), [QA-06](tasks-P5.md#qa-06), [QA-07](tasks-P5.md#qa-07), [QA-08](tasks-P5.md#qa-08), [OPS-01](tasks-P5.md#ops-01), [OPS-02](tasks-P5.md#ops-02), [OPS-03](tasks-P5.md#ops-03), [OPS-04](tasks-P5.md#ops-04), [OPS-05](tasks-P5.md#ops-05), [OPS-06](tasks-P5.md#ops-06), [OPS-07](tasks-P5.md#ops-07), [OPS-08](tasks-P5.md#ops-08), [OPS-09](tasks-P5.md#ops-09), [OPS-10](tasks-P5.md#ops-10), [REL-01](tasks-P5.md#rel-01), [REL-02](tasks-P5.md#rel-02) |
| [OPS-01](tasks-P5.md#ops-01) | Verify all native model calls use the existing reservation ledger | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-02](tasks-P5.md#qa-02) |
| [OPS-02](tasks-P5.md#ops-02) | Rehearse provider credential replacement and revocation | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-04](tasks-P5.md#qa-04) |
| [OPS-03](tasks-P5.md#ops-03) | Add a reviewed master-key rotation and recovery procedure | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-03](tasks-P5.md#qa-03), [OPS-02](tasks-P5.md#ops-02) |
| [OPS-04](tasks-P5.md#ops-04) | Document and rehearse scoped DB and OIDC secret rotation | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-02](tasks-P5.md#qa-02), [QA-03](tasks-P5.md#qa-03) |
| [OPS-08](tasks-P5.md#ops-08) | Verify native execution sandbox and independent QA boundaries | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-07](tasks-P5.md#qa-07) |
| [QA-02](tasks-P5.md#qa-02) | Execute existing PostgreSQL process-role tests in isolated CI | P5 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [QA-01](tasks-P0.md#qa-01) |
| [QA-03](tasks-P5.md#qa-03) | Promote the existing private-server recovery rehearsal to a gate | P5 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [QA-01](tasks-P0.md#qa-01), [QA-02](tasks-P5.md#qa-02) |
| [QA-04](tasks-P5.md#qa-04) | Extend the authorization and revocation matrix to native product surfaces | P5 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [QA-02](tasks-P5.md#qa-02) |
| [QA-05](tasks-P5.md#qa-05) | Verify real identity and browser session lifecycle | P5 | P0 | done | [FND-02](tasks-P0.md#fnd-02), [QA-04](tasks-P5.md#qa-04) |
| [QA-06](tasks-P5.md#qa-06) | Strengthen migration invariants and supported-version upgrade checks | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-02](tasks-P5.md#qa-02) |
| [QA-07](tasks-P5.md#qa-07) | Extend native crash and unknown-effect recovery tests | P5 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-02](tasks-P5.md#qa-02), [QA-03](tasks-P5.md#qa-03) |
| [REL-01](tasks-P5.md#rel-01) | Execute real native model compatibility and user acceptance | P5 | P0 | not_started | [FND-02](tasks-P0.md#fnd-02), [GATE-02](tasks-P2.md#gate-02), [QA-04](tasks-P5.md#qa-04), [OPS-01](tasks-P5.md#ops-01) |
| [REL-02](tasks-P5.md#rel-02) | Verify candidate provenance dependency scans and licensing | P5 | P0 | not_started | [FND-02](tasks-P0.md#fnd-02), [QA-01](tasks-P0.md#qa-01), [QA-06](tasks-P5.md#qa-06) |
| [OPS-05](tasks-P5.md#ops-05) | Add correlated native execution traces with first-party inspection | P5 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-01](tasks-P0.md#qa-01) |
| [OPS-06](tasks-P5.md#ops-06) | Unify worker inventory and add bounded operational metrics | P5 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-03](tasks-P5.md#qa-03), [OPS-05](tasks-P5.md#ops-05) |
| [OPS-07](tasks-P5.md#ops-07) | Enforce workload quotas and fair native admission | P5 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-02](tasks-P5.md#qa-02), [OPS-01](tasks-P5.md#ops-01) |
| [OPS-09](tasks-P5.md#ops-09) | Define bounded retention and scoped archive/export lifecycle | P5 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-04](tasks-P5.md#qa-04), [QA-03](tasks-P5.md#qa-03) |
| [OPS-10](tasks-P5.md#ops-10) | Add protected audit retention and export durability policy | P5 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-04](tasks-P5.md#qa-04), [OPS-06](tasks-P5.md#ops-06) |
| [QA-08](tasks-P5.md#qa-08) | Measure supported-host capacity and recovery performance | P5 | P1 | in_progress | [FND-02](tasks-P0.md#fnd-02), [QA-03](tasks-P5.md#qa-03) |
| [GATE-06](tasks-P6.md#gate-06) | Verify the full declared release evidence packet | P6 | P0 | not_started | [FND-02](tasks-P0.md#fnd-02), [GATE-05](tasks-P5.md#gate-05), [REL-03](tasks-P6.md#rel-03), [REL-04](tasks-P6.md#rel-04) |
| [REL-03](tasks-P6.md#rel-03) | Publish the documented scope and tested upgrade packet | P6 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [GATE-05](tasks-P5.md#gate-05) |
| [REL-04](tasks-P6.md#rel-04) | Assemble and verify the integrated release candidate | P6 | P0 | in_progress | [FND-02](tasks-P0.md#fnd-02), [GATE-00](tasks-P0.md#gate-00), [GATE-01](tasks-P1.md#gate-01), [GATE-02](tasks-P2.md#gate-02), [GATE-03](tasks-P3.md#gate-03), [GATE-04](tasks-P4.md#gate-04), [GATE-05](tasks-P5.md#gate-05), [REL-03](tasks-P6.md#rel-03) |
