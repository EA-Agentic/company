# M4 verification · 20 December 2026

[Integrated 5a0db1a verification](integrated-5a0db1a.md) reran offline Workbench and restricted PostgreSQL. The CAP-03 namespace preflight blocked isolated Chromium. A-12 remains dependency-blocked.

[Source PR #266](https://github.com/EA-Agentic/company/pull/266) · [Case mapping](m4-automation.md) · [Hosted run](https://github.com/EA-Agentic/company/actions/runs/50584359064) · [Machine-readable results](assets/m4-d7b60490/tests.json)

M4 has **12/15 (80.0%)** accepted. The accepted cards are AUTO-01, AUTO-02, AUTO-03, AUTO-04, AUTO-05, AUTO-06, CAP-01, CAP-02, CAP-04, TOOL-03, TOOL-04, TOOL-05. GATE-04 depends on GATE-03, CTX-02 and CTX-04. GATE-02 is still owned by the separate Local acceptance branch.

The [source checkout](https://github.com/EA-Agentic/company/commit/d7b604902ebe5e71233d19e2533ab7656a35961d) was `d7b604902ebe5e71233d19e2533ab7656a35961d`, tree `693546fb7ab5791375e6fb06e54f5f6ce1ac43f1`. The [hosted merge candidate](https://github.com/EA-Agentic/company/commit/6ca4d1689a2511439a0e257014bfc17ae02b4139) had the same tree. All selections in this table passed without skips. The figures count executions per selection. Shared cases are not additional unique tests.

| Selection | Passed | Boundary |
| --- | ---: | --- |
| Routine and Goal API | 24 | SQLite, synthetic identities, fixed schedules, process exits |
| Mission and patch API | 63 | Private candidate, held source, claim and QA checks |
| Workbench and egress | 24 | Synthetic TLS endpoint, offline Chromium, signed fixture, PDF and DOCX parsers |
| MCP and external operations | 27 | Intercepted MCP calls and a disposable HTTPS Staging target |
| PostgreSQL 17.12 | 19 + 13 + 1 | Three disposable databases, restricted roles, migration 0148. Includes pure assertions in the suites |
| Web | 142 | TypeScript, Vite production build and [test log](assets/m4-d7b60490/web.txt) |
| Browser | 6 + 6 + 6 + 6 | Three viewport sizes in two themes. Includes review, recovery, manifest publication and the signed snapshot link |

## Evidence

- [Routine review](assets/m4-d7b60490/routines-320-dark-review.png), [attention](assets/m4-d7b60490/routines-390-light-updates.png) and [fixture summary](assets/m4-d7b60490/routines-routines.json) use intercepted requests.
- [Recorded output](assets/m4-d7b60490/output-320-light.png) and [worker receipts](assets/m4-d7b60490/output-report.json) exercise the API and worker with a deterministic provider. The Local decision is synthetic.
- [Two-file review](assets/m4-d7b60490/manifest-manifest-390-dark.png) and [browser checks](assets/m4-d7b60490/manifest.log) exercise a disposable repository and synthetic model response. Original files stayed unchanged.
- [Snapshot receipt](assets/m4-d7b60490/ui-browser-snapshot.json), [rendered fixture](assets/m4-d7b60490/ui-browser-snapshot.png) and [handoff cases](assets/m4-d7b60490/ui-handoff.json) link the normal conversation Run panel to the exact observed generation. The fixture image ID and local signing key are synthetic. A screenshot cannot certify functional behavior.
- [Exact commands](assets/m4-d7b60490/verify4.txt), [local PostgreSQL adapter](assets/m4-d7b60490/pg4.py.txt), [handoff script](assets/m4-d7b60490/test_m4_handoff.py.txt) and [documentation checks](assets/m4-d7b60490/validate4.txt) preserve the local invocation context. The adapter starts a private loopback PostgreSQL instance and delegates migrations and role creation to the repository rehearsal. CI uses its normal Docker database fixture.

## Remaining checks

CAP-03 and A-12 remain open.

The Docker browser gate has no successful isolated render receipt. CAP-03 and its dependent A-12 remain in progress. Run the existing Docker probe on a host supporting the required Chromium isolation. Preserve seccomp and no-new-privileges.

The local checks used no paid model, production account or external business effect. The PDF profile rejects glyphs unavailable in the bundled font. The report covers the bounded implementation and does not authorize release or replace human usability review.

## Docker evidence and handoff

The [restricted-role job](https://github.com/EA-Agentic/company/actions/runs/50584359064/job/156084233522) ran the two-file approval, publication and static QA flow against the disposable PostgreSQL container. The executor used the runner's private filesystem. The [Workbench job](https://github.com/EA-Agentic/company/actions/runs/50584359064/job/156084233443) ran actual terminal, outline, PDF and DOCX containers with signed result verification. Its browser image built successfully. The host denied the namespace preflight before Chromium could run. The green job covers the mandatory checks only. The broader CI API selection reported 1,445 passed and 185 skipped. Script tests reported 320 passed, one skipped and 101 passing subtests. No skipped case was counted as accepted evidence.

Run the remaining proof from a clean checkout on an authorized disposable Linux Docker host with user namespaces and the repository's API development, Playwright and web dependencies installed. The fixture uses an isolated loopback TLS origin. No model or external credential is needed. Stop on any failed prerequisite. Save the checkout SHA, tree, image ID, fixture report, screenshot, test output and host configuration without secrets. Do not approve a partial result.

```bash
set -euo pipefail
test -z "$(git status --porcelain)"
git rev-parse HEAD HEAD^{tree}
export PYTHONPATH=apps/api:apps/api/tests:scripts
export M4_SNAPSHOT_DIR="$(mktemp -d)"
image=$(sed -n 's/^ARG PYTHON_IMAGE=//p' apps/api/Dockerfile)
docker build --target browser-alpine -f docker/workbench/Dockerfile \
  --build-arg BASE_IMAGE="$image" -t m4-browser:local .
export M4_BROWSER_TEST_IMAGE="$(docker image inspect --format '{{.Id}}' m4-browser:local)"
test -n "$M4_BROWSER_TEST_IMAGE"
echo "$M4_BROWSER_TEST_IMAGE"
python -m pytest -vv apps/api/tests/test_m4_browser_snapshot.py
npm --prefix apps/web run build
: "${M4_SNAPSHOT_CHROME:?Set the path to the host Chromium executable}"
export M4_SNAPSHOT_CHROME
python -m pytest -vv scripts/smoke_m4_handoff.py
echo "$M4_SNAPSHOT_DIR"
```

The handoff test enters the private conversation through the Run details panel using the keyboard. It checks the signed generation link and the grant selector bounds at 320, 390 and 1366 pixels in both themes. Recheck the reported generation and screenshot hash before sharing a link. The original Local captures above precede the narrow selector fix. The follow-up test used a fresh synthetic identity and six new views.

Once the Docker proof is available, check CAP-03 first, then A-12. Preserve the prior denied attempt. Keep GATE-04 open until every required dependency is accepted.
