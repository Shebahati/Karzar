# SEV1 release safety — deferred migration vs API compatibility

## Entrypoint modes (unchanged intent)

| Mode | Auto `alembic upgrade` | Boot behavior |
|------|------------------------|---------------|
| `recovery` (live default) | **No** | API starts; schema drift allowed intentionally |
| `normal` | **No** | Fail-closed if `alembic current` ≠ `KARZAR_EXPECTED_ALEMBIC_HEAD` |
| `authorized-upgrade` | **Yes** (requires `RUN_MIGRATIONS=1`) | Upgrade then verify expected head |

**Unset** `KARZAR_MIGRATION_MODE` → entrypoint **`recovery`** (skip Alembic; not a boot failure).
**Explicit empty** → `empty_KARZAR_MIGRATION_MODE` (fail-closed).
**Invalid explicit mode** → `unknown_KARZAR_MIGRATION_MODE` (fail-closed).

## Running new API against old schema (`d2e3`) while migration deferred

**Partial compatibility only.** Recovery mode allows process start and `/ready` may succeed, but:

- **Hero storefront tables/API** absent until `f2a3` + merge path applied — hero endpoints fail or fall back per app code.
- **Admin V2 brand pricing / order attribution** absent until Admin V2 branch applied — admin features error if enabled.
- **Fail-closed `normal` mode** prevents claiming steady-state readiness on drift.

Do **not** treat `/ready` alone as full application compatibility after merge deploy.

## Rollback / forward-fix

- **Forward-fix:** authorized-upgrade to `j0k1l2m3n4o5` after backup + **completed** disposable rehearsal (sanitized evidence in audit pack).
- **Rollback:** restore database from backup (not downgrade across merge revisions). **Disposable restore success does not prove production rollback is safe.**

## Deploy freeze (GitHub Actions)

| Variable | Attested value | Release impact |
|----------|----------------|----------------|
| `KARZAR_DEPLOY_FREEZE` | **`true`** | Deploy pipeline frozen at GitHub layer; **production GO still requires** owner merge + maintenance authorization + open operational blockers in `RELEASE_GATE_MATRIX.md` |

## Evidence status

| Artifact | Status |
|----------|--------|
| `SYNTHETIC_REHEARSAL_RESULT.json` | **`SYNTHETIC_REHEARSAL_COMPLETED`** (graph path) |
| `DISPOSABLE_REHEARSAL_RESULT.public.json` | **`DISPOSABLE_REHEARSAL_COMPLETED`** (real backup restore — sanitized) |
| `BACKUP_PRODUCTION_CENSUS.public.json` | Census count cross-check (not row-level equivalence) |
| Private operator JSON | Full attestation — **not in Git** |

See `REAL_BACKUP_REHEARSAL_EVIDENCE.md` and `RELEASE_GATE_MATRIX.md`.
