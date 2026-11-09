import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";

import { useHeroBuilderStore } from "@/entities/hero";
import type { PublishedHeroPack } from "@/entities/hero";

import * as heroDraftApi from "./hero-draft-api";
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
});
