# Hero Studio V2 — Phase 2A deliverables

**Scope:** Admin frontend only (`frontend/admin-panel`). No backend, flags, or production changes.

## UI changes

- RTL three-column workspace on `/cms/hero-design`: slide rail (right), preview (center), edit panel (left).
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

## Screenshots

- **Before:** three-phase tabs (اسلایدها / داک / تنظیمات) on `origin/main` pre-2A — capture from git parent if needed.
- **After:** `audit/hero-studio-v2-phase2a/screenshots/` (when Playwright capture run).

## Tests (local)

See PR body for exit codes.
