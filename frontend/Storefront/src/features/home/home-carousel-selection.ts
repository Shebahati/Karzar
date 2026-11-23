import { hasPublicProductImage } from "@/lib/product-image";
import { isPubliclyAvailable } from "@/lib/public-product-availability";
import type { ProductSummary } from "@/types/product";

/**
 * Home category carousels must not assume that the first 12 newest products
 * all have public images. Sample a bounded larger pool, then show only the
 * requested number of eligible cards. This changes no commerce visibility rules.
 */
export function homeCarouselCandidateLimit(displayLimit: number): number {
  const safeDisplay = Number.isFinite(displayLimit)
    ? Math.max(1, Math.min(48, Math.floor(displayLimit)))
    : 12;
  return Math.min(96, Math.max(48, safeDisplay * 4));
}

/** Explicit per-carousel merchandising order; missing, unavailable or imageless
 * selections disappear rather than being replaced with unrelated products. */
export function selectCuratedHomeCarouselProducts(
  selectedIds: number[],
  products: ProductSummary[] | undefined,
  displayLimit: number,
): ProductSummary[] {
  const byId = new Map((products ?? []).map((product) => [product.id, product]));
  const ordered = [...new Set(selectedIds)].flatMap((id) => {
    const product = byId.get(id);
    const price = Number(product?.base_price);
    return product && product.base_price !== null && Number.isFinite(price) && price > 0
      ? [product] : [];
  });
  return selectVisibleHomeCarouselProducts(ordered, displayLimit);
}

export function selectVisibleHomeCarouselProducts(
  products: ProductSummary[],
  displayLimit: number,
): ProductSummary[] {
  const safeDisplay = Number.isFinite(displayLimit)
    ? Math.max(1, Math.min(48, Math.floor(displayLimit)))
    : 12;
  return products
    .filter((product) => isPubliclyAvailable(product) && hasPublicProductImage(product))
    .slice(0, safeDisplay);
}
