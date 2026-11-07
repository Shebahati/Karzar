# 10 — PR #586 merge readiness

**Status:** Pending re-attest after deploy-safety commit (do **not** merge until CI green on new HEAD)  
**Date:** 2026-11-07

| Field | Value |
|-------|--------|
| PR | https://github.com/Shebahati/Karzar/pull/586 |
| Branch | `fix/admin-brand-bulk-pricing-release-readiness-20261107` |
| Prior green HEAD | `64f0b097f30793a60e1470258a9d66debf328814` |
| Base | `main` |
| Draft | yes (undraft at merge time) |

## Deploy-safety blockers (owner review)

| # | Requirement | Evidence |
|---|-------------|----------|
| 1 | `wait-staging-http.sh` invoked with `admin` + URL | `admin-only-deploy-lib.sh`; behavior + static selftest |
| 2 | Auto-rollback + rollback image verify before rm | `deploy-admin-only.sh`; mock docker behavior tests |
| 3 | No raw inspect in state; redacted spec; `0700`/`0600` | `admin_container_spec.py`; behavior tests |
| 4 | Preserve ports/network/mounts/restart; fail closed | `validate-deploy` + behavior `deploy-new` test |
| 5 | Executable mock-docker tests (not grep-only) | `test-admin-only-deploy-behavior.sh` |
| 6 | `validate-only` non-mutation + documented audit writes | `deploy-admin-only.sh` DIAG lines; behavior test |
| 7 | Isolation: ID + restart_count for shop/API/PG/Redis | `karzar_admin_assert_unrelated_unchanged` |
| 8 | Runbook + SHA256SUMS updated | `11_ADMIN_ONLY_DEPLOY_RUNBOOK.md` |

Local test command:

```bash
bash deploy/staging/scripts/test-deploy-admin-only.sh
python3 -m pytest tests/test_deploy_admin_only_safety.py -q
```

## Required checks

Re-run full GitHub Actions suite on **new HEAD** after deploy-safety push; prior green run was Backend `42383515158` @ `64f0b097`.

## Owner merge token

Merge only after explicit: **`APPROVE_PR586_MERGE`** on CI-green HEAD (re-attest if HEAD moves).

## Post-merge auto-deploy

No workflow auto-deploys production on merge to `main` (production deploy is `workflow_dispatch` only).

## Remaining risks before deploy

- Production VPS not reachable from agent network (SSH DNS failure) — readonly census pending operator path.
- Admin deploy requires second token: `APPROVE_ADMIN_ONLY_PRODUCTION_DEPLOY`.
