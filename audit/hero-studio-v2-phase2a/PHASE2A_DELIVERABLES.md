# Hero Studio V2 — Phase 2A deliverables

**Scope:** Admin frontend only (`frontend/admin-panel`). No backend, flags, or production changes.

## UI changes

- RTL workspace on `/cms/hero-design`: slide rail, center preview, edit panel. Below 1680px viewport width the settings column stacks under the preview (full content width) so the preview stays readable at 1280/1440; three columns from 1680px+.
- Legacy **انتشار روی سایت** removed from main flow; replaced with disabled **انتشار (غیرفعال)** + explanation.
- Draft state badges, static-JSON storefront warning, published pointer summary (read-only API).
- Mobile preview uses `mobileImageUrl` when device mode is mobile.
- Reborn-5 campaign: drag/position controls locked (preview + settings).

## ETag / server draft (unchanged)

- `use-server-hero-draft.ts`, `hero-draft-api.ts`, `pack-serialization.ts` — **not modified** for save/load semantics.
- Save still uses `PUT /cms/hero-design/draft` with `If-Match` strong ETag.

## Preview vs Storefront (known)

| Topic | Builder preview | Live Storefront |
|-------|-----------------|-----------------|
| Layout | Single-slide approximate stage | `DesignedHero` campaign geometry + sheet motion |
| Desktop positions | Draggable when not reborn-locked | Fixed campaign layout for reborn-5 IDs |
| Category dock | Embedded in desktop preview | Separate `HeroCategoryOrbs` below hero |
| Data source | Server draft | Static `hero-design.json` in shop image (today) |

## Screenshots (Playwright mock, 2026-11-09)

| Viewport | Before (`7feb2f10`) | After (PR #588) |
|----------|---------------------|-----------------|
| 1440×900 | `screenshots/before/hero-design-1440x900.png` | `screenshots/after/hero-design-1440x900.png` |
| 1280×800 | `screenshots/before/hero-design-1280x800.png` | `screenshots/after/hero-design-1280x800.png` |
| 390×844 | `screenshots/before/hero-design-390x844.png` | `screenshots/after/hero-design-390x844.png` |

**Asset mapping (test-only):** `e2e/hero-studio-global-setup.ts` symlinks `Storefront/public/images/hero/reborn-5` into Admin `public/` when `HERO_STUDIO_E2E=1` (Playwright `globalSetup`). Screenshots wait for workspace hydration, fonts, and hero images (`complete` + `naturalWidth > 0`); after-capture also asserts desktop vs mobile `src`.

## Dock mode UX (Phase 2A review)

- Shared `HeroStudioToolbar` exposes **ذخیرهٔ پیش‌نویس** in dock workspace.
- Draft load error + ETag conflict banners remain visible in dock mode.

## Tests (local)

See PR body for exit codes.
