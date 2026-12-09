import { toSafeNextImageSrc } from "@/lib/image-remote-patterns";
import type { ProductImage, ProductSummary } from "@/types/product";

const PLACEHOLDER_PATTERNS = [
  /placeholder/i,
  /woocommerce-placeholder/i,
  /no[-_]?image/i,
  /default[-_]?(image|product)/i,
  /karzar-editorial\.svg/i,
  /\/images\/placeholders\//i,
] as const;

/** True when the URL is null/empty or a known generic placeholder asset. */
export function isPlaceholderImageUrl(url: string | null | undefined): boolean {
  if (!url || !String(url).trim()) return true;
  const normalized = String(url).trim();
  return PLACEHOLDER_PATTERNS.some((pattern) => pattern.test(normalized));
}

/** Ordered unique image URLs safe for next/image (thumbnail first, then gallery). */
export function resolveProductCardImages(product: ProductSummary): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  const push = (url: string | null | undefined) => {
    if (isPlaceholderImageUrl(url)) return;
    const safe = toSafeNextImageSrc(url);
    if (!safe || seen.has(safe)) return;
    seen.add(safe);
    out.push(safe);
  };

  push(product.thumbnail);

  if (product.images?.length) {
    const sorted = [...product.images].sort(
      (a: ProductImage, b: ProductImage) =>
        Number(b.is_primary) - Number(a.is_primary) || a.id - b.id,
    );
    for (const img of sorted) push(img.url);
  }

  return out;
}

/** Storefront lists should not render products without a real displayable image. */
export function hasPublicProductImage(product: ProductSummary): boolean {
  return resolveProductCardImages(product).length > 0;
}

/** Fixed disclosure for reviewed representative photographs; legacy unchanged. */
export const FAMILY_IMAGE_CAPTION = "تصویر نمونه از خانواده محصول؛ اندازه یا جزئیات ممکن است متفاوت باشد. تصویر نشان‌دهنده تعداد اقلام خرید نیست.";

export function productImageAlt(name: string, role?: ProductImage["image_role"]): string {
  return role === "family_representative" ? `تصویر نمونه خانواده — ${name}` : name;
}

export function cardImageRole(product: ProductSummary, safeUrl: string | undefined): ProductImage["image_role"] {
  if (!safeUrl) return undefined;
  if (toSafeNextImageSrc(product.thumbnail) === safeUrl && product.thumbnail_image_role) {
    return product.thumbnail_image_role;
  }
  return product.images?.find((image) => toSafeNextImageSrc(image.url) === safeUrl)?.image_role;
}
