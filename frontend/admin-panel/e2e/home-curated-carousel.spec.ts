import { test, expect } from "@playwright/test";
import { loginAsMockAdmin } from "./theme-helpers";

/**
 * Local mock-mode browser test. No live API, no Production/shared-layout writes.
 * Mock catalog thumbnails intentionally use picsum.photos, which the Storefront
 * blocks; the curator must not let those images through to a green publication.
 * Detailed add/reorder/remove interactions use deterministic component fixtures.
 */
test("Admin home: switches from legacy category to manual and blocks unrenderable images", async ({ page }) => {
  await loginAsMockAdmin(page);
  await page.goto("/cms/home-layout");

  await expect(page.getByRole("heading", { name: "مدیریت صفحه هوم" })).toBeVisible({
    timeout: 30_000,
  });
  const edit = page.getByRole("button", { name: "ویرایش", exact: true }).first();
  await expect(edit).toBeVisible();
  await edit.click();

  const mode = page.locator('select[id^="mode-"]').first();
  await expect(mode).toHaveValue("category");
  await mode.selectOption("manual");
  await expect(page.getByText("چینش دستی محصولات کروسل")).toBeVisible();

  await page.getByRole("textbox", { name: "جست‌وجوی محصولات کروسل" })
    .fill("CNMG-120408");
  const matches = page.locator('[aria-label="نتایج جست‌وجوی کروسل"]');
  await expect(matches).toBeVisible({ timeout: 15_000 });
  // Search matches the exact SKU and its -V5/-V8 variants: a loose text
  // locator is ambiguous in Playwright strict mode.
  const exactProduct = matches.getByText(/· CNMG-120408$/);
  await expect(exactProduct).toHaveCount(1);
  await expect(exactProduct).toBeVisible();
  await expect(
    exactProduct.locator("..").getByRole("button", { name: "فاقد شرایط" }),
  ).toBeDisabled();

  // No mock picsum-backed result may become selectable, including variants.
  await expect(matches.getByRole("button", { name: "افزودن" })).toHaveCount(0);

  // Invalid manual selection must fail client-side before POSTing to shared storage.
  let publishPosts = 0;
  page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname === "/api/home-layout/publish") {
      publishPosts++;
    }
  });
  await page.getByRole("button", { name: "انتشار", exact: true }).click();
  await expect(page.getByText(/برای انتخاب دستی، ۱ تا ۴۸ شناسهٔ معتبر/)).toBeVisible();
  expect(publishPosts).toBe(0);
});
