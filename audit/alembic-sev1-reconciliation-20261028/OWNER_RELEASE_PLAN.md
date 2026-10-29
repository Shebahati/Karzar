# SEV1 Alembic reconciliation — owner release plan (revised draft)

**Status:** `FINAL_OWNER_REVIEW_READY` — sanitized evidence **committed** on PR branch; **merge/deploy/production maintenance not authorized**
**PR:** [#564](https://github.com/Shebahati/Karzar/pull/564) (draft)
**PR #564 HEAD:** `9bd0fa2497e27e588d49bfe46696d8240ba6e88a`
**Attested `origin/main`:** `322eae442a0640d8103b7fc966f13295bf0e3604` (PR #563 merge)

## Live attestation (unchanged — read-only preflight)

| Signal | Value |
|--------|--------|
| DB | `karzar_staging` (CR-011) |
| `alembic_version` | **`d2e3f4a5b6c7`** |
| `ast_catalog_execution_batches` | present |
| `home_bestseller_selection` | present |
| `hero_design_*` | **absent** (3 tables) |
| Admin V2 brand-pricing / attribution | **absent** on live schema at `d2e3` |
| API | healthy under **recovery entrypoint (Alembic skipped)** |
| Live backend tree | `/opt/karzar/Karzar` — **`frontend/` excluded** from backend rsync (`deploy-tree-lib.sh`) |

## Final Alembic DAG (post–main integration)

Single head after reconciliation merge **`j0k1l2m3n4o5`**.

| Revision | Role | Mutable in this PR? |
|----------|------|---------------------|
| `d2e3f4a5b6c7` | AST journal table | **No** — byte-identical to PR #552 blob `6b3ec835…` |
| `f2a3b4c5d6e7` | Hero DDL + R0 seed | **No** — original parents `(a2b3, a3f410)` |
| `f6e5d4c3b2a1` | Admin V2 merge (brand pricing + attribution) | **No** — from merged main |
| `h8i9j0k1l2m3` | Empty merge `(f2a3, f6e5)` | **No** — from merged main (Admin V2 + Hero Studio) |
| **`g9h0i1j2k3l4`** | Empty merge `(f2a3, d2e3)` | **Yes (PR #564)** — published on draft branch only; **never applied on live** |
| **`j0k1l2m3n4o5`** | Empty merge `(g9h0, h8i9)` | **Yes (this reconciliation)** — **sole Alembic head** |

### Why preserve `g9h0` and add `j0k1`?

| Approach | CI / fresh DB | Env at **`f2a3`** | Live at **`d2e3`** | Env at **`h8i9`** | History honesty |
|----------|---------------|-------------------|---------------------|-------------------|-----------------|
| Re-parent draft `g9h0` only | Risky if any disposable DB stamped `g9h0` | Varies | Works | **Two heads with main** | Rewrites unpublished merge parents |
| **Keep `g9h0` + additive `j0k1`** | Works | **`upgrade head` → `d2e3` + `g9h0` + `h8i9` path + `j0k1`** | Same from `d2e3` | **`upgrade head` → `j0k1` only** | **Preserves `d2e3`, `f2a3`, `f6e5`, `h8i9`, `g9h0` bodies** |

**`g9h0` application status:** Live preflight attests **`d2e3` only**. No evidence that `g9h0` was applied outside disposable/CI testing; preserving `g9h0` avoids rewriting draft merge metadata.

### Upgrade paths (synthetic — not run on live)

| Start revision | Expected path to head |
|----------------|------------------------|
| Fresh | Full chain → **`j0k1l2m3n4o5`** |
| **`d2e3f4a5b6c7`** (live) | `f2a3` (if not applied) → `g9h0` → parallel Admin V2 branch via `f6e5` → `h8i9` → **`j0k1`** |
| **`f2a3b4c5d6e7`** | `d2e3` + `g9h0` OR `f6e5` + `h8i9` → **`j0k1`** |
| **`h8i9j0k1l2m3`** | `g9h0` lineage from other parent → **`j0k1`** |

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
| **`recovery` (default when env unset)** | ignored | **Skipped** | Pending migrations — intentional until owner window |
| **`normal` (steady post-GO)** | must be `0` | **Skipped** | **Fail-closed boot** if `alembic current` ≠ `KARZAR_EXPECTED_ALEMBIC_HEAD` |
| **`authorized-upgrade` (maintenance only)** | **`1` required** | **`upgrade head` + verify expected head** | Owner-operated; requires backup + disposable rehearsal first |

**Unset vs invalid:** Entrypoint sets **`recovery` only when `KARZAR_MIGRATION_MODE` is unset** (`${KARZAR_MIGRATION_MODE+x}`). **Explicit empty** → `empty_KARZAR_MIGRATION_MODE` exit 1; **invalid** → `unknown_KARZAR_MIGRATION_MODE`. Tested via `sh docker-entrypoint.sh` in `tests/test_docker_entrypoint_migration_gate.py`. **Recovery does not auto-upgrade.**

**Production policy:** do **not** enable auto-migrations on production (`recovery` or `normal` only). Never set `RUN_MIGRATIONS=1` on production compose without an explicit authorized maintenance window.

**Post-GO expected head:** `KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5`

## Disposable restore rehearsal (mandatory before GO)

| Gate | Mechanism |
|------|-----------|
| Isolation | `alembic_sev1_isolation.py` — disposable **`system_identifier`** / **`data_directory`** / **`REHEARSAL_ATTESTED_INSTANCE_ID`** attested on rehearsal instance; **≠** production live cluster (numeric values in private archive only) |
| Orchestration | `scripts/ops/alembic_sev1_disposable_rehearsal.sh` — creates `karzar_sev1_reh_*` only; **never** `karzar_staging` on live cluster |
| Correctness | `scripts/ops/alembic_sev1_rehearsal_verify.py` — source `d2e3`, head **`j0k1l2m3n4o5`**, AST/products preserved, `a2b3` lifecycle, 3 hero tables, R0 SHA, Admin V2 tables, order attribution columns, DB readiness |
| Evidence | **`DISPOSABLE_REHEARSAL_COMPLETED`** — see `DISPOSABLE_REHEARSAL_RESULT.public.json`, `BACKUP_PRODUCTION_CENSUS.public.json`, `REAL_BACKUP_REHEARSAL_EVIDENCE.md`. Count match ≠ row-level equivalence. |

## Staging backend image proof

| Step | Command / test |
|------|----------------|
| Backend-only context | `scripts/ops/build_staging_backend_deploy_context.sh` (mirrors `karzar_backend_rsync_excludes`) |
| Build (operator / VPS) | `KARZAR_STAGING_DOCKER_PROOF=1 bash scripts/ops/staging_backend_docker_proof.sh` |
| Integrity | Dockerfile `RUN` asserts hero pack SHA == `hero_design_r0.sha256` |
| CI/local | Context + Dockerfile static tests; full image build gated on `KARZAR_STAGING_DOCKER_PROOF=1` |

## Backup restoration requirements (production window)

- HC-08 backup + offsite attestation before any **`authorized-upgrade`** on live.
- Restore drill on **disposable** Postgres — **completed** (2026-10-28); sanitized public JSON prepared for Git.
- Disk: owner attestation **~75% used / ~25 GB available** on VPS (2026-10-28) — confirm headroom before **production** restore/migration window (prior preflight cited ~89%).

## Schema ↔ application compatibility (live at `d2e3`)

Production DB remains at **`d2e3f4a5b6c7`**. PR #564 **code** includes Hero Studio routes and Admin V2 ORM surfaces that **require** migrations through **`f2a3`**, **`f6e5`/`h8i9`**, and final **`j0k1`**.

| Surface | At schema `d2e3` | New API image + `recovery` (no migration) |
|---------|------------------|-------------------------------------------|
| Core catalog / checkout (pre-Hero paths) | Works | Generally OK if routes unchanged |
| `/api/v1/storefront/hero-design` | **No `hero_design_*` tables** | **DB errors (500)** on query — not safe to expose |
| Hero CMS publish/rollback | Tables absent | **500**; keep **`HERO_STUDIO_API_PUBLISH=false`** |
| Admin V2 brand pricing (`brand_price_operations`) | **Absent** | **500** if admin V2 enabled |
| Order `acquisition_*` columns | **Absent** | **500** on attribution-aware order paths |

**Mandatory publish order (no compatibility proof → no new API on old schema):**

1. **Pre-merge:** disposable rehearsal **done**; owner reviews public evidence (`9bd0fa24`).
2. **Merge #564 only** (graph + gate + docs) — **no production deploy yet** unless explicitly scoped.
3. **If** deploying backend before migration: stay on **pre–Hero/Admin-V2 API image** **OR** keep **`KARZAR_MIGRATION_MODE=recovery`** and **do not** enable Hero publish / Admin V2 / attribution-dependent admin flows.
4. **Authorized maintenance window (required before Hero/Admin V2):** HC-08 backup + **offsite** attestation → `authorized-upgrade` to **`j0k1l2m3n4o5`** → verify fingerprints / smoke.
5. Switch steady state to **`normal`** + `KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5`.
6. **Separate owner gates** for Hero publish, Admin V2 activation, AST pricing APPLY.

**Forbidden:** deploy merged API expecting Hero/Admin V2 while DB remains at **`d2e3`** without proven graceful degradation.

## Rollback / NO-GO (production)

| Requirement | Why |
|-------------|-----|
| **Off-server backup** + integrity attestation before maintenance | HC-08; VPS-only backup **≠** disaster recovery |
| **Transaction-preserving rollback plan** | Post-upgrade rollback = **restore backup**, not `alembic downgrade` across merges |
| **NO-GO if** offsite not proven, disk headroom rejected, or maintenance window without restore drill acceptance | |
| **NO-GO if** treating disposable restore success as proof production rollback preserves commerce transactions | Rehearsal proves **upgrade path**, not live rollback economics |
| **NO-GO if** merge deploy + `recovery` while enabling Hero/Admin V2 product flags | Schema mismatch |

Successful disposable restore **does not** imply safe production rollback.

## PR #552 overlap (duplicate revision prevention)

| Topic | Resolution |
|-------|------------|
| AST migration body | PR #564 carries **`d2e3f4a5b6c7`** with git blob **`6b3ec8350c6e5868d55293905a4325e32c21b42d`** — same artifact PR #552 intended |
| Graph | PR #564 adds **`g9h0`** + **`j0k1`**; main adds **`f6e5`** + **`h8i9`**; **do not merge PR #552** if it introduces conflicting `d2e3` file or alternate graph |
| Operator action | **Do not close #552** until AST program ports via follow-up PR (`PR552_FOLLOWUP_PR_PLAN.md`). **#564 supersedes #552 for `d2e3` migration only.** |

## Recovery and rollback limitations

- **Recovery mode** keeps API up without applying migrations; schema drift remains until authorized window.
- **Rollback** after `authorized-upgrade` is **restore-from-backup**, not `alembic downgrade` across merge revisions. Disposable restore success **does not** prove production rollback is safe.
- No `alembic stamp` to hide missing migrations.

## GO / NO-GO gates

### NO-GO (production maintenance — review complete, GO not granted)

- [x] Sanitized rehearsal evidence **committed to Git** (`9bd0fa24`)
- [ ] PR #552 AST program **follow-up PR** plan accepted (B1)
- [ ] Offsite backup / OFFSITE_RECOVERY_PROVEN (operations)
- [ ] VPS disk headroom sign-off (**75% / ~25 GB free** attested — owner confirm)
- [ ] Owner **merge** authorization (#564)
- [ ] Owner **production maintenance** authorization (`authorized-upgrade`)
- [ ] Publish order accepted (no Hero/Admin V2 on schema `d2e3`)

### GO (strict order — **rehearse before merge authorization**)

1. **Backup** live DB + attestation (`docs/OPERATIONS.md` HC-08).
2. ~~Run disposable rehearsal~~ **Done** — attested restore `d2e3` → `j0k1`, fingerprints preserved, census cross-check documented.
   - `alembic_before` = `d2e3f4a5b6c7`
   - AST row counts preserved; synthetic `products` count unchanged
   - `alembic_after` = **`j0k1l2m3n4o5`**
   - `hero_design_*` = 3 tables; R0 SHA verified; Admin V2 tables + order attribution columns present
3. Owner reviews **`DISPOSABLE_REHEARSAL_RESULT.public.json`**, **`BACKUP_PRODUCTION_CENSUS.public.json`**, and **`REAL_BACKUP_REHEARSAL_EVIDENCE.md`** (+ optional `STAGING_BACKEND_DOCKER_PROOF.json` from VPS).
4. **Owner merge authorization** for PR #564 only after steps 1–3 pass.
5. **Deploy** new API image (after merge); production stays **`KARZAR_MIGRATION_MODE=recovery`** until authorized maintenance window.
6. Authorized maintenance: `KARZAR_MIGRATION_MODE=authorized-upgrade`, `RUN_MIGRATIONS=1`, `KARZAR_EXPECTED_ALEMBIC_HEAD=j0k1l2m3n4o5` — one window only.
7. Post-upgrade steady state: **`normal`** mode with mandatory expected head (fail-closed on drift).
8. Smoke: `/ready`, `/api/v1/storefront/hero-design`, AST apply gates unchanged.

**Forbidden:** merge PR #564 first and rehearse afterward.

## Source / image identities

| Artifact | Identity |
|----------|----------|
| Reconciliation commit | PR #564 HEAD **`9bd0fa2497e27e588d49bfe46696d8240ba6e88a`** |
| Prior PR #564 tip | `55e3104ec2a9ed73d856daa8658d01f773525cb3` (pre-evidence commit) |
| `d2e3` file | git blob `6b3ec8350c6e5868d55293905a4325e32c21b42d` |
| Hero seed | SHA256 `1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674` |
| Alembic head (post-reconciliation) | **`j0k1l2m3n4o5`** |
| Intermediate draft merge | **`g9h0i1j2k3l4`** (not live) |
| Admin V2 merge on main | **`h8i9j0k1l2m3`** |

## Remaining blockers

| ID | Blocker |
|----|---------|
| B1 | PR #552 AST program — follow-up PR (`PR552_FOLLOWUP_PR_PLAN.md`) |
| B2 | Sanitized evidence in Git | **Done** @ `9bd0fa24` |
| B3 | Offsite backup / OFFSITE_RECOVERY_PROVEN | Open |
| B4 | VPS disk headroom | Owner attestation **75% / ~25 GB** — sign-off open |
| B5 | Production schema ↔ application compatibility plan |
| B6 | Transaction-preserving rollback plan (restore-from-backup; not downgrade) |
| B7 | Owner explicit **merge** + **maintenance** GO |
| — | **`KARZAR_DEPLOY_FREEZE`** — GitHub **`true`** (necessary not sufficient; B7 still required) |

## Explicit non-actions

No production migration, stamp, deploy, container recreate, merge, or live DB mutation performed in this revision.
