# KARZAR_BACKEND_PRODUCTION_MAINTENANCE_GO_GATE

**Role:** Pre-migration maintenance window **preflight** (2026-11-03 attestation).  
**Production state after cutover (2026-11-04):** Alembic **`j0k1l2m3n4o5`**, API image **`118527e0…`** — migration **completed**.  
**Do not** use Tasks 4–5 below to migrate or redeploy production again without a **new** Owner window and fresh identity checks.  
**Authoritative execution record:** [`KARZAR_PRODUCTION_BACKEND_MIGRATION_EXECUTION_RESULT.md`](KARZAR_PRODUCTION_BACKEND_MIGRATION_EXECUTION_RESULT.md).  
**Corrected future procedures:** [`RUNBOOK_DEFECTS_CORRECTED.md`](RUNBOOK_DEFECTS_CORRECTED.md) and hardened `ops-vps-*.sh` scripts in this directory.

**Document:** maintenance go-gate companion (historical preflight)  
**Preflight status (2026-11-03):** `READY_FOR_OWNER_EXECUTION_APPROVAL`  
**Preflight mode:** read-only production inspection  
**Attested at:** 2026-11-03 (VPS `srv5944957438`)

---

## Executive summary

| Gate | Verdict |
|------|---------|
| Live identity (DB SID, Alembic, API/DB images) | **PASS** — matches approved baseline |
| Release image on VPS | **PASS** — `118527e0…` present |
| Local logical backup integrity | **PASS** — latest `20261103` gzip/tar OK |
| Disposable migration/API evidence | **PASS** — prior `BACKEND_MERGED_IMAGE_DISPOSABLE_VERIFIED` |
| Checkout freeze design (offline `nginx -t`) | **PASS** — snippet validated, live config restored without reload |
| Production cutover execution | **NOT AUTHORIZED** — Owner gates below |

**GO for maintenance window preparation.** **NO-GO for autonomous cutover** until Owner signs steps 3–12 and external backup gates close.

---

## Task 1 — Live baseline (read-only)

### Containers

| Service | Container ID | Image | Status |
|---------|--------------|-------|--------|
| API `lathe_api` | `6fbf4b3bfe47` | `karzar-app:staging` | Up 6d (healthy) |
| PostgreSQL `lathe_postgres` | `0d5d9126a23d` | `postgres:15-alpine` | Up 2w (healthy) |
| Redis `lathe_redis` | `6a0faa4cb562` | `redis:7-alpine` | Up 2w (healthy) |
| Storefront `karzar_shop` | `ab4ddc17fbe2` | `karzar-shop:sha-b1f28fed4159af1a4c9d05fa6882d98c7f91067c` | Up ~37m at inspection |
| Admin `karzar_admin` | `1fbaa2c82037` | `karzar-admin:sha-3d21491fcfa20a2b474c7afa9a94d3f79bacf2cc` | Up 9d |

### Image IDs

| Reference | ID |
|-----------|-----|
| Live API (`karzar-app:staging`) | `sha256:95766d200d0300ea244cd235da8930b6942c4c8b8f896e48621daeee6d97606e` |
| Release candidate | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` |
| Approved merge SHA | `b1f28fed4159af1a4c9d05fa6882d98c7f91067c` |

### API readiness

| Probe | Result |
|-------|--------|
| `https://api.karzartools.com/ready` | **200** |
| `GET /api/v1/commerce/purchase-status` | `purchase_checkout_enabled: true` |
| In-container `/ready` without `Host` | 400 (expected); use `Host: api.karzartools.com` |

### Database identity

| Field | Live value | Expected | Match |
|-------|------------|----------|-------|
| `system_identifier` | `7664189378775347234` | `7664189378775347234` | **yes** |
| Database | `karzar_staging` | `karzar_staging` | **yes** |
| `alembic_version` | `d2e3f4a5b6c7` | `d2e3f4a5b6c7` | **yes** |

### Deployment freeze / checkout

| Signal | Value |
|--------|--------|
| `KARZAR_DEPLOY_FREEZE` (API) | `true` |
| `PURCHASE_CHECKOUT_ENABLED` (API) | `true` (checkout **not** frozen at app layer yet) |
| Batch01 nginx snippet | `# karzar-batch01-freeze inactive` |

### Storefront / P574 / attribution

| Check | Result |
|-------|--------|
| Runtime env `NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION` | **not set** (no attribution flag in container env) |
| Public purchase status | checkout enabled |
| **Owner note** | Storefront container recently recreated on image `sha-b1f28fed…` (same merge SHA as backend release branch). Confirm this matches intended **P574 checkout behavior** before maintenance; **do not deploy Storefront/Admin during backend migration window**. |

---

## Task 2 — Backup readiness (local VPS backups only)

| Artifact | Path | Integrity | SHA-256 | Size | mtime (UTC) |
|----------|------|-----------|---------|------|-------------|
| Latest PG logical | `/opt/karzar/Karzar/backups/karzar_20261103_031501.sql.gz` | `gzip -t` OK | `123b56052c108627c7be2e773bdac371efafc14a56cecc631778d32922a91817` | 1,769,718 B | 2026-11-03 03:15:02 |
| Latest uploads | `/opt/karzar/Karzar/backups/karzar_uploads_20261103_033001.tar.gz` | `tar -tzf` OK | `c4647e96cd0c491ee8146209d723c5f70807b48388b5519758720fe4c722837b` | 126,587,028 B | 2026-11-03 03:30:09 |

**Disk:** `/` ~83% used (~17G avail on 96G).

**ParsPack (external Owner gate):** Active paid daily VPS backup acknowledged by Owner. **No ParsPack restore to live VPS.** Isolated offsite/whole-VPS restore proof is **not attached** in this preflight. Prior disposable restore of `karzar_20261103_031501.sql.gz` proves **logical** backup recoverability only.

**T0 requirement (execution phase):** Take and verify **fresh** PG + uploads backups immediately before step 7 (migration); do not rely on 03:15 UTC copies alone if window is later.

---

## Task 3 — Payment-safe checkout freeze (plan + offline validation)

**Live nginx:** `/etc/nginx/sites-enabled/karzar` — API server proxies to `127.0.0.1:8000` with existing headers, TLS, HSTS, `client_max_body_size 12m`, batch01 include (inactive).

**Proposed snippet:** `nginx-maintenance-checkout-freeze.snippet` — exact `location =` blocks for:

- `POST` path `/api/v1/checkout` → **503** JSON `PURCHASE_CHECKOUT_TEMPORARILY_DISABLED`
- `POST` path `/api/v1/payments/init` → **503** (same)

**Placement (required):** insert only inside the **`server_name api.karzartools.com;`** HTTPS `server {}`, immediately **before** that block’s `location / {` — not the storefront `karzartools.com` server. Verify with SNI, e.g. `curl --resolve api.karzartools.com:443:127.0.0.1 …`.

**Config backup (required):** copy live config to `/opt/karzar/Karzar/backups/nginx/` — **never** leave `*.bak` files under `/etc/nginx/sites-enabled/` (duplicate `server`/`upstream` breaks `nginx -t`).

**Preserved (unchanged `location /` proxy):**

- `POST /api/v1/payments/callback/sep`
- `POST /api/v1/payments/verify`
- `GET /api/v1/payments/callback`
- Catalog, auth, shipping quotes, admin API, etc.

**Offline validation:** Patched config passed `sudo nginx -t` (`NGINX_T_FREEZE=OK`); live file restored from backup **without** `systemctl reload nginx`.

### Freeze activation (Owner, step 3)

1. Insert snippet into API HTTPS `server {}` **before** `location /`.
2. `sudo nginx -t && sudo systemctl reload nginx`.
3. Verify `POST /api/v1/checkout` and `POST /api/v1/payments/init` return **503**; SEP callback/verify still reach upstream.

### Rollback (unfreeze)

1. Remove the two `location =` blocks (or restore `/etc/nginx/sites-enabled/karzar` from maintenance backup).
2. `sudo nginx -t && sudo systemctl reload nginx`.
3. Confirm checkout/init reach API (expect **401/422** on empty body, not nginx **503**).

---

## Task 4 — Migration one-shot (FUTURE maintenance only — production already at `j0k1l2m3n4o5`)

**Preferred:** run `audit/production-maintenance-go-gate-20261103/ops-vps-migration-one-shot.sh` on the VPS (loads **full** `lathe_api` env for live data-plane validation, then applies migration overrides).

**Manual equivalent (outline only — do not paste secrets into tickets):**

```bash
RELEASE_ID="sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6"
PROD_SID="7664189378775347234"
DISP_SID="7703896985343488034"   # disposable rehearsal SID — NOT production
POSTGRES_DB="karzar_staging"
NET="karzar_karzar"              # confirm: docker inspect lathe_api → Networks

# 1) docker inspect lathe_api → env file (all vars, incl. PAYMENT_PROVIDER=sep, SEP_*)
# 2) Strip KARZAR_MIGRATION_MODE / RUN_MIGRATIONS / POSTGRES_SERVER overrides from file
# 3) Append:
#    POSTGRES_SERVER=db, POSTGRES_DB, KARZAR_EXPECTED_POSTGRES_DB,
#    KARZAR_EXPECTED_PRODUCTION_SID=$PROD_SID,
#    KARZAR_FORBIDDEN_PRODUCTION_SID=$DISP_SID,
#    KARZAR_MIGRATION_MODE=authorized-upgrade, RUN_MIGRATIONS=1,
#    KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5

docker run --rm --network "$NET" --entrypoint "" --env-file <secure-env-file> \
  "$RELEASE_ID" \
  sh -ec 'python3 /app/scripts/ops/karzar_alembic_revision_inspect.py migration-gate \
    --mode authorized-upgrade --expected j0k1l2m3n4o5 --run-migrations 1'
```

**Gate pitfalls (2026-11-04 production):**

1. **`KARZAR_FORBIDDEN_PRODUCTION_SID` must not equal `KARZAR_EXPECTED_PRODUCTION_SID`** — equal values fail with `expected_sid_matches_forbidden_production_cluster` before connect.
2. **Partial env subsets fail Alembic** — `Settings` rejects `PAYMENT_PROVIDER=mock` on the live data plane; inherit live `lathe_api` env (especially `PAYMENT_PROVIDER=sep` and SEP terminal config).

**Post-migration verify (read-only SQL):**

- `alembic_version` = `j0k1l2m3n4o5`
- `inspect-current` single head
- 8× `orders.acquisition_*` columns + `ix_orders_acquisition_source`

Never log `.env` / `docker inspect` secret values.

---

## Task 5 — API-only activation & rollback (FUTURE maintenance only — not for current production state)

**Compose override (static):** `docker-compose.migration-release-pin.yml`

```bash
cd /opt/karzar/Karzar
docker compose -f docker-compose.yml -f docker-compose.staging.yml \
  -f docker-compose.migration-release-pin.yml \
  up -d --no-deps --force-recreate app
```

- **Only** service `app` (`lathe_api`).
- **Do not** run Deploy Staging workflow.
- Entrypoint runs `KARZAR_MIGRATION_MODE=normal`, `RUN_MIGRATIONS=0`, expected head `j0k1l2m3n4o5`.

### Application rollback (schema stays expanded)

```bash
# Pin back to proven API image ID (pre-release code on expanded DB — disposable-validated)
docker compose -f docker-compose.yml -f docker-compose.staging.yml \
  -f docker-compose.image.yml \
  up -d --no-deps --force-recreate app
# docker-compose.image.yml → image: karzar-app:staging (95766d20…)
```

**Do not** Alembic downgrade production after `j0k1` migration.

---

## Task 6 — Payment/order census & stop conditions

### Read-only aggregates (live DB)

| Metric | Count |
|--------|------:|
| Orders `status=pending_payment` | 0 |
| Orders `payment_status=paid` | 6 |
| Orders `payment_status=reconciliation_required` | 1 |
| Orders `payment_status=unpaid` | 18 |
| Txn `status=verifying` | 13 |
| Txn `status=reconciliation_required` | 1 |
| Txn `status=initiated` | 42 |
| SEP txn failed/recon (24h, `gateway=sep`) | 0 at inspection |

### Stop / hold conditions (before migration)

1. **Non-zero** new checkout/init after freeze (nginx or app) — investigate leak.
2. **`verifying` + `reconciliation_required` txn growth** during drain window — pause until SEP/reconcile stable or Owner accepts risk.
3. **Migration gate** any `FATAL:` — abort; do not activate new API.
4. **Post-migration head ≠ j0k1l2m3n4o5** or acquisition column/index mismatch — abort activation.
5. **API smoke failure** after pin — rollback app image to `95766d20…`; keep freeze until healthy.
6. **Database locks / migration timeout** — stop; restore from T0 backup per runbook (Owner).

### Maintenance sequence (plan only)

1. External GO gates + written Owner authorization  
2. Identity + release image ID re-check  
3. Nginx checkout/init freeze  
4. Drain in-flight init (monitor verifying txns)  
5. Fresh backups + checksum record  
6. Payment/order census snapshot  
7. Migration one-shot  
8. Schema verification  
9. API-only pin `118527e0…`  
10. Smoke (ready, purchase-status, mock path in staging/disposable only on prod: read-only + SEP paths live)  
11. Unfreeze nginx  
12. SEP reconciliation check + re-enable deploy freeze policy  

---

## Remaining external gates

1. **Owner written approval** for maintenance window and steps 3–12.  
2. **ParsPack / offsite isolated restore evidence** (not logical-only disposable proof).  
3. **T0 fresh backup** verification at window open.  
4. **Confirm storefront image** (`sha-b1f28fed…`) acceptable for P574 checkout during backend-only change.  
5. **Live SEP charge** remains operationally unproven per `docs/COMMERCE.md` — no new live charge in this window without Owner.

---

## Owner approval requirements

- [ ] Maintenance window scheduled  
- [ ] ParsPack/offsite restore gate satisfied or explicitly waived in writing  
- [ ] T0 backup checksums recorded  
- [ ] Accept in-flight `verifying` (13) / `reconciliation_required` (1) census  
- [ ] Authorize nginx freeze reload  
- [ ] Authorize migration one-shot + API recreate only  
- [ ] Authorize unfreeze after smoke  

---

## Safety attestation

No production migration, `docker compose up` for cutover, `.env` mutation, nginx reload for freeze (only offline `nginx -t` with immediate config restore), Storefront/Admin deploy, SEP config change, or attribution enablement was performed in this task.
