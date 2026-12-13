import { z } from "zod";

import { apiClient } from "@/lib/api-client";

const BASE = "/admin/catalog-content";
export const CATALOG_PAGE_SIZE = 25;

const count = z.number().int().nonnegative();

const statisticsSchema = z.object({
  total_products: count,
  active_products: count,
  inactive_products: count,
  products_with_image: count,
  products_without_image: count,
  products_without_description: count,
  categories_with_products: count,
  brands_with_products: count,
});

const productPageSchema = z.object({
  items: z.array(z.object({
    id: z.number().int().positive(),
    sku: z.string(),
    name: z.string(),
    is_active: z.boolean(),
  })),
  total: count,
  skip: count,
  limit: z.number().int().positive(),
});

export type CatalogStatistics = z.infer<typeof statisticsSchema>;
export type CatalogProductPage = z.infer<typeof productPageSchema>;

/** Dedicated restricted read contracts. Never fall back to legacy admin endpoints. */
export const catalogWorkspaceService = {
  async statistics(): Promise<CatalogStatistics> {
    const { data } = await apiClient.get<unknown>(BASE + "/statistics");
    return statisticsSchema.parse(data);
  },

  async products(skip: number, search: string): Promise<CatalogProductPage> {
    const term = search.trim();
    const { data } = await apiClient.get<unknown>(BASE + "/products", {
      params: {
        skip,
        limit: CATALOG_PAGE_SIZE,
        ...(term ? { search: term } : {}),
      },
    });
    // The safe API may contain additional content fields. The list needs only these four.
    return productPageSchema.parse(data);
  },
};
