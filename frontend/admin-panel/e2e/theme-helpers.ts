import { expect, type Page } from "@playwright/test";

export type ThemeMode = "light" | "dark" | "system";

export async function setThemeMode(page: Page, mode: ThemeMode) {
  await page.evaluate((m) => {
    localStorage.setItem("karzar-admin-theme", m);
    const dark =
      m === "dark" ||
      (m === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.style.colorScheme = dark ? "dark" : "light";
  }, mode);
}

export async function expectResolvedTheme(page: Page, mode: ThemeMode) {
  const dark = await page.evaluate((m) => {
    return (
      m === "dark" ||
      (m === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches)
    );
  }, mode);
  await expect(page.locator("html")).toHaveClass(dark ? /dark/ : /^((?!dark).)*$/);
}

export async function loginAsMockAdmin(page: Page) {
  const MOCK_PHONE = "09120000000";
  const MOCK_PASSWORD = "Admin@123456";
  await page.goto("/login");
  await page.locator("#phone").fill(MOCK_PHONE);
  const password = page.locator("#password");
  if (await password.isVisible()) {
    await password.fill(MOCK_PASSWORD);
  }
  await page.getByRole("button", { name: /^ورود$/ }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 30_000 });
}
