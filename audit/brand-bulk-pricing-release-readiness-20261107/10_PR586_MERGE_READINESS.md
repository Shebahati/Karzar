# 10 — PR #586 merge readiness

**Status:** `PR586_READY_FOR_OWNER_MERGE_APPROVAL`  
**Date:** 2026-11-07

| Field | Value |
|-------|--------|
| PR | https://github.com/Shebahati/Karzar/pull/586 |
| Branch | `fix/admin-brand-bulk-pricing-release-readiness-20261107` |
| HEAD | `b7f5001a1b43c75d6d51e299e99e72c7cbf4797a` |
| Base | `main` |
| Draft | yes (undraft at merge time) |
| Mergeable | yes (per GitHub) |
| Changed files | 19 (vs `origin/main`) |

## Required checks @ HEAD (GitHub attested)

| Check | Result |
|-------|--------|
| lint | SUCCESS |
| aods | SUCCESS |
| test | SUCCESS |
| admin-panel | SUCCESS |
| admin-panel-e2e | SUCCESS |
| storefront / storefront-e2e | SUCCESS (unchanged by PR) |
| workflow-lint, Collaborator Scope Gate, Classify | SUCCESS |

**Backend CI run:** https://github.com/Shebahati/Karzar/actions/runs/42383515158  
**Frontend CI run:** https://github.com/Shebahati/Karzar/actions/runs/42383515173  

CI enables `KARZAR_RUN_BBP_PG_CONCURRENCY=1` on dedicated `127.0.0.1:5432` disposable Postgres (not `karzar_staging`).

## Owner merge token

Merge only after explicit: **`APPROVE_PR586_MERGE`** on the HEAD above (re-attest if HEAD moves).

## Post-merge auto-deploy

No workflow auto-deploys production on merge to `main` (production deploy is `workflow_dispatch` only).

## Remaining risks before deploy

- Production VPS not reachable from agent network (SSH DNS failure) — readonly census pending operator path.
- Admin deploy requires second token: `APPROVE_ADMIN_ONLY_PRODUCTION_DEPLOY`.
