import { describe, expect, it } from "vitest";
import { buildEditedSpecificationsPayload, productFormDefaults, productDetailToFormValues, toProductUpdatePayload } from "@/features/catalog/product-schema";
import type { ProductDetail } from "@/types/product";

const raw = {
  technical_specs: { battery: "CR2032", accuracy: "0.02 mm" },
  dimensions: { L_mm: 0, d: "5 mm" },
  features: { waterproof: false, data_output: true, buttons_list: ["zero"], custom: 7 },
  optional_accessories: ["7315-25"],
  legacy_source: { page: 12 },
};
const product = {
  ...productFormDefaults, id: 1785, sku: "1108-150", name: "کولیس",
  category_id: 5, brand_id: 3, tax_percent: "9",
  specifications: raw,
} as unknown as ProductDetail;

describe("lossless specification editing", () => {
  it("omits specifications on an unrelated update", () => {
    expect(toProductUpdatePayload(productFormDefaults)).not.toHaveProperty("specifications");
  });
  it("preserves extensions, raw dimensions, arrays and numeric features", () => {
    const form = productDetailToFormValues(product);
    form.specifications.technical_specs[0]!.value = "SR44";
    const edited = buildEditedSpecificationsPayload(form.specifications, product);
    expect(edited.technical_specs).toEqual({ battery: "SR44", accuracy: "0.02 mm" });
    expect(edited.dimensions).toEqual(raw.dimensions);
    expect(edited.features).toEqual(raw.features);
    expect(edited.optional_accessories).toEqual(raw.optional_accessories);
    expect(edited.legacy_source).toEqual(raw.legacy_source);
  });
  it("does not equate legacy false with a verified negative", () => {
    const form = productDetailToFormValues(product);
    expect(form.specifications.featureToggles.waterproof).toBeUndefined();
    form.specifications.featureToggles.waterproof = false;
    const edited = buildEditedSpecificationsPayload(form.specifications, product);
    expect(edited.pdp_verified_feature_keys).toEqual(["waterproof"]);
    expect(edited.features).toEqual(raw.features);
  });
  it("requires the original snapshot for explicit spec edits", () => {
    expect(() => toProductUpdatePayload(productFormDefaults, null, { specificationsChanged: true })).toThrow(/Original specifications/);
  });
  it("preserves a legacy feature array during an explicit technical edit and blocks destructive feature edits", () => {
    const legacy = { ...product, specifications: { ...raw, features: ["legacy fact", { key: "custom", value: true }] } } as unknown as ProductDetail;
    const form = productDetailToFormValues(legacy);
    expect(form.specifications.featureDetails).toEqual({});
    form.specifications.technical_specs[0]!.value = "SR44";
    expect(buildEditedSpecificationsPayload(form.specifications, legacy).features).toEqual(legacy.specifications.features);
    form.specifications.featureToggles.waterproof = false;
    expect(() => buildEditedSpecificationsPayload(form.specifications, legacy)).toThrow(/ویژگی‌های آرایه‌ای قدیمی/);
  });

});
