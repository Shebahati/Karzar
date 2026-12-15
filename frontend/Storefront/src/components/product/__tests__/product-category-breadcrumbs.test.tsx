import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import {
  ProductCategoryBreadcrumbs,
  resolveProductCategoryCrumbs,
} from "@/components/product/product-category-breadcrumbs";
import type { CategoryBrief } from "@/types/product";

// Use the same anchor representation as the established home SSR link tests.
vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));

const category: CategoryBrief = {
  id: 67,
  name: "انواع گیج",
  slug: "انواع-گیج",
  ancestor_ids: [56],
  breadcrumb: ["اندازه گیری دقیق", "انواع گیج"],
};

const parent = { id: 56, name: "اندازه گیری دقیق", slug: "اندازه-گیری-دقیق" };

describe("PDP canonical category breadcrumbs in initial HTML", () => {
  it("renders a real canonical leaf link without hydrated flat categories", () => {
    const html = renderToStaticMarkup(
      <ProductCategoryBreadcrumbs category={category} categories={[]} />,
    );
    expect(html).toMatch(/<a[^>]*href="\/categories\/انواع-گیج"[^>]*>انواع گیج<\/a>/);
    expect(html).toContain(parent.name);
    expect(html).not.toContain('href="/categories/اندازه-گیری-دقیق"');
    expect(html).not.toContain("/catalog?");
  });

  it("keeps the assigned leaf when only the ancestor query result exists", () => {
    const html = renderToStaticMarkup(
      <ProductCategoryBreadcrumbs category={category} categories={[parent]} />,
    );
    expect(html).toContain('href="/categories/اندازه-گیری-دقیق"');
    expect(html).toContain('href="/categories/انواع-گیج"');
    expect(html.indexOf(parent.slug)).toBeLessThan(html.indexOf(category.slug!));
  });

  it("does not suppress the ancestor label when only the leaf is cached", () => {
    const html = renderToStaticMarkup(
      <ProductCategoryBreadcrumbs
        category={category}
        categories={[{ id: 67, name: category.name, slug: category.slug! }]}
      />,
    );
    expect(html).toContain(parent.name);
    expect(html).toContain('href="/categories/انواع-گیج"');
  });

  it("uses the current product category slug rather than a stale cached leaf", () => {
    const html = renderToStaticMarkup(
      <ProductCategoryBreadcrumbs
        category={category}
        categories={[parent, { id: 67, name: "old label", slug: "old-slug" }]}
      />,
    );
    expect(html).toContain('href="/categories/انواع-گیج"');
    expect(html).not.toContain("old-slug");
    expect(html).not.toContain("old label");
  });

  it("renders known ancestor and leaf URLs in order with complete categories", () => {
    expect(
      resolveProductCategoryCrumbs(category, [
        { id: 67, name: category.name, slug: category.slug! },
        parent,
      ]).map((crumb) => crumb.href),
    ).toEqual(["/categories/اندازه-گیری-دقیق", "/categories/انواع-گیج"]);
  });

  it("uses a matching cached leaf slug only when the brief has no slug", () => {
    expect(
      resolveProductCategoryCrumbs({ ...category, slug: null }, [
        { id: 67, name: category.name, slug: "verified-slug" },
        { id: 68, name: category.name, slug: "wrong-id" },
      ]).at(-1)?.href,
    ).toBe("/categories/verified-slug");
  });

  it("keeps a label instead of inventing a slug or faceted URL", () => {
    const html = renderToStaticMarkup(
      <ProductCategoryBreadcrumbs category={{ ...category, slug: null }} categories={[]} />,
    );
    expect(html).toContain("انواع گیج");
    expect(html).not.toContain("href=");
  });

  it("preserves ancestor labels in a DTO without ancestor ids", () => {
    expect(
      resolveProductCategoryCrumbs({ ...category, ancestor_ids: undefined }, []),
    ).toEqual([
      { key: "label-0", name: parent.name, href: null },
      { key: "category-67", name: category.name, href: "/categories/انواع-گیج" },
    ]);
  });

  it("renders no invented category for an uncategorized product", () => {
    expect(
      renderToStaticMarkup(<ProductCategoryBreadcrumbs category={null} categories={[parent]} />),
    ).toBe("");
  });

  it("never duplicates the leaf or an ancestor on a malformed path", () => {
    expect(
      resolveProductCategoryCrumbs({ ...category, ancestor_ids: [56, 56, 67] }, [parent])
        .map((crumb) => crumb.key),
    ).toEqual(["ancestor-56", "category-67"]);
  });
});
