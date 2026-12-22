<img src="docs/assets/cover.png" alt="Agentic Company · local alpha" width="100%" />

[Interface walkthrough and desktop/mobile captures](docs/design/next/P07-IMPLEMENTATION.md#interface-walkthrough) · develop preview with synthetic records.

# Delegate a task. Review the evidence.

**Agentic Company** is a self-hosted workspace where people and AI agents share tasks, record what they did and review the result.

**[Run locally](#quickstart)** · [Sample video](docs/assets/workshop-demo.mp4) · [Architecture](#architecture) · [Roadmap](#roadmap)

**Alpha** · Designed for one trusted local operator. You are reading the active development branch. [Read the deployment limits](docs/PUBLIC_READINESS.md).

## From assignment to review

A teammate asks for release notes. Before writing them, someone needs to check the preview. Here’s how to keep the result traceable from the first assignment to the final draft.

- **Define the work.** Put the expected result in a task. Make the release notes depend on the check.
- **Record the observation.** Keep the HTTP status, response and time with the task. For agent work, inspect the run and its outputs.
- **Review the claim.** A healthy API tells you the endpoint responded. Database, worker and model health each need their own checks.

<img src="docs/assets/workshop-board.webp" alt="Workshop board with an invitation review ready to start and the final draft waiting on that review" width="100%" />

*Earlier local demo · The final invitation waits for the review on the left.* [Mobile view](docs/assets/workshop-mobile.webp)

## Quickstart

The local demo gives you two linked tasks and a saved draft. It uses fictional data and runs without a model key. You perform the sample review yourself.

Prerequisites: Linux x86-64, Git, Docker Engine with Compose 2.24+, Python 3.12+ and Make.

```bash
git clone https://github.com/EA-Agentic/company.git
cd company
git switch develop
make local-init
make local-doctor
make local-up
make local-smoke
python3 scripts/demo_workspace.py
```

Open **Sample tasks** and choose **Review the workshop invitation**. Start manual work, record the agenda and unresolved questions, then report the review. **Prepare the final workshop invitation** should now be ready to start.

### Verify a software preview

```bash
python3 scripts/demo_workspace.py --scenario software
```

Open **Release checklist** and run the health check it provides. Record the observed result in **Verify the preview health endpoint**. If it fails, leave the task open. Otherwise, write release notes that cite the check.

**Repeat the demo.** Running the seed again preserves completed work and the saved invitation. Stop the stack with `make local-down`. Your local data stays in place.

[Walkthrough](docs/WORKSPACE.md) · [Model setup](docs/MODEL_CONNECTIONS.md) · [Troubleshooting](docs/DEPLOYMENT.md)

## Architecture

The React client sends work to the FastAPI application. Company checks scope, keeps state in PostgreSQL and assigns background work to workers. Configured models provide inference. Company retains responsibility for permissions and review.

<img src="docs/assets/map.svg" alt="React submits a task to FastAPI. PostgreSQL holds the queue and results. A worker calls the model and the reviewer sees its output in React." width="100%" />

[Native architecture](docs/ARCHITECTURE.md) · [Execution checks](https://github.com/EA-Agentic/company/blob/develop/docs/plan/EXECUTION_ASSURANCE.md) · [Architecture atlas](https://github.com/EA-Agentic/company/blob/develop/docs/plan/ecosystem/branding/ATLAS.md)

### Who controls an action?

A model can propose a tool call. Company checks the caller’s permissions and the task scope. When reviewing the result, inspect the artifact or receipt for the specific action. If delivery is uncertain, check the destination before retrying.

## Capabilities

- **Organize work** — Workspaces, Projects, Goals, Tasks, dependencies, Missions and Agent profiles.
- **Delegate and inspect** — Configured model-backed replies, consultations, scoped native execution and Run inspection.
- **Keep context traceable** — Versioned knowledge and Skills, scoped retrieval and provenance; broader Memory remains planned.
- **Govern changes** — Native workspace roles, scope, approvals, audit, model profiles and budget/usage records. Experimental OIDC profile; external policy is planned.
- **Connect tools** — Operator-approved MCP catalog discovery, bounded argument-free remote reads and grant-scoped inbound JSON paths in development; broader MCP/A2A/ACP remains staged.
- **Integrated verification** — Check the [current exact-source evidence](docs/acceptance/post-272-d37498b.md) for verified behavior, acceptance and remaining gates.
- **Review evidence** — Artifacts, reports and effect-specific review. A completed Task is not proof of accepted delivery.

[Exact capability inventory](docs/FEATURES.md) · [Acceptance records](https://github.com/EA-Agentic/company/tree/develop/docs/acceptance) · [Public readiness](docs/PUBLIC_READINESS.md)

## Roadmap

The first priority is verifying the core workflow on a single candidate. The [171 original tasks](https://github.com/EA-Agentic/company/blob/develop/docs/plan/PROGRAM_ROADMAP.md) track that effort. The [master plan](https://github.com/EA-Agentic/company/blob/develop/docs/plan/master/ROADMAP.md) groups later work by dependency. Some groups can overlap. Release dates remain open.

<img src="docs/assets/plan.svg" alt="P00 — Verify the core — Review each task on one build. P01–03 — Coordinate agents — Trace memory and delegated work. P04–06 — Automate workflows — Inspect tool runs and model choices. P07–08 — Connect conversations — Follow a message into a task. P09 — Define the SDK — Check a module’s permissions. P10–11 — Build Workrooms — Reuse a module across layouts." width="100%" />

### What would a Workroom look like?

A proposed **WebOps Workroom** could bring a site checklist, a content draft and a review queue into one view. A second team could reuse the review module without adopting the rest of that view. Publishing a layout would grant no extra permission to change a site.

The Builder and reusable modules are planned. [Workroom design](https://github.com/EA-Agentic/company/blob/develop/docs/plan/master/WORKROOMS.md) · [Illustrated examples](https://github.com/EA-Agentic/company/blob/develop/docs/plan/ecosystem/branding/FEATURE_ILLUSTRATIONS.md) · [Native memory](https://github.com/EA-Agentic/company/blob/develop/docs/plan/memory/README.md)

## Ecosystem

Company runs independently. [AI Gateway](https://github.com/EA-Agentic/gateway), [Security Fabric](https://github.com/EA-Agentic/security-fabric), [Context Engine](https://github.com/EA-Agentic/context-engine) and [Model Engine](https://github.com/EA-Agentic/model-engine) are proposals. [Platform](https://github.com/EA-Agentic/platform) documents their interfaces.

## Documentation

- **Start:** [Deployment](docs/DEPLOYMENT.md), [Workspace](docs/WORKSPACE.md), [Public readiness](docs/PUBLIC_READINESS.md)
- **Configure:** [Models](docs/MODEL_CONNECTIONS.md), [MCP catalog](docs/MCP_CATALOG.md), [Scoped MCP read](docs/MCP_READ_OPERATION.md)
- **Operate and secure:** [Operations](docs/OPERATIONS.md), [Security](SECURITY.md), [Governance](https://github.com/EA-Agentic/company/blob/develop/docs/plan/master/GOVERNANCE.md)
- **Develop:** [Repository guide](AGENTS.md), [Changelog](CHANGELOG.md), [Releasing](docs/RELEASING.md)
- **Explore evidence and plans:** [Architecture atlas](https://github.com/EA-Agentic/company/blob/develop/docs/plan/ecosystem/branding/ATLAS.md), [Positioning](https://github.com/EA-Agentic/company/blob/develop/docs/plan/ecosystem/branding/POSITIONING.md), [Project readiness dossier](https://github.com/EA-Agentic/company/blob/develop/docs/plan/funding/READINESS.md)
- **Earlier detailed overview:** [Previous README snapshot](https://github.com/EA-Agentic/company/blob/451bb4567b1882a1f7cbc7028f487287c6e0c92b/README.md)

## Contributing

Try the local workshop and report the first step that behaves differently from the walkthrough. Include the branch, commit, expected result and a redacted log. For a model compatibility report, include the provider and model identifier.

[Contribution guide](CONTRIBUTING.md) · [Report an issue](https://github.com/EA-Agentic/company/issues) · [Security policy](SECURITY.md)

We welcome technical feedback and collaboration in AI infrastructure and open-source research. No provider sponsorship, funding, partnership or production readiness is claimed. Keep credentials and private deployment data out of public issues.

## License

[Apache License 2.0](LICENSE) · [NOTICE](NOTICE)
