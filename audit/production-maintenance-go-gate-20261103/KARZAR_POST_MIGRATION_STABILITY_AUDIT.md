# KARZAR_POST_MIGRATION_STABILITY_AUDIT

**Verdict:** `KARZAR_POST_MIGRATION_STABILITY_VERIFIED`  
**Mode:** read-only (2026-11-04T07:50:04Z UTC on `srv5944957438`)  
**Cutover reference:** API `lathe_api` started 2026-11-04T07:46:13Z UTC (release image pin)

---

## Identity

| # | Check | Expected | Observed |
|---|--------|----------|----------|
| 1 | PostgreSQL SID | `7664189378775347234` | **match** |
| 2 | Alembic head | `j0k1l2m3n4o5` | **match** |
| 3 | Running API image | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` | **match** (`lathe_api` container `1b6e1f7167e5…`) |

---

## API runtime (since cutover)

| Signal | Result |
|--------|--------|
| `RestartCount` | **0** |
| Health | **healthy** |
| Application `Traceback` / non-uvicorn `ERROR` | **none** in logs since cutover |
| Access log HTTP 5xx | **none** in tail scan since cutover |

---

## Public GET smoke

| Endpoint | HTTP |
|----------|-----:|
| `/ready` | 200 |
| `/health` | 200 |
| `/api/v1/products/?limit=1` | 200 |
| `/api/v1/commerce/purchase-status` | 200 (`purchase_checkout_enabled: true`) |

---

## Nginx checkout freeze

| Check | Result |
|--------|--------|
| `karzar-maintenance-checkout-freeze` in live config | **0** occurrences |
| `nginx -T` grep | **0** |

---

## Order / payment census vs T0 (2026-11-04T07:44:24Z backup window)

| Metric | T0 (pre-migration) | Now | Delta |
|--------|-------------------:|----:|-------|
| Total orders | 45 | 45 | 0 |
| `max(order.id)` | 45 | 45 | 0 |
| `payment_status=paid` | 6 | 6 | 0 |
| `payment_status=reconciliation_required` | 1 | 1 | 0 |
| `status=pending_payment` | 0 | 0 | 0 |
| `payment_transactions` total | 112 | 112 | 0 |
| Ledger `status=verifying` (historical rows) | 13 | 13 | 0 |

**Since API cutover (≥ 07:46:11Z):** new SEP transactions **0**; new `payment_last_error` on orders **0**.

No unexplained drift; unfreeze at 07:46:30Z predates this audit with no new orders in the ~4-minute window.

---

## Dependency containers (unchanged except expected API recreate)

| Container | ID | Matches pre-migration census |
|-----------|-----|------------------------------|
| `lathe_postgres` | `0d5d9126a23d…` | **yes** |
| `lathe_redis` | `6a0faa4cb562…` | **yes** |
| `karzar_shop` | `ab4ddc17fbe2…` | **yes** |
| `karzar_admin` | `1fbaa2c82037…` | **yes** |
| `lathe_api` | `1b6e1f7167e5…` | **expected change** (post-migration pin) |

---

## Policy flags

| Flag | Value |
|------|--------|
| `KARZAR_DEPLOY_FREEZE` (API) | **true** |
| Storefront `NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION` | **unset** (attribution disabled) |

---

## Database health

| Metric | Value |
|--------|------:|
| Backends on `karzar_staging` | 9 |
| Ungranted locks | **0** |
| `ExclusiveLock` during audit query | 1 (self-query; no blocking) |

---

## T0 backups (maintenance window)

| File | Present | SHA-256 | Integrity |
|------|---------|---------|-----------|
| `karzar_20261104T074424Z.sql.gz` | yes | `dad8ff396e3da3e64c959aee90a341a2dc7c3b4e51564a6481b7a2f93d41e8d4` | `gzip -t` OK |
| `karzar_uploads_20261104T074424Z.tar.gz` | yes | `784056c50922d28f6711a9b6c489f5e6ec1540642b7b3fe3ccb7a2a34ad8dd4e` | `tar -tzf` OK |

---

## Recommended corrective action (documentation only)

Three runbook defects from the 2026-11-04 execution are addressed in this PR (documentation only; production already migrated).

See [`RUNBOOK_DEFECTS_CORRECTED.md`](RUNBOOK_DEFECTS_CORRECTED.md) and [`KARZAR_BACKEND_PRODUCTION_MAINTENANCE_GO_GATE.md`](KARZAR_BACKEND_PRODUCTION_MAINTENANCE_GO_GATE.md) Task 4 (future maintenance).
