import { describe, expect, it } from "vitest";

import {
  previewMatchesForm,
  sumMoneyStrings,
  validatePercentAmount,
} from "@/lib/brand-bulk-pricing-utils";

describe("validatePercentAmount", () => {
  it("rejects zero and negative", () => {
    expect(validatePercentAmount("0", "increase").ok).toBe(false);
    expect(validatePercentAmount("-5", "increase").ok).toBe(false);
  });

  it("rejects decrease at or above 100", () => {
    expect(validatePercentAmount("100", "decrease").ok).toBe(false);
    expect(validatePercentAmount("50", "decrease").ok).toBe(true);
  });

  it("accepts valid increase", () => {
    const result = validatePercentAmount("20.5", "increase");
    expect(result.ok).toBe(true);
    if (result.ok) expect(result.normalized).toBe("20.5");
  });
});

describe("sumMoneyStrings", () => {
  it("sums without floating-point loss", () => {
    expect(sumMoneyStrings(["10000000.00", "5000000.50"])).toBe("15000000.50");
  });
});

describe("previewMatchesForm", () => {
  it("detects stale preview when brand changes", () => {
    expect(
      previewMatchesForm(
        { brand_id: 1, direction: "increase", amount: "10" },
        "2",
        "increase",
        "10",
      ),
    ).toBe(false);
  });
});
