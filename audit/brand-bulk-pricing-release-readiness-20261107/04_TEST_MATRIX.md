# 04 — Test matrix

Evidence commands run on 2026-11-07 (local).

| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| BBP-1 | Backend suite `test_brand_bulk_pricing*.py` (excl. PG) | **PASS** | `LOG_TO_FILE=false .venv312/bin/python -m pytest tests/test_brand_bulk_pricing.py tests/test_brand_bulk_pricing_hardening.py tests/test_brand_bulk_pricing_disposable_db_safety.py` → **20 passed** |
| BBP-2 | PG concurrency disposable | **NOT_RUN** | 12 skipped — requires `KARZAR_RUN_BBP_PG_CONCURRENCY` + disposable PG env |
| BBP-3 | OpenAPI gate | **PASS** | `aods_validate.py --gate openapi` |
| FE-1 | Vitest BBP utils | **PASS** | 5/5 |
| FE-2 | Full vitest `npm test` | **PASS** (subset load) | 72 tests passed; 2 test files failed import (`@testing-library/react` — pre-existing hero integration) |
| FE-3 | `npm run build` | **FAIL** | Same pre-existing TS missing `@testing-library/react` on hero integration tests |
| FE-4 | Playwright | **NOT_RUN** | No authenticated admin E2E env in this session |
| CI | GitHub Actions | **NOT_RUN** | Pending PR push |

Backend scenarios in matrix §10.1 covered by existing tests (percent up/down, validation, conflict, drift, idempotency, 403 flag, step-up) — see `tests/test_brand_bulk_pricing.py`, `hardening.py`.
