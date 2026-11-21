import type { ProductSummary } from "@/types/product";

/**
 * Diagnostic only. An image URL candidate does NOT guarantee Storefront
 * `hasPublicProductImage` acceptance: that also checks Next's runtime host
 * allowlist. Keep this explicitly separate from a real browser render test.
 */
const PLACEHOLDER = [
  /placeholder/i,
  /woocommerce-placeholder/i,
  /no[-_]?image/i,
  /default[-_]?(image|product)/i,
  /karzar-editorial\.svg/i,
  /\/images\/placeholders\//i,
];

export function declaredImageCandidates(product: ProductSummary): string[] {
  const raw = [
    product.thumbnail,
    ...(product.images ?? []).map((image) => image.url),
  ];
  return [...new Set(raw.flatMap((value) => {
    const url = value?.trim();
    if (!url || PLACEHOLDER.some((pattern) => pattern.test(url))) return [];
    return [url];
  }))];
}

export function countProductsWithDeclaredImages(products: ProductSummary[]): number {
  return products.filter((product) => declaredImageCandidates(product).length > 0).length;
}
