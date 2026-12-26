# MASTER-P07 local recovery and integrated acceptance handoff

The tested commit is `ab7220da3353e022f21704135a96cd2318265545`, tree `aecf17fcedd7e82eb0686366ec881d3b0b50d6c0`. It includes [P07 source PR #283](https://github.com/EA-Agentic/company/pull/283), [PostgreSQL fix PR #284](https://github.com/EA-Agentic/company/pull/284) at `aca78f514517a2ad4769334544dc2f40af781b24`, and the Local startup preflight. The Web source is identical to that develop baseline. The built HTML served from port 5173 matched SHA-256 `612bdac2b739f838fba50fd0a1d12cc05945f89bc6e8a99d749116afbfc7cee8`. The [exact receipts](assets/p07-local-ab7220d/results.json) separate fixture types and source binding.

## Local recovery

- The older Local API bootstrapped metadata against a mixed schema with no Alembic record. Its Work and Assistant queries independently hit missing `mission_tasks.contract_revision` and `conversations.test_agent_version`. The same authorized GETs failed direct and through the proxy. The old server supplied no request ID for those errors. See [running images, exact timestamps and frames](local-test-schema-drift.md).
- A private, schema-only copy of that old PostgreSQL database failed startup with both column names before metadata changes. No stored workspace rows, prompts, upload bytes, settings values or credentials were copied. The new startup preflight detects drift and leaves the existing database unchanged.
- A separate known-version fixture upgraded from `call_context_manifest` to `0150_retention_events`, preserved its existing synthetic workspace and exposed both new columns to healthy reads. That route depends on a known migration lineage. The original unversioned database still needs a reviewed, data-preserving remediation on a protected copy.
- The independent INTRANS failure came from role-check queries leaving a transaction open on a fresh PostgreSQL connection. PR #284 rolls back those checkout-only reads so the application can start a REPEATABLE READ summary. The fixed candidate passed the fresh physical connection and snapshot checks. It also passed 24 mixed Home-summary and Assistant-history requests through an eight-thread client with three held physical checkouts. Viewer and cross-workspace checks passed. Starting a new API instance over the same database returned the same task and conversation identifiers.
- Port 5173 now serves the rebuilt P07 preview with disposable migrated PostgreSQL and a restricted API role. Use the directory to open **P07 Preview Workshop** or **P07 Empty Preview**. The previously installed Web container is stopped and retained to release the port. The old API, original database and volumes were left in place. The frame and screenshot evidence refers to the preview and synthetic data only. Restoring the previous screen is a reversible port switch: stop the identified preview process and start the retained `agentic-company-local-web-1` container.
- There were zero paid provider calls and zero changes to the previously recorded USD 0.019815 reservation. No database or volume from the original installation was reset or deleted.

## Executed verification

| Selection | Latest result | Scope |
| --- | --- | --- |
| PostgreSQL bootstrap, summaries, role hooks and migrated browser/authorization | 64 passed | Includes the two named read paths and real restricted PostgreSQL. |
| Old-schema copy, supported migration, concurrency, restart | 3 passed | Copy was definitions only. The versioned migration populated a separate synthetic workspace. |
| SQLite summary, task inbox, transcript and security | 66 passed | Existing read and authorization contracts. |
| Web | 147 passed and production build | Origin develop preview plus local API-only change. |
| Browser recovery and current real-API workspace journeys | 160 and 21 passed | Counts are for separate suites with intentionally overlapping flows. |
| Viewports and rendered states | 241 passed | 204 intercepted fixture observations, 36 restricted-API views and one injected Home read failure with keyboard recovery. |
| Advanced routes | 16 passed | Both themes for eight read-only area entries, including Memory, models, Access, Tools, versions and Operations. |
| True Chromium tab zoom | 12 passed | Home, Work and Assistant in both themes at 200% and 400%. Applied theme, DPR, visual viewport scale and full physical capture dimensions recorded. |
| Axe and keyboard | 32 views, 10 keyboard journeys, zero reported violations | Three color-contrast groups were inconclusive. |
| Scoped contrast follow-up | 24 passed, 4 not run | Sampled flat foreground/background pairs on Knowledge and Mission in both themes. Lowest measured ratio 5.462. Graph text selectors were absent at 390 px. |
| Supplemental browser suites | 13 passed | Agents, Studio, Skill and Memory, Knowledge, Settings, Routines, output delivery, manifests, registry, Protocol Studio and evaluation. Tests used intercepted or disposable synthetic fixtures documented per suite. |

Retained failures: the first PostgreSQL combined invocation passed 63 and failed one SQLite test because the runner inherited PostgreSQL's global bootstrap-disabled setting. The isolated rerun used the normal SQLite bootstrap default. Browser checks against the first preview launch failed at transport startup because the host runner stopped its child process. The detached preview and all HTTP checks passed on retry. The initial 400% browser probe compared Chromium's floating-point zoom return by exact equality. Its corrected diagnostic verifies the measured ratio within a numerical tolerance and still checks actual DPR, visual scale and overflow. The first screenshot API captured only a CSS-sized part of each zoomed viewport. The full physical-frame captures replaced those files in the follow-up evidence commit. No source assertion or approval rule was relaxed.

## Design gates in dependency order

[All 64 card and 12 gate dispositions](assets/p07-local-ab7220d/design-dispositions.json) retain each catalog criterion and failure case. The 64 source references are ancestors of the candidate. Scoped evidence covered part of 34 cards. The other 30 have no criterion-level execution recorded in this pass. **No design card is accepted.**

DSN-G00 is blocked on the concrete owner reference decision for this P07 candidate. Earlier provisional Work acceptance and the implementation reference do not supply that decision. DSN-G01 through DSN-G11 were evaluated in order and each recorded its unsatisfied prerequisites. Independently executable checks ran and retain their results without crediting blocked gates. **No design gate is accepted.** The original 171-card acceptance ledger was preserved.

Remaining evidence and development boundaries include the original unversioned data migration, contrast beyond the sampled text pairs, independent assistive-technology and representative-user sessions, the exact owner decision, and journeys requiring live provider, trusted runner, real identity or other external fixtures. The 34 partial dispositions identify the tested part and preserve the unexecuted requirements. No product-wide accessibility, upstream interoperability or visual acceptance is claimed.

## Hosted CI observations

The [initial PR #285 CI run](https://github.com/EA-Agentic/company/actions/runs/51972394843) passed Web tests/build and isolated private-server recovery. The [clean Local installation job](https://github.com/EA-Agentic/company/actions/runs/51972394843/job/160690045534) failed while retrieving the pinned Python and Node manifests from Public ECR with HTTP 429. The [isolated PostgreSQL process-roles job](https://github.com/EA-Agentic/company/actions/runs/51972394843/job/160690045349) stopped when the Docker registry returned `toomanyrequests: Data limit exceeded`. Neither result establishes a failure of the startup or role test assertions. Local PostgreSQL results are listed separately above.

## Capture index

- Restricted service [populated Home](assets/p07-local-ab7220d/screenshots/service-populated-overview-dark-1366.png), [populated Assistant](assets/p07-local-ab7220d/screenshots/service-populated-assistant-light-390.png), [populated Work](assets/p07-local-ab7220d/screenshots/service-populated-tasks-dark-390.png), [empty Home](assets/p07-local-ab7220d/screenshots/service-empty-overview-light-390.png), [injected read failure](assets/p07-local-ab7220d/screenshots/injected-home-read-error.png).
- [True 400% Work](assets/p07-local-ab7220d/screenshots/zoom-tasks-dark-400.png), [configuration versions](assets/p07-local-ab7220d/screenshots/advanced-s22-dark.png), [component sheet](assets/p07-local-ab7220d/screenshots/recovery-component-sheet-dark-1366x768.png).
- [Supplemental suite receipts and 12 screenshot links](assets/p07-local-ab7220d/supplemental-browser.json), [scoped contrast samples](assets/p07-local-ab7220d/contrast-probe.json).
- [Screen matrix and capture hashes](assets/p07-local-ab7220d/screen-matrix.json), [advanced entries](assets/p07-local-ab7220d/advanced-screens.json), [zoom](assets/p07-local-ab7220d/actual-zoom.json), [accessibility](assets/p07-local-ab7220d/accessibility.json), [commands](assets/p07-local-ab7220d/commands.txt). Capture classes distinguish fixture-intercepted observations, actual isolated service reads and simulated HTTP failure.

The production service and main were outside this work. The proposed startup fix and exact evidence are for review on develop.
