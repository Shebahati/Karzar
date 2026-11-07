# 04 — Test matrix (verified 2026-11-07, post–CI remediation)

| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| AODS-REG | `test_registered_markdown_passes_without_on_main` | **PASS** | Registry rows for 9 audit `.md` files; `09_OWNER_HANDOFF.md` (renamed from reserved `FINAL`) |
| AODS-NAMING | `--gate naming` | **PASS** | 3106 checked |
| BBP-BE | `test_brand_bulk_pricing*.py` (non-PG) | **PASS** | 20 passed (`LOG_TO_FILE=false`, Python 3.12 venv) |
| BBP-PG | `test_brand_bulk_pricing_postgres_concurrency.py` | **NOT_RUN** | Disposable sentinels + CI postgres credentials not configured on this host (local :5432 is not verified disposable) |
| FE-UTIL | `brand-bulk-pricing-utils.test.ts` | **PASS** | 16 tests (percent norm, stale generation, CSV injection, money) |
| FE-ALL | `npm test` (admin-panel, after `npm ci`) | **PASS** | 25 files, 93 tests |
| FE-TC | `npm run typecheck` | **PASS** | |
| FE-LINT | `npm run lint` | **PASS** | 0 errors (warnings only, baseline) |
| FE-BUILD | `npm run build` | **PASS** | Next.js 16.4 production build completed |
| FE-E2E | Playwright BBP | **NOT_RUN** | No dedicated BBP Playwright spec in repo |
| CI-HIST | Run `42379857975` (pre-fix) | **FAIL** | Registry unclassified audit md + naming `FINAL_HANDOFF` |
| CI-NEW | Post-push on PR #586 | *pending capture after push* | |

**Note:** Prior handoff stating admin build blocked by missing `@testing-library/react` was **incorrect** for a clean tree — package is in `devDependencies`; failure was unresolved `node_modules` / no `npm ci`.
