/**
 * Step 30 GSC regression:
 * Actual Google live rendering saw noindex on the clean INSIZE/DASQUA brand
 * hubs even though raw SSR HTML was indexable.
 *
 * Brand hub products are already scoped by lockedBrandId in CatalogView.
 * Hydration MUST NOT auto-push ?brand=<id> (a faceted noindex URL).
 * Runs with the standard Playwright mocked catalog (brands/bosch).
 */
import { expect, test, type Page } from "@playwright/test";

async function settleClientHydration(page: Page, path: string): Promise<void> {
  const response = await page.goto(path, { waitUntil: "domcontentloaded" });
  expect(response?.ok(), `brand hub response: ${path}`).toBe(true);
  await expect(page.locator("#main-content h1")).toBeVisible();
  await expect(page.locator("#karzar-mega-menu-trigger")).toHaveAttribute("data-hydrated", "true", { timeout: 20_000 });
  // Regression for the previous mount effect. Let hydration and URL effects run.
  await page.waitForTimeout(900);
}

async function expectIndexableRobots(page: Page): Promise<void> {
  const tags = await page.locator('meta[name="robots"]').evaluateAll(
    (nodes) => nodes.map((node) => node.getAttribute("content") ?? ""),
  );
  expect(tags.every((value) => !/noindex/i.test(value))).toBe(true);
}

test("clean brand hub remains clean and indexable after hydration", async ({ page }) => {
  await settleClientHydration(page, "/brands/bosch");
  const url = new URL(page.url());
  expect(url.pathname).toBe("/brands/bosch");
  expect(url.search).toBe("");
  await expectIndexableRobots(page);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute(
    "href",
    "https://www.karzartools.com/brands/bosch",
  );
});

test("tracking-only brand URL does not acquire an implicit brand facet", async ({ page }) => {
  await settleClientHydration(page, "/brands/bosch?utm_source=seo-test");
  const url = new URL(page.url());
  expect(url.searchParams.get("utm_source")).toBe("seo-test");
  expect(url.searchParams.has("brand")).toBe(false);
  await expectIndexableRobots(page);
});

test("brand hub page=2 retains indexable pagination without an implicit facet", async ({ page }) => {
  await settleClientHydration(page, "/brands/bosch?page=2");
  const url = new URL(page.url());
  expect(url.searchParams.get("page")).toBe("2");
  expect(url.searchParams.has("brand")).toBe(false);
  await expectIndexableRobots(page);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute(
    "href",
    "https://www.karzartools.com/brands/bosch?page=2",
  );
});

test("an explicitly faceted brand URL stays noindex with a clean canonical", async ({ page }) => {
  await settleClientHydration(page, "/brands/bosch?brand=1");
  const url = new URL(page.url());
  expect(url.searchParams.get("brand")).toBe("1");
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute(
    "content",
    /noindex/i,
  );
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute(
    "href",
    "https://www.karzartools.com/brands/bosch",
  );
});

test("brand SEO description stays in document metadata and out of rendered content", async ({ page }) => {
  const description = "BRAND_SEO_ONLY_DESCRIPTION_SENTINEL";
  await settleClientHydration(page, "/brands/bosch");
  await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", description);
  await expect(page.locator('meta[property="og:description"]')).toHaveAttribute("content", description);
  await expect(page.locator("#main-content")).not.toContainText(description);
  await expect(page.locator("#main-content h1")).toHaveText("بوش");
  await expectIndexableRobots(page);
});
