import { describe, expect, it } from "vitest";
import { isInvalidPdpPrice, hasValidCompareAtPrice } from "@/lib/pdp-price";
describe("PDP price guard", () => {
  it("preserves null-only inquiries and rejects zero, negative and invalid prices", () => {
    expect(isInvalidPdpPrice(null)).toBe(false);
    expect(isInvalidPdpPrice("150000")).toBe(false);
    for (const price of ["0","0.00","-1","","NaN","Infinity",undefined]) expect(isInvalidPdpPrice(price)).toBe(true);
  });
  it("shows compare-at only when it is a higher positive price", () => {
    expect(hasValidCompareAtPrice("100","200")).toBe(true);
    expect(hasValidCompareAtPrice("0","200")).toBe(false);
    expect(hasValidCompareAtPrice("100","50")).toBe(false);
    expect(hasValidCompareAtPrice("100",null)).toBe(false);
  });
});
