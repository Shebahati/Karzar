import { describe, expect, it } from "vitest";
import { CATALOG_PAGE_SIZE } from "@/config/catalog-page-size";
import { buildPaginatedHref } from "@/lib/pagination-url";
import {
  catalogPageGridProducts,
  catalogPageProductCount,
  catalogPaginationTotalPages,
} from "@/lib/catalog-plp-display";
import { hasPublicProductImage } from "@/lib/product-image";
import type { ProductSummary } from "@/types/product";

function summary(id: number, thumbnail: string | null): ProductSummary {
  return {
    id,
    sku: `SKU-${id}`,
    slug: `p-${id}`,
    name: `Product ${id}`,
    thumbnail,
    base_price: "10000",
    stock_status: "موجود",
    availability: true,
    is_original: true,
    category: null,
    brand: { id: 4, name: "DASQUA", slug: "dasqua" },
  };
}

describe("catalog PLP display (no post-pagination image filter)", () => {
  it("renders all 24 API products when every row lacks a public thumbnail", () => {
    const page = Array.from({ length: 24 }, (_, i) => summary(i + 1, null));
    expect(page.every((p) => !hasPublicProductImage(p))).toBe(true);
    expect(catalogPageGridProducts(page)).toHaveLength(24);
    expect(catalogPageProductCount(page)).toBe(24);
    expect(page.filter(hasPublicProductImage)).toHaveLength(0);
  });

  it("renders all 24 cards when only some rows have thumbnails", () => {
    const page = Array.from({ length: 24 }, (_, i) =>
      summary(i + 1, i % 3 === 0 ? "/media/x.webp" : null),
    );
    expect(catalogPageGridProducts(page)).toHaveLength(24);
    expect(catalogPageProductCount(page)).toBe(24);
  });

  it("uses API total_count for pagination, not image availability", () => {
    const apiTotal = 614;
    expect(catalogPaginationTotalPages(apiTotal, CATALOG_PAGE_SIZE)).toBe(31);
    const liveApiPageSize = 24;
    expect(catalogPaginationTotalPages(apiTotal, liveApiPageSize)).toBe(26);
    const imagelessPage = Array.from({ length: liveApiPageSize }, (_, i) =>
      summary(i + 1, null),
    );
    expect(catalogPageProductCount(imagelessPage)).toBe(liveApiPageSize);
  });

  it("preserves DASQUA brand filter across paginated catalog URLs", () => {
    const sp = new URLSearchParams("brand=4");
    expect(buildPaginatedHref("/catalog", sp, 1)).toBe("/catalog?brand=4");
    const page2 = buildPaginatedHref("/catalog", sp, 2);
    const q = new URL(page2, "https://www.karzartools.com").searchParams;
    expect(q.get("brand")).toBe("4");
    expect(q.get("page")).toBe("2");
  });
});
