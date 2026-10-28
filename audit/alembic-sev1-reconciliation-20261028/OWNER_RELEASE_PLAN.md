# SEV1 Alembic reconciliation — owner release plan (DRAFT)

**Status:** `READY_FOR_OWNER_REVIEW`  
**Attested `origin/main`:** `d0db312cd0db8bd320d54e53c32119a1e733c972` (2026-10-28)  
**Draft PR branch:** `draft/alembic-sev1-reconciliation` (not merged)

## Verified live plane (owner attested)

| Signal | Value |
|--------|--------|
| Database | `karzar_staging` (CR-011 live VPS) |
| `alembic_version` | **`d2e3f4a5b6c7`** (single row) |
| `ast_catalog_execution_batches` | **present** (AST Stage‑1 journal) |
| `home_bestseller_selection` | **present** |
| Hero Studio tables (`hero_design_*`) | **absent** (3 tables) |
| API | Temporarily healthy; **entrypoint skips Alembic** (recovery override) |
| Git `main` head (pre‑draft) | **`f2a3b4c5d6e7`** — file **missing** `d2e3` revision |
| Open AST PR | **#552** (`chore/ast-price-catalog-20261024`) — contains `d2e3` blob `6b3ec835…` |

## Root cause

1. **AST migration applied on live** (`d2e3f4a5b6c7`) from PR #552 tooling, **never merged** to `main`.
2. **`main` Hero merge** (`f2a3b4c5d6e7`) merges `(a2b3c4d5e6f7, a3f410b5c6d7)` and seeds Hero tables from `frontend/Storefront/public/hero-design.json`.
3. Live stopped at **`d2e3`** → Hero migrations never ran → API/code expecting Hero tables may be partially disabled or file‑fallback.
4. Re‑enabling stock `docker-entrypoint.sh` **`alembic upgrade head`** against **unreconciled** graph would either **fail** (missing `d2e3` in tree) or **fork** history if operators stamp manually.

## Proposed reconciliation (smallest, preserves revision IDs)

| Step | Action | Touches applied history? |
|------|--------|---------------------------|
| 1 | Add **`d2e3f4a5b6c7_ast_catalog_execution_batches.py`** unchanged (blob `6b3ec8350c6e5868d55293905a4325e32c21b42d`, parent `a3f410b5c6d7`) | **No** on live (already at `d2e3`) |
| 2 | **Edit** `f2a3b4c5d6e7` merge parents → `(a2b3c4d5e6f7, d2e3f4a5b6c7)` instead of `(a2b3, a3f410)` | **Justified graph surgery** — envs that already ran old `f2a3` from `a3f410` are **not** live plane; live never reached `f2a3` |
| 3 | Keep single Alembic head **`f2a3b4c5d6e7`** | — |
| 4 | Gate entrypoint: **`RUN_MIGRATIONS=1`** required to run Alembic (default **skip**) | Prevents accidental schema apply on container recreate during recovery |

**Live forward path after merge + authorized deploy:**

```text
current d2e3  →  alembic upgrade head  →  applies f2a3 only
(creates hero_design_* + R0 seed if absent)
```

**Fresh disposable DB path:**

```text
… → a3f410 → d2e3 → (parallel a2b3 branch) → f2a3 merge
```

## Hero design asset packaging

| Check | Result |
|-------|--------|
| Migration reads pack | `frontend/Storefront/public/hero-design.json` |
| Expected R0 SHA | `1d4e7aa46f2d6f3aa04578be67af18bbb9672e337ef1b1ad8eeaa16acbdae674` |
| Root `Dockerfile` | `COPY . .` — pack **included** (not in `.dockerignore`) |
| Duplicate seed guard | `f2a3` upgrade returns early if `hero_design_published.id=1` exists |

**Blocker:** If live pack on disk diverges from `EXPECTED_R0_SHA`, **`f2a3` upgrade will fail** until pack is aligned or owner approves a forward migration with a new expected SHA.

## Merge ≠ automatic schema change

| Event | Applies DDL? |
|-------|------------|
| Git merge of this PR | **No** |
| GitHub Actions CI `alembic upgrade head` | **Yes, on CI Postgres only** |
| VPS container start (recovery override) | **No** (Alembic skipped) |
| VPS container start after **`RUN_MIGRATIONS=1`** | **Yes** — owner must authorize window + backup |

Do **not** merge and deploy in one step without backup + scratch rehearsal.

## Automated evidence (draft PR)

| Test | Proves |
|------|--------|
| `test_alembic_sev1_reconciliation.py::test_d2e3_migration_file_matches_pr552_blob` | Byte-identical AST migration to PR #552 |
| `test_alembic_sev1_reconciliation.py::test_alembic_single_head_and_production_reconciliation_graph` | Single head `f2a3`, `d2e3` parent `a3f410`, hero merge on `d2e3` |
| `test_alembic_sev1_reconciliation.py::test_hero_design_pack_present_for_f2a3_seed` | Pack file + SHA for Docker/migration |
| `test_alembic_sev1_reconciliation.py::test_ast_revision_equivalent_upgrade_to_head` | Disposable PG: `a3f410` → `d2e3` → `head` |
| `test_knowledge_unit_dimensions_prompt150.py` (updated) | Graph regression |
| `test_brand_logo_url_migration_integration.py` | Prior u6/a3f410 → head path still valid |

Run locally:

```bash
pytest tests/test_alembic_sev1_reconciliation.py -q
USE_POSTGRES_TESTS=1 POSTGRES_SERVER=127.0.0.1 POSTGRES_PORT=5435 \
  POSTGRES_USER=… POSTGRES_PASSWORD=… pytest tests/test_alembic_sev1_reconciliation.py -q
```

## Owner GO checklist (not authorized by this document)

1. Read-only live: `alembic current`; confirm `d2e3`; `\dt hero_design*` absent; AST table row count baseline.
2. Fresh backup + attestation (`docs/OPERATIONS.md`).
3. Restore backup to **disposable** DB → run **`alembic upgrade head`** with draft code → expect **`f2a3`**, Hero tables, AST preserved.
4. Set compose env **`RUN_MIGRATIONS=1`** only for maintenance window OR run **`docker compose exec app alembic upgrade head`** once manually, then keep recovery skip until verified.
5. Smoke: `GET /api/v1/storefront/hero-design`, `GET /ready`, AST catalog apply gates unchanged.
6. Re-enable normal entrypoint policy only after sign-off.

## Remaining blockers

| ID | Blocker |
|----|---------|
| B1 | **PR #552** still open — reconcile overlap (close or merge strategy) so AST Python tooling and migration stay aligned |
| B2 | **Edited `f2a3` revision** — owner must accept merge-parent change (documented above) |
| B3 | **Live `a2b3` lifecycle DDL** not re-attested on VPS — `f2a3` merge requires **`a2b3` + `d2e3`** applied; verify before upgrade |
| B4 | **`RUN_MIGRATIONS` default** — compose/staging env must be updated when exiting recovery or boots will skip migrations |
| B5 | **Scratch restore rehearsal on clone of live backup** — mandatory HC‑08 gate; not executed in this draft |

## Explicit non-actions (this task)

- No production migration, stamp, deploy, container recreate, or schema mutation.
- No merge of draft PR.
- No modification of **`d2e3`** file content (blob preserved).
