import { expect, test } from "@playwright/test";

test.describe("taxonomy phase 1 mock catalog contracts", () => {
  test.describe.configure({ timeout: 90_000 });

  test("a real category filter overrides an unrelated stale buyer group", async ({ page }) => {
    await page.goto(
      "/catalog?buyer_group=KZ.CAT.BUYER_CUTTING_TOOLS&category=57",
      { waitUntil: "domcontentloaded" },
    );
    const panel = page.getByTestId("buyer-catalog-group-panel");
    await expect(panel).toHaveAttribute(
      "data-active-buyer-group",
      "KZ.CAT.BUYER_METROLOGY",
    );
    await expect(page.getByTestId("buyer-category-57")).toBeVisible();
  });

  test("buyer-group chooser URL is noindex and canonical to catalog", async ({ page }) => {
    await page.goto("/catalog?buyer_group=KZ.CAT.BUYER_METROLOGY", {
      waitUntil: "domcontentloaded",
    });
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/catalog$/);
  });
});
