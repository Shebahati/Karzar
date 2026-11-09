# Hero Studio — Admin post-publication draft safety

## Problem

After Publish/Rollback, dirty workspaces refreshed server ETag **and baseline**, allowing Save against a newer baseline while local editor state targeted the old baseline.

## Fix

| Scenario | Behavior |
|----------|----------|
| Clean workspace | Full `applyLoadedDraft` after publication |
| Dirty workspace | Update `draftEtag` only; **do not** replace `baselinePackRef`; set `saveBlockedReason=server_revision_advanced` |
| Sync failure | `saveBlockedReason=post_publication_sync_failed`; Save disabled |
| Resolution | Operator confirms **Reload from server (discard local)** — existing discard/reload flow; `forceApply` honors discard |
| Concurrency | Module `hero-draft-mutation-lock` (save / publication / publication_sync / draft_reload); `publication_sync` nests under `publication` without waiting for parent idle; post-publish refresh never skips sync; success toasts after sync |

Server validation disabled while `saveBlockedReason` or `publicationSyncBusy` is set.

## Safety

No production publish/rollback. Publication UI remains off by default.
