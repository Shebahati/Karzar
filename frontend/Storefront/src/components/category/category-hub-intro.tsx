"use client";

import Link from "next/link";
import type { HubIntro } from "@/lib/hub-intros";
import { categoryHref } from "@/config/nav-groups";
import type { CategoryFlat } from "@/types/category";

type Props = {
  intro: HubIntro;
  /** Direct children of the current hub — extra internal links from live taxonomy. */
  childCategories?: CategoryFlat[];
  /** Collapse long copy behind «بیشتر…» (used at page bottom). */
  collapsible?: boolean;
};

const COLLAPSE_CHARS = 280;
const COPY_CLASS = "space-y-3 text-sm leading-8 text-foreground/90 sm:text-[15px] sm:leading-9";

/**
 * SEO-002 hub body: unique Persian intro + curated internal links.
 * Native disclosure keeps the full copy and navigation in the initial HTML,
 * even when collapsed and before client hydration.
 * Child chips are taxonomy-derived (no fabricated slugs).
 */
export function CategoryHubIntro({
  intro,
  childCategories = [],
  collapsible = false,
}: Props) {
  const children = childCategories
    .filter((c) => Boolean(c.slug) && (c.product_count ?? 0) > 0)
    .slice(0, 8);

  // Keep one complete lead paragraph visible; never truncate or duplicate copy.
  const needsMore =
    collapsible &&
    intro.paragraphs.length > 1 &&
    (intro.paragraphs.join("\n").length > COLLAPSE_CHARS ||
      intro.paragraphs.length > 2);
  const previewCount = needsMore ? 1 : intro.paragraphs.length;
  const preview = intro.paragraphs.slice(0, previewCount);
  const remainder = intro.paragraphs.slice(previewCount);

  const navigation = (
    <>
      <nav aria-label="لینک‌های مرتبط" className="pt-1">
        <p className="text-xs font-bold text-muted-foreground">مسیرهای مرتبط</p>
        <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-2 text-sm">
          {intro.links.map((link) => (
            <li key={link.href}>
              <Link
                href={link.href}
                className="font-bold text-primary underline-offset-4 hover:underline"
              >
                {link.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      {children.length > 0 ? (
        <nav aria-label="زیر‌دسته‌ها" className="pt-1">
          <p className="text-xs font-bold text-muted-foreground">زیر‌دسته‌ها</p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {children.map((child) => (
              <li key={child.id}>
                <Link
                  href={categoryHref(child)}
                  className="inline-block border-b border-border/60 pb-0.5 text-sm text-foreground/90 transition hover:border-primary hover:text-primary"
                >
                  {child.name}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}
    </>
  );

  return (
    <section
      className="max-w-3xl space-y-4"
      aria-label={`معرفی دسته ${intro.name}`}
      dir="rtl"
    >
      <div className={COPY_CLASS}>
        {preview.map((paragraph, index) => (
          <p key={index}>{paragraph}</p>
        ))}
      </div>

      {needsMore ? (
        <details className="group space-y-4">
          <summary className="w-fit cursor-pointer list-none text-sm font-bold text-primary underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary [&::-webkit-details-marker]:hidden">
            <span className="group-open:hidden">بیشتر …</span>
            <span className="hidden group-open:inline">بستن</span>
          </summary>
          <div className={COPY_CLASS}>
            {remainder.map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </div>
          {navigation}
        </details>
      ) : (
        navigation
      )}
    </section>
  );
}
