import { beforeEach, describe, expect, it, vi } from "vitest";
import * as catalogService from "@/services/catalog";
import {
  collectBlogEntries,
  collectBrandEntries,
  collectCategoryEntries,
  fetchPublicProductTotalCount,
} from "../collect";
import { SitemapGenerationError } from "../errors";
import type { CategoryFlat } from "@/types/category";
import { getSiteUrl } from "@/lib/site-url";

describe("sitemap collectors fail closed", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("category API failure throws", async () => {
    vi.spyOn(catalogService.catalogService, "listCategoriesFlat").mockRejectedValue(
      new Error("timeout"),
    );
    await expect(collectCategoryEntries()).rejects.toBeInstanceOf(SitemapGenerationError);
  });

  function category(id: number, slug: string, count = 57): CategoryFlat {
    return {
      id, slug, name: slug, parent_id: null,
      depth: 2, is_leaf: true, is_selectable: true,
      breadcrumb: [slug], ancestor_ids: [], product_count: count,
    };
  }

  it.each([false, true])("lists only the canonical multi-spindle hub (consolidated=%s)", async (consolidated) => {
    const canonical = category(consolidated ? 162 : 161, "مولتی-اسپیندل");
    const rows = consolidated ? [canonical] : [
      canonical, category(162, "مولتی-اسپیندل-2"),
    ];
    rows.push(category(159, "ابزار-چوبی", 0), category(99, "unrelated"));
    vi.spyOn(catalogService.catalogService, "listCategoriesFlat").mockResolvedValue(rows);
    const result = await collectCategoryEntries();
    expect(result.entries.map((entry) => entry.loc)).toEqual([
      `${getSiteUrl()}/categories/مولتی-اسپیندل`,
      `${getSiteUrl()}/categories/unrelated`,
    ]);
    expect(result.entryCount).toBe(2);
  });

  it("fails closed if a populated alias lacks its populated canonical target", async () => {
    vi.spyOn(catalogService.catalogService, "listCategoriesFlat").mockResolvedValue([
      category(162, "مولتی-اسپیندل-2"), category(161, "مولتی-اسپیندل", 0),
    ]);
    await expect(collectCategoryEntries()).rejects.toBeInstanceOf(SitemapGenerationError);
  });

  it("brand API failure throws", async () => {
    vi.spyOn(catalogService.catalogService, "listBrands").mockRejectedValue(
      new Error("5xx"),
    );
    await expect(collectBrandEntries()).rejects.toBeInstanceOf(SitemapGenerationError);
  });

  it("blog API failure throws", async () => {
    vi.spyOn(catalogService.catalogService, "listArticles").mockRejectedValue(
      new Error("network"),
    );
    await expect(collectBlogEntries()).rejects.toBeInstanceOf(SitemapGenerationError);
  });

  it("real empty blog list is not a failure", async () => {
    vi.spyOn(catalogService.catalogService, "listArticles").mockResolvedValue([]);
    const result = await collectBlogEntries();
    expect(result.entryCount).toBe(0);
  });

  it("product count failure throws", async () => {
    vi.spyOn(catalogService.catalogService, "listProducts").mockRejectedValue(
      new Error("down"),
    );
    await expect(fetchPublicProductTotalCount()).rejects.toBeInstanceOf(
      SitemapGenerationError,
    );
  });
});
