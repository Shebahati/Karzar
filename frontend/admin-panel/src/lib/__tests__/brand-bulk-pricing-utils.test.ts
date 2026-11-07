import { describe, expect, it, vi } from "vitest";

import type { BrandBulkPricingPreviewLine } from "@/types/brand-bulk-pricing";
import {
  buildPreviewCsv,
  csvEscapeCell,
  isInteractionGenerationCurrent,
  moneyDiff,
  normalizePercentAmountString,
  previewMatchesForm,
  sumMoneyStrings,
  validatePercentAmount,
} from "@/lib/brand-bulk-pricing-utils";

describe("normalizePercentAmountString", () => {
  it.each([
    ["10", "10"],
    ["10.0", "10"],
    ["10.00", "10"],
    ["0.5", "0.5"],
    ["0.50", "0.5"],
  ])("normalizes %s to %s", (input, expected) => {
    expect(normalizePercentAmountString(input)).toBe(expected);
  });
});

describe("previewMatchesForm", () => {
  const base = { brand_id: 1, direction: "increase" as const };

  it("treats equivalent percent strings as matching", () => {
    expect(
      previewMatchesForm({ ...base, amount: "10" }, "1", "increase", "10.00"),
    ).toBe(true);
    expect(
      previewMatchesForm({ ...base, amount: "10.0" }, "1", "increase", "10"),
    ).toBe(true);
  });

  it("rejects brand or direction drift", () => {
    expect(previewMatchesForm({ ...base, amount: "10" }, "2", "increase", "10")).toBe(false);
    expect(previewMatchesForm({ ...base, amount: "10" }, "1", "decrease", "10")).toBe(false);
  });
});

describe("validatePercentAmount", () => {
  it("rejects zero and negative", () => {
    expect(validatePercentAmount("0", "increase").ok).toBe(false);
    expect(validatePercentAmount("-5", "increase").ok).toBe(false);
  });

  it("rejects decrease at or above 100", () => {
    expect(validatePercentAmount("100", "decrease").ok).toBe(false);
    expect(validatePercentAmount("50", "decrease").ok).toBe(true);
  });
});

describe("async interaction generation (stale preview/confirm)", () => {
  it("rejects late responses after form generation bumps", async () => {
    let generation = 0;
    const captured = generation;
    const delayed = new Promise<number>((resolve) => {
      setTimeout(() => resolve(captured), 20);
    });
    generation += 1;
    const finished = await delayed;
    expect(isInteractionGenerationCurrent(finished, generation)).toBe(false);
  });
});

describe("sumMoneyStrings and moneyDiff", () => {
  it("sums large values without float loss", () => {
    expect(sumMoneyStrings(["10000000.00", "5000000.50"])).toBe("15000000.50");
  });

  it("computes positive and negative deltas", () => {
    expect(moneyDiff("120.00", "100.00")).toBe("20.00");
    expect(moneyDiff("80.00", "100.00")).toBe("-20.00");
  });

  it("handles fractional and zero contributions", () => {
    expect(sumMoneyStrings(["0.01", "0.02"])).toBe("0.03");
    expect(sumMoneyStrings([])).toBe("0.00");
  });
});

describe("csvEscapeCell", () => {
  it("prefixes formula-like cells", () => {
    expect(csvEscapeCell("=cmd")).toBe(`"'=cmd"`);
    expect(csvEscapeCell("+SUM(A1)")).toBe(`"'+SUM(A1)"`);
  });

  it("escapes quotes without stripping content", () => {
    expect(csvEscapeCell('say "hi"')).toBe(`"say ""hi"""`);
  });
});

describe("buildPreviewCsv", () => {
  it("exports formula-like SKU and product names safely", () => {
    const lines: BrandBulkPricingPreviewLine[] = [
      {
        product_id: 1,
        sku: "=1+1",
        product_name: "+evil()",
        old_base_price: "100",
        new_base_price: "110",
        original_price: null,
        line_status: "pending",
      },
    ];
    const csv = buildPreviewCsv(lines, { brandName: "T", direction: "increase", amount: "10" });
    expect(csv).toContain(`"'=1+1"`);
    expect(csv).toContain(`"'+evil()"`);
  });
});
