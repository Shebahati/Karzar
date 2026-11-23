"use client";

import { useState } from "react";
import { TickSquare, CloseSquare, Document } from "react-iconly";
import { cn } from "@/lib/utils";
import { getFeatureLabel, useFeatureLabelsReady } from "@/lib/feature-labels";
import { parseEditorialTextBlocks } from "@/lib/pdp-editorial-format";
import {
  filterEditorialDescription,
  hasRenderableSpecs,
  parseEditorialBlocks,
} from "@/lib/pdp-description";
import type { ProductSpecifications } from "@/types/product";

type TabKey = "specs" | "features" | "dimensions";

export function ProductSpecTabs({
  specifications,
  description,
  shortDescription,
}: {
  specifications: ProductSpecifications | null | undefined;
  description: string | null;
  shortDescription?: string | null;
}) {
  useFeatureLabelsReady();
  const tech = specifications?.technical_specs ?? [];
  const dims = specifications?.dimensions ?? [];
  const features = Object.entries(specifications?.features ?? {});
  const editorial = filterEditorialDescription(
    description,
    specifications,
    shortDescription,
  );
  const editorialBlocks = editorial ? parseEditorialBlocks(editorial) : [];
  const showSpecs = hasRenderableSpecs(specifications);

  const allTabs: { key: TabKey; label: string; count: number }[] = [
    { key: "specs", label: "مشخصات فنی", count: tech.length },
    { key: "features", label: "ویژگی‌ها", count: features.length },
    { key: "dimensions", label: "ابعاد", count: dims.length },
  ];
  const available = allTabs.filter((t) => t.count > 0);
  const [tab, setTab] = useState<TabKey>(available[0]?.key ?? "specs");
  const activeTab = available.some((item) => item.key === tab) ? tab : (available[0]?.key ?? "specs");

  if (!showSpecs && !editorial) return null;

  return (
    <div className="space-y-6">
      {showSpecs ? (
        <div className="overflow-hidden rounded-2xl border border-border/55 bg-card shadow-soft">
          {available.length > 1 ? (
            <div
              role="tablist"
              aria-label="بخش‌های مشخصات"
              className="flex gap-1 border-b border-border/50 bg-secondary/50 p-1.5"
            >
              {available.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === t.key}
                  onClick={() => setTab(t.key)}
                  className={cn(
                    "flex-1 rounded-lg py-2.5 text-sm font-bold transition-colors",
                    activeTab === t.key
                      ? "bg-card text-primary shadow-soft"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {t.label}
                  <span className="ms-1.5 text-xs font-medium text-muted-foreground tnum">
                    ({t.count})
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <div className="border-b border-border/50 px-5 py-3 sm:px-7">
              <h3 className="text-sm font-bold text-foreground">
                {available[0]?.label ?? "مشخصات فنی"}
              </h3>
              <p className="mt-0.5 text-xs text-muted-foreground">
                منبع مشخصات فنی محصول (جدول مشخصات)
              </p>
            </div>
          )}

          <div className="p-2 sm:p-3">
            {activeTab === "specs" && <KeyValueTable items={tech} />}
            {activeTab === "dimensions" && <KeyValueTable items={dims} unit="mm" />}
            {activeTab === "features" && <FeatureList features={features} />}
          </div>
        </div>
      ) : null}

      {editorial ? (
        <article
          aria-labelledby="pdp-editorial-heading"
          className={cn(
            "relative overflow-hidden rounded-[1.25rem]",
            "bg-[linear-gradient(165deg,#FFFFFF_0%,#F8F7F5_48%,#F4F3F1_100%)]",
            "ring-1 ring-steel/[0.08]",
            "shadow-[0_18px_40px_-32px_rgba(94,95,94,0.45)]",
          )}
        >
          <span
            aria-hidden
            className="pointer-events-none absolute inset-0"
            style={{
              background: `
                radial-gradient(48% 55% at 100% 0%, rgba(208,35,39,0.07), transparent 70%),
                radial-gradient(42% 50% at 0% 100%, rgba(94,95,94,0.045), transparent 68%)
              `,
            }}
          />
          <span
            aria-hidden
            className="absolute inset-y-3 start-0 w-[3px] rounded-full bg-[#D02327]/85"
          />

          <div className="relative px-5 py-5 sm:px-7 sm:py-6">
            <header className="flex items-start gap-3">
              <span
                aria-hidden
                className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#D02327]/[0.09] ring-1 ring-inset ring-[#D02327]/12"
              >
                <Document set="bold" size="small" primaryColor="#D02327" />
              </span>
              <div className="min-w-0">
                <h3
                  id="pdp-editorial-heading"
                  className="text-[15px] font-bold tracking-tight text-foreground sm:text-base"
                >
                  توضیحات
                </h3>
                <p className="mt-0.5 text-[11px] font-medium leading-relaxed text-steel sm:text-xs">
                  راهنمای کاربرد، انتخاب و استفاده از محصول
                </p>
              </div>
            </header>

            <div
              aria-hidden
              className="mt-4 h-px w-full bg-gradient-to-l from-[#D02327]/20 via-steel/15 to-transparent sm:mt-5"
            />

            <div
              className={cn(
                "mt-4 space-y-4 text-[13.5px] font-medium text-foreground/88 sm:mt-5 sm:text-[15px]",
                "leading-[1.95] sm:leading-[2.05]",
                "max-w-[65ch]",
              )}
            >
              {editorialBlocks.map((block, index) =>
                block.type === "image" ? (
                  <figure
                    key={`img-${index}-${block.src}`}
                    className="overflow-hidden rounded-xl bg-white/70 ring-1 ring-steel/[0.08]"
                  >
                    {/* Native img: description URLs may be any http(s) host */}
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={block.src}
                      alt={block.alt}
                      className="mx-auto max-h-[min(70vw,420px)] w-full object-contain"
                      loading="lazy"
                      decoding="async"
                    />
                    {block.alt && block.alt !== "تصویر محصول" ? (
                      <figcaption className="border-t border-border/40 px-3 py-2 text-center text-[11px] font-medium text-steel sm:text-xs">
                        {block.alt}
                      </figcaption>
                    ) : null}
                  </figure>
                ) : (
                  <EditorialText key={`text-${index}`} text={block.text} />
                ),
              )}
            </div>
          </div>
        </article>
      ) : null}
    </div>
  );
}


/** React escapes all authored text; raw HTML and untrusted links are never rendered. */
function renderInline(text: string) {
  return text.split(/(\*\*[^*\n]+\*\*|__[^_\n]+__|[\x60][^\x60\n]+[\x60])/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={index} className="font-bold">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("__") && part.endsWith("__")) {
      return <strong key={index} className="font-bold">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith(String.fromCharCode(96)) && part.endsWith(String.fromCharCode(96))) {
      return <code key={index} dir="ltr" className="rounded bg-secondary/70 px-1">{part.slice(1, -1)}</code>;
    }
    return part;
  });
}

function EditorialText({ text }: { text: string }) {
  return (
    <>
      {parseEditorialTextBlocks(text).map((block, index) => {
        if (block.type === "heading") {
          if (block.level === 2) return <h4 key={index} className="pt-2 text-base font-bold leading-relaxed text-foreground">{renderInline(block.text)}</h4>;
          if (block.level === 3) return <h5 key={index} className="pt-1 text-sm font-bold leading-relaxed text-foreground">{renderInline(block.text)}</h5>;
          return <h6 key={index} className="pt-1 text-sm font-semibold leading-relaxed text-foreground">{renderInline(block.text)}</h6>;
        }
        if (block.type === "list") {
          const Tag = block.ordered ? "ol" : "ul";
          return (
            <Tag key={index} className={cn("space-y-1 pe-5", block.ordered ? "list-decimal" : "list-disc")}>
              {block.items.map((item, itemIndex) => <li key={itemIndex}>{renderInline(item)}</li>)}
            </Tag>
          );
        }
        if (block.type === "table") {
          return (
            <div key={index} className="max-w-full overflow-x-auto rounded-lg border border-border/50" dir="rtl">
              <table className="w-full min-w-[320px] border-collapse text-sm">
                <thead className="bg-secondary/65">
                  <tr>{block.headers.map((head, headIndex) => <th key={headIndex} scope="col" className="border-b border-border/50 px-3 py-2 text-start font-bold">{renderInline(head)}</th>)}</tr>
                </thead>
                <tbody>{block.rows.map((row, rowIndex) => (
                  <tr key={rowIndex} className="border-b border-border/40 last:border-0">
                    {row.map((value, cellIndex) => <td key={cellIndex} className="px-3 py-2 align-top">{renderInline(value)}</td>)}
                  </tr>
                ))}</tbody>
              </table>
            </div>
          );
        }
        return <p key={index} className="whitespace-pre-line">{renderInline(block.text)}</p>;
      })}
    </>
  );
}

function KeyValueTable({
  items,
  unit,
}: {
  items: { key: string; value: string }[];
  unit?: string;
}) {
  return (
    <div className="h-scroll max-w-full" dir="rtl">
      <table className="w-full min-w-[280px] border-collapse text-sm">
        <caption className="sr-only">جدول مشخصات فنی</caption>
        <tbody>
          {items.map((item, i) => (
            <tr
              key={`${item.key}-${i}`}
              className={cn(
                "border-b border-border/40 last:border-b-0",
                i % 2 === 0 ? "bg-secondary/35" : "bg-transparent",
              )}
            >
              <th
                scope="row"
                className="w-[42%] px-4 py-3 text-start align-middle font-medium text-muted-foreground sm:px-5"
              >
                {getFeatureLabel(item.key)}
              </th>
              <td className="px-4 py-3 text-start align-middle font-bold text-foreground tnum sm:px-5">
                {item.value}
                {unit && !/(?:\bmm\b|میلی[\s\u200c-]*متر)$/i.test(item.value.trim()) ? ` ${unit}` : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FeatureList({
  features,
}: {
  features: [string, boolean | string][];
}) {
  return (
    <ul className="grid gap-2 p-2 sm:grid-cols-2 sm:p-3">
      {features.map(([name, value]) => {
        const enabled = value === true || (typeof value === "string" && value !== "");
        return (
          <li
            key={name}
            className="flex items-center justify-between gap-2 rounded-xl bg-secondary/50 px-4 py-3"
          >
            <span className="flex items-center gap-2 text-sm text-foreground">
              <span className={enabled ? "text-success" : "text-muted-foreground"}>
                {enabled ? (
                  <TickSquare size="small" set="bold" />
                ) : (
                  <CloseSquare size="small" set="light" />
                )}
              </span>
              {getFeatureLabel(name)}
            </span>
            {typeof value === "string" && value !== "" && (
              <span className="text-sm font-bold text-foreground tnum">{value}</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
