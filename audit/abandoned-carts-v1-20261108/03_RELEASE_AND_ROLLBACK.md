# Release and rollback — Abandoned Carts V1

**Not executed in this task.** Owner merge/deploy approval required.

## Scope
- **API** (`lathe_api`): abandoned-cart query + cart activity timestamp touches
- **Admin** (`karzar_admin`): `/finance/abandoned-carts` UI
- **No migration**, no feature-flag change, no checkout/payment config change

## Production baseline (readonly 2026-11-08)

| Item | Value |
|------|--------|
| Host | `srv5944957438` |
| PostgreSQL SID | `7664189378775347234` |
| Compose project | `karzar` |
| Compose files (live) | `docker-compose.yml`, `docker-compose.staging.yml`, `docker-compose.migration-release-pin.yml` |
| API image ref | `karzar-app:release-b1f28fed4159af1a4c9d05fa6882d98c7f91067c` |
| API image ID | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` |
| Admin image ref | `karzar-admin:sha-64d748733cbdf3f5fedd6b370015bf791bf8ebf9` |
| Admin image ID | `sha256:d4dfc2e20d44095ef0e3832f56713088d1380a5dc7308a0114688d77b3996e30` |
| `BRAND_BULK_PRICE_APPLY_ENABLED` (runtime) | **true** (must remain after deploy) |

Record immutable image IDs before deploy for rollback.

## Deploy order (coordinated)

1. Build/tag API image from merge SHA; verify OCI revision label.
2. Build/tag Admin image from same SHA; verify OCI revision.
3. **API first:** recreate only `lathe_api` via verified Compose file set (same as migration pin); **do not** change `.env` except if unrelated hotfix — preserve `BRAND_BULK_PRICE_APPLY_ENABLED=true`.
4. Smoke: `GET /api/v1/ready`, `GET /api/v1/abandoned-carts` (super-admin).
5. **Admin second:** `deploy/staging/scripts/deploy-admin-only.sh` (`MODE=deploy`) — `karzar_admin` only.
6. Smoke: Admin login; open `/finance/abandoned-carts`; expand one cart; confirm guest rows have no tokens.

**Forbidden:** `deploy-frontend.sh`, `deploy-backend.sh` full stack, `docker compose down`, general Deploy Staging workflow, DB migrations.

## API-only recreate guardrails (reference)
```bash
cd /opt/karzar/Karzar
docker compose -f docker-compose.yml -f docker-compose.staging.yml -f docker-compose.migration-release-pin.yml \
  up -d --no-deps --no-build --force-recreate app
```
Preflight: resolved image ref must match running release pin; census `lathe_postgres` / `lathe_redis` / shop unchanged.

## Rollback

1. Restore previous API image ref/ID; `force-recreate app` only.
2. Restore previous Admin image via `deploy-admin-only.sh` or prior `run-spec.json` state.
3. Verify `BRAND_BULK_PRICE_APPLY_ENABLED` still **true** if unchanged by incident.
4. Verify checkout `/ready` and abandoned-cart list still respond.

## Acceptance
- Newest abandoned cart first; pagination stable.
- All line items visible when expanded; `product_sku` ≠ `manufacturer_code`.
- Incomplete cart totals labeled (`cart_value_is_complete=false`).
