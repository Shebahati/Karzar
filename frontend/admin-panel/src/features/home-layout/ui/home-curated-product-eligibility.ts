import type { ProductSummary } from "@/types/product";
import { isCuratedAvailable } from "./home-bestsellers-availability";
import { declaredImageCandidates } from "./home-image-eligibility";

/** Admin pre-publication guard; Storefront independently filters public cards. */
export function isEligibleHomeCuratedProduct(product: ProductSummary): boolean {
  const price = Number(product.base_price);
  return isCuratedAvailable(product) &&
    product.base_price !== null &&
    Number.isFinite(price) && price > 0 &&
    declaredImageCandidates(product).length > 0;
}

/** Requires all chosen IDs, in order, to remain active, available, and image-bearing. */
export function selectionHasEligibleProducts(
  ids: number[],
  eligiblePublicRows: ProductSummary[],
): boolean {
  if (!ids.length || ids.length > 48 ||
      ids.some((id) => !Number.isSafeInteger(id) || id <= 0) ||
      new Set(ids).size !== ids.length) return false;
  const byId = new Map(eligiblePublicRows.map((p) => [p.id, p]));
  return ids.every((id) => {
    const product = byId.get(id);
    return Boolean(product && isEligibleHomeCuratedProduct(product));
  });
}
