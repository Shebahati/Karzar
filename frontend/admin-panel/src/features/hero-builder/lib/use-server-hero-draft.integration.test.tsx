import { describe, expect, it, vi, beforeEach } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { act, renderHook, waitFor } from "@testing-library/react";

import { useHeroBuilderStore } from "@/entities/hero";
import type { PublishedHeroPack } from "@/entities/hero";

import { useServerHeroDraft } from "./use-server-hero-draft";
import * as heroDraftApi from "./hero-draft-api";

vi.mock("@/config/env", () => ({
  env: { USE_MOCK: false, API_BASE_URL: "http://localhost:8000/api/v1" },
}));

const packFixture = JSON.parse(
  readFileSync(resolve(__dirname, "../../../../../../tests/fixtures/hero_design_r0.json"), "utf-8"),
) as PublishedHeroPack;

describe("useServerHeroDraft integration", () => {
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

  it("rejects a delayed initial GET after local edits without enabling save", async () => {
    let resolveLoad!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveLoad = resolve;
        }),
    );

    const { result } = renderHook(() => useServerHeroDraft());

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 800 });
    });

    await act(async () => {
      resolveLoad({
        draft: {
          base_revision_id: "rev",
          draft_json: packFixture,
          lock_version: 1,
          updated_at: "2026-10-21T09:18:00.000Z",
        },
        etag: '"hero-draft-1"',
      });
    });

    await waitFor(() => {
      expect(result.current.loadBlockedByLocalEdits).toBe(true);
      expect(result.current.canSaveDraft).toBe(false);
      expect(result.current.draftLoad).toBe("error");
    });
  });

  it("applies server draft after confirmed discard reload", async () => {
    let resolveInitial!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveInitial = resolve;
        }),
    );

    const { result } = renderHook(() => useServerHeroDraft());

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 820 });
    });

    await act(async () => {
      resolveInitial({
        draft: {
          base_revision_id: "rev",
          draft_json: packFixture,
          lock_version: 1,
          updated_at: "2026-10-21T09:18:00.000Z",
        },
        etag: '"hero-draft-1"',
      });
    });

    await waitFor(() => expect(result.current.loadBlockedByLocalEdits).toBe(true));

    act(() => {
      result.current.requestDiscardReloadConfirmation();
    });
    expect(result.current.discardReloadConfirmPending).toBe(true);

    vi.spyOn(heroDraftApi, "loadHeroDraft").mockResolvedValue({
      draft: {
        base_revision_id: "rev",
        draft_json: packFixture,
        lock_version: 2,
        updated_at: "2026-10-21T09:18:00.000Z",
      },
      etag: '"hero-draft-2"',
    });

    await act(async () => {
      await result.current.confirmDiscardAndReloadServerDraft();
    });

    await waitFor(() => {
      expect(result.current.canSaveDraft).toBe(true);
      expect(result.current.draftLoad).toBe("ready");
      expect(result.current.loadBlockedByLocalEdits).toBe(false);
    });
  });

  it("keeps local edits when discard reload is cancelled", async () => {
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise(() => {
          /* never resolves */
        }),
    );

    const { result } = renderHook(() => useServerHeroDraft());

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 900 });
    });

    act(() => {
      result.current.requestDiscardReloadConfirmation();
      result.current.cancelDiscardReloadConfirmation();
    });

    expect(result.current.discardReloadConfirmPending).toBe(false);
    expect(useHeroBuilderStore.getState().dirty).toBe(true);
  });
  it("rejects forced reload when user edits during pending GET after confirmation", async () => {
    let resolveInitial!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveInitial = resolve;
        }),
    );

    const { result } = renderHook(() => useServerHeroDraft());

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 810 });
    });

    await act(async () => {
      resolveInitial({
        draft: {
          base_revision_id: "rev",
          draft_json: packFixture,
          lock_version: 1,
          updated_at: "2026-10-21T09:18:00.000Z",
        },
        etag: '"hero-draft-1"',
      });
    });

    await waitFor(() => expect(result.current.loadBlockedByLocalEdits).toBe(true));

    let resolveForced!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveForced = resolve;
        }),
    );

    await act(async () => {
      void result.current.confirmDiscardAndReloadServerDraft();
    });

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 999 });
    });

    await act(async () => {
      resolveForced({
        draft: {
          base_revision_id: "rev",
          draft_json: packFixture,
          lock_version: 2,
          updated_at: "2026-10-21T09:18:00.000Z",
        },
        etag: '"hero-draft-2"',
      });
    });

    await waitFor(() => {
      expect(result.current.draftLoad).toBe("error");
      expect(result.current.loadBlockedByLocalEdits).toBe(true);
      expect(result.current.canSaveDraft).toBe(false);
    });

    const active = useHeroBuilderStore.getState().activeSlide();
    expect(active?.config.minHeight).toBe(999);
  });

  it("applies forced reload when no edits occur during pending GET", async () => {
    let resolveInitial!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveInitial = resolve;
        }),
    );

    const { result } = renderHook(() => useServerHeroDraft());

    act(() => {
      useHeroBuilderStore.getState().patchConfig({ minHeight: 815 });
    });

    await act(async () => {
      resolveInitial({
        draft: {
          base_revision_id: "rev",
          draft_json: packFixture,
          lock_version: 1,
          updated_at: "2026-10-21T09:18:00.000Z",
        },
        etag: '"hero-draft-1"',
      });
    });

    await waitFor(() => expect(result.current.loadBlockedByLocalEdits).toBe(true));

    let resolveForced!: (value: heroDraftApi.HeroDraftLoadResult) => void;
    vi.spyOn(heroDraftApi, "loadHeroDraft").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveForced = resolve;
        }),
    );

    await act(async () => {
      void result.current.confirmDiscardAndReloadServerDraft();
    });

    await act(async () => {
      resolveForced({
        draft: {
          base_revision_id: "rev",
          draft_json: packFixture,
          lock_version: 2,
          updated_at: "2026-10-21T09:18:00.000Z",
        },
        etag: '"hero-draft-2"',
      });
    });

    await waitFor(() => {
      expect(result.current.draftLoad).toBe("ready");
      expect(result.current.canSaveDraft).toBe(true);
      expect(result.current.loadBlockedByLocalEdits).toBe(false);
    });
  });

});
