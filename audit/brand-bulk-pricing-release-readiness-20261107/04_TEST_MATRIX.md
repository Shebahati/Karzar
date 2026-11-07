# 04 — Test matrix (verified)

| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| AODS | registry + naming | **PASS** | `aods` job on CI |
| BBP-BE | Unit/hardening/safety tests | **PASS** | 20 local; full suite in CI `test` job |
| BBP-PG | `test_brand_bulk_pricing_postgres_concurrency.py` (12) | **PASS in CI** | Backend CI env: `KARZAR_RUN_BBP_PG_CONCURRENCY=1`, disposable `127.0.0.1:5432`, sentinel `karzar-ci-disposable-pg-v1` |
| FE | admin-panel build + vitest | **PASS** | CI `admin-panel`; local `npm test` 93 |
| FE-E2E | admin-panel-e2e | **PASS** | CI run `42383515173` |
| COV | Backend coverage | **PASS** | CI backend `test` job (≥68% gate on merge HEAD `b7f5001a`) |
| CI | Backend `42383515158` @ `b7f5001a` | **SUCCESS** | lint, aods, test |
| CI | Frontend `42383515173` @ `b7f5001a` | **SUCCESS** | all frontend jobs |
| PROD-PG | Tests against `karzar_staging` | **NOT RUN** | Forbidden |

**Historical failure:** run `42379857975` (registry/naming) — remediated before `b7f5001a`.
