# 06 — Release plan (Admin-only, Production VPS)

## Environment truth

- VPS host: `srv5944957438` (resolve/SSH from operator network).
- Database name `karzar_staging` is **production business data** — not a disposable lab.
- Any handler hitting that database is **Production**, regardless of URL label.

## Preconditions (Owner)

1. **Merge** PR #586 to `main` (`APPROVE_PR586_MERGE` on attested HEAD).
2. Backend on production already exposes Brand Bulk Pricing API (no new migration in PR #586).
3. `BRAND_BULK_PRICE_APPLY_ENABLED` stays **off** until a separate Owner decision.

## Forbidden deploy paths

- **Do not** run `deploy/staging/scripts/deploy-frontend.sh` (recreates `karzar_shop` + `karzar_admin`).
- **Do not** run `deploy-frontend-build-local.sh` end-to-end (execs `deploy-frontend.sh`).
- **Do not** trigger full-stack production deploy workflows for this UI change.

## Approved admin-only path (repository)

Use **`deploy/staging/scripts/deploy-admin-only.sh`**:

- `MODE=validate-only` — preflight + image SHA label check + isolation census (**ID + restart_count**); no container mutations; ephemeral audit dir unless `KARZAR_ADMIN_VALIDATE_STATE_DIR` set.
- `MODE=deploy` — recreates **`karzar_admin` only**; verifies rollback image before removal; auto-rollback on failure; asserts unrelated containers' **IDs and restart_count** unchanged.

Required env (deploy): `GITHUB_SHA`, `KARZAR_ADMIN_IMAGE`, `ADMIN_SESSION_SECRET` (from existing host secret store — never log).

Build image on CI artifact path or VPS `deploy/staging/scripts/build-staging-frontend-images.sh` **admin target only**; tag with merge SHA OCI label.

## Smoke matrix

| Surface | Production allowed? | Notes |
|---------|---------------------|--------|
| Admin login | Yes | Read/exercise UI |
| `/catalog/brand-bulk-pricing` | Yes | Page load, brand list |
| **Preview** (`POST …/preview`) | Yes **only** after verifying handler is read-only for `products` (no INSERT/UPDATE) | Use super-admin session; single brand; no bulk abuse |
| **Confirm** | **No** | Persists operations in DB |
| **Apply** | **No** | Would change prices if flag on |
| Preview→Confirm→Apply chain | **Disposable PG CI / lab only** | CI: `KARZAR_RUN_BBP_PG_CONCURRENCY=1` on `127.0.0.1:5432` disposable DB |

## Post-deploy

- Owner signs `08_OWNER_ACCEPTANCE_CHECKLIST.md`.
- Keep apply decision in `14_APPLY_ACTIVATION_DECISION_PACKAGE.md` (separate gate).
