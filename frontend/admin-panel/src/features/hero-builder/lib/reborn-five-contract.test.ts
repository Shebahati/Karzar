import { describe, expect, it, vi } from "vitest";

import {
  isCanonicalRebornDockKey,
  isCanonicalRebornSlideId,
  isServerRebornFiveDraftMode,
} from "./reborn-five-contract";

describe("reborn-five contract", () => {
  it("recognises canonical slide and dock ids", () => {
    expect(isCanonicalRebornSlideId("slide_h01_special_offers")).toBe(true);
    expect(isCanonicalRebornSlideId("slide_custom")).toBe(false);
    expect(isCanonicalRebornDockKey("discounts")).toBe(true);
    expect(isCanonicalRebornDockKey("taps")).toBe(false);
  });

  it("enables server draft mode when mock is off", () => {
    vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "false");
    expect(isServerRebornFiveDraftMode()).toBe(true);
    vi.unstubAllEnvs();
  });
});
