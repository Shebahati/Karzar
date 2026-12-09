import { expect, test } from "@playwright/test";
import { loginAsMockAdmin, setThemeMode, expectResolvedTheme } from "./theme-helpers";

test.describe("responsive admin navigation", () => {
  for (const width of [320, 390, 768]) {
    test(`mobile drawer at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await loginAsMockAdmin(page);
      const trigger = page.getByRole("button", { name: "باز کردن منوی مدیریت" });
      const drawer = page.getByRole("dialog", { name: "منوی مدیریت کارزار" });
      await expect(trigger).toBeVisible();
      await expect(drawer).toBeHidden();
      await trigger.click();
      await expect(drawer).toBeVisible();
      const bounds = await drawer.boundingBox();
      expect(bounds).not.toBeNull();
      expect(Math.abs(bounds!.x + bounds!.width - width)).toBeLessThan(2);
      expect(bounds!.width).toBeLessThan(width);
      const nav = drawer.getByRole("navigation", { name: "ناوبری مدیریت" });
      await expect(nav.getByRole("link", { name: "داشبورد", exact: true })).toHaveAttribute("aria-current", "page");
      const scrollable = await nav.evaluate((el) => el.scrollHeight > el.clientHeight);
      expect(scrollable).toBe(true);
      await nav.getByRole("link", { name: "تنظیمات دستگاه" }).scrollIntoViewIfNeeded();
      await expect(nav.getByRole("link", { name: "تنظیمات دستگاه" })).toBeInViewport();
      await expect(drawer.getByRole("button", { name: "خروج", exact: true })).toBeInViewport();
      await page.keyboard.press("Escape");
      await expect(drawer).toBeHidden();
      await expect(trigger).toBeFocused();
      await trigger.click();
      await page.mouse.click(5, 120);
      await expect(drawer).toBeHidden();
      await trigger.click();
      await drawer.getByRole("link", { name: "داشبورد", exact: true }).click();
      await expect(drawer).toBeHidden();
      await trigger.click();
      await drawer.getByRole("link", { name: "محصولات", exact: true }).click();
      await expect(page).toHaveURL(/\/catalog\/products$/);
      await expect(drawer).toBeHidden();
      await trigger.click();
      await expect(drawer.getByRole("link", { name: "محصولات", exact: true })).toHaveAttribute("aria-current", "page");
      await drawer.getByRole("button", { name: "بستن", exact: true }).click();
      await expect(drawer).toBeHidden();
    });
  }

  test("dark theme and desktop resize release the drawer", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loginAsMockAdmin(page);
    await setThemeMode(page, "dark");
    await expectResolvedTheme(page, "dark");
    const trigger = page.getByRole("button", { name: "باز کردن منوی مدیریت" });
    const drawer = page.getByRole("dialog", { name: "منوی مدیریت کارزار" });
    await trigger.click();
    await expect(drawer).toBeVisible();
    await expectResolvedTheme(page, "dark");
    await page.setViewportSize({ width: 1280, height: 900 });
    await expect(drawer).toBeHidden();
    await expect(trigger).toBeHidden();
    const desktop = page.locator("aside").filter({ has: page.getByRole("link", { name: "داشبورد", exact: true }) });
    await expect(desktop).toBeVisible();
    await expect(desktop.getByRole("link", { name: "محصولات", exact: true })).toBeVisible();
    await desktop.locator("button").first().click();
    await expect(desktop).toHaveCSS("width", "90px");
    await desktop.locator("button").first().click();
    await expect(desktop).toHaveCSS("width", "288px");
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(trigger).toBeVisible();
    await expect(drawer).toBeHidden();
  });
});
