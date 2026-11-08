# 11 — Admin-only deploy runbook (Production VPS)

## Stop conditions

- Host/DB identity mismatch (SID ≠ `7664189378775347234`) → **STOP**
- `BRAND_BULK_PRICE_APPLY_ENABLED` true or unverifiable → **STOP**
- Rollback image not recoverable (`admin_container_spec.py verify`) → **STOP**
- Unsupported existing admin runtime (ports, restart, network, mounts) → **STOP** (`validate-deploy`)
- Any requirement to run `deploy-frontend.sh` → **STOP**

## Safety properties (repository script)

Script: `deploy/staging/scripts/deploy-admin-only.sh` (sources `admin-only-deploy-lib.sh`).

| Property | Behavior |
|----------|----------|
| Scope | Recreates **`karzar_admin` only** — never `karzar_shop`, `lathe_api`, `lathe_postgres`, `lathe_redis` |
| Census | Before/after: container **ID**, **restart_count**, `started_at`, `status` for admin + four unrelated containers |
| Spec capture | `admin_container_spec.py capture` → redacted `run-spec.json` (mode `0600`, dir `0700`); **no raw `docker inspect` files** |
| Preflight rollback | Verifies previous image ID exists before `docker rm` |
| HTTP readiness | `wait-staging-http.sh admin "${ADMIN_BASE}/login" 200` (same contract as `wait-staging-frontends.sh`) |
| Auto-rollback | On `deploy-new`, readiness, or isolation breach → restore prior spec; exit `3` if recovered, `4` if `MANUAL_RECOVERY_REQUIRED` |
| `validate-only` | No `docker run` / `docker rm`; optional ephemeral state (`mktemp`, `0700`, removed on exit unless `KARZAR_ADMIN_VALIDATE_STATE_DIR` set); writes census audit only |

Required deploy env: `GITHUB_SHA` (40-hex), `KARZAR_ADMIN_IMAGE`, `ADMIN_SESSION_SECRET` (injected at run — never stored in spec JSON).

State dir (deploy): default `/opt/karzar/state/admin-only-${GITHUB_SHA}` (override: `KARZAR_ADMIN_DEPLOY_STATE_DIR`).

## Local regression tests (no Docker daemon required)

```bash
bash deploy/staging/scripts/test-deploy-admin-only.sh
python3 -m pytest tests/test_deploy_admin_only_safety.py -q
```

Mocked scenarios: success, `docker run` failure + rollback, readiness failure + rollback, image revision mismatch, `validate-only` non-mutation, isolation census.

## 1. Readonly baseline

Record container ID **and restart_count** for: `karzar_admin`, `karzar_shop`, `lathe_api`, `lathe_postgres`, `lathe_redis`.

Readonly DB: `SELECT system_identifier FROM pg_control_system();` and current alembic version (SELECT only).

## 2. Build / obtain image

From merged `main` SHA: build admin image with OCI label `org.opencontainers.image.revision` = merge commit.

## 3. Preflight

```bash
MODE=validate-only GITHUB_SHA=<merge_sha> KARZAR_ADMIN_IMAGE=<tag> \
  bash deploy/staging/scripts/deploy-admin-only.sh
```

Expect: `VERIFY=OK validate-only complete` and no container mutations.

## 4. Deploy (Owner `APPROVE_ADMIN_ONLY_PRODUCTION_DEPLOY`)

```bash
MODE=deploy GITHUB_SHA=<merge_sha> KARZAR_ADMIN_IMAGE=<tag> ADMIN_SESSION_SECRET=<from host env> \
  bash deploy/staging/scripts/deploy-admin-only.sh
```

## 5. Post-deploy smoke (allowed)

- HTTPS admin login
- Open `/catalog/brand-bulk-pricing`
- Optional: Preview for one brand if API read-only verified
- **No Confirm, no Apply**

## 6. Rollback

Automatic on failed deploy/readiness/isolation (script). Manual: redeploy previous admin image via same script after restoring from captured `run-spec.json`; do not touch shop/API/DB containers.

## 7. Price non-mutation

Compare readonly fingerprint of `product_id` + `base_price` sample (or full hash) before/after deploy if Owner requires; deploy must not alter prices.
