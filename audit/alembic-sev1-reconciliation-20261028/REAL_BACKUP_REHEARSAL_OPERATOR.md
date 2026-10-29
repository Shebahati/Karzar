# Real backup restore rehearsal — operator instructions (separate authorization)

**Not executed under preparation authorization.** Synthetic rehearsal alone does **not** prove a production backup can be restored.

## Preconditions

1. **Owner authorization** explicitly covering real backup fetch/transfer/restore (not this document alone).
2. **Dedicated disposable PostgreSQL** on the owner workstation (or other attested non-VPS instance):
   - Unique Docker volume (never `postgres_data` / live volumes).
   - `REHEARSAL_PG_CONTAINER` naming must not match `lathe_postgres`, `karzar_staging`, or `karzar_catalog_staging`.
3. Run isolation attestation **before** `CREATE DATABASE` or restore:

```bash
export REHEARSAL_DEDICATED_PG=1
export REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER="$(docker exec "$REHEARSAL_PG_CONTAINER" psql -U postgres -At -c 'SELECT system_identifier FROM pg_control_system();')"
export REHEARSAL_ATTESTED_DATA_DIRECTORY="$(docker exec "$REHEARSAL_PG_CONTAINER" psql -U postgres -At -c 'SHOW data_directory;')"
export REHEARSAL_ATTESTED_INSTANCE_ID="workstation-docker-${REHEARSAL_PG_CONTAINER}"
export TARGET_PGHOST=127.0.0.1
export TARGET_PGPORT=<mapped_port>
export TARGET_PGUSER=postgres
export TARGET_PGPASSWORD=<disposable_only>
python3 scripts/ops/alembic_sev1_isolation.py
```

Stop if isolation exits non-zero.

## Backup handling

| Rule | Detail |
|------|--------|
| Source | Recent HC-08 on-host backup; validate gzip integrity (`gzip -t`) before restore |
| Transfer | SCP/rsync to workstation only; **never** commit backup bytes to Git |
| Integrity evidence | Record `backup_sha256` via streaming hash in verify (no full-file RAM load) |
| Restore target | Unique `karzar_sev1_reh_*` database only |

## Execution

```bash
export BACKUP_SQL_GZ=/secure/local/path/karzar_staging_YYYYMMDD.sql.gz
export REHEARSAL_REPO_ROOT=/path/to/Karzar
export REHEARSAL_PYTHON_SITE_PACKAGES=/path/to/.venv/lib/python3.12/site-packages
bash scripts/ops/alembic_sev1_disposable_rehearsal.sh
```

Expected outcomes (sanitized in `DISPOSABLE_REHEARSAL_RESULT.json`):

| Check | Expected |
|-------|----------|
| `alembic_before` | `d2e3f4a5b6c7` |
| `alembic_version_rows_before` | `1` |
| `alembic_after` | `j0k1l2m3n4o5` |
| `alembic_version_rows_after` | `1` |
| Fingerprints | AST, product prices, order monetary, brand logos unchanged |
| `repeat_upgrade_noop_verified` | `true` |
| Hero R0 SHA | `1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674` |

## Forbidden

- Restore into `karzar_staging` on the live production PostgreSQL cluster (production `system_identifier` attested only in the **private operator archive** — never paste into Git or tickets).
- Catalog-staging, scratch, or Gate F databases/volumes.
- Customer row payloads in logs, CI artifacts, or Git.
- Treating synthetic success as backup restore proof.

## Cleanup

Script drops only the created `karzar_sev1_reh_*` database on exit. Disposable container/volume removal is operator choice after evidence is copied.
