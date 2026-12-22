import { describe, expect, it } from "vitest";
import {
  countWords,
  getHubIntro,
  hubIntroExcerpt,
  hubIntroWordCount,
  listHubIntros,
  resolveHubSeoDescription,
} from "@/lib/hub-intros";

describe("SEO-002 hub intros", () => {
  const hubs = listHubIntros();

  it("ships exactly 18 unique hubs", () => {
    expect(hubs).toHaveLength(18);
    const slugs = hubs.map((h) => h.slug);
    expect(new Set(slugs).size).toBe(18);
  });

  it("each hub has unique 150–300w intro and ≥3 internal links", () => {
    for (const hub of hubs) {
      const wc = hubIntroWordCount(hub);
      expect(wc, hub.slug).toBeGreaterThanOrEqual(150);
      expect(wc, hub.slug).toBeLessThanOrEqual(300);
      expect(hub.paragraphs.length, hub.slug).toBeGreaterThanOrEqual(2);
      expect(hub.links.length, hub.slug).toBeGreaterThanOrEqual(3);
      for (const link of hub.links) {
        expect(link.href.startsWith("/"), `${hub.slug} ${link.href}`).toBe(true);
        expect(link.label.trim().length, hub.slug).toBeGreaterThan(0);
      }
    }
  });

  it("never claims price or stock in intro copy", () => {
    const banned = /(قیمت|موجودی|تومان|ریال|انبار|stock|price)/i;
    for (const hub of hubs) {
      const text = hub.paragraphs.join(" ");
      // Allow explicit "این متن … قیمت … صحبت نمی‌کند" disclaimers — flag positive claims only
      const claim = /(قیمت\s+\d|موجودی\s+(دارد|ندارد)|در انبار|تومان\b|ریال\b)/i;
      expect(claim.test(text), hub.slug).toBe(false);
      expect(banned.test(hub.links.map((l) => l.label).join(" ")), hub.slug).toBe(
        false,
      );
    }
  });

  it("resolves known metrology/cutting slugs", () => {
    expect(getHubIntro("انواع-کولیس")?.name).toContain("کولیس");
    expect(getHubIntro("mete")?.links.length).toBeGreaterThanOrEqual(3);
    expect(getHubIntro("andaze-giri-daghigh")?.name).toContain("اندازه");
    expect(getHubIntro("missing-slug-xyz")).toBeNull();
  });

  it("binds category 41 content to its canonical carbide drill slug", () => {
    const intro = getHubIntro("مته-کارباید");
    expect(intro).toBeTruthy();
    expect(intro?.slug).toBe("مته-کارباید");
    expect(intro?.name).toBe("مته کارباید");
    expect(intro?.paragraphs).toHaveLength(3);
    expect(intro?.links).toHaveLength(4);
    expect(getHubIntro("مته-کارباید(الماس)")).toBe(intro);
    expect(intro?.links.map((link) => link.href)).toContain("/categories/مته");
    expect(getHubIntro("مته")?.links.map((link) => link.href)).toContain("/categories/مته-کارباید");
    expect(hubs.flatMap((hub) => hub.links.map((link) => link.href)))
      .not.toContain("/categories/مته-کارباید(الماس)");
    expect(getHubIntro("مولتی-اسپیندل-2")).toBeNull();
  });

  it("adds the three W06 M01 hubs with four internal links each", () => {
    for (const slug of ["فیلر", "ترکمتر", "دستگاه-ابزار-تیزکن"]) {
      expect(getHubIntro(slug)?.links).toHaveLength(4);
    }
    const explicit = hubs.filter((hub) => hub.seoTitle || hub.seoDescription);
    expect(explicit.map((hub) => hub.slug).sort()).toEqual(["ترکمتر", "فیلر"]);
    for (const hub of explicit) {
      expect(hub.seoTitle).toBeTruthy();
      expect(hub.seoTitle).not.toContain("| کارزار");
      expect(hub.seoDescription).toBeTruthy();
    }
  });

  it("resolves description in DB, curated fallback, excerpt order", () => {
    const intro = getHubIntro("فیلر")!;
    expect(resolveHubSeoDescription("متن اختصاصی ادمین", intro)).toBe("متن اختصاصی ادمین");
    for (const blank of [null, undefined, "", "   "]) {
      expect(resolveHubSeoDescription(blank, intro)).toBe(intro.seoDescription);
    }
    const existing = getHubIntro("دستگاه-ابزار-تیزکن")!;
    expect(resolveHubSeoDescription("متادیتای فعلی", existing)).toBe("متادیتای فعلی");
    expect(resolveHubSeoDescription(null, existing)).toBe(hubIntroExcerpt(existing));
    expect(resolveHubSeoDescription(null, null)).toBeNull();
  });

  it("countWords and excerpt helpers", () => {
    expect(countWords("یک دو سه")).toBe(3);
    expect(countWords("")).toBe(0);
    const intro = getHubIntro("انواع-کولیس");
    expect(intro).toBeTruthy();
    const excerpt = hubIntroExcerpt(intro!, 80);
    expect(excerpt.length).toBeLessThanOrEqual(81);
  });
});
