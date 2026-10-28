# SEV1 Alembic reconciliation — owner release plan (revised draft)

**Status:** `HOLD_NO_MERGE` → agent deliverable: **`SEV1_RECONCILIATION_FINAL_REVIEW_READY`** (pending owner sign-off + operator backup rehearsal)  
**PR:** [#564](https://github.com/Shebahati/Karzar/pull/564) (draft)  
**Attested `origin/main`:** `d0db312cd0db8bd320d54e53c32119a1e733c972`

## Live attestation (unchanged)

| Signal | Value |
|--------|--------|
| DB | `karzar_staging` (CR-011) |
| `alembic_version` | **`d2e3f4a5b6c7`** |
| `ast_catalog_execution_batches` | present |
| `home_bestseller_selection` | present |
| `hero_design_*` | **absent** (3 tables) |
| API | healthy under **recovery entrypoint (Alembic skipped)** |
| Live backend tree | `/opt/karzar/Karzar` — **`frontend/` excluded** from backend rsync (`deploy-tree-lib.sh`) |

## Migration graph design (preferred: additive merge)

| Revision | Role | Mutable in this PR? |
|----------|------|---------------------|
| `d2e3f4a5b6c7` | AST journal table | **No** — byte-identical to PR #552 blob `6b3ec835…` |
| `f2a3b4c5d6e7` | Hero DDL + R0 seed | **No** — restored to original parents `(a2b3, a3f410)` |
| **`g9h0i1j2k3l4`** | **Empty merge** of `(f2a3, d2e3)` | **New** — single head |

### Why not re-parent `f2a3`?

| Approach | CI / fresh DB | Env already at **`f2a3`** | Live at **`d2e3`** | History honesty |
|----------|---------------|---------------------------|---------------------|-----------------|
| Re-parent `f2a3` → `(a2b3, d2e3)` | Works | **Invalidates applied merge metadata** | Works | **Rewrites published revision meaning** |
| **Additive merge `g9h0…`** | Works | **`upgrade head` → applies `d2e3` + merge** | **`upgrade head` → applies `f2a3` + merge** | **Preserves `f2a3` and `d2e3` bodies** |

**Preferred:** additive merge **`g9h0i1j2k3l4`**.

## Hero R0 packaging (production-correct)

| Layer | Mechanism |
|-------|-----------|
| Source of truth | `app/data/seeds/hero_design_r0.json` + sidecar `.sha256` (`1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674`) |
| Backend deploy tree | Tracked under `app/` — **included** when `frontend/` is excluded |
| Staging API image | `deploy/staging/Dockerfile.staging` copies seed → `/app/frontend/Storefront/public/hero-design.json` for **`f2a3` path** |
| Dev API image | Root `Dockerfile` — same COPY |
| Tests | `test_backend_deploy_tree_excludes_frontend_but_includes_seed`, `test_staging_dockerfile_injects_hero_pack_for_f2a3_path` |

**Not assumed:** monorepo `COPY . .` alone on live backend tree.

## `RUN_MIGRATIONS` / `KARZAR_MIGRATION_MODE` boundaries

| Mode | `RUN_MIGRATIONS` | Alembic on container start | Drift visibility |
|------|------------------|----------------------------|------------------|
| **`recovery` (default; current live)** | ignored | **Skipped** | Pending `f2a3` + merge — intentional until owner window |
| **`normal` (steady post-GO)** | must be `0` | **Skipped** | **Fail-closed boot** if `alembic current` ≠ `KARZAR_EXPECTED_ALEMBIC_HEAD` |
| **`authorized-upgrade` (maintenance only)** | **`1` required** | **`upgrade head` + verify expected head** | Owner-operated; requires backup + disposable rehearsal first |

**Production policy:** do **not** enable auto-migrations on production (`recovery` or `normal` only). Never set `RUN_MIGRATIONS=1` on production compose without an explicit authorized maintenance window.

## Disposable restore rehearsal (mandatory before GO)

| Gate | Mechanism |
|------|-----------|
| Isolation | `scripts/ops/alembic_sev1_isolation.py` — attested `REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER` must match target and **≠** live `7664189378775347234` |
| Orchestration | `scripts/ops/alembic_sev1_disposable_rehearsal.sh` — creates `karzar_sev1_reh_*` only; **never** `karzar_staging` on live cluster |
| Correctness | `scripts/ops/alembic_sev1_rehearsal_verify.py` — source `d2e3`, head `g9h0`, AST/products preserved, `a2b3` lifecycle, 3 hero tables, R0 SHA, DB readiness |
| Evidence | `audit/.../DISPOSABLE_REHEARSAL_RESULT.json` — `COMPLETED` or `FAILED` (Alembic exit alone is insufficient) |

## Staging backend image proof

| Step | Command / test |
|------|----------------|
| Backend-only context | `scripts/ops/build_staging_backend_deploy_context.sh` (mirrors `karzar_backend_rsync_excludes`) |
| Build (operator / VPS) | `KARZAR_STAGING_DOCKER_PROOF=1 bash scripts/ops/staging_backend_docker_proof.sh` |
| Integrity | Dockerfile `RUN` asserts hero pack SHA == `hero_design_r0.sha256` |
| CI/local | Context + Dockerfile static tests; full image build gated on `KARZAR_STAGING_DOCKER_PROOF=1` |


## GO / NO-GO gates

### NO-GO (current)

- [ ] Owner accepts **`HOLD_NO_MERGE`** until disposable restore rehearsal passes
- [ ] Live backup restore rehearsal **not executed** in agent workspace (see `DISPOSABLE_REHEARSAL_RESULT.json`)
- [ ] PR #552 / AST tooling alignment unresolved (B1)

### GO (all required)

1. **Merge PR #564** (after owner sign-off only — **not authorized now**).
2. **Backup** live DB + attestation (`docs/OPERATIONS.md` HC-08).
3. Run `scripts/ops/alembic_sev1_disposable_rehearsal.sh` on **isolated** Postgres with recent backup:
   - `alembic_before` = `d2e3f4a5b6c7`
   - AST row counts preserved
   - `products` count unchanged
   - `alembic_after` = `g9h0i1j2k3l4`
   - `hero_design_*` = 3 tables; R0 SHA verified
   - `a2b3` lifecycle objects present (manual `\d` / catalog check on rehearsal DB)
4. **Deploy** new API image (staging Dockerfile includes hero seed COPY).
5. Set **`RUN_MIGRATIONS=1`** for **one** maintenance recreate **or** run manual `alembic upgrade head` once.
6. Smoke: `/ready`, `/api/v1/storefront/hero-design`, AST apply gates unchanged.
7. Restore recovery policy: either keep `RUN_MIGRATIONS=0` until verified, then enable permanently.

## Recovery procedure (validated in isolation only)

1. Keep live API on **entrypoint override** (no Alembic) — **do not change during HOLD**.
2. After GO merge + image: **rehearse first** on disposable DB (script above).
3. Production window: backup → `alembic upgrade head` → verify head `g9h0…` → smoke → remove skip override **only if** `RUN_MIGRATIONS=1` policy approved.

## Source / image identities

| Artifact | Identity |
|----------|----------|
| Reconciliation commit | PR #564 HEAD (post-revision push) |
| `d2e3` file | git blob `6b3ec8350c6e5868d55293905a4325e32c21b42d` |
| Hero seed | SHA256 `1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674` |
| Alembic head (post-merge) | **`g9h0i1j2k3l4`** |
| Staging image build | `deploy/staging/Dockerfile.staging` from `/opt/karzar/Karzar` backend tree |

## Remaining blockers

| ID | Blocker |
|----|---------|
| B1 | PR #552 overlap / AST program alignment |
| B2 | **Mandatory backup restore rehearsal** not completed (operator) |
| B3 | Live **`a2b3`** lifecycle schema attestation on rehearsal clone |
| B4 | Compose policy for `RUN_MIGRATIONS` after recovery |
| B5 | Owner explicit **GO** on additive merge + Dockerfile seed COPY |

## Explicit non-actions

No production migration, stamp, deploy, container recreate, merge, or live DB mutation performed in this revision.
