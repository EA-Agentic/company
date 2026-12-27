# M3 through M8 independent follow-up

Base 66c1b5379ce03d9cf7447fa1032f40b01511e416 on develop, after P07 #293. This packet reserves the paths below. Acceptance stays with the original ledgers. Keep the parallel P07 preview and original data intact.

- M3 UX-22. TeamStructureExplorer.tsx and its list/map navigation. Check filter, page, selection and fallback.
- M4 CAP-03 and A-12. scripts/smoke_m4_handoff.py, the snapshot probe and CI evidence capture. Require precise observed generation and digest correspondence. Never change sandbox settings.
- M5 E-VER-06 and E-UX-01. WorkspaceVersionControl.tsx and the shared contract history selector. Validate immutable publication scope and compare revisions.
- M6 E-INT-03 and E-INT-04. scripts/agentic_acp.py, m6_ag_ui.py and isolated peer checks. No new remote write authority.
- M7 CTX-02 and CTX-04. ConversationCompaction.tsx and SkillImprovements.tsx. Validate source and receipt identity and matched cases.
- M8. RunHistory.tsx, scoped operations and retention readers, offline verification and operational evidence. No schema writes, credential rotation, external calls or automated purges.

## Card dependency snapshot

The last column names unaccepted direct prerequisites on the base. Ready means the dependency ledger allows independent work. It does not imply a runnable human or infrastructure check.

| Phase | Open card | Dependencies |
| --- | --- | --- |
| M3 | GATE-03 | GATE-02, UX-22 |
| M3 | UX-22 | Ready |
| M4 | GATE-04 | GATE-03, CTX-02, CTX-04, CAP-03 |
| M4 | CAP-03 | Ready |
| M4 | A-12 | CAP-03 |
| M5 | E-VER-06 | Ready |
| M5 | E-VER-07 | CTX-04 |
| M5 | E-VER-08 | E-VER-06, E-VER-07 |
| M5 | E-MR-01 | E-VER-08 |
| M5 | E-MR-02 | E-MR-01 |
| M5 | E-REL-01 | E-MR-01 |
| M5 | E-REL-02 | E-REL-01, E-MR-02 |
| M5 | E-UX-01 | Ready |
| M5 | E-UX-02 | E-UX-01, E-MR-01, E-REL-02 |
| M5 | E-GATE-02 | E-UX-02, E-REL-02, GATE-02 |
| M5 | E-GIT-01 | E-REL-01, E-REG-02 |
| M5 | E-GIT-02 | E-GIT-01, E-MR-01 |
| M6 | E-REG-01 | E-REL-01 |
| M6 | E-REG-02 | E-REG-01 |
| M6 | E-REG-03 | E-REG-01, E-REG-02, E-VER-06 |
| M6 | E-MCP-01 | E-VER-06 |
| M6 | E-MCP-02 | E-MCP-01 |
| M6 | E-MCP-03 | E-MCP-02, E-REG-03 |
| M6 | E-MCP-04 | E-MCP-03 |
| M6 | E-INT-01 | E-REG-01 |
| M6 | E-INT-02 | E-INT-01, E-MCP-01 |
| M6 | E-INT-03 | Ready |
| M6 | E-INT-04 | Ready |
| M6 | E-INT-05 | E-INT-04 |
| M6 | E-INT-06 | E-REG-03 |
| M6 | E-GATE-03 | E-REG-03, E-MCP-04, E-INT-02, E-INT-03, E-INT-04, E-INT-05, E-INT-06 |
| M6 | E-OPT-01 | E-INT-02 |
| M6 | E-OPT-02 | E-MCP-04 |
| M6 | A-13 | E-MCP-02, E-INT-05 |
| M6 | A-14 | E-MCP-03, E-INT-02, E-INT-03, E-INT-04 |
| M7 | CTX-02 | Ready |
| M7 | CTX-04 | Ready |
| M7 | E-CI-01 | E-MR-01, CTX-04 |
| M7 | E-CI-02 | E-CI-01, E-REG-03 |
| M7 | E-CI-03 | E-REL-02, E-CI-01, OPS-08 |
| M7 | E-CI-04 | E-CI-03, OPS-01 |
| M7 | E-CI-05 | E-CI-02, E-MR-02, CTX-04 |
| M7 | E-UX-03 | E-UX-02, E-CI-01 |
| M7 | E-GATE-04 | E-GATE-02, E-CI-04, E-CI-05, E-GIT-02, E-UX-03 |
| M7 | A-15 | E-VER-07 |
| M7 | A-16 | E-CI-01, E-CI-03, CTX-04 |
| M8 | GATE-05 | GATE-04, QA-06, QA-07, QA-08, OPS-01, OPS-02, OPS-03, OPS-04, OPS-05, OPS-06, OPS-07, OPS-08, OPS-09, OPS-10, REL-01, REL-02 |
| M8 | OPS-01 | Ready |
| M8 | OPS-02 | Ready |
| M8 | OPS-03 | OPS-02 |
| M8 | OPS-04 | Ready |
| M8 | OPS-08 | QA-07 |
| M8 | QA-06 | Ready |
| M8 | QA-07 | Ready |
| M8 | REL-01 | GATE-02, OPS-01 |
| M8 | REL-02 | QA-06 |
| M8 | OPS-05 | Ready |
| M8 | OPS-06 | OPS-05 |
| M8 | OPS-07 | OPS-01 |
| M8 | OPS-09 | Ready |
| M8 | OPS-10 | OPS-06 |
| M8 | QA-08 | Ready |
| M8 | E-OPS-01 | E-GATE-03, OPS-05, OPS-10 |
| M8 | E-OPS-02 | E-REL-02, QA-06 |
| M8 | E-OPS-03 | E-REG-03, E-GIT-01, REL-02 |
