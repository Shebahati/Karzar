import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { CategoryHubIntro } from "@/components/category/category-hub-intro";
import { listHubIntros, type HubIntro } from "@/lib/hub-intros";
import type { CategoryFlat } from "@/types/category";

vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));

function render(intro: HubIntro, collapsible = true, childCategories: CategoryFlat[] = []) {
  const html = renderToStaticMarkup(
    <CategoryHubIntro intro={intro} collapsible={collapsible} childCategories={childCategories} />,
  );
  const host = document.createElement("div");
  host.innerHTML = html;
  return host;
}

function copyParagraphs(host: Element) {
  return Array.from(host.querySelectorAll("p"))
    .filter((p) => !p.closest("nav"))
    .map((p) => p.textContent);
}

const example: HubIntro = {
  slug: "example",
  name: "راهنمای آزمایشی",
  paragraphs: ["متن کوتاه", "پاراگراف دوم"],
  links: [
    { href: "/categories/related-one", label: "مسیر اول" },
    { href: "/categories/related-two", label: "مسیر دوم" },
  ],
};

const child = (id: number, count: number, slug?: string): CategoryFlat => ({
  id, name: `child-${id}`, slug, parent_id: 100,
  depth: 1, is_leaf: true, is_selectable: true,
  breadcrumb: [], ancestor_ids: [100], product_count: count,
});

describe("SEO category intro native disclosure", () => {
  it.each(listHubIntros())("includes every paragraph and curated href in the closed SSR markup: $slug", (intro) => {
    const host = render(intro);
    const details = host.querySelector("details");
    expect(details).not.toBeNull();
    expect(details?.hasAttribute("open")).toBe(false);
    expect(details?.firstElementChild?.tagName).toBe("SUMMARY");
    expect(details?.querySelector("summary")?.textContent).toContain("بیشتر");
    expect(copyParagraphs(host)).toEqual(intro.paragraphs);
    expect(copyParagraphs(details!)).toEqual(intro.paragraphs.slice(1));
    const links = Array.from(host.querySelectorAll('nav[aria-label="لینک‌های مرتبط"] a'));
    expect(links.map((link) => link.getAttribute("href"))).toEqual(intro.links.map((link) => link.href));
    expect(links.map((link) => link.textContent)).toEqual(intro.links.map((link) => link.label));
    expect(host.querySelectorAll("nav")).toHaveLength(1);
  });

  it("preserves filtered taxonomy child links and the eight-link limit in initial HTML", () => {
    const intro = { ...example, paragraphs: ["الف".repeat(300), "متن دوم"] };
    const children = [
      child(1, 0, "empty"),
      child(2, 2),
      ...Array.from({ length: 10 }, (_, n) => child(n + 3, 5, `child-${n + 3}`)),
    ];
    const host = render(intro, true, children);
    const nav = host.querySelector('nav[aria-label="زیر‌دسته‌ها"]');
    expect(nav).not.toBeNull();
    expect(Array.from(nav!.querySelectorAll("a"), (a) => a.getAttribute("href"))).toEqual(
      Array.from({ length: 8 }, (_, n) => `/categories/child-${n + 3}`),
    );
    expect(host.querySelector("details")?.contains(nav!)).toBe(true);
  });

  it("shows short introductions without an unnecessary disclosure", () => {
    const host = render(example);
    expect(host.querySelector("details")).toBeNull();
    expect(copyParagraphs(host)).toEqual(example.paragraphs);
    expect(host.querySelectorAll("nav a")).toHaveLength(2);
  });

  it("does not hide or duplicate a single long paragraph", () => {
    const intro = { ...example, paragraphs: ["الف".repeat(350)] };
    const host = render(intro);
    expect(host.querySelector("details")).toBeNull();
    expect(copyParagraphs(host)).toEqual(intro.paragraphs);
    expect(host.querySelectorAll("nav a")).toHaveLength(2);
  });

  it("respects noncollapsible mode for long introductions", () => {
    const intro = { ...example, paragraphs: ["الف".repeat(350), "متن دوم", "متن سوم"] };
    const host = render(intro, false);
    expect(host.querySelector("details")).toBeNull();
    expect(copyParagraphs(host)).toEqual(intro.paragraphs);
    expect(host.querySelectorAll("nav a")).toHaveLength(2);
  });
});
