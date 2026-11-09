# Hero Studio V2 Phase 2C — Unified Storefront hero read

## Audit: sources before 2C

| Layer | Mechanism |
|-------|-----------|
| **SSR** (`page.tsx`) | `readPublishedHeroDesignPack()` — static file or API when `HERO_STOREFRONT_API_READ=1` |
| **Hydration** | `initialDesignedHeroPack` props into `Hero` |
| **Client refetch** | `useDesignedHeroPack` → **`fetch("/hero-design.json")`** (always static) |

**Defect:** API mode SSR could show DB-backed pack while React Query refetch replaced it with static JSON.

## Phase 2C contract

| Mode | Selector | SSR + BFF + client |
|------|----------|-------------------|
| Default | `HERO_STOREFRONT_API_READ` unset / `0` | `public/hero-design.json` (file SHA256 etag) |
| API | `HERO_STOREFRONT_API_READ=1` | `GET /api/v1/storefront/hero-design` (revision etag) |

- Browser reads **`GET /api/storefront/hero-design`** (same-origin BFF) only.
- React Query key: **`["hero-design-pack", source]`** — revision identity lives in query data (R0→R1).
- **Client fail-closed:** stale reuse only when BFF returns HTTP 200 + `readStatus: stale_verified_cache`; browser never honors `fallbackMeta.staleCache` on non-2xx.
- API failures: reuse last **verified API** in-process cache only for **transient** errors (timeout, 429, 5xx) within **`VERIFIED_API_HERO_CACHE_MAX_AGE_MS` (5m)** — **no static fallback**; 404/4xx clears cache.
- `304` without local verified cache → unconditional upstream fetch (multi-instance safe).
- BFF exposes `readStatus`, `staleCache`, `staleCacheAgeMs`, `apiErrorStatus` + `X-Hero-Read-Status` headers.
- API mode with no pack: **`HeroDesignUnavailable`** — not the legacy orb carousel.

## Safety (production today)

| Gate | Value |
|------|-------|
| `HERO_STOREFRONT_API_READ` | **0** (default) |
| `HERO_STUDIO_API_PUBLISH` | **false** |
| Admin `NEXT_PUBLIC_HERO_STUDIO_PUBLICATION_UI` | **false** |

No cutover in this PR.

## Cutover plan (Owner-only, later)

1. Run parity audit (`scripts/ops/hero_design_parity_audit.py`) until `content_parity: true`.
2. Rebuild **Storefront** image with `HERO_STOREFRONT_API_READ=1` (staging first).
3. Verify SSR + client hero via BFF on staging; API 404/5xx → **`HeroDesignUnavailable`** (not legacy orb carousel).
4. Playwright in this PR covers **mock BFF** + static UI — **not** full `HERO_STOREFRONT_API_READ=1` SSR integration (Vitest server tests).
5. Enable on production Shop image only — **no** Admin/API publish flags required for read path.
6. Rollback: redeploy previous Shop image with `HERO_STOREFRONT_API_READ=0` or prior tag.

## Rollback (code)

Revert Storefront Phase 2C deploy; static `hero-design.json` in image remains live.

## Related

- Parity evidence: `HERO_SOURCE_PARITY_REPORT.json`
- Admin save gate: `ADMIN_DRAFT_ETAG_POST_PUBLISH.md`
