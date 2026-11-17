import type { HomeLayoutPack } from "@/entities/home-layout";

/** Success means the public Storefront read path returned the exact published layout. */
export function matchesPublishedHomeLayout(
  expected: HomeLayoutPack,
  received: unknown,
): boolean {
  if (!received || typeof received !== "object") return false;
  const actual = received as Partial<HomeLayoutPack>;
  return (
    actual.version === 1 &&
    actual.publishedAt === expected.publishedAt &&
    Array.isArray(actual.sections) &&
    JSON.stringify(actual.sections) === JSON.stringify(expected.sections)
  );
}
