# Production backend migration — runbook corrections (2026-11-04)

Documents defects found during owner-authorized production execution. **Documentation and VPS helper scripts only** — no application or production config changes in this PR.

| # | Defect | Correction |
|---|--------|------------|
| 1 | `KARZAR_FORBIDDEN_PRODUCTION_SID` set equal to production SID in go-gate Task 4 | Use disposable SID `7703896985343488034` (or omit forbidden on production); never equal expected SID |
| 2 | Migration one-shot used a minimal `-e` env list | Use full `lathe_api` `--env-file` plus migration overrides (`ops-vps-migration-one-shot.sh`) so live data-plane `PAYMENT_PROVIDER=sep` validates |
| 3 | Checkout freeze snippet inserted before first `location /` (storefront server) | Insert only in **`api.karzartools.com`** server block; store nginx backups under `/opt/karzar/Karzar/backups/nginx/` |

Evidence: [`KARZAR_PRODUCTION_BACKEND_MIGRATION_EXECUTION_RESULT.md`](KARZAR_PRODUCTION_BACKEND_MIGRATION_EXECUTION_RESULT.md), [`KARZAR_POST_MIGRATION_STABILITY_AUDIT.md`](KARZAR_POST_MIGRATION_STABILITY_AUDIT.md). Preflight archive: [`KARZAR_BACKEND_PRODUCTION_MAINTENANCE_GO_GATE.md`](KARZAR_BACKEND_PRODUCTION_MAINTENANCE_GO_GATE.md).
