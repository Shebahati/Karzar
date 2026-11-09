# Hero Studio V2 — Phase 2B deliverables

**Scope:** Admin frontend only. Publication workflow UI + mock fixtures. No production publish activation.

## Features

- Revision history panel (`hero-revision-history-panel.tsx`)
- Published revision summary with timestamp + `publish_comment`
- Server validation against **publishable pack** (`serializeServerDraftPack` + `stablePackJson`); stale/disabled when draft dirty or ETag out of date
- Post-publish/rollback: refresh published + revisions + server draft ETag (`syncDraftAfterPublication`)
- Publish confirmation + step-up (`hero-publish-dialog.tsx`)
- Rollback selection + stale revision guards (`hero-rollback-dialog.tsx`)
- Persian error mapping (`hero-publication-errors.ts`) for 401/403/409/412/422/network
- Draft save / ETag path unchanged (`hero-draft-api.ts`, `use-server-hero-draft.ts`)

## Safety gates

| Gate | Default |
|------|---------|
| `NEXT_PUBLIC_HERO_STUDIO_PUBLICATION_UI` | **false** — publish/rollback buttons disabled label |
| Backend `HERO_STUDIO_API_PUBLISH` | **unchanged false** |
| Storefront static JSON | unchanged |
| Legacy `/api/hero-design/publish` file route | not used |

Success toasts explicitly state **DB-only** — not live storefront proof.

## Production activation requirements (Owner)

1. Storefront API-read compatibility verified for published pack
2. `HERO_STUDIO_API_PUBLISH=true` on API (Owner-only)
3. `NEXT_PUBLIC_HERO_STUDIO_PUBLICATION_UI=true` on Admin image build
4. Coordinated storefront cutover off static JSON (separate program)
5. Post-deploy authenticated publish/rollback smoke on staging

## Security review

- Publish/rollback require `StepUpDialog` → `X-Step-Up-Token` (same pattern as catalog/orders)
- No step-up tokens logged; mock store isolated to `USE_MOCK`
- UI fails closed when backend returns 403 `HERO_STUDIO_API_PUBLISH`
- Stale parent / current revision via `expected_*` fields (409)

## Tests

See PR body for exit codes.
