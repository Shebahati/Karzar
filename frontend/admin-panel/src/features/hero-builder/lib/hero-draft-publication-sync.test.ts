import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";

import { useHeroBuilderStore } from "@/entities/hero";
import type { PublishedHeroPack } from "@/entities/hero";

import * as heroDraftApi from "./hero-draft-api";
import * as mutationLock from "./hero-draft-mutation-lock";
import { runPostPublicationWorkspaceRefresh } from "./post-publication-workspace-refresh";
import {
  acquireHeroDraftMutation,
  heroDraftMutationActive,
  releaseHeroDraftMutation,
  resetHeroDraftMutationLockForTests,
} from "./hero-draft-mutation-lock";
import { useServerHeroDraft } from "./use-server-hero-draft";

vi.mock("@/config/env", () => ({
  env: { USE_MOCK: false, API_BASE_URL: "http://localhost:8000/api/v1" },
}));

const packFixture = JSON.parse(
  readFileSync(resolve(__dirname, "../../../../../../tests/fixtures/hero_design_r0.json"), "utf-8"),
) as PublishedHeroPack;

const draftReady = {
  draft: {
    base_revision_id: "r0",
    draft_json: packFixture,
    lock_version: 2,
    updated_at: "",
  },
  etag: '"hero-draft-2"',
};

describe("syncDraftAfterPublication", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    resetHeroDraftMutationLockForTests();
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockResolvedValue(draftReady);
    useHeroBuilderStore.getState().importProject({
      version: 1,
      activeSlideId: "slide_h01_special_offers",
      slides: [],
      categoryDock: { categories: [] },
      showGrid: false,
      snapToGrid: true,
      gridSize: 4,
      previewDevice: "desktop",
      mobilePreset: "balanced",
    });
  });

  it("blocks save and refreshes ETag only when local edits exist", async () => {
    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 900 });
    });

    const syncResult = await act(async () => result.current.syncDraftAfterPublication());

    expect(syncResult).toEqual({ kind: "etag_blocked", saveBlocked: true });
    expect(result.current.saveBlockedReason).toBe("server_revision_advanced");
    expect(result.current.canSaveDraft).toBe(false);
  });

  it("reloads draft when workspace is clean", async () => {
    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    const syncResult = await act(async () => result.current.syncDraftAfterPublication());

    expect(syncResult.kind).toBe("reloaded");
    expect(result.current.saveBlockedReason).toBeNull();
  });

  it("blocks save when post-publication sync fails", async () => {
    vi.spyOn(heroDraftApi, "loadHeroDraft")
      .mockResolvedValueOnce(draftReady)
      .mockRejectedValueOnce(new Error("network"));

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    const syncResult = await act(async () => result.current.syncDraftAfterPublication());

    expect(syncResult.kind).toBe("failed");
    expect(result.current.saveBlockedReason).toBe("post_publication_sync_failed");
    expect(result.current.canSaveDraft).toBe(false);
  });

  it("saveDraft does not call API while save is blocked", async () => {
    const saveSpy = vi.spyOn(heroDraftApi, "saveHeroDraft");

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 900 });
    });
    await act(async () => result.current.syncDraftAfterPublication());

    await act(async () => result.current.saveDraft());

    expect(saveSpy).not.toHaveBeenCalled();
  });

  it("persists save block when mutation idle wait times out", async () => {
    vi.spyOn(mutationLock, "waitForHeroDraftMutationIdle").mockResolvedValue(false);

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    expect(acquireHeroDraftMutation("save")).toBe(true);
    let syncResult: Awaited<ReturnType<typeof result.current.syncDraftAfterPublication>> | undefined;
    try {
      await act(async () => {
        syncResult = await result.current.syncDraftAfterPublication();
      });
      expect(syncResult?.kind).toBe("failed");
      expect(result.current.saveBlockedReason).toBe("post_publication_sync_failed");
    } finally {
      releaseHeroDraftMutation("save");
    }
  });

  it("waits for in-flight save then completes sync", async () => {
    let resolveSave!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "saveHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSave = resolve;
        }),
    );

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    let syncResult: Awaited<ReturnType<typeof result.current.syncDraftAfterPublication>> | undefined;

    await act(async () => {
      const savePromise = result.current.saveDraft();
      const syncPromise = result.current.syncDraftAfterPublication();
      resolveSave({
        draft: { ...draftReady.draft, lock_version: 3 },
        etag: '"hero-draft-3"',
      });
      await savePromise;
      syncResult = await syncPromise;
    });

    expect(syncResult?.kind).toBe("reloaded");
    expect(result.current.saveBlockedReason).toBeNull();
  });

  it("rejects save while publication sync holds the lock", async () => {
    let resolveLoad!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    let loadCalls = 0;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(() => {
      loadCalls += 1;
      if (loadCalls === 1) {
        return Promise.resolve(draftReady);
      }
      return new Promise((resolve) => {
        resolveLoad = resolve;
      });
    });

    const saveSpy = vi.spyOn(heroDraftApi, "saveHeroDraft");

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    let syncPromise!: ReturnType<typeof result.current.syncDraftAfterPublication>;
    act(() => {
      syncPromise = result.current.syncDraftAfterPublication();
    });
    await waitFor(() => expect(result.current.publicationSyncBusy).toBe(true));

    await act(async () => {
      await result.current.saveDraft();
    });
    expect(saveSpy).not.toHaveBeenCalled();

    await act(async () => {
      resolveLoad(draftReady);
      await syncPromise;
    });
  });

  it("etag-blocks save when local edit happens while refresh is pending", async () => {
    let resolveLoad!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    let loadCalls = 0;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(() => {
      loadCalls += 1;
      if (loadCalls === 1) {
        return Promise.resolve(draftReady);
      }
      return new Promise((resolve) => {
        resolveLoad = resolve;
      });
    });

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    let syncPromise!: ReturnType<typeof result.current.syncDraftAfterPublication>;
    act(() => {
      syncPromise = result.current.syncDraftAfterPublication();
    });
    await waitFor(() => expect(result.current.publicationSyncBusy).toBe(true));

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 910 });
    });

    let syncResult: Awaited<ReturnType<typeof result.current.syncDraftAfterPublication>> | undefined;
    await act(async () => {
      resolveLoad(draftReady);
      syncResult = await syncPromise;
    });

    expect(syncResult?.kind).toBe("etag_blocked");
    expect(result.current.saveBlockedReason).toBe("server_revision_advanced");
    expect(result.current.canSaveDraft).toBe(false);
  });

  it("clears save block after confirmed discard reload", async () => {
    let loadCalls = 0;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(() => {
      loadCalls += 1;
      return Promise.resolve({
        ...draftReady,
        etag: `"hero-draft-${loadCalls}"`,
      });
    });

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 900 });
    });
    await act(async () => result.current.syncDraftAfterPublication());
    expect(result.current.saveBlockedReason).toBe("server_revision_advanced");
    expect(heroDraftMutationActive()).toBeNull();

    await act(async () => {
      result.current.requestDiscardReloadConfirmation();
      await result.current.confirmDiscardAndReloadServerDraft();
    });

    await waitFor(() => expect(result.current.saveBlockedReason).toBeNull());
    expect(result.current.canSaveDraft).toBe(true);
  });

  it("keeps save blocked when authorized reload fails", async () => {
    let loadCalls = 0;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(() => {
      loadCalls += 1;
      if (loadCalls === 1) {
        return Promise.resolve(draftReady);
      }
      if (loadCalls === 2) {
        return Promise.reject(new Error("network"));
      }
      return Promise.reject(new Error("network"));
    });

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    await act(async () => result.current.syncDraftAfterPublication());
    expect(result.current.saveBlockedReason).toBe("post_publication_sync_failed");

    await act(async () => {
      result.current.requestDiscardReloadConfirmation();
      await result.current.confirmDiscardAndReloadServerDraft();
    });

    expect(result.current.saveBlockedReason).toBe("post_publication_sync_failed");
    expect(result.current.canSaveDraft).toBe(false);
  });

  it("nests sync under publication without waiting for parent idle", async () => {
    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    expect(acquireHeroDraftMutation("publication")).toBe(true);
    const started = Date.now();

    let syncResult: Awaited<ReturnType<typeof result.current.syncDraftAfterPublication>> | undefined;
    await act(async () => {
      syncResult = await result.current.syncDraftAfterPublication();
    });

    expect(Date.now() - started).toBeLessThan(2_000);
    expect(syncResult?.kind).toBe("reloaded");
    expect(heroDraftMutationActive()).toBe("publication");

    releaseHeroDraftMutation("publication");
    expect(heroDraftMutationActive()).toBeNull();
  });

  it("releases all locks after publication refresh transaction", async () => {
    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    expect(acquireHeroDraftMutation("publication")).toBe(true);
    const started = Date.now();

    await act(async () => {
      const sync = await runPostPublicationWorkspaceRefresh({
        reloadPublished: vi.fn().mockResolvedValue(undefined),
        reloadRevisions: vi.fn().mockResolvedValue(undefined),
        syncDraftAfterPublication: result.current.syncDraftAfterPublication,
      });
      expect(sync.kind).toBe("reloaded");
      releaseHeroDraftMutation("publication");
    });

    expect(Date.now() - started).toBeLessThan(2_000);
    expect(heroDraftMutationActive()).toBeNull();
    expect(result.current.publicationSyncBusy).toBe(false);
  });

  it("fails sync when another mutation cannot nest", async () => {
    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    expect(acquireHeroDraftMutation("draft_reload")).toBe(true);
    let syncResult: Awaited<ReturnType<typeof result.current.syncDraftAfterPublication>> | undefined;
    try {
      await act(async () => {
        syncResult = await result.current.syncDraftAfterPublication();
      });
      expect(syncResult?.kind).toBe("failed");
      expect(result.current.saveBlockedReason).toBe("post_publication_sync_failed");
    } finally {
      releaseHeroDraftMutation("draft_reload");
    }
  });
});
