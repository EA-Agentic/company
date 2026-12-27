# P07 integrated follow-up

Integration base c70a722512b11d0213ff6eeee3dab141a6149088 includes the evidence from #291 and source from #292. Preserve the approved direction in P07-REFERENCE.md. The six clipped profiles on e47ca8b are historical findings. Short viewports on #292 do not establish real zoom success.

## Work packet

In order, reserve these files under apps/web/src for this follow-up. Keep routes, API payloads, workspace permissions and native actions unchanged. See SCREEN_CONTRACTS.md and JOURNEYS.md.

| Gate | File | Expected behavior |
| --- | --- | --- |
| G02 | ui/GuidedTextarea.tsx | Communicate the trimmed minimum without announcing every keystroke. |
| G03 | ui/CommandMenu.tsx | Keep keyboard focus on search, cancel superseded selections and describe results. |
| G04 | ui/RequestComposer.tsx, WorkspaceDashboard.tsx, ConversationsPanel.tsx | Explain remaining input capacity on long drafts without disturbing short drafts or attachments. |
| G05 | ManualTaskRelationshipsPanel.tsx | Prevent selecting previous search results after editing the query. |
| G06 | SkillBuilderPanel.tsx | Explain the Skill ID format and guard invalid proposals. |
| G07 | MemoryPanel.tsx | Identify the preview in progress and discard superseded reads. |
| G08 | PatchProposalPanel.tsx | Require fresh consent after instruction edits and freeze the submitted request. |
| G09 | ModelProfiles.tsx | Avoid whitespace-only registrations and invalid trimmed names. |
| G10 | NativeEvaluationPanel.tsx | Invalidate stale candidate state and explain blocked acceptance. |
| G11 | This packet and integrated verification instructions | Verify the combined source, distinguish source review from observed acceptance and preserve all evidence. |

The scope also includes the isolated evaluation fixture and its browser probe for G11 regression coverage. No formal acceptance changes.
