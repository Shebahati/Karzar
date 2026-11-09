import { expect, test } from "@playwright/test";

const MOCK_PHONE = "09120000000";
const MOCK_PASSWORD = "Admin@123456";

test.describe("Hero Studio publication UI (mock)", () => {
  test.skip(
    process.env.NEXT_PUBLIC_HERO_STUDIO_PUBLICATION_UI !== "true",
    "requires NEXT_PUBLIC_HERO_STUDIO_PUBLICATION_UI=true",
  );

  test("shows revision history and disabled publish when draft dirty", async ({ page }) => {
    await page.goto("/login");
    await page.locator("#phone").fill(MOCK_PHONE);
  await page.locator("#password").fill(MOCK_PASSWORD);
    await page.getByRole("button", { name: /^ورود$/ }).click();
    await page.waitForURL((url) => !url.pathname.startsWith("/login"));
    await page.goto("/cms/hero-design", { waitUntil: "networkidle" });
    await expect(page.getByTestId("hero-studio-revision-history")).toBeVisible({ timeout: 45_000 });
    await expect(page.getByTestId("hero-studio-publish-active")).toBeDisabled();
    await page.screenshot({
      path: "../../audit/hero-studio-v2-phase2b/screenshots/publication-ui-mock.png",
      fullPage: true,
    });
  });
});
