# Admin V2 + Hero Studio integration report

**Authorization:** `OWNER_ADMIN_V2_HERO_INTEGRATION_IMPLEMENTATION_AUTHORIZED`  
**Status:** `ADMIN_V2_HERO_INTEGRATION_LOCAL_READY_FOR_HUMAN_PUSH` (integration commit local; push/CI pending human)

## 1. Source identity (verified)

| Ref | Expected SHA | Verified |
|-----|----------------|----------|
| `origin/main` | `08cc62a3aa23a9e38800af65cc4d6001a85ac35a` | **yes** |
| PR #553 | `588d2c890e9cefd4fcf61d0855f068a6f28a1229` | **yes** (OPEN) |
| PR #554 | `afb5943cdfad9c883d5e6996888be59d889c7bf3` | **yes** (OPEN) |
| PR #555 | `600484233228e78fd17d908802da6cb28ea6e2bb` | **yes** (OPEN) |
| PR #556 | `dd9e08f3fabf0e78652b190315e54d72fc6d9337` | **yes** (OPEN) |
| PR #559 | `16329bf4026ad6a4d54f0b445da00b2a70bfe849` | **yes** (OPEN) |

`origin/main` Backend + Frontend CI at `08cc62a3`: **success** (runs `40519285206`, `40519285397`, `40519285567`).

## 2. Worktree / branch

- Path: `/home/shebahati/Projects/Karzar-admin-v2-hero-integration`
- Branch: `chore/admin-v2-hero-integration-verify`
- Integration commit: `bad22beb` (merge commit; run `git rev-parse HEAD` after any follow-up commits)

## 3. Merge strategy

1. Regular `--no-ff` merge of `16329bf` (#559) onto `08cc62a3` main.
2. **#553 / #554:** contained in #559.
3. **#555:** one extra commit `60048423` (alembic head assertion) — **not** cherry-picked; integration tests updated to final merge head `h8i9j0k1l2m3` instead of superseded `c3d4e5f6a7b8` / `f6e5d4c3b2a1` alone.
4. **#556:** commits `ccbf3b01`, `dd9e08f3` — mobile dark-mode Playwright smoke **already present** in #559 tree (`admin-theme-routes.spec.ts`, `admin-panel-e2e` job).

## 4. Conflicts resolved

| Path | Resolution |
|------|------------|
| `openapi/v1.json` | Regenerated from `app.openapi()` (170 paths) |
| `tests/test_brand_logo_url_migration_integration.py` | Single head `h8i9j0k1l2m3` |
| `tests/test_knowledge_unit_dimensions_prompt150.py` | Merge head + Hero branch ancestry preserved |
| Hero builder UI / API registry | Auto-merged; Hero PR2 + Admin V2 dark mode retained |

## 5. Alembic

- Hero head: `f2a3b4c5d6e7`
- Admin V2 head: `f6e5d4c3b2a1`
- **New merge revision:** `h8i9j0k1l2m3` (`alembic/versions/h8i9j0k1l2m3_merge_hero_studio_and_admin_v2.py`)
- `alembic heads` → **`h8i9j0k1l2m3` (single head)**

## 6. Feature flags (preserved)

- `HERO_STUDIO_API_PUBLISH=False` (`app/core/config.py`)
- `BRAND_BULK_PRICE_APPLY_ENABLED=False` (`app/core/config.py`)
- Next.js **16.4.3** (Storefront + Admin `package.json`)

## 7. Local validation

| Check | Result |
|-------|--------|
| Alembic graph (local CLI) | Single head `h8i9j0k1l2m3` |
| `tests/test_order_attribution.py` + related (sqlite) | **passed** (batch run) |
| `tests/test_hero_design_api.py` (sqlite, no CI env) | **fails** `Invalid host header` — environment mismatch; passes in CI with `USE_POSTGRES_TESTS` + `LOG_TO_FILE=false` |
| Disposable PG rehearsal (dedicated container `karzar_admin_v2_integ_pg`, sysid `7701357119689273377`) | **partial** — host TCP to published ports fails in agent environment; in-network `docker exec` healthy. Full `alembic upgrade` rehearsal should be re-run on owner host or GitHub CI. |
| Full backend pytest / Playwright / builds | **not completed in-agent** — run on push via CI |

**Protected DBs:** no connections to catalog staging (`5436`), scratch, Gate F, or production.

## 8. Human actions

```bash
cd /home/shebahati/Projects/Karzar-admin-v2-hero-integration
git push -u origin chore/admin-v2-hero-integration-verify

gh pr create --draft --base main \
  --head chore/admin-v2-hero-integration-verify \
  --title "chore(admin-v2): Hero + Admin V2 integration verify" \
  --body "Integrates #559 onto post–Hero main with Alembic merge h8i9j0k1l2m3. See audit/admin-v2-hero-integration-2026-10-27/ADMIN_V2_HERO_INTEGRATION_REPORT.md"
```

If push is blocked by Cursor safety hook, use GitHub UI or authorized CLI outside the agent.

## 9. Risks / limitations

- Exact-tree equivalence with #559 **plus** Hero main is **not** identical to #559 alone (expected).
- Full BBP PostgreSQL concurrency matrix requires CI disposable Postgres sentinel (`KARZAR_BBP_DISPOSABLE_PG_SENTINEL`).
- Storefront calibrated-hero E2E on main may still need the PR #561 synchronization fix if not yet on `08cc62a3`; verify on integration PR CI.

**No merge, deploy, migration on production, or APPLY authorized.**
