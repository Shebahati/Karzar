# Admin V2 + Hero Studio integration report (PR #563)

**Authorization:** `OWNER_ADMIN_V2_HERO_INTEGRATION_IMPLEMENTATION_AUTHORIZED`  
**Remediation:** `OWNER_ADMIN_V2_HERO_PR563_REMEDIATION_AUTHORIZED`  
**Draft PR:** https://github.com/Shebahati/Karzar/pull/563  
**Branch:** `chore/admin-v2-hero-integration-verify`

## Identity

| Ref | SHA |
|-----|-----|
| Original integration base (Hero main) | `08cc62a3aa23a9e38800af65cc4d6001a85ac35a` |
| Current `origin/main` (includes #562 catalog pagination) | `d0db312cd0db8bd320d54e53c32119a1e733c972` |
| PR #563 remediation HEAD | `dbf0fc2d5d02752c719ded219ee04dbb09a08e19` |
| PR #563 tree | `e153be3796cad0d0cbec35aaca83b8b40a25484e` |

## Integration scope

- Merge #559 (`16329bf`) onto Hero main; Alembic merge **`h8i9j0k1l2m3`** (`f2a3b4c5d6e7` + `f6e5d4c3b2a1`).
- **#562** merged via `origin/main` — catalog pagination integrity, products without images, placeholder behavior + regression tests preserved.
- Admin V2: fulfillment tracking code, attribution, dark mode (+ mobile Playwright), brand bulk pricing (preview only; APPLY disabled).

## CI findings (pre-remediation, `caa0bf1b`)

| Job | Run | Result | Notes |
|-----|-----|--------|-------|
| Backend CI | `40524211379` | **fail** | AODS `registry` + `tests/test_aods_registry_no_on_main.py` — unregistered `ADMIN_V2_HERO_INTEGRATION_REPORT.md`; pytest stopped early (~36.6% coverage artifact) |
| Backend lint | same workflow | **pass** | |
| AODS fast gates (workflow) | same | **fail** | registry only |
| Frontend CI | `40524211428` | **pass** | storefront, admin-panel, e2e jobs per owner attestation |
| Workflow lint | `40524211428` | **pass** | |

**Remediation:** register report as `ADMIN-V2-HERO-INTEGRATION-REPORT-20261027` in `aods/registry/document-registry.yaml` (EVIDENCE, R-DOC-ARCH).

## AODS (post-remediation, local)

```
python3 aods/tools/aods_validate.py --gate registry --gate links --gate naming --gate ingestion-boundary
→ PASS (307 registry paths)
```

## PostgreSQL migration evidence

1. **GitHub CI fresh database:** `alembic upgrade head` through **`h8i9j0k1l2m3`** (Backend run `40524211379`, migrations step succeeded before test abort).
2. **Hero-existing path (local disposable):** `PR563_MIGRATION_REHEARSAL_EVIDENCE.txt` — upgrade to `f2a3b4c5d6e7`, then to `h8i9j0k1l2m3`; R0 etag and draft `lock_version=1` preserved; BBP + attribution schema present; repeat upgrade no-op.

**Not used:** production CR-011, catalog staging, scratch, Gate F.

## Feature flags / versions

| Setting | Default |
|---------|---------|
| `HERO_STUDIO_API_PUBLISH` | **False** |
| `BRAND_BULK_PRICE_APPLY_ENABLED` | **False** |
| Storefront Hero API-read | no dedicated enable flag in config; publish path remains gated by `HERO_STUDIO_API_PUBLISH` |
| Next.js (Storefront + Admin) | **16.4.3** |

## CI after remediation push (`dbf0fc2d`)

| Check | Run | Result |
|-------|-----|--------|
| AODS fast gates | `40526704826` | **pass** |
| Backend lint | same | **pass** |
| Backend test + coverage | job `122268337232` | **fail (canceled)** — 25m job timeout; not registry-related |
| Frontend (storefront, admin, e2e) | `40526704384` | **pass** |
| Workflow lint / scope gate | `40526704294`, `40526704309` | **pass** |

## Remaining verification

- Backend CI **test** job on `dbf0fc2d`: canceled at workflow timeout while pytest still running — re-run or investigate stall (no merge authorized here).

## BBP concurrency hang remediation (2026-10-28)

- **Root cause:** apply holds `brands` `FOR UPDATE` while race harness waited on competitor insert that needs FK `KEY SHARE` on the same row → deadlock before `test_concurrent_product_insert_*`.
- **Fix:** Test A (post-confirm insert drift) + Test B (insert serialized after apply); bounded waits in `bbp_apply_race_harness.py`. Production `FOR UPDATE` unchanged.
- **Evidence:** `PR563_BBP_CONCURRENCY_HANG_REMEDIATION.md` (AODS registered).
- **CI on `8bdc0e84`:** all 12 PG concurrency tests passed (run `40657141691`); job failed later on security + unrelated coverage artifact.

## Final CI blockers on `8bdc0e84` (remediated)

| Blocker | Run | Fix |
|---------|-----|-----|
| `test_inferred_live_rejects_mock_payment` | Backend `40657141691` | Clear inherited `KARZAR_DATA_PLANE` in inferred-live Settings tests |
| Hero E2E 390×844 margin 0px | Frontend `40657141678` | Scope hero by slide heading; hide parked strip copy; poll stable inset |

See `PR563_FINAL_CI_BLOCKER_REMEDIATION.md` (AODS registered).

## Restrictions

No merge to `main`, deploy, production migration, real BBP APPLY, Hero publish activation, or protected DB mutation.
