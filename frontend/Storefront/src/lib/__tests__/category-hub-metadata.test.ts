import { describe, expect, it, vi } from "vitest";
import { generateMetadata } from "@/app/categories/[slug]/page";
import { NOINDEX_FOLLOW } from "@/lib/crawl-hygiene";
import { getHubIntro, hubIntroExcerpt } from "@/lib/hub-intros";
import { catalogService } from "@/services/catalog";
import type { CategoryFlat } from "@/types/category";

vi.mock("@/services/catalog", () => ({
  catalogService: { getCategoryBySlug: vi.fn() },
}));
vi.mock("@/components/category/category-hub-view", () => ({
  CategoryHubView: () => null,
}));

function metadata(
  slug: string,
  name: string,
  overrides: Partial<CategoryFlat> = {},
  searchParams: Record<string, string> = {},
) {
  vi.mocked(catalogService.getCategoryBySlug).mockResolvedValue({
    id: 73,
    slug,
    name,
    parent_id: null,
    depth: 0,
    is_leaf: true,
    is_selectable: true,
    breadcrumb: [name],
    ancestor_ids: [],
    product_count: 88,
    ...overrides,
  });
  return generateMetadata({
    params: Promise.resolve({ slug }),
    searchParams: Promise.resolve(searchParams),
  });
}

describe("W06 M01 category metadata", () => {
  it.each([
    ["فیلر", "خرید فیلر اندازه‌گیری و فیلر نواری"],
    ["ترکمتر", "خرید و قیمت ترکمتر (آچار ترک‌متر)"],
  ])("uses curated fallbacks for %s", async (slug, title) => {
    const intro = getHubIntro(slug)!;
    for (const blank of [null, undefined, "", "   "]) {
      const result = await metadata(slug, slug, {
        meta_title: blank,
        meta_description: blank,
      });
      expect(result.title).toBe(title);
      expect(result.description).toBe(intro.seoDescription);
      expect(result.openGraph?.title).toBe(`${title} | کارزار`);
      expect(result.openGraph?.description).toBe(intro.seoDescription);
      expect(result.alternates?.canonical).toBe(`/categories/${slug}`);
      expect(result.robots).toBeUndefined();
    }
  });

  it("preserves explicit admin metadata, including unbranded OG", async () => {
    const result = await metadata("فیلر", "فیلر", {
      meta_title: "عنوان ادمین",
      meta_description: "توضیحات ادمین",
    });
    expect(result.title).toBe("عنوان ادمین");
    expect(result.description).toBe("توضیحات ادمین");
    expect(result.openGraph?.title).toBe("عنوان ادمین");
    expect(result.openGraph?.description).toBe("توضیحات ادمین");
  });

  it("preserves the existing tool-sharpener metadata", async () => {
    const title = "خرید دستگاه ابزار تیزکن صنعتی";
    const description = "مدل‌های دستگاه ابزار تیزکن برای آماده‌سازی مجدد ابزار برشی؛ مشخصات دستگاه، نوع ابزار قابل تیزکردن و قیمت را بررسی کنید.";
    const result = await metadata("دستگاه-ابزار-تیزکن", "دستگاه ابزار تیزکن", {
      meta_title: title,
      meta_description: description,
    });
    expect(result.title).toBe(title);
    expect(result.description).toBe(description);
    expect(result.openGraph?.title).toBe(title);
  });

  it("resolves title and description independently without overriding admin fields", async () => {
    const titleOnly = await metadata("فیلر", "فیلر", { meta_title: "عنوان ادمین | کارزار" });
    expect(titleOnly.title).toBe("عنوان ادمین");
    expect(titleOnly.openGraph?.title).toBe("عنوان ادمین | کارزار");
    expect(titleOnly.description).toBe(getHubIntro("فیلر")?.seoDescription);
    const descriptionOnly = await metadata("ترکمتر", "ترکمتر", { meta_description: "توضیحات ادمین" });
    expect(descriptionOnly.title).toBe(getHubIntro("ترکمتر")?.seoTitle);
    expect(descriptionOnly.description).toBe("توضیحات ادمین");
  });

  it("preserves clean pagination and faceted canonical/noindex", async () => {
    const title = getHubIntro("فیلر")!.seoTitle!;
    const paged = await metadata("فیلر", "فیلر", {}, { page: "2" });
    expect(paged.title).toBe(`${title} – صفحه 2`);
    expect(paged.openGraph?.title).toBe(`${title} – صفحه 2 | کارزار`);
    expect(paged.alternates?.canonical).toBe("/categories/فیلر?page=2");
    expect(paged.robots).toBeUndefined();
    const faceted = await metadata("فیلر", "فیلر", {}, { page: "2", sort: "price_asc" });
    expect(faceted.title).toBe(title);
    expect(faceted.alternates?.canonical).toBe("/categories/فیلر");
    expect(faceted.robots).toEqual(NOINDEX_FOLLOW);
  });

  it("resolves the renamed carbide drill category with existing admin metadata priority", async () => {
    const slug = "مته-کارباید";
    const name = "مته کارباید";
    const intro = getHubIntro(slug)!;
    expect(intro).toBeTruthy();
    const result = await metadata(slug, name, {
      id: 41,
      product_count: 261,
      meta_title: null,
      meta_description: null,
    });
    expect(result.title).toBe(name);
    expect(result.description).toBe(hubIntroExcerpt(intro));
    expect(result.openGraph?.title).toBe(`${name} | کارزار`);
    expect(result.alternates?.canonical).toBe(`/categories/${slug}`);
    expect(result.robots).toBeUndefined();
    const admin = await metadata(slug, name, {
      id: 41,
      product_count: 261,
      meta_title: "عنوان ثبت‌شده",
      meta_description: "توضیحات ثبت‌شده",
    });
    expect(admin.title).toBe("عنوان ثبت‌شده");
    expect(admin.description).toBe("توضیحات ثبت‌شده");
  });

  it("preserves earlier intro-only and generic category fallbacks", async () => {
    const withIntro = await metadata("انواع-کولیس", "انواع کولیس");
    expect(withIntro.title).toBe("انواع کولیس");
    expect(withIntro.description).toBe(hubIntroExcerpt(getHubIntro("انواع-کولیس")!));
    const generic = await metadata("no-curated-intro", "دسته آزمایشی");
    expect(generic.title).toBe("دسته آزمایشی");
    expect(generic.openGraph?.title).toBe("دسته آزمایشی | کارزار");
    expect(generic.description).toBe("خرید و مشاهده محصولات دسته دسته آزمایشی در فروشگاه ابزار صنعتی کارزار.");
  });
});
