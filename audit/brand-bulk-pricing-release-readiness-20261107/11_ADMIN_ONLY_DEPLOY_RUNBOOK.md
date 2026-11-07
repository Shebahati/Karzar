# 11 — Admin-only deploy runbook (Production VPS)

## Stop conditions

- Host/DB identity mismatch (SID ≠ `7664189378775347234`) → **STOP**
- `BRAND_BULK_PRICE_APPLY_ENABLED` true or unverifiable → **STOP**
- Rollback image not captured → **STOP**
- Any requirement to run `deploy-frontend.sh` → **STOP**

## 1. Readonly baseline

Record container ID + image for: `karzar_admin`, `karzar_shop`, `lathe_api`, `lathe_postgres`, `lathe_redis`.

Readonly DB: `SELECT system_identifier FROM pg_control_system();` and current alembic version (SELECT only).

## 2. Build / obtain image

From merged `main` SHA: build admin image with OCI revision label = merge commit.

## 3. Preflight

```bash
MODE=validate-only GITHUB_SHA=<merge_sha> KARZAR_ADMIN_IMAGE=<tag> bash deploy/staging/scripts/deploy-admin-only.sh
```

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

Redeploy previous admin image via same script; do not touch shop/API/DB containers.

## 7. Price non-mutation

Compare readonly fingerprint of `product_id` + `base_price` sample (or full hash) before/after deploy if Owner requires; deploy must not alter prices.
