# Admin draft ETag after publish / rollback (tracked defect)

**Scope:** Hero Studio Admin (`use-server-hero-draft.ts`), not Storefront Phase 2C.

## Observed behavior (Phase 2B)

After successful **Publish** or **Rollback**, `syncDraftAfterPublication()`:

- **Clean draft:** full reload from server (safe).
- **Dirty draft:** refreshes `draftEtag` + `baselinePackRef` but **keeps local editor state** (toast: local edits preserved).

## Risk

An operator with **unsaved local edits** can still press **Save** after publication. The save may target a **stale baseline** relative to the new server `lock_version` / pack content, or apply local deltas onto a baseline that no longer matches what was published.

## Fix

Implemented in PR **Admin ETag safety** (`feat/hero-studio-admin-etag-safety`). See `audit/hero-studio-admin-etag-safety/DELIVERABLES.md`.

## Original requirements (separate PR)

1. When dirty after publish/rollback sync, set `saveBlockedReason` (e.g. `server_revision_advanced`).
2. Disable **Save** until explicit **Reload from server** or **Discard local edits**.
3. Never auto-merge local slides onto the new baseline without user confirmation.
4. Preserve **412** conflict handling on forced save attempts.

## Phase 2C stance

Document only. Storefront unified read does not depend on this fix. Cutover remains blocked until Admin save gate ships or Owner accepts operational discipline.
