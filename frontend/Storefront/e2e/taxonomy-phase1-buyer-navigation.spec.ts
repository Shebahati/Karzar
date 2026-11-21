import { expect, test, type Page } from "@playwright/test";

const BUYER_GROUP_KEYS = [
  "KZ.CAT.BUYER_METROLOGY",
  "KZ.CAT.BUYER_CUTTING_TOOLS",
  "KZ.CAT.BUYER_WORKHOLDING",
  "KZ.CAT.BUYER_TOOLHOLDING",
  "KZ.CAT.BUYER_THREAD_REPAIR",
  "KZ.CAT.BUYER_MACHINES",
  "KZ.CAT.BUYER_FLUIDS",
];

const METROLOGY_FAMILIES = [
  "اندازه‌گیری دقیق",
  "تجهیزات آزمون و کنترل کیفیت",
  "اندازه‌گیری و تنظیم سی ان سی",
];

test.describe.configure({ timeout: 90_000 });

async function gotoReady(page: Page, path: string) {
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page.locator("#main-content, main").first().waitFor({ state: "visible" });
}

async function openMegaMenu(page: Page) {
  const trigger = page.locator("#karzar-mega-menu-trigger");
  // DOMContentLoaded can precede React hydration. Hovering an unhydrated
  // button silently loses the event; do not hide that race with retries.
  await expect(trigger).toHaveAttribute("data-hydrated", "true", { timeout: 20_000 });
  await trigger.scrollIntoViewIfNeeded();
  // Move outside the header first so hover fires even after an Escape/reopen.
  // Clicking the trigger after hover can inadvertently toggle the menu closed.
  await page.mouse.move(1, 250);
  await trigger.hover();
  await expect(trigger).toHaveAttribute("aria-expanded", "true", { timeout: 10_000 });
  await expect(page.locator("#karzar-mega-menu")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("buyer-mega-menu-groups")).toBeVisible({ timeout: 20_000 });
}

test.describe("taxonomy phase 1 buyer navigation", () => {
  test("desktop mega menu shows seven buyer groups", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(page, "/");
    await openMegaMenu(page);
    await expect(
      page.getByTestId("buyer-mega-menu-groups").getByRole("button"),
    ).toHaveCount(7);
    for (const key of BUYER_GROUP_KEYS) {
      await expect(page.getByTestId(`buyer-group-${key}`)).toBeAttached();
    }
    const actualOrder = await page
      .getByTestId("buyer-mega-menu-groups")
      .getByRole("button")
      .evaluateAll((buttons) =>
        buttons.map((button) =>
          button.getAttribute("data-testid")?.replace("buyer-group-", ""),
        ),
      );
    expect(actualOrder).toEqual(BUYER_GROUP_KEYS);
  });

  test("mega menu search resets on reopen without effect state warnings", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(page, "/");
    await openMegaMenu(page);
    const search = page.getByRole("textbox", { name: "جستجو در منوی دسته‌بندی" });
    await search.fill("no-matching-buyer-category-xyz-123");
    await expect(page.getByText("دسته‌ای مطابق جست‌وجوی شما یافت نشد.")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#karzar-mega-menu")).toBeHidden();
    await openMegaMenu(page);
    await expect(page.getByRole("textbox", { name: "جستجو در منوی دسته‌بندی" })).toHaveValue("");
    await expect(page.getByTestId("buyer-mega-menu-panel")).toHaveAttribute(
      "data-active-buyer-group",
      BUYER_GROUP_KEYS[0],
    );
  });

  test("desktop mega menu shows metrology families and category links", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(page, "/");
    await openMegaMenu(page);
    await page.getByTestId("buyer-group-KZ.CAT.BUYER_METROLOGY").click();
    const panel = page.getByTestId("buyer-mega-menu-panel");
    await expect(panel).toHaveAttribute(
      "data-active-buyer-group",
      "KZ.CAT.BUYER_METROLOGY",
    );
    for (const key of [
      "KZ.CAT.METROLOGY_FAMILY_PRECISION",
      "KZ.CAT.METROLOGY_FAMILY_LABORATORY",
      "KZ.CAT.METROLOGY_FAMILY_CNC",
    ]) {
      await expect(page.getByTestId(`buyer-section-${key}`)).toBeVisible();
    }
    const sectionNames = await panel.locator('[data-testid^="buyer-section-"]').allTextContents();
    expect(sectionNames).toEqual(METROLOGY_FAMILIES);
    const firstLink = panel.locator('a[href^="/categories/"]').first();
    await expect(firstLink).toBeVisible();
    expect(await firstLink.getAttribute("href")).toMatch(/^\/categories\//);
  });

  test("home desktop grid exposes buyer tiles", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(page, "/");
    await expect(page.getByTestId("buyer-home-grid")).toBeVisible();
    await expect(
      page.getByTestId("buyer-home-tile-KZ.CAT.BUYER_METROLOGY"),
    ).toBeVisible();
  });

  test("home mobile grid exposes buyer tiles", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await gotoReady(page, "/");
    const mobileGrid = page.getByTestId("buyer-mobile-home-grid");
    await expect(mobileGrid).toBeVisible();
    // Other home sections may repeat this label; assert within the mobile navigation grid.
    await expect(mobileGrid.getByText("ابزار اندازه‌گیری", { exact: true })).toBeVisible();
  });

  test("catalog group selection waits for a real category before filtering", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(page, "/catalog");
    const carousel = page.getByTestId("catalog-root-carousel");
    await expect(carousel).toBeVisible();
    // Legacy real L1 icons are independently selectable category filters.
    const originalRoot = carousel.getByRole("button").first();
    await originalRoot.click();
    await expect(page).toHaveURL(/[?&]category=\d+/);
    // A buyer group is a separate chooser state, not a fake category ID.
    await gotoReady(page, "/catalog?buyer_group=KZ.CAT.BUYER_METROLOGY");
    await expect(page).not.toHaveURL(/[?&]category=/);
    const panel = page.getByTestId("buyer-catalog-group-panel");
    await expect(panel).toHaveAttribute(
      "data-active-buyer-group",
      "KZ.CAT.BUYER_METROLOGY",
    );
    const realCategory = panel.locator('[data-testid^="buyer-category-"]').first();
    await expect(realCategory).toBeVisible();
    const testId = await realCategory.getAttribute("data-testid");
    const categoryId = testId?.replace("buyer-category-", "");
    await realCategory.click();
    await expect(page).toHaveURL(new RegExp(`[?&]category=${categoryId}(?:&|$)`));
  });

  test("hero buyer-section destination focuses the right cutting family without fake filters", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(
      page,
      "/catalog?buyer_group=KZ.CAT.BUYER_CUTTING_TOOLS&buyer_section=KZ.CAT.CUTTING_FAMILY_INSERTS",
    );
    await expect(page).not.toHaveURL(/[?&]category=/);
    const panel = page.getByTestId("buyer-catalog-group-panel");
    await expect(panel).toHaveAttribute(
      "data-active-buyer-group",
      "KZ.CAT.BUYER_CUTTING_TOOLS",
    );
    await expect(
      panel.getByRole("heading", { name: "اینسرت و ابزارهای اینسرتی" }),
    ).toBeVisible();
    await expect(panel.getByRole("heading", { name: "فرز انگشتی" })).toHaveCount(0);
    await panel.getByRole("button", { name: "نمایش همه زیردسته‌های این گروه" }).click();
    await expect(panel.getByRole("heading", { name: "فرز انگشتی" })).toBeVisible();
  });

  test("retained Helicoil category remains linked in its approved buyer group", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await gotoReady(page, "/");
    await openMegaMenu(page);
    // Category 55 belongs to thread repair; no separate legacy-access panel is rendered.
    const groupKey = "KZ.CAT.BUYER_THREAD_REPAIR";
    await page.getByTestId("buyer-group-" + groupKey).click();
    const panel = page.getByTestId("buyer-mega-menu-panel");
    await expect(panel).toHaveAttribute("data-active-buyer-group", groupKey);
    const helicoil = panel.getByRole("link", { name: "هلی‌کویل", exact: true });
    await expect(helicoil).toBeVisible();
    const href = await helicoil.getAttribute("href");
    expect(href).toMatch(/^\/categories\//);
    expect(decodeURI(href ?? "")).toBe("/categories/هلی‌کویل-(helicoil)");
  });
});
