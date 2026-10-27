import { describe, expect, it, vi, beforeEach } from "vitest";

import {
  canRunLegacyDockPublish,
  canSyncSlidesFromDock,
  guardCanonicalDockMutation,
  shouldSyncDockCategoriesOnMount,
} from "./dock-server-guards";

vi.mock("./reborn-five-contract", () => ({
  isServerRebornFiveDraftMode: vi.fn(() => true),
  isCanonicalRebornDockKey: (key: string) => key === "discounts",
  REBORN_FIVE_CONTRACT_HINT_FA: "locked",
}));

vi.mock("sonner", () => ({
  toast: { message: vi.fn() },
}));

describe("dock-server-guards", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("blocks category sync on mount in server-draft mode", () => {
    expect(shouldSyncDockCategoriesOnMount(true)).toBe(false);
    expect(shouldSyncDockCategoriesOnMount(false)).toBe(true);
  });

  it("blocks legacy publish and slide sync in server-draft mode", () => {
    expect(canRunLegacyDockPublish(true)).toBe(false);
    expect(canSyncSlidesFromDock(true)).toBe(false);
  });

  it("blocks canonical dock key mutations", () => {
    expect(guardCanonicalDockMutation("discounts")).toBe(false);
    expect(guardCanonicalDockMutation("taps")).toBe(true);
  });
});
