import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import {
  buildCheckoutAcquisitionField,
  normalizeAttributionCheckoutSnapshot,
} from "@/lib/attribution/checkout-payload";

describe("normalizeAttributionCheckoutSnapshot", () => {
  it("drops invalid legacy source values", () => {
    const result = normalizeAttributionCheckoutSnapshot({
      first_touch: {
        source: "facebook",
        method: "utm",
        captured_at: "2026-11-01T10:00:00.000Z",
      },
      last_non_direct_touch: null,
    });
    expect(result).toBeUndefined();
  });

  it("keeps valid torob touch", () => {
    const result = normalizeAttributionCheckoutSnapshot({
      first_touch: {
        source: "torob",
        method: "utm",
        landing_path: "/",
        captured_at: "2026-11-01T10:00:00.000Z",
      },
      last_non_direct_touch: null,
    });
    expect(result?.first_touch?.source).toBe("torob");
  });
});

describe("buildCheckoutAcquisitionField", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION", "false");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("omits acquisition by default for backward-compatible APIs", () => {
    expect(buildCheckoutAcquisitionField()).toEqual({});
  });
});
