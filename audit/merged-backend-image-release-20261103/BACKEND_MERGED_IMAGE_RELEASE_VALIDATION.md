# BACKEND_MERGED_IMAGE_RELEASE_VALIDATION

**Status:** `BACKEND_MERGED_IMAGE_DISPOSABLE_VERIFIED`  
**Production:** not modified (no migration, restart, env, nginx, compose up on `lathe_*`).

## Phase 1 — Source verification

| Check | Result |
|--------|--------|
| `origin/main` HEAD | `b1f28fed4159af1a4c9d05fa6882d98c7f91067c` (merge PR #581) |
| Merge SHA on main | yes |
| Main advanced beyond merge | **no** at task start |
| Package source | `git archive b1f28fed4159af1a4c9d05fa6882d98c7f91067c` → `/tmp/karzar-release-b1f28fed…` (local + VPS) |
| `/opt/karzar/Karzar` on VPS | preserved (rsync tree; no checkout) |
| PR #581 safety strings in image | `postgres_db_identity_mismatch` present in gate script |

## Phase 2 — Image build

| Field | Value |
|--------|--------|
| Dockerfile | `deploy/staging/Dockerfile.staging` |
| Context | `scripts/ops/build_staging_backend_deploy_context.sh` (backend-only rsync) |
| Tag | `karzar-app:release-b1f28fed4159af1a4c9d05fa6882d98c7f91067c` |
| **Image ID** | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` |
| Architecture | `amd64` |
| Build host | **VPS** `srv5944957438` (Arvan Debian + Aliyun/Tsinghua PyPI) |
| Local build | **BLOCKED** — DNS failure resolving `mirror.arvancloud.ir` |
| Hero pack SHA (build-time assert) | `1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674` |
| `karzar-app:staging` on VPS | unchanged `sha256:95766d200d0300ea244cd235da8930b6942c4c8b8f896e48621daeee6d97606e` |

## Phase 3 — Disposable PostgreSQL (local `karzar_reh_*`)

| Check | Value |
|--------|--------|
| Network | `karzar_reh_gate_net` (not production bridge) |
| PostgreSQL | `karzar_reh_pg` |
| Backup restore | `karzar_20261103_031501.sql.gz` (stream from VPS, read-only) |
| Disposable SID | `7703896985343488034` |
| Production SID | `7664189378775347234` |
| Pre-migration Alembic | `d2e3f4a5b6c7` |

### Migration (release image, authorized-upgrade)

- **Outcome:** success (`d2e3` → `j0k1l2m3n4o5`)
- **Post:** 8× `acquisition_*` on `orders`, index `ix_orders_acquisition_source` present
- **`inspect-current`:** single revision `j0k1l2m3n4o5`

### Normal entrypoint gate

- `migration-gate --mode normal --run-migrations 0` → success; **no** `alembic upgrade`
- Requires `APP_ENV=development`, `DEBUG=true`, and non-default `ADMIN_STEP_UP_PIN` for Settings validation

### API (release image container `karzar_release_api_test`)

| Test | Result |
|------|--------|
| `/ready` | 200 |
| `GET /api/v1/commerce/purchase-status` | 200 |
| `GET /api/v1/products/?limit=1` | 200 |
| Checkout product 1056 (mock) | 201 order 42 |
| `POST /api/v1/payments/init` | 200 |
| `POST /api/v1/payments/verify` | 200 paid |
| Duplicate verify | 200 idempotent |
| Simulated `POST /api/v1/payments/callback/sep` | 303 |
| `payment_status` | `paid` |

### Old production-equivalent API on expanded schema (`95766d20…`, order 43)

Same commerce path **pass** on `j0k1l2m3n4o5` disposable DB.

Logs: `/tmp/karzar_release_val_20261103T164506.log`, `/tmp/karzar_release_api_val.log`

## Phase 4 — Production commands (PREPARED ONLY — DO NOT RUN)

### A. Maintenance migration one-shot (production values at execution time)

Use `audit/production-maintenance-go-gate-20261103/ops-vps-migration-one-shot.sh` on the VPS, or the corrected outline in `KARZAR_BACKEND_PRODUCTION_MAINTENANCE_GO_GATE.md` Task 4.

**Production cluster attestation:**

- `KARZAR_EXPECTED_PRODUCTION_SID=7664189378775347234`
- `KARZAR_FORBIDDEN_PRODUCTION_SID=7703896985343488034` (disposable SID — **not** production)
- Full `lathe_api` env via `--env-file` (live data plane; do not hand-pick a minimal subset)
- Docker network `karzar_karzar` (confirm at execution)

### B. API-only activation (no Deploy Staging; no Storefront/Admin)

```bash
# docker-compose.image.yml override example — pin release ID, not :staging tag
# docker compose -f docker-compose.yml -f docker-compose.image.yml up -d --no-deps --force-recreate app
# Scope: lathe_api / app service only — do not recreate db, redis, storefront, admin
```

### Rollback readiness

- Revert `app.image` to `sha256:95766d200d0300ea244cd235da8930b6942c4c8b8f896e48621daeee6d97606e` and `--no-deps --force-recreate app` only.
- **Do not** downgrade Alembic on production after migration; expanded schema requires release or verified-compatible API (old API validated on disposable `j0k1`).
- P574 / checkout freeze / `NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION` off — unchanged by this task.

## GO / NO-GO

| Gate | Verdict |
|------|---------|
| Reproducible merged backend image | **GO** (VPS build; pin `118527e0…`) |
| Disposable migration + schema | **GO** |
| Release image commerce + payment mock | **GO** |
| Old API on expanded DB (disposable) | **GO** |
| Production execution | **NO-GO until Owner window** (freeze, backup proof, nginx checkout policy, ordered migration → API pin) |
| Offsite isolated restore proof | **External Owner gate** (ParsPack acknowledged; drill not attached here) |

## Remaining Owner gates

1. Attach isolated offsite restore verification before live migration.  
2. Execute migration one-shot in maintenance with production SID + matching `POSTGRES_DB` / `KARZAR_EXPECTED_POSTGRES_DB`.  
3. API-only pin with `118527e0…`; keep PostgreSQL/Redis/Storefront/Admin/nginx checkout freeze as designed.  
4. Post-activation smoke (read-only + controlled mock payment in staging/disposable only).  
5. Live SEP charge remains unproven per `docs/COMMERCE.md`.
