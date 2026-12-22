import { expect, test, type Page } from "@playwright/test";
import plan from "../src/config/phase1-buyer-navigation.json";
import { RETAINED_LEGACY_GROUP_BY_ID, DIRECT_PRODUCT_PARENT_GROUP_BY_ID, PR598_LIVE_NEW_LEAVES } from "../src/config/buyer-navigation";

type ApiCategory = {
  id: number;
  name: string;
  parent_id: number | null;
  megamenu_hidden?: boolean;
  megamenu_as_leaf?: boolean;
  slug?: string | null;
  product_count?: number | null;
  subcategories?: ApiCategory[];
};

const FRONTEND = "http://127.0.0.1:3108";
const API = "http://127.0.0.1:3109/api/v1";

function flatten(tree: ApiCategory[]): Map<number, ApiCategory> {
  const byId = new Map<number, ApiCategory>();
  const walk = (node: ApiCategory) => {
    byId.set(node.id, node);
    for (const child of node.subcategories ?? []) walk(child);
  };
  for (const node of tree) walk(node);
  return byId;
}

const byKey = new Map(plan.groups_and_links.map((node) => [node.navigation_key, node]));

function ownerBuyerGroup(navigationKey: string): string {
  let key = navigationKey;
  const seen = new Set<string>();
  while (!plan.buyer_group_order.includes(key)) {
    if (seen.has(key)) throw new Error("Plan cycle at " + key);
    seen.add(key);
    key = byKey.get(key)?.parent_navigation_key ?? "";
    if (!key) throw new Error("Missing buyer group ancestor for " + navigationKey);
  }
  return key;
}

async function openDesktopMenu(page: Page) {
  const trigger = page.locator("#karzar-mega-menu-trigger");
  // Wait until SiteHeader's mount effect completed; DOMContentLoaded alone
  // does not guarantee that React's onMouseEnter handler is connected.
  await expect(trigger).toHaveAttribute("data-hydrated", "true", { timeout: 20_000 });
  await trigger.scrollIntoViewIfNeeded();
  await page.mouse.move(1, 250);
  await trigger.hover();
  await expect(trigger).toHaveAttribute("aria-expanded", "true", { timeout: 10_000 });
  await expect(page.locator("#karzar-mega-menu")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("buyer-mega-menu-groups")).toBeVisible({ timeout: 20_000 });
}

test.describe("taxonomy phase 1 browser — REAL API DATA, GET-only relay", () => {
  test.describe.configure({ timeout: 90_000 });

  test("desktop mega-menu links match real category counts for every buyer group", async ({
    page,
    request,
  }) => {
    const live = await request.get(API + "/categories/tree");
    expect(live.status()).toBe(200);
    const tree = (await live.json()) as ApiCategory[];
    const categories = flatten(tree);
    expect(categories.size).toBeGreaterThan(100);

    const home = await page.goto(FRONTEND + "/", { waitUntil: "domcontentloaded" });
    expect(home?.ok()).toBe(true);
    await openDesktopMenu(page);
    const groupButtons = page.getByTestId("buyer-mega-menu-groups").getByRole("button");
    await expect(groupButtons).toHaveCount(7);

    for (const groupKey of plan.buyer_group_order) {
      const expected = new Set<number>();
      // Independent oracle: frozen plan plus the approved PR598 additions and
      // live visibility / direct-product rules. Do not call buildBuyerNavigation.
      const navigable = (id: number): boolean => {
        let cat = categories.get(id);
        if (!cat || (cat.product_count ?? 0) <= 0) return false;
        const seen = new Set<number>();
        while (cat) {
          if (seen.has(cat.id)) throw new Error("Cycle in real category ancestors: " + id);
          seen.add(cat.id);
          if (cat.megamenu_hidden || (cat.id !== id && cat.megamenu_as_leaf)) return false;
          cat = cat.parent_id == null ? undefined : categories.get(cat.parent_id);
        }
        return true;
      };
      for (const node of plan.groups_and_links) {
        if (node.kind === "EXISTING_CATEGORY_LINK" &&
            ownerBuyerGroup(node.navigation_key) === groupKey &&
            node.source_category_id != null && navigable(node.source_category_id)) {
          expected.add(node.source_category_id);
        }
      }
      for (const row of plan.legacy_access) {
        if (RETAINED_LEGACY_GROUP_BY_ID[row.category_id] === groupKey && navigable(row.category_id)) {
          expected.add(row.category_id);
        }
      }
      expect(PR598_LIVE_NEW_LEAVES).toHaveLength(19);
      for (const spec of PR598_LIVE_NEW_LEAVES) {
        if (spec.buyerGroupKey !== groupKey) continue;
        const matches = [...categories.values()].filter((cat) =>
          cat.name === spec.categoryName && cat.slug === spec.canonicalSlug &&
          cat.parent_id === spec.parentCategoryId);
        expect(matches.length, "Ambiguous approved category " + spec.canonicalSlug).toBeLessThanOrEqual(1);
        if (matches.length === 1 && navigable(matches[0].id)) expected.add(matches[0].id);
      }
      for (const [rawId, owner] of Object.entries(DIRECT_PRODUCT_PARENT_GROUP_BY_ID)) {
        const id = Number(rawId);
        const cat = categories.get(id);
        if (owner !== groupKey || !cat || !navigable(id)) continue;
        const children = (cat.subcategories ?? []).reduce((n, child) => n + (child.product_count ?? 0), 0);
        if ((cat.product_count ?? 0) > children) expected.add(id);
      }
      const expectedIds = [...expected];

      await page.getByTestId("buyer-group-" + groupKey).hover();
      const panel = page.getByTestId("buyer-mega-menu-panel");
      await expect(panel).toHaveAttribute("data-active-buyer-group", groupKey);
      const links = panel.locator('a[href^="/categories/"]');
      await expect(links, "Buyer group " + groupKey).toHaveCount(expectedIds.length);

      const actualHrefs = await links.evaluateAll((elements) =>
        elements.map((el) => decodeURI(el.getAttribute("href") ?? "")),
      );
      expect(new Set(actualHrefs).size, "Duplicate links in " + groupKey).toBe(actualHrefs.length);
      for (const categoryId of expectedIds) {
        const slug = categories.get(categoryId)?.slug;
        expect(slug, "Missing real API slug for " + categoryId).toBeTruthy();
        // M06 must link to the unsuffixed canonical hub in both DB states.
        const expectedSlug = categoryId === 162 && slug === "مولتی-اسپیندل-2"
          ? "مولتی-اسپیندل" : slug;
        expect(actualHrefs).toContain("/categories/" + expectedSlug);
      }
      if (expectedIds.length === 0) {
        await expect(panel.getByText("فعلاً دسته‌ای با محصول فعال در این گروه وجود ندارد.")).toBeVisible();
      }
    }
  });

  test("the local API adapter rejects writes rather than forwarding them", async ({ request }) => {
    // POST is sent ONLY to the local GET-only adapter, never to production API.
    const rejected = await request.post(API + "/categories/tree", { data: {} });
    expect(rejected.status()).toBe(405);
  });

  test("catalog does not send a fake category ID for buyer-group state", async ({ page, request }) => {
    await page.goto("/catalog", { waitUntil: "domcontentloaded" });
    const carousel = page.getByTestId("catalog-root-carousel");
    await expect(carousel).toBeVisible();
    expect(await carousel.getByRole("button").count()).toBeGreaterThanOrEqual(7);
    // The original top-level category icons remain live API category filters.
    await expect(page.locator("#karzar-mega-menu-trigger")).toHaveAttribute("data-hydrated", "true", { timeout: 20_000 });
    const treeResponse = await request.get(API + "/categories/tree");
    expect(treeResponse.status()).toBe(200);
    const roots = (await treeResponse.json()) as ApiCategory[];
    const actualRoots = carousel.locator("button[aria-pressed]");
    const selected = roots.find((root) => root.parent_id === null && (root.product_count ?? 0) > 0);
    expect(selected, "No populated real L1 root").toBeDefined();
    const rootButton = actualRoots.filter({ has: page.getByText(selected!.name, { exact: true }) });
    await expect(rootButton).toHaveCount(1);
    await expect(rootButton).toHaveAttribute("aria-pressed", "false");
    await rootButton.click();
    await expect(page).toHaveURL(new RegExp("[?&]category=" + selected!.id + "(?:&|$)"));
    // Buyer groups are separate chooser links, not a fake category_id.
    await page.goto("/catalog?buyer_group=KZ.CAT.BUYER_METROLOGY", {
      waitUntil: "domcontentloaded",
    });
    await expect(page).not.toHaveURL(/[?&]category=/);
    const panel = page.getByTestId("buyer-catalog-group-panel");
    await expect(panel).toBeVisible();
    const firstReal = panel.locator('[data-testid^="buyer-category-"]').first();
    await expect(firstReal).toBeVisible();
    const id = (await firstReal.getAttribute("data-testid"))?.replace("buyer-category-", "");
    expect(id).toMatch(/^\d+$/);
    await firstReal.click();
    await expect(page).toHaveURL(new RegExp("[?&]category=" + id + "(?:&|$)"));
  });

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
