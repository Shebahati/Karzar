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

describe("syncDraftAfterPublication", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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

  it("refreshes etag without applying when local edits exist", async () => {
    vi.spyOn(heroDraftApi, "loadHeroDraft")
      .mockResolvedValueOnce({
        draft: { base_revision_id: "r0", draft_json: packFixture, lock_version: 2, updated_at: "" },
        etag: '"hero-draft-2"',
      })
      .mockResolvedValueOnce({
        draft: { base_revision_id: "r0", draft_json: packFixture, lock_version: 3, updated_at: "" },
        etag: '"hero-draft-3"',
      });

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    const baseState = useHeroBuilderStore.getState();
    vi.spyOn(useHeroBuilderStore, "getState").mockReturnValue({
      ...baseState,
      dirty: true,
    });

    const syncResult = await act(async () => result.current.syncDraftAfterPublication());

    expect(syncResult.kind).toBe("etag_refreshed");
  });

  it("reloads draft when workspace is clean", async () => {
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockResolvedValue({
      draft: { base_revision_id: "r0", draft_json: packFixture, lock_version: 4, updated_at: "" },
      etag: '"hero-draft-4"',
    });

    const { result } = renderHook(() => useServerHeroDraft());
    await waitFor(() => expect(result.current.draftLoad).toBe("ready"));

    const syncResult = await act(async () => result.current.syncDraftAfterPublication());

    expect(syncResult.kind).toBe("reloaded");
  });
});
