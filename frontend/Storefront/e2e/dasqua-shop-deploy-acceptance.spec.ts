/**
 * Mandatory post-deploy acceptance: visible DASQUA PLP cards (not HTTP-only).
 * Run via deploy/staging/scripts/verify-shop-dasqua-render.sh
 */
import { expect, test, type Page } from "@playwright/test";

const BRAND_CATALOG = "/catalog?brand=4";
const MIN_VISIBLE_PRODUCT_LINKS = 10;
const MIN_PLACEHOLDER_IMAGES = 1;

async function assertDasquaPlpPage(
  page: Page,
  pagePath: string,
  requirePlaceholders: boolean,
) {
  await page.goto(pagePath, { waitUntil: "domcontentloaded" });
  const main = page.locator("main");
  const productLinks = main.locator('a[href*="/product/"]');
  await expect(productLinks.first()).toBeVisible();
  const linkCount = await productLinks.count();
  expect(linkCount).toBeGreaterThanOrEqual(MIN_VISIBLE_PRODUCT_LINKS);

  if (requirePlaceholders) {
    const placeholders = main.locator('[role="img"][aria-label]');
    await expect(placeholders.first()).toBeVisible();
    expect(await placeholders.count()).toBeGreaterThanOrEqual(MIN_PLACEHOLDER_IMAGES);
  }
}

test.describe("DASQUA shop deploy acceptance", () => {
  test("catalog brand=4 page 1 — visible product cards", async ({ page }) => {
    await assertDasquaPlpPage(page, BRAND_CATALOG, false);
  });

  test("catalog brand=4 page 2 — visible product cards and placeholders", async ({ page }) => {
    await assertDasquaPlpPage(page, `${BRAND_CATALOG}&page=2`, true);
  });
});
