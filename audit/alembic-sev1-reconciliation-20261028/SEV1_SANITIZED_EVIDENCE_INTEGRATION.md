# SEV1 — Sanitized evidence integration (commit review gate)

**Status:** `SEV1_FINAL_GIT_STAGE_READY_FOR_COMMIT_REVIEW` (after owner re-attests staging)
**Branch:** `draft/alembic-sev1-reconciliation` @ PR #564 HEAD `55e3104e`
**No commit/push in this integration step.**

## Evidence review

| Check | Result |
|-------|--------|
| Private full rehearsal JSON | **Archived outside Git** (SHA256 attested pre-replacement); not in repository |
| Git-tracked `DISPOSABLE_REHEARSAL_RESULT.json` | **Sanitized stub** — working tree matches staged index |
| Rehearsal outcome | `COMPLETED`, `d2e3` → `j0k1`, repeat upgrade no-op |
| Fingerprints | AST/products/orders/brand aggregates unchanged (private archive + public JSON) |
| Census | Matches `BACKUP_PRODUCTION_CENSUS.public.json` — **counts only**, not row-level or point-in-time equivalence |
| Cleanup | 0 rehearsal DBs |
| Deploy freeze | GitHub **`KARZAR_DEPLOY_FREEZE`** = **`true`** |

## Staged sanitized artifacts (nine-file allowlist)

| File | Purpose |
|------|---------|
| `DISPOSABLE_REHEARSAL_RESULT.json` | Public index stub |
| `DISPOSABLE_REHEARSAL_RESULT.public.json` | Rehearsal metrics (no raw infrastructure identifiers) |
| `BACKUP_PRODUCTION_CENSUS.public.json` | Backup vs production count table + disclaimer |
| `REAL_BACKUP_REHEARSAL_EVIDENCE.md` | Index + redaction policy |
| `PR552_FOLLOWUP_PR_PLAN.md` | Lossless AST port; **#552 stays open** until follow-up merges |
| `RELEASE_GATE_MATRIX.md` | Passed vs open gates |
| `OWNER_RELEASE_PLAN.md` | Owner GO/NO-GO (canonical) |
| `REHEARSAL_RELEASE_SAFETY.md` | Freeze + rollback caveats (canonical) |
| `SEV1_SANITIZED_EVIDENCE_INTEGRATION.md` | This integration record |

Local-only drafts (`*.proposed.md`, `*.patch`, operator summaries) are **not** staged.

## PR #552

`PR552_FOLLOWUP_PR_PLAN.md` — port AST business logic after #564 merge; **do not close #552** until follow-up lands.

## Owner next step (separate authorization)

1. Review `git diff --cached` for residual sensitivity.
2. If satisfied, **commit** to `draft/alembic-sev1-reconciliation` and push to PR #564.
3. Keep private archive outside Git; never `git add -A` on the audit pack without allowlist review.
