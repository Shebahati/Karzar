/**
 * DASQUA brand PLP smoke (read-only against SHOP_BASE).
 * Run: SHOP_BASE=https://www.karzartools.com npx playwright test e2e/dasqua-brand-plp-smoke.spec.ts
 */
import { expect, test } from "@playwright/test";

const BASE = process.env.SHOP_BASE ?? "https://www.karzartools.com";
const ENCODED_HUB = "/brands/dasqua-%7C-%D8%AF%D8%A7%D8%B3%DA%A9%D9%88%D8%A7";

test.describe("DASQUA PLP smoke (production URLs)", () => {
  test("catalog brand=4 page 1 renders product links", async ({ page }) => {
    await page.goto(`${BASE}/catalog?brand=4`, { waitUntil: "domcontentloaded" });
    const links = page.locator('a[href^="/product/"]');
    await expect(links.first()).toBeVisible({ timeout: 30_000 });
    expect(await links.count()).toBeGreaterThanOrEqual(10);
  });

  test("catalog brand=4 page 2 renders product links", async ({ page }) => {
    await page.goto(`${BASE}/catalog?brand=4&page=2`, { waitUntil: "domcontentloaded" });
    const links = page.locator('a[href^="/product/"]');
    await expect(links.first()).toBeVisible({ timeout: 30_000 });
    expect(await links.count()).toBeGreaterThanOrEqual(10);
  });

  test("encoded brand hub page 2 renders product links", async ({ page }) => {
    await page.goto(`${BASE}${ENCODED_HUB}?page=2`, { waitUntil: "domcontentloaded" });
    const links = page.locator('a[href^="/product/"]');
    await expect(links.first()).toBeVisible({ timeout: 30_000 });
    expect(await links.count()).toBeGreaterThanOrEqual(10);
  });

  test("alias /brands/dasqua is not a valid live slug (documents smoke trap)", async ({ request }) => {
    const res = await request.get(`${BASE}/brands/dasqua`, { maxRedirects: 0 });
    expect(res.status()).toBe(404);
  });
});
