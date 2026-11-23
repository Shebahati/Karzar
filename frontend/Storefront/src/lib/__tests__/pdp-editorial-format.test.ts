import { describe, expect, it } from "vitest";
import {
  editorialPlainText,
  parseEditorialTextBlocks,
} from "@/lib/pdp-editorial-format";

describe("product editorial format", () => {
  it("renders ordinary multi-line legacy text as a plain paragraph", () => {
    expect(parseEditorialTextBlocks("متن اول\nمتن دوم")).toEqual([
      { type: "paragraph", text: "متن اول\nمتن دوم" },
    ]);
  });

  it("recognizes headings, lists and tabular content", () => {
    const blocks = parseEditorialTextBlocks([
      "## کاربردهای صنعتی",
      "مناسب برای کنترل قطعات.",
      "",
      "- تراشکاری",
      "- قالب‌سازی",
      "",
      "### مشخصات بیشتر",
      "| ویژگی | مقدار |",
      "| --- | --- |",
      "| دقت | ±0.02 میلی‌متر |",
      "| دامنه | 0-150 میلی‌متر |",
      "",
      "1. بررسی صفر",
      "2. اندازه‌گیری",
    ].join("\n"));

    expect(blocks).toEqual([
      { type: "heading", level: 2, text: "کاربردهای صنعتی" },
      { type: "paragraph", text: "مناسب برای کنترل قطعات." },
      { type: "list", ordered: false, items: ["تراشکاری", "قالب‌سازی"] },
      { type: "heading", level: 3, text: "مشخصات بیشتر" },
      { type: "table", headers: ["ویژگی", "مقدار"], rows: [
        ["دقت", "±0.02 میلی‌متر"],
        ["دامنه", "0-150 میلی‌متر"],
      ] },
      { type: "list", ordered: true, items: ["بررسی صفر", "اندازه‌گیری"] },
    ]);
  });

  it("keeps malformed tables as plain text instead of creating broken markup", () => {
    expect(parseEditorialTextBlocks("| نام | مقدار |\n| x | y |")).toEqual([
      { type: "paragraph", text: "| نام | مقدار |\n| x | y |" },
    ]);
  });

  it("flattens markdown for meta description and JSON-LD without images or syntax", () => {
    const text = [
      "## بررسی **کولیس**",
      "آماده بررسی قطعات.",
      "![عکس](https://cdn.example.com/1.png)",
      "| ویژگی | مقدار |",
      "| --- | --- |",
      "| دقت | ±0.02 |",
      "- اندازه‌گیری داخلی",
    ].join("\n");
    const plain = editorialPlainText(text);
    expect(plain).toContain("بررسی کولیس");
    expect(plain).toContain("دقت ±0.02");
    expect(plain).toContain("اندازه‌گیری داخلی");
    expect(plain).not.toMatch(/!\[|https:|##|\*\*|---|\|/);
  });

  it("removes both whole-line and inline image markers from SEO fallback", () => {
    const plain = editorialPlainText(
      "متن پیش ![یک تصویر](https://cdn.example.com/a.png) و متن پس\n![دوم](https://cdn.example.com/b.png)",
    );
    expect(plain).toBe("متن پیش و متن پس");
    expect(plain).not.toContain("https:");
  });

  it("retains untrusted markup as text for React's escaping (never HTML conversion)", () => {
    expect(parseEditorialTextBlocks("<script>alert(1)</script>")).toEqual([
      { type: "paragraph", text: "<script>alert(1)</script>" },
    ]);
  });
});
