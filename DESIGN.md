---
version: alpha
name: Agentic Company
description: Design guidance for a self-hosted workspace that organizes, delegates, and reviews human and agent work.
colors:
  light:
    page: "#f6f7f5"
    surface: "#ffffff"
    raised: "#eff3ef"
    text: "#192a28"
    muted: "#596861"
    control: "#728278"
    accent: "#086452"
    action: "#086452"
    focus: "#086452"
    success: "#006a45"
    warning: "#7b5316"
    danger: "#9d263b"
    info: "#3159ae"
  dark:
    page: "#14191d"
    surface: "#1c2428"
    raised: "#263136"
    text: "#eef3f1"
    muted: "#aebbb6"
    control: "#81998c"
    accent: "#9cddbc"
    action: "#1e6a50"
    leadAction: "#9cddbc"
    onLeadAction: "#102a1c"
    focus: "#a3e7c6"
    success: "#88d9af"
    warning: "#e9c27b"
    danger: "#f0a0a5"
    info: "#a1bcff"
typography:
  body:
    fontFamily: "Inter, Vazirmatn, ui-sans-serif, system-ui"
    fontSize: 14px
    lineHeight: 1.58
  label:
    fontSize: 13px
  metadata:
    fontSize: 12px
  heading:
    fontSize: 28px
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 20px
  xxl: 24px
  section: 32px
rounded:
  control: 6px
  panel: 12px
---

# Agentic Company Design

## Current design program — 2026-12-07

The owner requests a complete UI/UX and brand-quality redesign plan because the previous overall result was unsatisfactory. The [product design program](docs/design/next/README.md) is the current planning authority for that request: 12 phases, 64 future source cards, 12 Codex gates, 32 screen contracts, 16 journeys and updated repository skills. Read [authority and scope](docs/design/next/AUTHORITY.md), [the visual system](docs/design/next/DESIGN_SYSTEM.md) and [the selected screen contract](docs/design/next/SCREEN_CONTRACTS.md). New values in `tokens.proposed.json` are proposals, not current application tokens or verified contrast results. Broad visual migration uses a concrete reviewed reference and bounded work packet. Production source, tests and owner acceptance remain separate.

## Current tokens and historical references

The frontmatter describes the current workspace semantic tokens in [tokens.css](apps/web/src/ui/tokens.css), including the palette already migrated by the first-work branch. It does not claim that every production screen has completed the reference migration.

The [recovery contract](docs/design/RECOVERY.md), [earlier redesign specification](docs/design/REDESIGN.md), [interactive reference](docs/design/prototype/index.html) and [implementation record](docs/design/IMPLEMENTATION.md) preserve previous targets, synthetic examples and source-bound evidence. The owner-authorized new program supersedes their recovery-only visual freeze for assigned redesign work. It does not erase historical acceptance or authorize each implementation agent to invent a different design direction.

## Product direction

Design a professional workspace for directing a team, following durable work and reviewing useful outputs. Let Assistant help define and refine that work. Make the relationship between a request, accountable owner, plan, output, evidence and next decision visible.

For substantial changes, carry the same scenario through `agentic-ux-journey`, `agentic-ui-build` and `agentic-ui-review`. State the operator's job and observable outcome before selecting a layout. Evaluate visual quality and task completion separately.

## Screen priorities

| Surface | Primary job | Information that should lead |
| --- | --- | --- |
| Home | Start useful work or resume it | Relevant next action, decisions and current work; contextual readiness |
| Assistant | Define a request and inspect a proposal | Recipient/mode, request and sources, proposed work, next action |
| Work | Find and act on a work item | Scannable title, owner, precise state and essential context |
| Mission | Coordinate work and inspect its result | Outcome, current plan or deliverable, responsible roles and next decision |
| Inbox | Make a scoped decision | Target, exact revision, evidence and effect of the available action |
| Team | Understand and prepare specialists | Role, capabilities, action-specific readiness and related work |
| Knowledge | Find and inspect supporting material | Source, revision, access scope and relevant content |
| Settings | Configure what a task needs | Purpose-based groups and identifiable readiness gaps |

## Stable contracts and flexible presentation

Preserve server authorization, identity and scope, direct links, browser history, artifact revisions, privacy boundaries and execution semantics. Keep manual work usable without model configuration when the operation does not require it. A Project or Goal must not become mandatory unless the underlying operation requires it.

Presentation is replaceable: navigation geometry, page composition, panels, form layout, typography and control emphasis may be substantially redesigned. Reuse an existing pattern when it supports the user job. Do not reproduce an awkward interaction solely because nearby screens already use it.

## Visual and interaction rules

- Use production semantic tokens and shared components. Introduce proposed palette or sizing changes through a deliberate token migration; update this guide when those values change.
- Use a clear page background, primary work surface and restrained raised surface. Group related information with spacing and headings before adding more bordered containers.
- Use a consistent action hierarchy. Give the current decision one prominent action; keep alternatives and cancel nearby with lower emphasis. A navigation selection, a link and an execution action have different visual roles.
- Use a readable type scale and enough room for actual content. Give prose and forms a bounded reading width; let queues, boards and evidence comparisons use available space. Preserve a useful work area on laptop screens when secondary panes collapse.
- Use the shared Inter and Vazirmatn stack. Reserve monospace for revisions, commands and technical identifiers. Apply `dir="auto"` to user-authored content and `bdi` to mixed-direction identifiers when needed.
- Make state visible near the action that changes it. Prevent duplicate pending submissions, retain entered work after failure and restore focus and queue context after detail views.
- Use motion to explain real transitions, with reduced-motion support. Show recorded activity with its scope; do not create decorative live agents, invented progress or unsupported completion estimates.

## State and content contracts

Use concise English for interface copy and preserve the language of workspace content. Name the action's result, such as **Save completion report**, **Approve plan** or **Review draft**, according to the actual endpoint and decision.

Keep task progress, Agent Run state, review decisions, QA and external effects distinct. Use the precedence and mappings in [taskStatus.ts](apps/web/src/taskStatus.ts) and [workBoard.ts](apps/web/src/workBoard.ts); see the [state contract](docs/design/REDESIGN.md#state-and-evidence-contract) for presentation requirements. Reporting completion or reviewing advice must not look like independent QA acceptance or release authorization.

Give empty, no-results, loading, stale, forbidden, failed and unknown states different messages and appropriate available actions. Explain the missing prerequisite by name and link to its configuration when the operator has access. Keep unavailable planned capabilities distinguishable from usable tools.

## Production implementation references

- [Primitives.tsx](apps/web/src/ui/Primitives.tsx): shared buttons, badges, panels, notices, forms, dialogs and drawers. Extend these rather than creating a second UI system.
- [Access.tsx](apps/web/src/Access.tsx): permission-aware controls; retain server authorization.
- [workspaceNavigation.ts](apps/web/src/workspaceNavigation.ts) and [routes.ts](apps/web/src/routes.ts): route and workspace semantics, even when presentation changes.
- `/__design/components` and [ComponentSheet.tsx](apps/web/src/ui/ComponentSheet.tsx): component states. Use real journeys as well as the sheet.

## Verification

Verify the normal entry path and its reachable exceptions with synthetic records. For a broad redesign, compare populated Home, Work and Mission screens at the same viewport and state. Check keyboard use, focus return, narrow layout, both themes and long content as relevant. Record which results come from static inspection, browser observation, service acceptance or actual user research. The reference prototype is design evidence, not proof that production behavior has changed.


## Historical measured semantic contrast

These measurements describe the recorded existing palette and evidence, not the new proposed token values. Codex must measure the exact implemented pairs after any migration.

The shared semantic tokens are paired with `light-dark()` values in `apps/web/src/ui/tokens.css`. The WCAG 2.2 relative-luminance calculation is enforced by `apps/web/tests/appearance.test.mjs`; normal text/status labels target at least 4.5:1. The current source values measure:

| Pair | Light | Dark |
| --- | ---: | ---: |
| Body text / page | 13.93:1 | 15.88:1 |
| Muted text / page | 5.46:1 | 8.58:1 |
| Accent / surface | 6.61:1 | 11.68:1 |
| White / primary action | 7.11:1 | 6.50:1 |
| Lead-action label / lead action | 7.11:1 | 9.84:1 |
| Navigation ink / navigation background | 14.63:1 | 16.46:1 |
| Navigation muted / navigation background | 9.36:1 | 10.52:1 |

Semantic success, warning, danger, info, orange and research colors also pass 4.5:1 against the page surface in both themes. Borders and focus indicators are separate non-text contrast requirements; passing text contrast does not replace keyboard, focus-visible, zoom or visual-state review.

The synthetic component sheet is available at `/__design/components`. It demonstrates shared primitives, empty/loading/error states, task dependency maps, and mixed-direction content without reading workspace data or performing mutations. The browser matrix captures it in both themes and tests a 200% zoom layout.

