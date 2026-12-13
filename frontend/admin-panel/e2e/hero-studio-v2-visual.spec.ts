import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const MOCK_PHONE = "09120000000";
const MOCK_PASSWORD = "Admin@123456";

const REPO_ROOT = process.env.HERO_STUDIO_SCREENSHOT_ROOT
  ? path.resolve(process.env.HERO_STUDIO_SCREENSHOT_ROOT)
  : path.resolve(__dirname, "../../..");
const CAPTURE_LABEL = process.env.HERO_STUDIO_CAPTURE ?? "after";
const IS_AFTER = CAPTURE_LABEL === "after";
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

async function waitForFontsReady(page: Page) {
  await page.evaluate(async () => {
    if (document.fonts?.ready) {
      await document.fonts.ready;
    }
  });
}

async function setPreviewDeviceForViewport(
  page: Page,
  viewportWidth: number,
): Promise<"desktop" | "mobile"> {
  if (!IS_AFTER) {
    return viewportWidth <= 480 ? "mobile" : "desktop";
  }
  const target = viewportWidth <= 480 ? "موبایل" : "دسکتاپ";
  await page.getByTestId("hero-preview-device-switch").getByRole("button", { name: target }).click();
  return viewportWidth <= 480 ? "mobile" : "desktop";
}

async function assertWideThreeColumnLayout(page: Page, viewportWidth: number) {
  if (!IS_AFTER || viewportWidth < 1680) {
    return;
  }
  const grid = page.getByTestId("hero-studio-workspace-grid");
  const flexDirection = await grid.evaluate((el) => getComputedStyle(el).flexDirection);
  expect(flexDirection).toBe("row");

  const preview = await page.getByTestId("hero-studio-preview-column").boundingBox();
  const settings = await page.getByTestId("hero-studio-settings-column").boundingBox();
  expect(preview).toBeTruthy();
  expect(settings).toBeTruthy();
  const rowDelta = Math.abs((preview!.y + preview!.height / 2) - (settings!.y + settings!.height / 2));
  expect(rowDelta).toBeLessThan(120);
}

async function assertPreviewStageUsable(page: Page, device: "desktop" | "mobile", viewportWidth: number) {
  const frame = page.getByTestId("hero-studio-preview-frame");
  await expect(frame).toBeVisible();
  const box = await frame.boundingBox();
  expect(box).toBeTruthy();
  if (device === "desktop" && viewportWidth >= 1200) {
    expect(box!.width).toBeGreaterThan(520);
  }
  if (device === "mobile") {
    expect(box!.width).toBeGreaterThan(300);
    await expect(page.locator("[data-hero-stage]").getByText(/موبایل ·/)).toBeVisible();
  }

  if (device === "desktop") {
    const separated = await page.evaluate(() => {
      const stage = document.querySelector("[data-hero-stage]");
      if (!stage) return false;
      const title = stage.querySelector("h2");
      const dock = stage.querySelector("[data-hero-dock-preview]");
      if (!title || !dock) return true;
      const t = title.getBoundingClientRect();
      const d = dock.getBoundingClientRect();
      const titleBottom = t.bottom;
      const dockTop = d.top;
      return dockTop - titleBottom >= 8;
    });
    expect(separated).toBe(true);
  }
}

async function assertNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return doc.scrollWidth - doc.clientWidth;
  });
  expect(overflow).toBeLessThanOrEqual(2);
}

async function assertNoAuthSkeleton(page: Page) {
  const gateSkeleton = page.locator(".min-h-screen.flex-col.gap-4 .animate-pulse");
  await expect(gateSkeleton).toHaveCount(0, { timeout: 5000 });
}

async function waitForHeroWorkspaceReady(page: Page) {
  await assertNoAuthSkeleton(page);

  if (IS_AFTER) {
    await expect(page.getByTestId("hero-studio-v2-workspace")).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByTestId("hero-studio-v2-workspace")).toHaveAttribute("dir", "rtl");
    await expect(page.getByTestId("hero-studio-toolbar")).toBeVisible();
    await expect(page.getByTestId("hero-studio-save-draft")).toBeVisible();
    await expect(page.getByTestId("hero-studio-publish-disabled")).toBeDisabled();
    const rail = page.getByRole("navigation", { name: "اسلایدهای هیرو" });
    await expect(rail).toBeVisible();
    for (const slot of ["H01", "H02", "H03", "H04", "H05"]) {
      await expect(rail.getByText(slot, { exact: true })).toBeVisible();
    }
    await expect(page.getByTestId("hero-studio-preview-column")).toBeVisible();
    await expect(page.getByTestId("hero-studio-settings-column")).toBeVisible();
  } else {
    await expect(page.getByRole("navigation", { name: "مراحل هیرو" })).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByRole("button", { name: "اسلایدها" })).toBeVisible();
    await expect(page.getByRole("heading", { name: /اسلاید ثابت/ })).toBeVisible();
    const loadDefault = page.getByRole("button", { name: "بارگذاری پیش‌فرض" });
    if (await loadDefault.isEnabled()) {
      await loadDefault.click();
    }
    await page.getByRole("button", { name: "تنظیمات و پیش‌نمایش" }).click();
    await expect(page.locator("[data-hero-stage]")).toBeVisible({ timeout: 30_000 });
  }

  await waitForFontsReady(page);
}

async function waitForStageImageLoaded(page: Page) {
  const img = page.locator("[data-hero-stage] img").first();
  await expect(img).toBeVisible({ timeout: 20_000 });
  await expect
    .poll(
      async () =>
        img.evaluate(
          (el: HTMLImageElement) => el.complete && el.naturalWidth > 0 && el.naturalHeight > 0,
        ),
      { timeout: 20_000 },
    )
    .toBe(true);
}

async function assertHeroImagesDesktopAndMobile(page: Page) {
  if (IS_AFTER) {
    await page.getByTestId("hero-preview-device-switch").getByRole("button", { name: "دسکتاپ" }).click();
  } else {
    await page.getByRole("button", { name: "دسکتاپ" }).click();
  }
  await waitForStageImageLoaded(page);
  const desktopSrc = await page.locator("[data-hero-stage] img").first().getAttribute("src");
  expect(desktopSrc).toBeTruthy();

  if (IS_AFTER) {
    await page.getByTestId("hero-preview-device-switch").getByRole("button", { name: "موبایل" }).click();
    await waitForStageImageLoaded(page);
    const mobileSrc = await page.locator("[data-hero-stage] img").first().getAttribute("src");
    expect(mobileSrc).toBeTruthy();
    expect(mobileSrc).not.toBe(desktopSrc);
    return;
  }

  await page.getByRole("button", { name: "موبایل" }).click();
  await waitForStageImageLoaded(page);
}

async function gotoHeroDesignReady(page: Page) {
  // The dev server and authenticated session may keep background requests active.
  // Wait for document load and the real workspace readiness assertions below.
  await page.goto("/cms/hero-design", { waitUntil: "domcontentloaded" });
  await waitForHeroWorkspaceReady(page);
}

test.describe("Hero Studio V2 visual smoke", () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test("capture and verify hero-design workspace", async ({ page }) => {
    test.setTimeout(120_000);
    await loginAsMockAdmin(page);

    const viewports: { name: string; width: number; height: number }[] = [
      { name: "1920x1080", width: 1920, height: 1080 },
      { name: "1440x900", width: 1440, height: 900 },
      { name: "1280x800", width: 1280, height: 800 },
      { name: "390x844", width: 390, height: 844 },
    ];

    for (const vp of viewports) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await gotoHeroDesignReady(page);
      const device = await setPreviewDeviceForViewport(page, vp.width);
      await assertNoHorizontalOverflow(page);
      await assertPreviewStageUsable(page, device, vp.width);
      await assertWideThreeColumnLayout(page, vp.width);
      await assertHeroImagesDesktopAndMobile(page);
      await gotoHeroDesignReady(page);
      await setPreviewDeviceForViewport(page, vp.width);
      await waitForStageImageLoaded(page);

      const skeletons = page.locator('[data-testid="hero-studio-v2-workspace"] .animate-pulse');
      if (IS_AFTER) {
        await expect(skeletons).toHaveCount(0);
      }

      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, `hero-design-${vp.name}.png`),
        fullPage: true,
      });
    }

    await page.setViewportSize({ width: 1440, height: 900 });
    await gotoHeroDesignReady(page);
    await assertHeroImagesDesktopAndMobile(page);
  });
});
