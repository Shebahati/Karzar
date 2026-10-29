# SEV1 release gate matrix (2026-10-28)

**PR #564 HEAD (remote):** `26bb8c758d45875394f86c4376725bef8ff28e44`
**Pending local patch:** entrypoint unset-only recovery + synthetic JSON redaction (not pushed)
**Attested `origin/main`:** `322eae442a0640d8103b7fc966f13295bf0e3604`
**Owner review status:** `PR564_FINAL_GATE_FIX_READY_FOR_OWNER_APPROVAL` (awaiting commit/push authorization)

| Gate | Category | Status | Notes |
|------|----------|--------|-------|
| Alembic graph single head `j0k1l2m3n4o5` | Code (#564) | **Passed** | `tests/test_alembic_sev1_reconciliation.py` @ HEAD |
| `d2e3` blob = PR #552 artifact | Code (#564) | **Passed** | git blob `6b3ec8350c6e5868d55293905a4325e32c21b42d` |
| Migration gate (`recovery` / `normal` / `authorized-upgrade`) | Code (#564) | **Passed (local patch)** | Unset-only recovery in `docker-entrypoint.sh`; `sh` integration tests |
| Synthetic rehearsal | Rehearsal | **Passed** | `SYNTHETIC_REHEARSAL_COMPLETED` (sanitized JSON) |
| Real backup restore rehearsal | Rehearsal | **Passed** | Public JSON + private archive |
| Backup ↔ production census (counts) | Attestation | **Passed** | Count match only |
| GitHub `KARZAR_DEPLOY_FREEZE` | Policy | **Passed** | **`true`** |
| Sensitive artifact redaction | Evidence | **Passed (local patch)** | `ISOLATION_PROOF`, operator @ `26bb8c75`; **`SYNTHETIC_REHEARSAL_RESULT.json`** here |
| PR #564 CI on remote HEAD | CI | **Passed** | Run `40840671799` @ `26bb8c75` — re-attest after push |
| PR #552 AST program on `main` | Program | **Open** | `PR552_FOLLOWUP_PR_PLAN.md` — **do not re-import `d2e3`** |
| Offsite backup / OFFSITE_RECOVERY_PROVEN | Operations | **Open** | `docs/OPERATIONS.md` HC-08 |
| VPS disk headroom | Operations | **Open — owner sign-off** | Owner attestation **75% used / ~25 GB free** (2026-10-28); improved vs earlier ~89% preflight |
| Production schema ↔ application compatibility | Release | **Open** | See `OWNER_RELEASE_PLAN.md` publish order — **no new API on `d2e3` with Hero/Admin V2 live** |
| Transaction-preserving production rollback | Release | **Open** | Restore-from-backup plan; disposable rehearse **≠** production rollback safety |
| Owner merge authorization (#564) | Owner | **Not granted** | |
| Owner production maintenance (`authorized-upgrade`) | Owner | **Not granted** | |

**Legend:** *Passed* = evidence or code ready for review; *Open* = blocker before production GO.
