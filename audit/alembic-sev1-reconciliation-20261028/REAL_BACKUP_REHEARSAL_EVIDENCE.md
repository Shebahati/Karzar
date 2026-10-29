# Real backup restore — sanitized public evidence index

**Git publication paths (this audit pack):**

| File | Role |
|------|------|
| `DISPOSABLE_REHEARSAL_RESULT.json` | Sanitized index stub (matches `DISPOSABLE_REHEARSAL_RESULT.public.json` summary) |
| `DISPOSABLE_REHEARSAL_RESULT.public.json` | Sanitized rehearsal metrics |
| `BACKUP_PRODUCTION_CENSUS.public.json` | Read-only census cross-check (counts only) |
| `REAL_BACKUP_REHEARSAL_EVIDENCE.md` | This index |

**Private (never commit):**

| Store | Role |
|-------|------|
| Operator private archive outside Git | Full rehearsal attestation (hostname, container, port, PostgreSQL `system_identifier` values, `data_directory`, instance id) |

## Rehearsal summary

| Gate | Result |
|------|--------|
| Restore + upgrade | **`d2e3f4a5b6c7` → `j0k1l2m3n4o5`** |
| Alembic version rows | **1** before and after |
| Fingerprints | Unchanged across upgrade (see public JSON) |
| Repeat `alembic upgrade head` | No-op verified |
| Cleanup | **0** rehearsal databases remaining |
| Production cluster | **Not modified** — disposable PostgreSQL identity independently verified; **did not match** production identity (details in private archive) |

## Redactions applied for public JSON

Removed or generalized vs private archive: workstation hostname, Docker container name, TCP port, verbose `attested_instance_id`, raw `data_directory` paths, host-specific labels, **numeric PostgreSQL `system_identifier` values**.

Retained: revision IDs, counts, aggregate fingerprints, backup SHA256, boolean isolation attestation, capacity gate thresholds.

`ISOLATION_PROOF.json` in Git is **synthetic-rehearsal sample only**; pending patch redacts host/container/port and production gate identifiers (placeholders only).

## Rollback safety

Successful disposable restore **does not** prove production rollback is safe. Production GO still requires offsite recovery proof, disk headroom, explicit maintenance authorization, and restore drill on production backup policy — not rehearse-only evidence.
