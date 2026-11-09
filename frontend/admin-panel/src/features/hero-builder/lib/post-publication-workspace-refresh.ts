import type { DraftPublicationSyncResult } from "./draft-post-publication-safety";

export type PostPublicationRefreshDeps = {
  reloadPublished: () => Promise<void>;
  reloadRevisions: () => Promise<void>;
  syncDraftAfterPublication: () => Promise<DraftPublicationSyncResult>;
};

/** Always runs draft sync after publication APIs succeed (never skips silently). */
export async function runPostPublicationWorkspaceRefresh(
  deps: PostPublicationRefreshDeps,
): Promise<DraftPublicationSyncResult> {
  await deps.reloadPublished();
  await deps.reloadRevisions();
  return deps.syncDraftAfterPublication();
}
