import { z } from "zod";

import { apiClient } from "@/lib/api-client";

export const TECHNICAL_KEYS = [
  "range", "accuracy", "resolution", "material", "standard", "battery_type",
  "grade", "coating", "geometry", "insert_shape", "corner_radius_mm",
  "diameter_mm", "flutes", "helix_angle", "length_of_cut_mm", "point_angle", "flute_length_mm",
] as const;
export type TechnicalKey = (typeof TECHNICAL_KEYS)[number];
export type TechnicalValue = string | number | boolean;

const idSchema = z.number().int().positive().max(Number.MAX_SAFE_INTEGER);
const scalarSchema = z.union([z.string(), z.number().finite(), z.boolean()]);
const technicalShape = Object.fromEntries(
  TECHNICAL_KEYS.map((key) => [key, scalarSchema]),
) as Record<TechnicalKey, typeof scalarSchema>;
const technicalSchema = z.object(technicalShape).partial().strict();
const contentSchema = z.object({
  id: idSchema,
  sku: z.string(),
  name: z.string(),
  description: z.string().nullable(),
  short_description: z.string().nullable(),
  meta_title: z.string().nullable(),
  meta_description: z.string().nullable(),
  warranty_text: z.string().nullable(),
  pdf_catalog_url: z.string().nullable(),
  technical_specs: technicalSchema,
});
export type CatalogProductContent = z.infer<typeof contentSchema>;

const pdfSchema = z.string().max(500).refine(
  (value) => /^(https?:\/\/|\/static\/)/.test(value), "Invalid PDF URL",
);
const patchSchema = z.strictObject({
  name: z.string().trim().min(1).max(255).optional(),
  description: z.string().max(50000).nullable().optional(),
  short_description: z.string().max(5000).nullable().optional(),
  meta_title: z.string().max(255).nullable().optional(),
  meta_description: z.string().max(500).nullable().optional(),
  warranty_text: z.string().max(255).nullable().optional(),
  pdf_catalog_url: pdfSchema.nullable().optional(),
  technical_specs: technicalSchema.refine((value) => {
    const entries = Object.values(value);
    return entries.some((entry) => entry !== undefined)
      && entries.every((entry) => typeof entry !== "string" || entry.length <= 2000);
  }).optional(),
}).refine((value) => Object.values(value).some((entry) => entry !== undefined));
export type CatalogContentPatch = z.infer<typeof patchSchema>;

export const IMAGE_ROLES = ["legacy_unknown", "exact_model", "family_representative"] as const;
export type ImageRole = (typeof IMAGE_ROLES)[number];
const imageRoleSchema = z.enum(IMAGE_ROLES);
const imagesSchema = z.object({
  product_id: idSchema,
  images: z.array(z.object({
    id: idSchema,
    url: z.string(),
    is_primary: z.boolean(),
    image_role: imageRoleSchema,
    display_order: z.number().int(),
  })),
});
export type CatalogImages = z.infer<typeof imagesSchema>;

function productPath(productId: number) {
  return "/admin/catalog-content/products/" + idSchema.parse(productId);
}

function parseContent(data: unknown, productId: number) {
  const product = contentSchema.parse(data);
  if (product.id !== productId) throw new Error("Unexpected product");
  return product;
}

function parseImages(data: unknown, productId: number) {
  const images = imagesSchema.parse(data);
  if (images.product_id !== productId) throw new Error("Unexpected product");
  return images;
}

/** All calls use the restricted routes, with explicit outbound schemas. */
export const catalogProductEditor = {
  async read(id: number): Promise<CatalogProductContent> {
    const { data } = await apiClient.get<unknown>(productPath(id));
    return parseContent(data, id);
  },
  async patch(id: number, patch: CatalogContentPatch): Promise<CatalogProductContent> {
    const payload = patchSchema.parse(patch);
    const { data } = await apiClient.patch<unknown>(productPath(id), payload);
    return parseContent(data, id);
  },
  async images(id: number): Promise<CatalogImages> {
    const { data } = await apiClient.get<unknown>(productPath(id) + "/images");
    return parseImages(data, id);
  },
  async addImage(id: number, imageUrl: string, role: ImageRole): Promise<CatalogImages> {
    const payload = z.strictObject({
      image_url: z.string().trim().min(1).max(500).refine((value) => /^https?:\/\//i.test(value)),
      image_role: imageRoleSchema,
    }).parse({ image_url: imageUrl, image_role: role });
    const { data } = await apiClient.post<unknown>(productPath(id) + "/images", payload);
    return parseImages(data, id);
  },
  async uploadImage(id: number, file: File, role: ImageRole): Promise<CatalogImages> {
    const form = new FormData();
    form.append("file", file);
    form.append("image_role", imageRoleSchema.parse(role));
    const { data } = await apiClient.post<unknown>(productPath(id) + "/images/upload", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return parseImages(data, id);
  },
  async reorderImages(id: number, imageIds: number[]): Promise<CatalogImages> {
    const image_ids = z.array(idSchema).min(1).refine(
      (value) => new Set(value).size === value.length,
    ).parse(imageIds);
    const { data } = await apiClient.patch<unknown>(productPath(id) + "/images/reorder", { image_ids });
    return parseImages(data, id);
  },
  async setPrimary(id: number, imageId: number): Promise<CatalogImages> {
    const { data } = await apiClient.patch<unknown>(
      productPath(id) + "/images/" + idSchema.parse(imageId) + "/primary",
    );
    return parseImages(data, id);
  },
  async deleteImage(id: number, imageId: number): Promise<CatalogImages> {
    const { data } = await apiClient.delete<unknown>(productPath(id) + "/images/" + idSchema.parse(imageId));
    return parseImages(data, id);
  },
};
