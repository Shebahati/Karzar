import { z } from "zod";

import { DEFAULT_TAX_PERCENT } from "@/lib/constants";
import { STOCK_UNITS } from "@/types/product";
import type { ProductCreatePayload, ProductDetail, ProductUpdatePayload } from "@/types/product";
import type { CategorySpecTemplate } from "@/types/spec-template";
import type { SpecificationsFormValues } from "@/features/catalog/utils/specifications";

const optionalNumberString = (opts?: { min?: number; max?: number }) =>
  z
    .string()
    .trim()
    .refine(
      (value) => {
        if (value === "") return true;
        const n = Number(value);
        if (Number.isNaN(n)) return false;
        if (opts?.min !== undefined && n < opts.min) return false;
        if (opts?.max !== undefined && n > opts.max) return false;
        return true;
      },
      { message: "مقدار عددی معتبر وارد کنید." },
    );

/** Blank allowed; when present must be strictly > 0 (package dims). */
const optionalPositiveNumberString = () =>
  z
    .string()
    .trim()
    .refine(
      (value) => {
        if (value === "") return true;
        const n = Number(value);
        if (Number.isNaN(n)) return false;
        return n > 0;
      },
      { message: "مقدار باید بزرگ‌تر از صفر باشد." },
    );

/** Tri-state logistics facts: unknown must not collapse to false/parcel. */
export const logisticsTriStateSchema = z.enum(["unknown", "true", "false"]);
export const shippingClassFormSchema = z.enum(["unknown", "parcel", "freight_only"]);

const requiredNumberString = (opts?: { min?: number; max?: number }) =>
  z
    .string()
    .trim()
    .min(1, { message: "این فیلد الزامی است." })
    .refine(
      (value) => {
        const n = Number(value);
        if (Number.isNaN(n)) return false;
        if (opts?.min !== undefined && n < opts.min) return false;
        if (opts?.max !== undefined && n > opts.max) return false;
        return true;
      },
      { message: "مقدار عددی معتبر وارد کنید." },
    );

export const keyValueRowSchema = z.object({
  key: z.string().trim(),
  value: z.string().trim(),
});

export const dimensionRowSchema = z.object({
  key: z.string().trim(),
  value: z.string().trim(),
});

export const specificationsFormSchema = z.object({
  technical_specs: z.array(keyValueRowSchema),
  featureToggles: z.record(z.string(), z.boolean()),
  featureDetails: z.record(z.string(), z.union([z.string(), z.array(z.string())])),
  dimensions: z.array(dimensionRowSchema),
});

function isBlankOrValidUrl(value: string): boolean {
  if (value.trim() === "") return true;
  try {
    new URL(value.trim());
    return true;
  } catch {
    return false;
  }
}

function validateKeyValueRows(
  rows: { key: string; value: string }[],
  section: "technical_specs",
  ctx: z.RefinementCtx,
) {
  const seen = new Set<string>();
  rows.forEach((entry, index) => {
    const hasKey = entry.key.length > 0;
    const hasValue = entry.value.length > 0;
    if (hasValue && !hasKey) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["specifications", section, index, "key"],
        message: "نام ویژگی را وارد کنید.",
      });
    }
    if (hasKey && !hasValue) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["specifications", section, index, "value"],
        message: "مقدار ویژگی را وارد کنید.",
      });
    }
    if (hasKey) {
      const normalized = entry.key.toLowerCase();
      if (seen.has(normalized)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["specifications", section, index, "key"],
          message: "این ویژگی تکراری است.",
        });
      }
      seen.add(normalized);
    }
  });
}

function validateDimensionRows(
  rows: { key: string; value: string }[],
  ctx: z.RefinementCtx,
) {
  const seen = new Set<string>();
  rows.forEach((entry, index) => {
    const hasKey = entry.key.length > 0;
    const hasValue = entry.value.trim() !== "";
    if (hasValue && !hasKey) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["specifications", "dimensions", index, "key"],
        message: "نام بعد را وارد کنید.",
      });
    }
    if (hasKey && !hasValue) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["specifications", "dimensions", index, "value"],
        message: "مقدار عددی را وارد کنید.",
      });
    }
    if (hasKey && hasValue && Number.isNaN(Number(entry.value))) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["specifications", "dimensions", index, "value"],
        message: "مقدار باید عددی باشد.",
      });
    }
    if (hasKey) {
      const normalized = entry.key.toLowerCase();
      if (seen.has(normalized)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["specifications", "dimensions", index, "key"],
          message: "این بعد تکراری است.",
        });
      }
      seen.add(normalized);
    }
  });
}

export function createProductFormSchema(template?: CategorySpecTemplate | null) {
  return z
    .object({
      sku: z
        .string()
        .trim()
        .min(1, { message: "کد محصول (SKU) الزامی است." })
        .max(50, { message: "حداکثر ۵۰ کاراکتر." }),
      name: z
        .string()
        .trim()
        .min(1, { message: "نام محصول الزامی است." })
        .max(255, { message: "حداکثر ۲۵۵ کاراکتر." }),
      short_description: z.string().max(1000, { message: "حداکثر ۱۰۰۰ کاراکتر." }),
      description: z.string().max(5000, { message: "حداکثر ۵۰۰۰ کاراکتر." }),
      meta_title: z.string().max(255, { message: "حداکثر ۲۵۵ کاراکتر." }),
      meta_description: z.string().max(500, { message: "حداکثر ۵۰۰ کاراکتر." }),
      category_id: z.string().min(1, { message: "انتخاب دسته‌بندی برگ الزامی است." }),
      brand_id: z.string(),
      base_price: optionalNumberString({ min: 0 }),
      original_price: optionalNumberString({ min: 0 }),
      is_available: z.boolean(),
      stock_unit: z.enum(STOCK_UNITS),
      weight_grams: optionalNumberString({ min: 0 }),
      package_length_cm: optionalPositiveNumberString(),
      package_width_cm: optionalPositiveNumberString(),
      package_height_cm: optionalPositiveNumberString(),
      shipping_is_fragile: logisticsTriStateSchema,
      shipping_is_liquid: logisticsTriStateSchema,
      shipping_class: shippingClassFormSchema,
      tax_percent: requiredNumberString({ min: 0, max: 100 }),
      warranty_text: z.string().max(255, { message: "حداکثر ۲۵۵ کاراکتر." }),
      pdf_catalog_url: z
        .string()
        .refine(isBlankOrValidUrl, { message: "آدرس URL معتبر وارد کنید." }),
      is_original: z.boolean(),
      is_active: z.boolean(),
      hesabfa_category_override_code: z.string().max(64, { message: "حداکثر ۶۴ کاراکتر." }),
      specifications: specificationsFormSchema,
    })
    .superRefine((data, ctx) => {
      validateKeyValueRows(data.specifications.technical_specs, "technical_specs", ctx);
      validateDimensionRows(data.specifications.dimensions, ctx);

      if (template) {
        for (const feature of template.features) {
          if (!feature.detail) continue;
          const enabled = data.specifications.featureToggles[feature.key];
          if (!enabled) continue;

          const detailValue = data.specifications.featureDetails[feature.detail.key];
          if (feature.detail.type === "string_array") {
            const list = Array.isArray(detailValue) ? detailValue : [];
            if (list.length === 0 || list.every((item) => !item.trim())) {
              ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ["specifications", "featureDetails", feature.detail.key],
                message: `${feature.detail.label} را وارد کنید.`,
              });
            }
          }
          if (feature.detail.type === "string") {
            const text = typeof detailValue === "string" ? detailValue.trim() : "";
            if (!text) {
              ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ["specifications", "featureDetails", feature.detail.key],
                message: `${feature.detail.label} را وارد کنید.`,
              });
            }
          }
        }
      }
    });
}

export const productFormSchema = createProductFormSchema();

export type ProductFormValues = z.infer<typeof productFormSchema>;

export const productFormDefaults: ProductFormValues = {
  sku: "",
  name: "",
  short_description: "",
  description: "",
  meta_title: "",
  meta_description: "",
  category_id: "",
  brand_id: "",
  base_price: "",
  original_price: "",
  is_available: true,
  stock_unit: "piece",
  weight_grams: "",
  package_length_cm: "",
  package_width_cm: "",
  package_height_cm: "",
  shipping_is_fragile: "unknown",
  shipping_is_liquid: "unknown",
  shipping_class: "unknown",
  tax_percent: String(DEFAULT_TAX_PERCENT),
  warranty_text: "",
  pdf_catalog_url: "",
  is_original: true,
  is_active: true,
  hesabfa_category_override_code: "",
  specifications: {
    technical_specs: [{ key: "", value: "" }],
    featureToggles: {},
    featureDetails: {},
    dimensions: [{ key: "", value: "" }],
  },
};

function parseNullableNumber(value: string): number | null {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  return Number.isNaN(n) ? null : n;
}

export function buildSpecificationsPayload(
  specs: SpecificationsFormValues,
  template?: CategorySpecTemplate | null,
): Record<string, unknown> {
  const technical_specs = specs.technical_specs
    .filter((row) => row.key.trim() && row.value.trim())
    .map((row) => ({ key: row.key.trim(), value: row.value.trim() }));

  const dimensions = specs.dimensions
    .filter((row) => row.key.trim() && row.value.trim() !== "")
    .map((row) => ({
      key: row.key.trim(),
      value: Number(row.value),
    }));

  const features: Record<string, unknown> = { ...specs.featureToggles };

  if (template) {
    for (const feature of template.features) {
      features[feature.key] = Boolean(specs.featureToggles[feature.key]);
      if (feature.detail) {
        const detailKey = feature.detail.key;
        if (specs.featureToggles[feature.key]) {
          const raw = specs.featureDetails[detailKey];
          if (feature.detail.type === "string_array") {
            features[detailKey] = Array.isArray(raw)
              ? raw.map((s) => s.trim()).filter(Boolean)
              : [];
          } else {
            features[detailKey] = typeof raw === "string" ? raw.trim() : "";
          }
        } else {
          delete features[detailKey];
        }
      }
    }
  } else {
    Object.assign(features, specs.featureToggles);
    Object.entries(specs.featureDetails).forEach(([key, value]) => {
      if (Array.isArray(value) ? value.length > 0 : String(value).trim()) {
        features[key] = value;
      }
    });
  }

  return { technical_specs, features, dimensions };
}

export function toProductCreatePayload(
  values: ProductFormValues,
  template?: CategorySpecTemplate | null,
): ProductCreatePayload {
  return {
    sku: values.sku.trim().toUpperCase(),
    name: values.name.trim(),
    short_description: values.short_description?.trim() || null,
    description: values.description?.trim() || null,
    meta_title: values.meta_title?.trim() || null,
    meta_description: values.meta_description?.trim() || null,
    category_id: Number(values.category_id),
    brand_id: values.brand_id ? Number(values.brand_id) : null,
    base_price: parseNullableNumber(values.base_price),
    original_price: parseNullableNumber(values.original_price),
    is_available: values.is_available,
    stock_unit: values.stock_unit,
    weight_grams: parseNullableNumber(values.weight_grams),
    package_length_cm: parseNullableNumber(values.package_length_cm),
    package_width_cm: parseNullableNumber(values.package_width_cm),
    package_height_cm: parseNullableNumber(values.package_height_cm),
    shipping_is_fragile:
      values.shipping_is_fragile === "unknown" ? null : values.shipping_is_fragile === "true",
    shipping_is_liquid:
      values.shipping_is_liquid === "unknown" ? null : values.shipping_is_liquid === "true",
    shipping_class: values.shipping_class === "unknown" ? null : values.shipping_class,
    tax_percent: Number(values.tax_percent),
    warranty_text: values.warranty_text?.trim() || null,
    pdf_catalog_url: values.pdf_catalog_url?.trim() || null,
    is_original: values.is_original,
    is_active: values.is_active,
    specifications: buildSpecificationsPayload(values.specifications, template),
  };
}

export function toProductUpdatePayload(
  values: ProductFormValues,
  template?: CategorySpecTemplate | null,
  options?: { brandChanged?: boolean },
): ProductUpdatePayload {
  // FE-A-21: availability is owned by ProductStockSection (PUT /availability), not form save.
  // A reset/partially populated edit form must never clear a persisted brand.
  // Send brand_id only after a deliberate brand-field edit (React Hook Form dirty state).
  const { is_available: _availability, brand_id: _brandId, ...rest } =
    toProductCreatePayload(values, template);
  const override = values.hesabfa_category_override_code.trim();
  let brandUpdate: Pick<ProductUpdatePayload, "brand_id"> = {};
  if (options?.brandChanged) {
    const brandId = Number(values.brand_id);
    if (!values.brand_id.trim() || !Number.isSafeInteger(brandId) || brandId <= 0) {
      throw new Error("Cannot clear or invalidate brand via the general edit form");
    }
    brandUpdate = { brand_id: brandId };
  }
  return {
    ...rest,
    ...brandUpdate,
    hesabfa_category_override_code: override || null,
  };
}

export function productDetailToFormValues(detail: ProductDetail): ProductFormValues {
  const specs = detail.specifications as Record<string, unknown>;
  const rawFeatures = (specs.features as Record<string, unknown>) ?? {};
  const featureToggles: Record<string, boolean> = {};
  const featureDetails: Record<string, string | string[]> = {};

  for (const [key, value] of Object.entries(rawFeatures)) {
    if (typeof value === "boolean") {
      featureToggles[key] = value;
    } else if (Array.isArray(value)) {
      featureDetails[key] = value.map(String);
    } else if (typeof value === "string") {
      featureDetails[key] = value;
    }
  }

  const technicalRaw = specs.technical_specs;
  const technical_specs = Array.isArray(technicalRaw)
    ? technicalRaw.map((row) => {
        const item = row as { key?: string; value?: string };
        return { key: String(item.key ?? ""), value: String(item.value ?? "") };
      })
    : Object.entries((technicalRaw as Record<string, string>) ?? {}).map(([key, value]) => ({
        key,
        value: String(value ?? ""),
      }));

  const dimensionsRaw = specs.dimensions;
  const dimensions = Array.isArray(dimensionsRaw)
    ? dimensionsRaw.map((row) => {
        const item = row as { key?: string; value?: number | string };
        return {
          key: String(item.key ?? ""),
          value: item.value === null || item.value === undefined ? "" : String(item.value),
        };
      })
    : Object.entries((dimensionsRaw as Record<string, number>) ?? {}).map(([key, value]) => ({
        key,
        value: String(value ?? ""),
      }));

  return {
    sku: detail.sku,
    name: detail.name,
    short_description: detail.short_description ?? "",
    description: detail.description ?? "",
    meta_title: detail.meta_title ?? "",
    meta_description: detail.meta_description ?? "",
    category_id: detail.category_id ? String(detail.category_id) : "",
    brand_id: detail.brand_id ? String(detail.brand_id) : "",
    base_price: detail.base_price ?? "",
    original_price: detail.original_price ?? "",
    is_available: detail.is_available ?? detail.availability,
    stock_unit: detail.stock_unit,
    weight_grams: detail.weight_grams ?? "",
    package_length_cm: detail.package_length_cm ?? "",
    package_width_cm: detail.package_width_cm ?? "",
    package_height_cm: detail.package_height_cm ?? "",
    shipping_is_fragile:
      detail.shipping_is_fragile === null || detail.shipping_is_fragile === undefined
        ? "unknown"
        : detail.shipping_is_fragile
          ? "true"
          : "false",
    shipping_is_liquid:
      detail.shipping_is_liquid === null || detail.shipping_is_liquid === undefined
        ? "unknown"
        : detail.shipping_is_liquid
          ? "true"
          : "false",
    shipping_class:
      detail.shipping_class === "parcel" || detail.shipping_class === "freight_only"
        ? detail.shipping_class
        : "unknown",
    tax_percent: detail.tax_percent,
    warranty_text: detail.warranty_text ?? "",
    pdf_catalog_url: detail.pdf_catalog_url ?? "",
    is_original: detail.is_original,
    is_active: detail.is_active,
    hesabfa_category_override_code: detail.hesabfa_category_override_code ?? "",
    specifications: {
      technical_specs: technical_specs.length ? technical_specs : [{ key: "", value: "" }],
      featureToggles,
      featureDetails,
      dimensions: dimensions.length ? dimensions : [{ key: "", value: "" }],
    },
  };
}
