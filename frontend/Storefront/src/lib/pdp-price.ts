/** Existing commerce contract: only null is an inquiry. Nonpositive or
 * malformed catalog prices are data errors, not free products or inquiries.
 */
export function isInvalidPdpPrice(price: string | null | undefined): boolean {
  if (price === null) return false;
  if (typeof price !== "string" || !price.trim()) return true;
  const numeric = Number(price);
  return !Number.isFinite(numeric) || numeric <= 0;
}
export function hasValidCompareAtPrice(price: string | null, original: string | null): boolean {
  return price !== null && original !== null && !isInvalidPdpPrice(price) &&
    !isInvalidPdpPrice(original) && Number(original) > Number(price);
}
