# PR #563 — final CI blocker remediation (security + Hero E2E)

UTC: 2026-10-28

## Prior HEAD (BBP hang fixed)
- `8bdc0e842e78538e16d7411b17951c4ebdfad8f8`
- Backend run `40657141691`: all 12 BBP PG concurrency tests **PASSED**; job failed on unrelated tests.

## Blocker 1 — `test_inferred_live_rejects_mock_payment`

### Root cause
Backend CI exports `KARZAR_DATA_PLANE=development` and `APP_ENV=development`.  
`Settings(_env_file=None, **kwargs)` still reads process env (pydantic-settings). Inferred-live cases use `APP_ENV=staging` + `POSTGRES_DB=karzar_staging` but inherited explicit `development` plane prevented live inference → mock payment allowed → **DID NOT RAISE**.

### Fix (test-only)
- Fixture `clear_inherited_data_plane` (`monkeypatch.delenv("KARZAR_DATA_PLANE")`) on inferred-live and production-live-guard tests.
- Files: `tests/test_p3_security.py`

### Local verification (`KARZAR_DATA_PLANE=development`)
- `TestLivePlaneProviderGuards`: **9 passed** (mock + console inferred live, explicit live, production mock guard).

### Separate policy note (unchanged contract)
`APP_ENV=development` + explicit `KARZAR_DATA_PLANE=development` + `POSTGRES_DB=karzar_staging` remains a documented fail-closed import guard (`tests/test_property_dictionary_import_safety.py::test_inferred_development_with_live_db_name_refused`). Not altered in this remediation.

## Blocker 2 — Hero E2E `hero-calibrated-campaign.spec.ts` @ 390×844

### Root cause
Mobile `HeroSheetStrip` renders **next | current | prev** compact canvases. E2E `activeHero()` used the first `:visible` `[data-testid=campaign-hero-compact"]`, which matched the **offscreen next** slide (DOM order), yielding **0px** right inset vs parent.

Evidence: CI artifact `karzar-calibrated-hero-review` on run `40657141678` (390×844-H01.png captured before failure on margin assert).

### Fix
1. **E2E:** `heroForSlide()` scopes compact/fullbleed hero by slide **heading** within the hero region; compact margin uses `expect.poll` for stable geometry (≥19px).
2. **Component (narrow):** parked next/prev strip slides use `contentVisible={false}` so offscreen copy is not exposed (`designed-hero.tsx`).

Files:
- `frontend/Storefront/e2e/hero-calibrated-campaign.spec.ts`
- `frontend/Storefront/src/components/home/designed-hero.tsx`

## Preserved
- BBP concurrency harness + matrix (`8bdc0e84` lineage).
- `HERO_STUDIO_API_PUBLISH=False`, `BRAND_BULK_PRICE_APPLY_ENABLED=False`.
- Alembic head `h8i9j0k1l2m3`.

## CI expectation
Fresh GitHub runs required on post-remediation HEAD (this commit).

## Verified CI (2026-10-28)
| Job | Run | HEAD | Result |
|-----|-----|------|--------|
| Backend CI (test 16m, aods, lint) | [40662755751](https://github.com/Shebahati/Karzar/actions/runs/40662755751) | `6f5d4e1f` | **success** |
| Frontend CI (storefront-e2e incl. hero spec) | [40662755685](https://github.com/Shebahati/Karzar/actions/runs/40662755685) | `6f5d4e1f` | **success** |

Intermediate commits: `bbe39466` (security + first e2e pass), `6f5d4e1f` (AODS naming + heading-ancestor e2e).
