# SEV1 release gate matrix (2026-10-28)

**PR #564 HEAD:** `9bd0fa2497e27e588d49bfe46696d8240ba6e88a`
**Attested `origin/main`:** `322eae442a0640d8103b7fc966f13295bf0e3604`
**Owner review status:** `FINAL_OWNER_REVIEW_READY` → pending patch adds doc redaction + migration-mode tests (re-run CI after push)

| Gate | Category | Status | Notes |
|------|----------|--------|-------|
| Alembic graph single head `j0k1l2m3n4o5` | Code (#564) | **Passed** | `tests/test_alembic_sev1_reconciliation.py` @ HEAD |
| `d2e3` blob = PR #552 artifact | Code (#564) | **Passed** | git blob `6b3ec8350c6e5868d55293905a4325e32c21b42d` |
| Migration gate (`recovery` / `normal` / `authorized-upgrade`) | Code (#564) | **Passed** | `tests/test_docker_entrypoint_migration_gate.py` |
| Synthetic rehearsal | Rehearsal | **Passed** | `SYNTHETIC_REHEARSAL_COMPLETED` |
| Real backup restore rehearsal | Rehearsal | **Passed** | Sanitized public JSON + private archive |
| Backup ↔ production census (counts) | Attestation | **Passed** | `BACKUP_PRODUCTION_CENSUS.public.json`; **not** row-level equivalence |
| Migration fingerprints preserved | Rehearsal | **Passed** | Matches `alembic_sev1_fingerprints` + public JSON |
| Repeat upgrade no-op | Rehearsal | **Passed** | |
| Rehearsal DB cleanup | Rehearsal | **Passed** | 0 `karzar_sev1_*` DBs remaining |
| GitHub `KARZAR_DEPLOY_FREEZE` | Policy | **Passed** | **`true`** |
| Sanitized rehearsal evidence in Git | Evidence | **Passed** | Commit `9bd0fa24` on branch |
| Sensitive artifact redaction (`ISOLATION_PROOF.json`, operator doc) | Evidence | **Passed (local patch)** | Removes host/port/production PG id from Git-tracked files; **push + CI re-attest required** |
| PR #564 CI on HEAD | CI | **Passed** | Backend run `40746958272` @ `9bd0fa24` — lint/aods/test green; Frontend CI green |
| PR #552 AST program on `main` | Program | **Open** | `PR552_FOLLOWUP_PR_PLAN.md` — **do not re-import `d2e3`** |
| Offsite backup / OFFSITE_RECOVERY_PROVEN | Operations | **Open** | `docs/OPERATIONS.md` HC-08 |
| VPS disk headroom | Operations | **Open — owner sign-off** | Owner attestation **75% used / ~25 GB free** (2026-10-28); improved vs earlier ~89% preflight |
| Production schema ↔ application compatibility | Release | **Open** | See `OWNER_RELEASE_PLAN.md` publish order — **no new API on `d2e3` with Hero/Admin V2 live** |
| Transaction-preserving production rollback | Release | **Open** | Restore-from-backup plan; disposable rehearse **≠** production rollback safety |
| Owner merge authorization (#564) | Owner | **Not granted** | |
| Owner production maintenance (`authorized-upgrade`) | Owner | **Not granted** | |

**Legend:** *Passed* = evidence or code ready for review; *Open* = blocker before production GO.
