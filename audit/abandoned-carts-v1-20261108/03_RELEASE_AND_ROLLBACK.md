# Release and rollback

## Release (after Owner merge/deploy approval — **not executed**)
1. Deploy API + Admin images containing this PR (no DB migration).
2. Smoke: `GET /api/v1/abandoned-carts` as super-admin; open `/finance/abandoned-carts`.
3. Verify guest rows without token leakage; returning customer with paid history still listed when cart inactive.

## Rollback
Revert PR; redeploy previous API/Admin images. No schema change to reverse.

## Production policy
This task did **not** merge, deploy, or mutate production.
