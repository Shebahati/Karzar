# PR #552 — lossless follow-up PR plan (AST program port)

**Target base:** `main` after merge of PR **#564**
**PR #552 disposition:** Keep open until this follow-up merges or supersedes with checklist.

## Scope

| In scope | Out of scope |
|----------|--------------|
| All PR #552 paths except `d2e3` migration | Re-landing `alembic/versions/d2e3f4a5b6c7_*.py` (already on `main` via #564) |
| `scripts/catalog_target/ast_price_catalog_*.py` | SEV1 merges, migration gate, Hero R0 (#564) |
| `scripts/ops/ast_price_catalog_apply_once.py` | Production pricing APPLY |
| Tests `tests/test_ast_price_catalog_*` | Unrelated hero UI (#552 `campaign-hero-slide.tsx` — rebase/drop per main) |
| `audit/ast-price-and-catalog-20261024/sanitized/**` | |
| Registry rows for AST program in `aods/registry/document-registry.yaml` | |

## Suggested branch name

`feat/ast-price-catalog-program-port-from-552`

## Execution steps

1. Branch from post-#564 `main`.
2. Cherry-pick or replay PR #552 commits; **drop** any commit that only adds `d2e3` migration (file already identical on `main`).
3. Merge `document-registry.yaml` with #564 SEV1 rows — **union**, no deletions.
4. Rebase-resolve `tests/test_brand_logo_url_migration_integration.py` and `tests/test_knowledge_unit_dimensions_prompt150.py` (already touched by both PRs).
5. Run full backend CI including `tests/test_ast_price_catalog_*` and manifest gate tests.
6. Open PR referencing #552: “AST program port; migration superseded by #564.”
7. Close #552 only after merge with owner sign-off on manifest/signature program continuity.

## Acceptance (follow-up PR)

- [ ] All AST apply/reconcile/manifest/signature modules present on `main`
- [ ] No second `d2e3` Alembic file
- [ ] AODS registry includes AST sanitized audit paths
- [ ] CI green; no production APPLY in PR
- [ ] Owner acknowledges #552 retired by link to new PR number

## d2e3 equivalence record

Git blob **`6b3ec8350c6e5868d55293905a4325e32c21b42d`** on #552, #564, and `main` (post-#564) — do not duplicate.
