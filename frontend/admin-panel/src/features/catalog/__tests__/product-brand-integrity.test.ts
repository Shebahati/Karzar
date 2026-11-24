import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { productFormDefaults, toProductUpdatePayload } from "@/features/catalog/product-schema";

function formValues(brandId: string) {
  return {
    ...productFormDefaults,
    sku: "3203-50",
    name: "Micrometer INSIZE 3203-50",
    category_id: "58",
    brand_id: brandId,
    base_price: "7500000",
    meta_title: "Micrometer INSIZE 3203-50",
    tax_percent: "9",
  };
}

describe("admin product brand integrity on edit", () => {
  it("omits brand_id on price, name and meta edits when brand was not touched", () => {
    for (const brand of ["3", ""]) {
      const payload = toProductUpdatePayload(formValues(brand));
      expect(payload).not.toHaveProperty("brand_id");
      expect(payload).not.toHaveProperty("is_available");
      expect(payload.base_price).toBe(7500000);
      expect(payload.name).toContain("3203-50");
      expect(payload.meta_title).toContain("3203-50");
    }
  });

  it("sends a valid brand only after explicit brand selection", () => {
    const payload = toProductUpdatePayload(formValues("4"), null, { brandChanged: true });
    expect(payload.brand_id).toBe(4);
  });

  it("never turns a blank/invalid brand selection into an explicit clear", () => {
    for (const brand of ["", "0", "foo"]) {
      expect(() =>
        toProductUpdatePayload(formValues(brand), null, { brandChanged: true }),
      ).toThrow(/Cannot clear or invalidate brand/);
    }
  });

  it("edit page passes the brand field's dirty state into the mapper", () => {
    const page = readFileSync(
      resolve(__dirname, "../../../app/(dashboard)/catalog/products/[id]/edit/page.tsx"),
      "utf8",
    );
    expect(page).toContain("formState: { errors, isSubmitting, dirtyFields }");
    expect(page).toContain("Boolean(dirtyFields.brand_id)");
    expect(page).toContain("brandChanged,");
  });
});
