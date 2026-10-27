import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

describe("ship-order-dialog contract", () => {
  it("submits shipped status with postal tracking only", () => {
    const src = readFileSync(
      join(__dirname, "../components/ship-order-dialog.tsx"),
      "utf8",
    );
    expect(src).toMatch(/mutateAsync\(\{[\s\S]*status:\s*"shipped"[\s\S]*postal_tracking_code:/);
    expect(src).not.toMatch(/mutateAsync\(\{[\s\S]*delivery_eta:/);
    expect(src).not.toMatch(/mutateAsync\(\{[\s\S]*note:/);
  });
});
