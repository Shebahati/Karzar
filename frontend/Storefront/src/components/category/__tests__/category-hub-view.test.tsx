import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { CategoryHubView } from "@/components/category/category-hub-view";
import type { CategoryFlat } from "@/types/category";

vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));
vi.mock("react-iconly", () => ({ ChevronLeft: () => null }));
vi.mock("@/features/catalog/queries", () => ({
  useFlatCategories: () => ({ data: undefined }),
}));
vi.mock("@/components/catalog/root-category-carousel", () => ({
  RootCategoryCarousel: () => null,
}));
vi.mock("@/components/catalog/catalog-view", () => ({
  CatalogView: ({ headingOverride }: { headingOverride: string }) => (
    <h1>{headingOverride}</h1>
  ),
}));

const description = "SEO_ONLY_DESCRIPTION_SENTINEL";
const category: CategoryFlat = {
  id: 100,
  name: "ابزار آزمایشی",
  slug: "example-hub",
  parent_id: null,
  depth: 0,
  is_leaf: false,
  is_selectable: true,
  breadcrumb: ["ابزار آزمایشی"],
  ancestor_ids: [],
  meta_description: description,
};
const child: CategoryFlat = {
  id: 101,
  name: "زیرشاخه آزمایشی",
  slug: "example-child",
  parent_id: 100,
  depth: 1,
  is_leaf: true,
  is_selectable: true,
  breadcrumb: [category.name, "زیرشاخه آزمایشی"],
  ancestor_ids: [100],
  product_count: 5,
};

describe("category hub customer-facing content", () => {
  it("does not render a meta description as visible copy in initial HTML", () => {
    const html = renderToStaticMarkup(
      <CategoryHubView category={category} initialFlat={[category, child]} />,
    );
    expect(html).not.toContain(description);
    expect(html).not.toContain("معرفی دسته");
    expect(html).toContain(`<h1>${category.name}</h1>`);
    expect(html).toContain('href="/categories/example-child"');
  });

  it("omits a generic introduction when no dedicated content exists", () => {
    const html = renderToStaticMarkup(
      <CategoryHubView category={{ ...category, meta_description: null }} />,
    );
    expect(html).not.toContain("محصولات دسته");
    expect(html).not.toContain("معرفی دسته");
    expect(html).toContain(`<h1>${category.name}</h1>`);
  });

  it("server-renders all long intro copy and links in a closed disclosure", () => {
    const paragraphs = ["متن آغازین ".repeat(35), "پاراگراف دوم کامل", "پاراگراف سوم کامل"];
    const html = renderToStaticMarkup(
      <CategoryHubView
        category={category}
        initialFlat={[category, child]}
        intro={{
          slug: category.slug!,
          name: category.name,
          paragraphs,
          links: [{ href: "/categories/related-hub", label: "راهنمای مرتبط" }],
        }}
      />,
    );
    const host = document.createElement("div");
    host.innerHTML = html;
    const section = host.querySelector('section[aria-label="معرفی دسته ابزار آزمایشی"]');
    expect(section).not.toBeNull();
    const details = section?.querySelector("details");
    expect(details).not.toBeNull();
    expect(details?.hasAttribute("open")).toBe(false);
    expect(details?.textContent).toContain(paragraphs[1]);
    expect(details?.textContent).toContain(paragraphs[2]);
    expect(details?.querySelector('a[href="/categories/related-hub"]')).not.toBeNull();
    expect(details?.querySelector('a[href="/categories/example-child"]')).not.toBeNull();
    expect(html).not.toContain(description);
  });

  it("preserves dedicated introductions and related links without copying metadata", () => {
    const paragraph = "راهنمای مستقل انتخاب ابزار برای مشتریان.";
    const html = renderToStaticMarkup(
      <CategoryHubView
        category={category}
        initialFlat={[category, child]}
        intro={{
          slug: category.slug!,
          name: category.name,
          paragraphs: [paragraph],
          links: [{ href: "/categories/related-hub", label: "راهنمای مرتبط" }],
        }}
      />,
    );
    expect(html).toContain(paragraph);
    expect(html).toContain('href="/categories/related-hub"');
    expect(html).toContain('href="/categories/example-child"');
    expect(html).not.toContain(description);
  });
});
