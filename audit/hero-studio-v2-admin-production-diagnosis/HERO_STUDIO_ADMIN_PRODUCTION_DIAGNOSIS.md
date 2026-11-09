# Hero Studio — Admin production diagnosis

**Token:** `HERO_STUDIO_ADMIN_PRODUCTION_DIAGNOSIS_COMPLETE`  
**Date:** 2026-11-09  
**Scope:** Read-only production verification + Admin-only code correction (no deploy/restart/DB/publish).

## Production symptoms

- Hero Studio preview stage and slide thumbnails show broken imagery on `https://admin.karzartools.com`.
- Amber status note and publication toasts still implied static JSON / “storefront unchanged” semantics from pre–API-read cutover.

## Root cause — missing preview images (primary)

| Check | Result |
|-------|--------|
| Draft pack image URLs | Relative paths e.g. `/images/hero/reborn-5/photo-20261021-v2/H01-special-offers-desktop-16x9.webp` |
| Browser resolves against | Admin origin (`admin.karzartools.com`) |
| Storefront HEAD | `https://www.karzartools.com/.../H01-special-offers-desktop-16x9.webp` → **HTTP 200** |
| Admin HEAD | `https://admin.karzartools.com/.../H01-special-offers-desktop-16x9.webp` → **HTTP 404** |

Deployed Admin image `public/images/hero/` contains only legacy JPG assets (no `reborn-5/` tree). Storefront ships reborn-5 WebPs. E2E symlink helper (`hero-studio-e2e-asset-link.ts`) is test-only and must not be relied on in production.

**Mechanism:** `hero-preview.tsx`, `hero-slide-rail.tsx`, and `hero-slide-picker.tsx` used raw relative URLs as `<img src>` on the Admin host.

## Root cause — misleading copy (secondary)

| Location | Issue |
|----------|--------|
| `hero-studio-status-panel.tsx` | Published summary implied divergence from “static Storefront file” |
| `hero-publication-config.ts` | Success + follow-up toasts treated live shop as unchanged after publish |
| `hero-published-api.ts` | `STOREFRONT_STATIC_HERO_JSON_FA` name legacy; message updated for API-read |

Production Storefront is on **API-read** (`HERO_STOREFRONT_API_READ=1`, revision `207a6fce-cf9a-4301-b5db-7bdd61e6c8af` per cutover audit). After a successful API publish, live shop reads `GET /storefront/hero-design`; unsaved drafts are not live.

## CMS connectivity (unauthenticated baseline)

- `GET /api/v1/cms/hero-design/draft` → **401** without session (expected).
- `GET /api/v1/cms/hero-design/published` → **401** without session (expected).

Authenticated ETag/draft load was not re-run in this pass (no session export). Owner UI observation from prior deploy gate: draft loads when authenticated; failures were preview 404s, not API shape.

## Minimal correction plan (implemented in repo, activation = new Admin image deploy)

1. **`resolveHeroPreviewMediaUrl()`** (`hero-preview-media-url.ts`): prefix `/images/hero/…` with `NEXT_PUBLIC_STOREFRONT_MEDIA_ORIGIN` (default `https://www.karzartools.com`); prefix `/static/uploads/…` with API origin derived from `NEXT_PUBLIC_API_BASE_URL` / `NEXT_PUBLIC_BACKEND_MEDIA_ORIGIN` (FastAPI `StaticFiles` on `api.karzartools.com`). **Does not mutate** pack JSON saved to the server.
2. Wire resolver in `hero-preview.tsx`, `hero-slide-rail.tsx`, `hero-slide-picker.tsx`.
3. Update Farsi status/publication copy for API-read; single success toast after publish.
4. Optional build arg at Admin image build: `NEXT_PUBLIC_STOREFRONT_MEDIA_ORIGIN=https://www.karzartools.com` (matches default in `env.ts`).

## PR status

- **PR:** https://github.com/Shebahati/Karzar/pull/593 (Admin-only)
- **Branch:** `fix/hero-studio-admin-preview-media-origin`
- **State:** safety-patched; ready for Owner merge review (no auto-merge/deploy)

## Local verification

| Gate | Result |
|------|--------|
| `npm run typecheck` (admin-panel) | pass |
| `npm run lint` (admin-panel) | 0 errors (pre-existing warnings) |
| Vitest `src/features/hero-builder/**` | see PR HEAD (media URL + UI guard tests) |
| Authenticated Playwright | **pending** — run `e2e/hero-studio-v2-visual.spec.ts` after Admin deploy |

## Affected paths (Admin-only PR)

```
frontend/admin-panel/src/config/env.ts
frontend/admin-panel/src/features/hero-builder/lib/hero-preview-media-url.ts
frontend/admin-panel/src/features/hero-builder/lib/hero-preview-media-url.test.ts
frontend/admin-panel/src/features/hero-builder/lib/hero-publication-config.ts
frontend/admin-panel/src/features/hero-builder/lib/hero-published-api.ts
frontend/admin-panel/src/features/hero-builder/ui/hero-builder-shell.tsx
frontend/admin-panel/src/features/hero-builder/ui/hero-preview.tsx
frontend/admin-panel/src/features/hero-builder/ui/hero-slide-picker.tsx
frontend/admin-panel/src/features/hero-builder/ui/hero-slide-rail.tsx
frontend/admin-panel/src/features/hero-builder/ui/hero-studio-status-panel.tsx
```

## Safety attestation

- No production deploy/restart, DB writes, draft save, publish/rollback, Storefront changes, or GitHub Actions executed in this diagnosis/fix pass.
