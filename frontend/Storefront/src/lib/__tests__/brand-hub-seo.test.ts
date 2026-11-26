import { describe, expect, it, vi } from "vitest";
import { isVerifiedThinBrandHub } from "@/lib/brand-hub-seo";

describe("brand hub crawl hygiene: verified empty only", () => {
  it("keeps a known populated brand indexable without a second lookup", async () => {
    const verify = vi.fn(async () => 0);
    expect(await isVerifiedThinBrandHub(872, verify)).toBe(false);
    expect(verify).not.toHaveBeenCalled();
  });

  it.each([null, undefined, 0])(
    "does not emit noindex for %s when the product listing has products",
    async (uncertainCount) => {
      const verify = vi.fn(async () => 725);
      expect(await isVerifiedThinBrandHub(uncertainCount, verify)).toBe(false);
      expect(verify).toHaveBeenCalledTimes(1);
    },
  );

  it.each([null, undefined, 0])(
    "preserves noindex for genuinely empty public brand (input %s)",
    async (uncertainCount) => {
      expect(await isVerifiedThinBrandHub(uncertainCount, async () => 0)).toBe(true);
    },
  );

  it("does not treat an unknown verified count as zero", async () => {
    expect(await isVerifiedThinBrandHub(null, async () => undefined)).toBe(false);
  });

  it("propagates product-list failure rather than silently declaring noindex", async () => {
    await expect(
      isVerifiedThinBrandHub(null, async () => { throw new Error("upstream unavailable"); }),
    ).rejects.toThrow("upstream unavailable");
  });
});
