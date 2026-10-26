import { test, expect } from "@playwright/test";
import { ADMIN_APP_ROUTES } from "./admin-routes";
import {
  expectResolvedTheme,
  loginAsMockAdmin,
  setThemeMode,
  type ThemeMode,
} from "./theme-helpers";

const THEMES: ThemeMode[] = ["light", "dark", "system"];

/** Dynamic segments use mock ids supported by NEXT_PUBLIC_USE_MOCK fixtures. */
function resolveRoute(route: string): string {
  return route
    .replace("[id]", "1")
    .replace("[slug]", "about");
}

for (const theme of THEMES) {
  test.describe(`admin routes (${theme})`, () => {
    test.beforeEach(async ({ page }) => {
      await loginAsMockAdmin(page);
      await setThemeMode(page, theme);
      await expectResolvedTheme(page, theme);
    });

    for (const route of ADMIN_APP_ROUTES) {
      if (route === "/login") continue;
      const path = resolveRoute(route);
      test(`renders ${path}`, async ({ page }) => {
        await page.goto(path);
        await expect(page.locator("body")).toBeVisible({ timeout: 30_000 });
        await expectResolvedTheme(page, theme);
        await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
      });
    }
  });
}

test.describe("theme persistence", () => {
  test("dark survives reload", async ({ page }) => {
    await loginAsMockAdmin(page);
    await setThemeMode(page, "dark");
    await page.reload();
    await expectResolvedTheme(page, "dark");
    const stored = await page.evaluate(() => localStorage.getItem("karzar-admin-theme"));
    expect(stored).toBe("dark");
  });
});


test.describe("mobile viewport theme smoke", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("login and dashboard render dark with RTL", async ({ page }) => {
    await loginAsMockAdmin(page);
    await setThemeMode(page, "dark");
    await expectResolvedTheme(page, "dark");
    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.locator("body")).toBeVisible();
  });

  test("theme select control is keyboard reachable", async ({ page }) => {
    await loginAsMockAdmin(page);
    const toggle = page.getByRole("combobox", { name: "انتخاب پوسته" });
    await expect(toggle).toBeVisible();
    await toggle.focus();
    await page.keyboard.press("Enter");
    await page.getByRole("option", { name: "تاریک" }).click();
    await expectResolvedTheme(page, "dark");
  });
});
