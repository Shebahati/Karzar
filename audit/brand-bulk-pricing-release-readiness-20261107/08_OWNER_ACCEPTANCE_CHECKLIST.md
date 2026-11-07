# 08 — Owner acceptance checklist (PR #586 + admin deploy)

## Merge gate (`APPROVE_PR586_MERGE`)

- [ ] Final HEAD SHA attested on GitHub matches approval
- [ ] All **required** GitHub Actions checks **SUCCESS** on that SHA
- [ ] PR scope reviewed (brand bulk pricing + audit + admin-only deploy script only)
- [ ] Draft PR ready to undraft and merge (no force-push)

## CI evidence (attest on merge SHA)

- [ ] Backend CI: lint, aods, test (incl. `test_brand_bulk_pricing_postgres_concurrency.py` ×12 in CI disposable PG)
- [ ] Frontend CI: `admin-panel` build, `admin-panel-e2e`
- [ ] Coverage ≥ 68% on backend test job

## Build

- [ ] Admin `npm ci` + `npm run build` reproducible (lockfile)

## Production identity (pre-deploy)

- [ ] Hostname / VPS identity confirmed
- [ ] PostgreSQL system identifier = `7664189378775347234`
- [ ] DB name acknowledged as production data (`karzar_staging`)
- [ ] Alembic head matches expectation (readonly)
- [ ] Runtime `BRAND_BULK_PRICE_APPLY_ENABLED` verified **false** (not source default alone)

## Product policy

- [ ] **Percent-only** UI/API for this release; fixed amount deferred
- [ ] Scope: all **non-deleted** brand products in preview; apply only rows with valid `base_price`
- [ ] **`original_price` never auto-adjusted**; discount conflict policy accepted
- [ ] No unintended price writes during deploy/smoke

## Deploy gate (`APPROVE_ADMIN_ONLY_PRODUCTION_DEPLOY`)

- [ ] Rollback image tag/digest captured for current `karzar_admin`
- [ ] Deploy via `deploy-admin-only.sh` only (not `deploy-frontend.sh`)
- [ ] Storefront, API, Postgres, Redis remain same container IDs
- [ ] Production smoke: login + page + optional read-only preview (no confirm)

## Apply (out of scope for this mission)

- [ ] `BRAND_BULK_PRICE_APPLY_ENABLED` remains **disabled** after admin deploy
- [ ] Separate Owner decision before any apply enablement (`14_APPLY_ACTIVATION_DECISION_PACKAGE.md`)
