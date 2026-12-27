# DSN-06-05 · Skill comparison · PARTIAL

27 December 2026. S17/S23, J06/J14, G06. Base 6e27e9232828d632e46852969342dbf397f9e0b6. [Source](https://github.com/EA-Agentic/company/commit/445e094f5cac6bcbd346efb8f8c628db02725582) and clean local browser checkout c861055746685c6aeb6e36c988ceb7fb86c41d83 share tree b0b4f6c753ee077bb9123c5ff9565bde2a3b1f09. Web index SHA-256 d76437d76afc29ca901bb2d7351791d1e021ec49718d9727bc01bc3ce8b6a7df.

The previous detail page iterated only returned outcomes and defaulted to two cases. It could hide absent results. The revised detail shows suite scenarios, exact available fingerprints, expected and actual decisions and the two run links. It suppresses unsupported scores and withholds staging or activation when the evidence is incomplete or inconsistent. The API still owns every decision. No backend or permission changes.

## Reproduction

Use a disposable test profile and a clean checkout. Set AGENTIC_COMPANY_TEST_PROCESS_DB_URL only to a disposable migrated PostgreSQL instance. Serve the built assets at 127.0.0.1:5187 with Vite preview. Use an installed Chromium executable and an output path outside the checkout.

```sh
(cd apps/web && npm test && npm run build)
python -m pytest -q apps/api/tests/test_skill_improvements.py apps/api/tests/test_knowledge_improvements.py apps/api/tests/test_process_improvements.py
python scripts/smoke_skill_review_browser.py --chrome "$CHROME" --base-url http://127.0.0.1:5187 --output "$OUT"
```

- Web build passed and 147 Web tests passed. API test selection first passed 18 with the PostgreSQL case skipped. The initial empty database lacked agentic_company_parent_doc_context. A fresh disposable database migrated through 0150_retention_events passed the selection with 19 passed and no skips. Only the process concurrency case required PostgreSQL.
- Chromium synthetic reads on reviews/improvements/CHANGE at 100% zoom, normal density. Each combination below covered ten states. The administrator sees a comparable pinned proposal with fingerprint and disabled staging until prerequisites are supplied. Missing results, absent checks, missing count, inconsistent checks, unknown run and incomparable evidence cannot offer staging or activation. Legacy confirmation remains separate. A stale record hides the candidate. A non-manager gets an access message. No unexpected fixture calls or writes occurred.
- [Light 390](comparison-light-390.png), [dark 390](comparison-dark-390.png), [light 1366](comparison-light-1366.png), [dark 1366](comparison-dark-1366.png). Height 844 CSS pixels. Full-page screenshots show synthetic data. Hashes are in SHA256SUMS.

## Codex Local handoff

Recheck on the merged build. Exercise the full path with real disposable service responses and a scoped administrator. Verify the baseline version, proposed instruction hash and review digest against the exact run receipts. Include revoked scope, private feedback, missing evidence, changed candidate, stale review, independent evaluation and return after rejection. Verify staging alone cannot activate a revision. Keep production, main, paid models, original volumes and prior reservations untouched. Continue the [P07 plan](../../../design/next/P07-LOCAL.md) with the actual G01 and G03 dependencies. Human assistive technology and participant evidence remain pending. No new gate or product acceptance is claimed.
