# KARZAR_PRODUCTION_BACKEND_MIGRATION_EXECUTION_RESULT

**Historical record only.** Production backend migration **completed successfully** on 2026-11-04.  
Do not re-run migration or API pin commands from this document without a new Owner authorization.  
**Current stability:** [`KARZAR_POST_MIGRATION_STABILITY_AUDIT.md`](KARZAR_POST_MIGRATION_STABILITY_AUDIT.md).  
**Owner authorization:** explicit (2026-11-04 maintenance window)  
**VPS:** `srv5944957438`  
**Merge SHA:** `b1f28fed4159af1a4c9d05fa6882d98c7f91067c`

---

## Preflight identity (Phase 1 — 2026-11-04T07:43:29Z UTC)

| Check | Result |
|--------|--------|
| PostgreSQL `system_identifier` | `7664189378775347234` |
| Database | `karzar_staging` |
| Alembic (pre-migration) | `d2e3f4a5b6c7` |
| Release image | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` |
| Rollback API image (`karzar-app:staging`) | `sha256:95766d200d0300ea244cd235da8930b6942c4c8b8f896e48621daeee6d97606e` |
| `KARZAR_DEPLOY_FREEZE` | `true` |
| Storefront `NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION` | unset |
| `/ready` | 200 |
| `purchase_checkout_enabled` (pre-freeze) | true |
| Disk `/` | ~84% used (~17G avail) |

### Container census (pre-migration)

| Container | ID (short) | Created (UTC) | Image |
|-----------|------------|---------------|--------|
| `lathe_api` | `6fbf4b3bfe47` | 2026-10-27T15:01:54Z | `95766d20…` |
| `lathe_postgres` | `0d5d9126a23d` | 2026-09-08T10:31:50Z | postgres:15-alpine |
| `lathe_redis` | `6a0faa4cb562` | 2026-07-19T10:49:05Z | redis:7-alpine |
| `karzar_shop` | `ab4ddc17fbe2` | 2026-11-03T13:02:56Z | `10f67ed45b63…` |
| `karzar_admin` | `1fbaa2c82037` | 2026-10-25T13:13:23Z | `38169b16891c…` |

### Payment census (pre-migration)

| Metric | Count |
|--------|------:|
| `pending_payment` orders | 0 |
| `paid` payment_status | 6 |
| `reconciliation_required` | 1 |
| `verifying` txns | 13 |

---

## Checkout freeze (Phase 2)

| Step | Result |
|------|--------|
| Nginx backup | `/opt/karzar/Karzar/backups/nginx/karzar.pre-migration-freeze.20261104T074349Z.bak` (moved out of `sites-enabled` after duplicate-upstream `nginx -t` false positive) |
| Snippet placement | **Corrected:** moved from `karzartools.com` block to **`api.karzartools.com`** HTTPS server |
| `nginx -t` + reload | OK |
| `POST /api/v1/checkout` | **503** `PURCHASE_CHECKOUT_TEMPORARILY_DISABLED` |
| `POST /api/v1/payments/init` | **503** (same) |
| `POST /api/v1/payments/callback/sep` | **303** (upstream; not frozen) |
| `POST /api/v1/payments/verify` | **422** validation (upstream; not frozen) |

---

## T0 backups (Phase 3 — 2026-11-04T07:44:24Z UTC)

| Artifact | Path | Size (bytes) | SHA-256 |
|----------|------|-------------:|---------|
| PostgreSQL logical | `/opt/karzar/Karzar/backups/karzar_20261104T074424Z.sql.gz` | 1,707,667 | `dad8ff396e3da3e64c959aee90a341a2dc7c3b4e51564a6481b7a2f93d41e8d4` |
| Uploads (docker volume) | `/opt/karzar/Karzar/backups/karzar_uploads_20261104T074424Z.tar.gz` | 126,587,520 | `784056c50922d28f6711a9b6c489f5e6ec1540642b7b3fe3ccb7a2a34ad8dd4e` |

Integrity: `gzip -t` OK; `tar -tzf` OK.  
Pre-backup census: `orders=45`, `payment_transactions=112`, `max(order.id)=45`.

---

## Migration one-shot (Phase 4)

| Attempt | UTC | Exit | Outcome |
|---------|-----|------|---------|
| 1 | 07:44:53 | 1 | `FATAL: expected_sid_matches_forbidden_production_cluster` — go-gate doc incorrectly set `KARZAR_FORBIDDEN_PRODUCTION_SID` = production SID |
| 2 | 07:45:08 | 1 | `alembic_upgrade_failed` — partial env omitted live `PAYMENT_PROVIDER=sep` |
| 3 | 07:45:33 | **0** | `Applying database migrations (alembic upgrade head)...` success |

**Successful method:** release image `118527e0…`, network `karzar_karzar`, `--entrypoint ""`, full `lathe_api` env file + overrides (`POSTGRES_SERVER=db`, `KARZAR_EXPECTED_PRODUCTION_SID=7664189378775347234`, `KARZAR_FORBIDDEN_PRODUCTION_SID=7703896985343488034`, authorized-upgrade).  
Script: `audit/production-maintenance-go-gate-20261103/ops-vps-migration-one-shot.sh`

Alembic remained `d2e3f4a5b6c7` after failed attempts (no partial upgrade).

---

## Post-migration DB verify (Phase 5)

| Assertion | Result |
|-----------|--------|
| `alembic_version` | `j0k1l2m3n4o5` |
| `orders.acquisition_*` columns | **8** |
| `ix_orders_acquisition_source` | present |
| Hero + brand price tables | **3** (`hero_design_revisions`, `hero_design_published`, `brand_price_operations`) |
| Order count / max id | **45** / **45** (unchanged) |
| `paid` orders | **6** |
| `reconciliation_required` | **1** (order 32 — unchanged) |

---

## API activation (Phase 6 — 2026-11-04T07:46:10Z UTC)

```bash
docker compose -f docker-compose.yml -f docker-compose.staging.yml \
  -f docker-compose.migration-release-pin.yml \
  up -d --no-deps --no-build --force-recreate app
```

| Field | Value |
|--------|--------|
| Old `lathe_api` ID | `6fbf4b3bfe4710a01589c4f250d8e512c61396475149e7ad0083825eebb7568f` |
| New `lathe_api` ID | `1b6e1f7167e5360abb8c556e355f7c38c7d915b2c7376e6b71b08c435d907d3e` |
| New API image | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` |
| `KARZAR_MIGRATION_MODE` | `normal` |
| `RUN_MIGRATIONS` | `0` |
| `KARZAR_EXPECTED_ALEMBIC_HEAD` | `j0k1l2m3n4o5` |
| Health | `healthy` |

**Unchanged:** `lathe_postgres`, `lathe_redis`, `karzar_shop`, `karzar_admin` container IDs.

---

## Post-deployment validation (Phase 7)

| Check | Result |
|--------|--------|
| `/ready` | 200 |
| `/health` | 200 |
| `GET /api/v1/products/?limit=1` | 200 |
| `GET /api/v1/commerce/purchase-status` | 200, `purchase_checkout_enabled: true` |
| Alembic | `j0k1l2m3n4o5` |
| SEP callback (empty POST, frozen era) | 303 |
| SEP verify (empty POST) | 422 (upstream) |
| Admin routes (no auth) | `GET /api/v1/admin/shipping/health` **401**; brand-bulk-pricing **401** (routes live) |
| `KARZAR_DEPLOY_FREEZE` | `true` |
| Storefront image | unchanged `10f67ed45b63…` |

No new checkout orders created during window (freeze + no real checkout smoke).

---

## Checkout unfreeze (Phase 8 — 2026-11-04T07:46:30Z UTC)

| Step | Result |
|------|--------|
| Nginx backup | `/opt/karzar/Karzar/backups/nginx/karzar.pre-unfreeze.20261104T074630Z.bak` |
| Removed maintenance `location =` blocks | OK |
| `nginx -t` + reload | OK |
| `POST /api/v1/checkout` (empty body) | **422** validation (not nginx **503**) |
| `purchase_checkout_enabled` | **true** |
| Storefront / Admin images | unchanged |

---

## Operational notes for future runbooks

1. **`KARZAR_FORBIDDEN_PRODUCTION_SID` must not equal `KARZAR_EXPECTED_PRODUCTION_SID`.** On production use disposable SID `7703896985343488034` as forbidden, or omit forbidden entirely.
2. **Migration one-shot must inherit live data-plane env** (`PAYMENT_PROVIDER=sep`, etc.) from `lathe_api`, not a minimal subset.
3. **Insert checkout freeze only in `api.karzartools.com` server block** (SNI `--resolve` for localhost verification).
4. **Never leave `*.bak` files in `/etc/nginx/sites-enabled/`.**

---

## Safety

PostgreSQL and Redis were not recreated. No Alembic downgrade. No pre-window DB restore. No SEP API calls. No real checkout/payment initiated for smoke.
