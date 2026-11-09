import { describe, expect, it, vi } from "vitest";

import { runPostPublicationWorkspaceRefresh } from "./post-publication-workspace-refresh";

describe("runPostPublicationWorkspaceRefresh", () => {
  it("always invokes draft sync after publication metadata reload", async () => {
    const reloadPublished = vi.fn().mockResolvedValue(undefined);
    const reloadRevisions = vi.fn().mockResolvedValue(undefined);
    const syncDraftAfterPublication = vi
      .fn()
      .mockResolvedValue({ kind: "reloaded" as const });

    const result = await runPostPublicationWorkspaceRefresh({
      reloadPublished,
      reloadRevisions,
      syncDraftAfterPublication,
    });

    expect(reloadPublished).toHaveBeenCalled();
    expect(reloadRevisions).toHaveBeenCalled();
    expect(syncDraftAfterPublication).toHaveBeenCalled();
    expect(result.kind).toBe("reloaded");
  });
});
