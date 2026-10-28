# SEV1 release gate matrix (2026-10-28)

| Gate | Category | Status | Notes |
|------|----------|--------|-------|
| Alembic graph single head `j0k1l2m3n4o5` | Code (#564) | **Passed** | PR #564 @ `55e3104e` |
| Migration gate (`recovery` / `normal` / `authorized-upgrade`) | Code (#564) | **Passed** | Not activated on production |
| Synthetic rehearsal | Rehearsal | **Passed** | `SYNTHETIC_REHEARSAL_COMPLETED` (GitHub) |
| Real backup restore rehearsal | Rehearsal | **Passed (local)** | Private archive + public sanitized JSON in this pack |
| Backup ↔ production census (counts) | Attestation | **Passed** | See `BACKUP_PRODUCTION_CENSUS.public.json`; **not** row-level equivalence |
| Migration fingerprints preserved | Rehearsal | **Passed** | Public sanitized JSON |
| Repeat upgrade no-op | Rehearsal | **Passed** | |
| Rehearsal DB cleanup | Rehearsal | **Passed** | 0 `karzar_sev1_*` DBs remaining |
| GitHub `KARZAR_DEPLOY_FREEZE` | Policy | **Passed** | **`true`** |
| Sanitized evidence committed to Git | Evidence | **Pending owner commit** | Staged allowlist; full attestation remains in private archive |
| PR #564 CI on HEAD | CI | **Verify** | Re-attest Actions for `55e3104e` before merge |
| PR #552 AST program on `main` | Program | **Open** | Follow-up PR per `PR552_FOLLOWUP_PR_PLAN.md` |
| Offsite backup / OFFSITE_RECOVERY_PROVEN | Operations | **Open** | `docs/OPERATIONS.md` HC-08 |
| VPS disk headroom (~89% preflight) | Operations | **Open** | Owner capacity sign-off |
| Production schema ↔ application compatibility | Release | **Open** | Recovery boot ≠ full Hero/Admin V2 without migration |
| Transaction-preserving production rollback | Release | **Open** | Restore-from-backup plan; **not** proven by disposable rehearse alone |
| Owner merge authorization (#564) | Owner | **Not granted** | |
| Owner production maintenance (`authorized-upgrade`) | Owner | **Not granted** | |
| Pricing / AST production APPLY | Owner | **Forbidden** | Until AST follow-up + manifest gates |

**Legend:** *Passed* = evidence or code ready for review; *Open* = blocker before production GO; *Pending* = awaiting owner commit decision.
