import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { CategoryTreeNode } from "@/types/category";
import {
  HomeCanonicalCategoryLinks,
  selectHomeCanonicalCategoryLinks,
} from "@/components/home/home-canonical-category-links";

vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));
vi.mock("@/components/ui/container", () => ({
  Container: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const node = (
  id: number,
  slug: string,
  count: number,
  subcategories: CategoryTreeNode[] = [],
): CategoryTreeNode => ({
  id,
  slug,
  name: slug,
  parent_id: null,
  product_count: count,
  subcategories,
});

describe("Step 38 homepage canonical hub links", () => {
  it("includes exact live category slugs only, in curated order", () => {
    const tree = [
      node(50, "unused", 100, [node(69, "ارتفاع-سنج", 26)]),
      node(51, "انواع-کولیس", 9),
      node(52, "unknown-fake-category", 99),
      node(53, "خط-کش", 0),
    ];
    expect(selectHomeCanonicalCategoryLinks(tree).map((x) => x.slug)).toEqual([
      "انواع-کولیس", "ارتفاع-سنج",
    ]);
  });

  it("includes nonempty descendants under an otherwise empty parent, not a dead empty hub", () => {
    const tree = [
      node(20, "انواع-میکرومتر", 0, [node(21, "child", 3)]),
      node(22, "مته", 0),
    ];
    expect(selectHomeCanonicalCategoryLinks(tree).map((x) => x.slug)).toEqual([
      "انواع-میکرومتر",
    ]);
  });

  it("SSR renders Persian canonical hubs as normal href anchors", () => {
    const html = renderToStaticMarkup(
      <HomeCanonicalCategoryLinks
        initialTree={[node(69, "ارتفاع-سنج", 26), node(70, "خط-کش", 10)]}
      />,
    );
    expect(html).toContain('href="/categories/ارتفاع-سنج"');
    expect(html).toContain('href="/categories/خط-کش"');
    expect(html).not.toContain("/catalog?");
    expect(html).toContain('aria-label="دسترسی به دسته‌بندی‌های ابزار صنعتی"');
  });

  it("does not render a link block when the live tree does not verify a hub", () => {
    const html = renderToStaticMarkup(
      <HomeCanonicalCategoryLinks initialTree={[]} />,
    );
    expect(html).toBe("");
  });
});
