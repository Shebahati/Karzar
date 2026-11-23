import type { ProductSummary } from "@/types/product";
import { isCuratedAvailable } from "./home-bestsellers-availability";
import { declaredImageCandidates } from "./home-image-eligibility";

/**
 * Keep the manual picker conservative: the Storefront SafeImage/next/image
 * allowlist accepts a local path or a URL on the explicit static-upload
 * origins below. Merely seeing a non-placeholder thumbnail is NOT enough.
 *
 * This mirrors Storefront/src/lib/image-remote-patterns.ts's default origins.
 * If the Storefront's image config changes, review this guard as well.
 */
export function isStorefrontAllowedHomeImage(url: string): boolean {
  const src = url.trim();
  if (!src) return false;
  if (src.startsWith("/") && !src.startsWith("//")) return true;
  let target: URL;
  try {
    target = new URL(src);
  } catch {
    return false;
  }
  if (target.protocol !== "http:" && target.protocol !== "https:") return false;
  const host = target.hostname.toLowerCase();
  if (host === "picsum.photos" || host.endsWith(".picsum.photos") ||
      host === "fastly.picsum.photos") return false;
  if (!target.pathname.startsWith("/static/uploads/")) return false;

  const knownOrigins = [
    "https://api.karzartools.com",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    process.env.NEXT_PUBLIC_API_BASE_URL,
    process.env.NEXT_PUBLIC_ASSET_BASE_URL,
  ];
  return knownOrigins.some((candidate) => {
    if (!candidate) return false;
    try {
      return target.origin === new URL(candidate).origin;
    } catch {
      return false;
    }
  });
}

/** Admin pre-publication guard; Storefront independently filters public cards. */
export function isEligibleHomeCuratedProduct(product: ProductSummary): boolean {
  const price = Number(product.base_price);
  return isCuratedAvailable(product) &&
    product.base_price !== null &&
    Number.isFinite(price) && price > 0 &&
    declaredImageCandidates(product).some(isStorefrontAllowedHomeImage);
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
