/**
 * SEO safeguard for public brand hubs.
 *
 * Keep clean hubs indexable unless zero visible products is confirmed by the
 * authoritative public product list. Brand product_count can be missing or
 * temporarily stale in independent metadata/page server renders; treating
 * null as zero silently emits noindex on populated commercial pages.
 *
 * Facet noindex policy is handled separately at the route level.
 */
export async function isVerifiedThinBrandHub(
  brandProductCount: number | null | undefined,
  verifyPublicProductCount: () => Promise<number | null | undefined>,
): Promise<boolean> {
  if (
    typeof brandProductCount === "number" &&
    Number.isFinite(brandProductCount) &&
    brandProductCount > 0
  ) {
    return false;
  }

  const verifiedCount = await verifyPublicProductCount();
  return (
    typeof verifiedCount === "number" &&
    Number.isFinite(verifiedCount) &&
    verifiedCount === 0
  );
}
