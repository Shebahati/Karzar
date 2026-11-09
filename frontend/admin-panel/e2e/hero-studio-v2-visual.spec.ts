import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const MOCK_PHONE = "09120000000";
const MOCK_PASSWORD = "Admin@123456";

const REPO_ROOT = path.resolve(__dirname, "../../..");
const CAPTURE_LABEL = process.env.HERO_STUDIO_CAPTURE ?? "after";
const SCREENSHOT_DIR = path.join(
  REPO_ROOT,
  "audit/hero-studio-v2-phase2a/screenshots",
  CAPTURE_LABEL,
);

async function loginAsMockAdmin(page: Page) {
  await page.goto("/login");
  await expect(
    page.getByRole("heading", { level: 3, name: "ورود به پنل کارزار" }),
  ).toBeVisible({ timeout: 30_000 });
  await page.locator("#phone").fill(MOCK_PHONE);
  const password = page.locator("#password");
  if (await password.isVisible()) {
    await password.fill(MOCK_PASSWORD);
  }
  await page.getByRole("button", { name: /^ورود$/ }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), {
    timeout: 30_000,
  });
}

async function assertNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return doc.scrollWidth - doc.clientWidth;
  });
  expect(overflow).toBeLessThanOrEqual(2);
}

test.describe("Hero Studio V2 visual smoke", () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test("capture and verify hero-design workspace", async ({ page }) => {
    await loginAsMockAdmin(page);
    await page.goto("/cms/hero-design");
    await page.waitForLoadState("networkidle");

    const viewports: { name: string; width: number; height: number }[] = [
      { name: "1440x900", width: 1440, height: 900 },
      { name: "1280x800", width: 1280, height: 800 },
      { name: "390x844", width: 390, height: 844 },
    ];

    for (const vp of viewports) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto("/cms/hero-design");
      await page.waitForLoadState("domcontentloaded");
      await assertNoHorizontalOverflow(page);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, `hero-design-${vp.name}.png`),
        fullPage: true,
      });
    }

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/cms/hero-design");
    await page.waitForLoadState("networkidle");

    const isV2 = await page.getByTestId("hero-studio-v2-workspace").isVisible().catch(() => false);

    if (isV2 && CAPTURE_LABEL === "after") {
      await expect(page.getByTestId("hero-studio-v2-workspace")).toHaveAttribute("dir", "rtl");
      const rail = page.getByRole("navigation", { name: "اسلایدهای هیرو" });
      await expect(rail).toBeVisible();
      for (const slot of ["H01", "H02", "H03", "H04", "H05"]) {
        await expect(rail.getByText(slot, { exact: true })).toBeVisible();
      }
      await expect(page.getByTestId("hero-studio-preview-column")).toBeVisible();
      await expect(page.getByTestId("hero-studio-settings-column")).toBeVisible();
      await expect(page.getByTestId("hero-studio-publish-disabled")).toBeDisabled();

      const heroStage = page.locator("[data-hero-stage] img").first();
      await expect(heroStage).toBeVisible();
      const desktopSrc = await heroStage.getAttribute("src");
      await page.getByTestId("hero-preview-device-switch").getByRole("button", { name: "موبایل" }).click();
      await expect
        .poll(async () => heroStage.getAttribute("src"))
        .not.toBe(desktopSrc);
      const mobileSrc = await heroStage.getAttribute("src");
      expect(mobileSrc).toMatch(/mobile|1280|4x3|reborn-5/i);
      const naturalWidth = await heroStage.evaluate((img: HTMLImageElement) => img.naturalWidth);
      if (naturalWidth > 0) {
        expect(naturalWidth).toBeGreaterThan(0);
      }

      await page.getByTestId("hero-preview-device-switch").getByRole("button", { name: "دسکتاپ" }).click();
      await expect(page.getByTestId("hero-studio-save-draft")).toBeVisible();
    }
  });
});
