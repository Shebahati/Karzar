import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ProductSpecTabs } from "@/components/product/product-spec-tabs";
import type { ProductSpecifications } from "@/types/product";

const specs: ProductSpecifications = {
  technical_specs: [
    { key: "measuring_range", value: "0-150 mm" },
    { key: "accuracy", value: "±0.02 mm" },
  ],
  dimensions: [{ key: "overall_length_mm", value: "236 mm" }],
  features: { waterproof: false, data_output: true },
};

describe("ProductSpecTabs editorial semantics", () => {
  it("renders semantic headings, bold text, lists and a table with Persian labels", () => {
    const html = renderToStaticMarkup(
      <ProductSpecTabs
        specifications={specs}
        description={[
          "## کاربردهای کولیس",
          "اندازه‌گیری **داخلی و خارجی**.",
          "",
          "- اندازه‌گیری عمق",
          "- اندازه‌گیری پله",
          "",
          "| ویژگی | مقدار |",
          "| --- | --- |",
          "| جنس بدنه | فولاد ضدزنگ |",
        ].join("\n")}
      />,
    );
    expect(html).toContain("<h4");
    expect(html).toContain("کاربردهای کولیس");
    expect(html).toContain("<strong");
    expect(html).toContain("داخلی و خارجی");
    expect(html).toContain("<ul");
    expect(html).toContain("<thead");
    expect(html).toContain("فولاد ضدزنگ");
    expect(html).toContain("دامنه اندازه‌گیری");
    expect(html).not.toContain(">measuring_range<");
  });

  it("does not interpret HTML from a product description", () => {
    const html = renderToStaticMarkup(
      <ProductSpecTabs
        specifications={null}
        description={"## توضیحات\n<script>alert(1)</script>"}
      />,
    );
    expect(html).toContain("&lt;script&gt;");
    expect(html).not.toContain("<script>");
    expect(html).toContain("<h4");
  });

  it("does not duplicate a millimetre unit already included in a dimension value", () => {
    const html = renderToStaticMarkup(
      <ProductSpecTabs
        specifications={{ technical_specs: [], dimensions: specs.dimensions, features: {} }}
        description={null}
      />,
    );
    expect(html).toContain("236 mm");
    expect(html).not.toContain("236 mm mm");
  });

  it("retains the previous short-description dedup guard", () => {
    const html = renderToStaticMarkup(
      <ProductSpecTabs
        specifications={null}
        description={"کولیس دقیق برای کارگاه"}
        shortDescription={"کولیس دقیق برای کارگاه"}
      />,
    );
    expect(html).toBe("");
  });
});
