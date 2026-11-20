# PR598 / Issue 354 — Current 542-row isolated PG16 test (2026-11-18)

**Status: REVIEW/TEST ONLY. No production APPLY, category creation, Merge or Deploy.**
Previous result: 40 offline Python tests PASS; 1365 current products, 542 moves,
823 protected, 20 soft-deleted excluded, 17 proposed leaves. The 1365 version
has NOT been tested in PostgreSQL until this command returns PASS.

## Why this path exists

Historical SQL renderer and PG16 test runner used the old 1385/550 cohort.
The new path uses the original ledger, verified Nov17 snapshot, verified
Nov18 repeatable-read snapshot and re-computes the offline 1365/542 result.
It byte-compares its four CSV SHA256 digests with the previous output.
The SQL renderer explicitly **refuses 1365 production SQL**, even if a caller
supplies a production approval flag. Only the fixed local disposable
karzar_legacy9_sandbox PostgreSQL database is supported.

## Operator run on laptop only

No SSH, no VPS, no Docker pull, no production database, no secrets:

    (
      set -euo pipefail
      ROOT="$HOME/Projects/Karzar-worktrees/pr598-legacy9"
      BASE="$HOME/Downloads/KARZAR_PR598_LIVE_READONLY_20261117_113242"
      FRESH="$HOME/Downloads/KARZAR_PR598_FRESH_READONLY_20261118_105248"
      REBASED="$HOME/Downloads/KARZAR_PR598_STEP9_REBASED_REVIEW_20261118_160105"
      REPORT="$HOME/Downloads/KARZAR_PR598_CURRENT_542_PG16_$(date +%Y%m%d_%H%M%S).json"

      test "$(git -C "$ROOT" branch --show-current)" = "fix/issue-354-legacy9-taxonomy-resolution"
      test -z "$(git -C "$ROOT" status --porcelain)"
      git -C "$ROOT" pull --ff-only origin fix/issue-354-legacy9-taxonomy-resolution
      cd "$ROOT"
      for f in "$BASE/SUMMARY.json" "$FRESH/SUMMARY.json" "$REBASED/05_REBASE_MANIFEST.json"; do
        test -f "$f" || { echo "BLOCKED: Missing $f" >&2; exit 2; }
      done
      PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
        -s tests -p 'test_legacy9*.py' -v
      test -z "$(printenv DOCKER_HOST || true)" && test -z "$(printenv DOCKER_CONTEXT || true)" || {
        echo "BLOCKED: Docker overrides" >&2; exit 3;
      }
      docker image inspect postgres:16-alpine >/dev/null
      PYTHONDONTWRITEBYTECODE=1 python3 scripts/catalog_target/legacy9_step9_pg_isolated_current.py \
        --baseline "$BASE" --fresh "$FRESH" --rebased "$REBASED" \
        --report "$REPORT" --image postgres:16-alpine
      echo "TEST_REPORT=$REPORT"
    )

No restart, deployment, host volume, network, remote context, or production
credential is required. Runner uses network=none, no mapped ports, tmpfs,
and removes its temporary container in its finally block.

Expected:
- Python tests PASS;
- isolated seed: 1365 products and 135 original categories;
- validate-only SQL rolls back;
- deliberate title drift fails closed;
- synthetic 542 updates and 17 new category inserts succeed;
- 823 protected assignments are unchanged;
- rollback returns all 1365 assignments;
- duplicate rollback blocked;
- receipt status PASS; production_access=false, production_write=false,
  rebased_review_used=true.

Do **not** treat isolated PASS as permission to apply live. Next required:
independent code review, release-safe 1365 production renderer design,
final live repeatable-read preflight, browser SEO/navigation/redirect tests,
explicit NEW owner authorization for any production changes.
