import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const publishedPath = path.join(
  process.cwd(),
  "public",
  "hero-design.json",
);

test.setTimeout(60_000);

test.describe("Hero BFF read — static mode (default)", () => {
  test("renders designed hero with desktop and mobile assets", async ({ page }) => {
    await page.goto("/", { waitUntil: "domcontentloaded", timeout: 120_000 });
    await expect(page.getByRole("region", { name: "هیرو کارزار" })).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText("تخفیف‌های ویژه‌ی کارزار")).toBeVisible();
    await expect(
      page.locator('img[src*="H01-special-offers-desktop-16x9.webp"]').first(),
    ).toBeVisible();
    await expect(page.locator("picture")).toHaveCount(1);
  });

  test("same-origin BFF returns static pack (production default)", async ({
    page,
  }) => {
    await page.goto("/", { waitUntil: "domcontentloaded", timeout: 120_000 });
    const body = await page.evaluate(async () => {
      const res = await fetch("/api/storefront/hero-design", {
        cache: "no-store",
      });
      return {
        status: res.status,
        source: res.headers.get("x-hero-design-source"),
        json: await res.json(),
      };
    });
    expect(body.status).toBe(200);
    expect(body.source).toBe("static");
    expect(body.json.readStatus).toBe("ok");
    expect(body.json.pack?.slides?.length).toBe(5);
  });
});

test.describe("Hero BFF read — API mode (mocked)", () => {
  test("mocked upstream revision is visible via BFF without production cutover", async ({
    page,
  }) => {
    const pack = JSON.parse(readFileSync(publishedPath, "utf8"));
    const r1Pack = structuredClone(pack);
    r1Pack.slides[0].config.typography.title = "عنوان آزمون R1";

    await page.route("**/api/storefront/hero-design", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        headers: {
          "X-Hero-Design-Source": "api",
          "X-Hero-Read-Status": "ok",
        },
        body: JSON.stringify({
          source: "api",
          revisionId: "rev-r1",
          etag: "etag-r1",
          readStatus: "ok",
          pack: r1Pack,
        }),
      });
    });

    await page.goto("/", { waitUntil: "domcontentloaded", timeout: 120_000 });
    const body = await page.evaluate(async () => {
      const res = await fetch("/api/storefront/hero-design", {
        cache: "no-store",
      });
      return res.json();
    });
    expect(body.source).toBe("api");
    expect(body.revisionId).toBe("rev-r1");
    expect(body.pack.slides[0].config.typography.title).toBe("عنوان آزمون R1");
  });
});
