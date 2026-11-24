"use client";

import { Document } from "react-iconly";
import { cn } from "@/lib/utils";
import { buildPdpSpecPresentation } from "@/lib/pdp-spec-presentation";
import { parseEditorialTextBlocks } from "@/lib/pdp-editorial-format";
import {
  filterEditorialDescription,
  parseEditorialBlocks,
} from "@/lib/pdp-description";
import type { ProductSpecifications } from "@/types/product";

/** Kept export name for callers; specifications no longer use tabs. */
export function ProductSpecTabs({
  specifications,
  description,
  shortDescription,
}: {
  specifications: ProductSpecifications | null | undefined;
  description: string | null;
  shortDescription?: string | null;
}) {
  const { rows } = buildPdpSpecPresentation(specifications);
  const editorial = filterEditorialDescription(description, specifications, shortDescription);
  const editorialBlocks = editorial ? parseEditorialBlocks(editorial) : [];
  if (!rows.length && !editorial) return null;
  return (
    <div className="space-y-6">
      {rows.length ? (
        <div className="overflow-hidden rounded-2xl border border-border/55 bg-card shadow-soft" dir="rtl">
          <table className="w-full table-fixed border-collapse text-sm">
            <caption className="sr-only">مشخصات فنی ابزار</caption>
            <colgroup><col className="w-[42%]" /><col /></colgroup>
            <tbody>
              {rows.map((row) => (
                <tr key={row.section + ":" + row.key} className="border-b border-border/40 last:border-b-0">
                  <th scope="row" className="bg-secondary/45 px-3 py-3 text-start align-top font-medium text-muted-foreground sm:px-5 [overflow-wrap:anywhere]">
                    {row.label}
                  </th>
                  <td className="px-3 py-3 text-start align-top font-semibold text-foreground sm:px-5 [overflow-wrap:anywhere]">
                    <bdi dir="auto">{row.value}</bdi>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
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

