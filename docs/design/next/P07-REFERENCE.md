# MASTER-P07 reference decision · 26 December 2026

The product owner explicitly approved the current P07 direction as the baseline for further work and requested improvements to Home and Assistant. This records the DSN-G00 Q18 direction decision only. Final visual approval, participant observations, individual criteria and gate results remain separate.

## Frozen reference

- Source ab7220da3353e022f21704135a96cd2318265545, tree aecf17fcedd7e82eb0686366ec881d3b0b50d6c0.
- Evidence a26eb437147bb8b6b604bb5c3bf53c5b90992ad3, integrated by [PR 285](https://github.com/EA-Agentic/company/pull/285) at 7603f9892fce731d5a70c640f580194ef1efb82f.
- [Home](../../acceptance/assets/p07-local-ab7220d/screenshots/service-populated-overview-dark-1366.png), [Assistant](../../acceptance/assets/p07-local-ab7220d/screenshots/service-populated-assistant-light-390.png), [Work](../../acceptance/assets/p07-local-ab7220d/screenshots/service-populated-tasks-dark-390.png) use an isolated synthetic workspace. Keep the [historical dispositions](../../acceptance/assets/p07-local-ab7220d/design-dispositions.json) unchanged.

Retain the seven destinations, slate neutrals, mint primary action, list-first Work and readable central Assistant column. Preserve theme, motion, density, route and permission semantics. Revisit material changes with the owner.

## Follow-up scope

Base 7603f9892fce731d5a70c640f580194ef1efb82f. DSN-04-01/02 then 03/05. S03 overview to S04 assistant, J01–03. Lock WorkspaceDashboard.tsx/.css and ConversationsPanel.tsx plus AssistantDesk.css in apps/web/src. Keep the existing Access checks, WorkspaceView draft and API contracts. Operators should see the highest priority action, inspect work scope and carry an unsent draft to Assistant. Verify empty, populated, partial, denied, archived, uncertain save and recovery states in both themes. Recheck at 320, 390 and desktop widths with keyboard and zoom. No approval of follow-up screenshots is implied.
