import { describe, expect, it } from "vitest";

import {
  categoryHubPath,
  canonicalArticleCategoryHref,
  resolveStorefrontCategoryRedirect,
  resolveCategorySlugRedirect,
} from "@/lib/category-slug-redirect";

describe("category slug redirects", () => {
  it("returns null when no redirect is configured", () => {
    expect(resolveCategorySlugRedirect("andaze-daghigh")).toBeNull();
  });

  it.each([
    ["انگشتی-پخ-زن(45-درجه-و-60-درجه)", "انگشتی-پخ-زن"],
    ["مته-کارباید(الماس)", "مته-کارباید"],
    ["دستگاه-کُر-گیری-(کُر-دریل)", "دستگاه-کُر-گیری"],
  ])("resolves same-ID historical slug %s to %s", (oldSlug, newSlug) => {
    expect(resolveCategorySlugRedirect(oldSlug)).toBe(newSlug);
  });

  it.each([
    "فنر-هلی-کویل",
    "قلاویز-هلی-کویل",
    "کیت-کامل-هلی-کویل",
    "غیرموجود-بدون-هم‌ارز",
  ])("does not redirect unapproved or nonexistent historical slug %s", (slug) => {
    expect(resolveCategorySlugRedirect(slug)).toBeNull();
  });

  it("redirects the duplicate multi-spindle hub, never the canonical hub", () => {
    expect(resolveCategorySlugRedirect("مولتی-اسپیندل-2")).toBe("مولتی-اسپیندل");
    expect(resolveCategorySlugRedirect("مولتی-اسپیندل")).toBeNull();
    expect(resolveCategorySlugRedirect("ابزار-چوبی")).toBeNull();
    expect(resolveCategorySlugRedirect("ابزار-آلات-چوبی")).toBeNull();
    expect(resolveCategorySlugRedirect("constructor")).toBeNull();
  });

  it("builds encoded category hub paths", () => {
    expect(categoryHubPath("مته-hss")).toBe(
      `/categories/${encodeURIComponent("مته-hss")}`,
    );
  });
});


describe("Step 37 legacy content aliases", () => {
  it.each([
    ["abzar-gireshi", "ابزار-گیرشی"],
    ["abzargir", "ابزارگیر"],
    ["abzargir-تراش-cnc", "ابزارگیر-تراش-cnc"],
    ["abzargir-فرز-cnc", "ابزارگیر-فرز-cnc"],
    ["andaze-giri-azmayeshgahi", "اندازه-گیری-آزمایشگاهی"],
    ["andaze-giri-cnc", "cnc-اندازه-گیری"],
    ["andaze-giri-daghigh", "اندازه-گیری-دقیق"],
    ["ghalaviz", "قلاویز"],
    ["ghalaviz-ماشینی-صاف", "قلاویز-ماشینی-صاف"],
    ["heli-coil", "هلی‌کویل-(helicoil)"],
    ["insert", "اینسرت"],
    ["insert-تراش-cnc", "اینسرت-تراش-cnc"],
  ])("maps %s only in live mode", (oldSlug, newSlug) => {
    expect(resolveStorefrontCategoryRedirect(oldSlug, false)).toBe(newSlug);
    expect(resolveStorefrontCategoryRedirect(oldSlug, true)).toBeNull();
    expect(resolveStorefrontCategoryRedirect(newSlug, false)).toBeNull();
    expect(canonicalArticleCategoryHref(`/categories/${oldSlug}?page=2#x`, false))
      .toBe(categoryHubPath(newSlug) + "?page=2#x");
    expect(canonicalArticleCategoryHref(`/categories/${oldSlug}`, true)).toBe(`/categories/${oldSlug}`);
  });
  it.each(["abzar-kargahi", "فنر-هلی-کویل", "قلاویز-هلی-کویل", "کیت-کامل-هلی-کویل", "constructor"])(
    "does not redirect a non-equivalent or unknown slug %s", (slug) => {
      expect(resolveStorefrontCategoryRedirect(slug, false)).toBeNull();
      expect(canonicalArticleCategoryHref(`/categories/${slug}`, false)).toBe(`/categories/${slug}`);
    },
  );
  it("does not rewrite external or malformed links", () => {
    for (const href of ["https://example.com/categories/insert", "/categories/%zz", "/product/insert"]) {
      expect(canonicalArticleCategoryHref(href, false)).toBe(href);
    }
  });
});
