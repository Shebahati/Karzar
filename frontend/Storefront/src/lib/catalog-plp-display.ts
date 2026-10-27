import { CATALOG_PAGE_SIZE } from "@/config/catalog-page-size";
import type { ProductSummary } from "@/types/product";

/**
 * PLP grid rows for the current API page. Pagination is server-side; never drop
 * products after fetch based on thumbnail availability.
 */
export function catalogPageGridProducts(products: ProductSummary[]): ProductSummary[] {
  return products;
}

export function catalogPageProductCount(products: ProductSummary[]): number {
  return catalogPageGridProducts(products).length;
}

export function catalogPaginationTotalPages(
  apiTotalCount: number,
  pageSize: number = CATALOG_PAGE_SIZE,
): number {
  return Math.max(1, Math.ceil(apiTotalCount / pageSize) || 1);
}
