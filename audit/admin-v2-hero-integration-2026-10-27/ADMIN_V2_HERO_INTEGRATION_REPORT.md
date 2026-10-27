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
| PR #563 HEAD (update after remediation push) | see `git rev-parse HEAD` on branch |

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

## Remaining verification

- Full backend pytest + coverage gate on new HEAD (post-registry fix).
- Confirm PR #563 GitHub CI all required checks green after push.
- Human merge **not** authorized in remediation scope.

## Restrictions

No merge to `main`, deploy, production migration, real BBP APPLY, Hero publish activation, or protected DB mutation.
