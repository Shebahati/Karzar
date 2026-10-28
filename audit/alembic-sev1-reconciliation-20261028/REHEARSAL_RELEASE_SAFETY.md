# SEV1 release safety — deferred migration vs API compatibility

## Entrypoint modes (unchanged intent)

| Mode | Auto `alembic upgrade` | Boot behavior |
|------|------------------------|---------------|
| `recovery` (live default) | **No** | API starts; schema drift allowed intentionally |
| `normal` | **No** | Fail-closed if `alembic current` ≠ `KARZAR_EXPECTED_ALEMBIC_HEAD` |
| `authorized-upgrade` | **Yes** (requires `RUN_MIGRATIONS=1`) | Upgrade then verify expected head |

Missing/invalid mode → safe failure (no silent upgrade).

## Running new API against old schema (`d2e3`) while migration deferred

**Partial compatibility only.** Recovery mode allows process start and `/ready` may succeed, but:

- **Hero storefront tables/API** absent until `f2a3` + merge path applied — hero endpoints fail or fall back per app code.
- **Admin V2 brand pricing / order attribution** absent until Admin V2 branch applied — admin features error if enabled.
- **Fail-closed `normal` mode** prevents claiming steady-state readiness on drift.

Do **not** treat `/ready` alone as full application compatibility after merge deploy.

## Rollback / forward-fix

- **Forward-fix:** authorized-upgrade to `j0k1l2m3n4o5` after backup + real restore rehearsal evidence.
- **Rollback:** restore database from backup (not downgrade across merge revisions). Requires transaction-preserving restore plan before Production GO.

## Deploy freeze (GitHub Actions)

| Variable | Attested value (2026-10-28) | Release impact |
|----------|----------------------------|----------------|
| `KARZAR_DEPLOY_FREEZE` | **`false`** | **Blocker B6** — freeze not enabled; owner must re-enable before production deploy regardless of merge |

Preparation authorization does **not** change repository variables.

## Evidence status

| Artifact | Status |
|----------|--------|
| `SYNTHETIC_REHEARSAL_RESULT.json` | **`SYNTHETIC_REHEARSAL_COMPLETED`** (workstation disposable PG) |
| `DISPOSABLE_REHEARSAL_RESULT.json` | **`DISPOSABLE_REHEARSAL_NOT_RUN`** (real backup path) |
