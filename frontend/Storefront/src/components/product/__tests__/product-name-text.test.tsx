import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ProductNameText } from "@/components/product/product-name-text";

describe("ProductNameText", () => {
  it("isolates the exact OEM code as left-to-right without changing the title text", () => {
    const name = "کولیس استاندارد دیجیتال ۱۵ سانتی‌متری برند اینسایز (insize) مدل 1108-150";
    const html = renderToStaticMarkup(<ProductNameText name={name} code="1108-150" />);

    expect(html).toContain('<bdi dir="ltr">1108-150</bdi>');
    expect(html.replace(/<[^>]+>/g, "")).toBe(name);
  });

  it("does not guess or alter a title when the exact code is absent", () => {
    const name = "کولیس ورنیه ۰ تا ۲۰۰ میلی‌متر";
    const html = renderToStaticMarkup(<ProductNameText name={name} code="1205-200S" />);

    expect(html).toBe(name);
    expect(html).not.toContain("<bdi");
  });

  it("preserves letters and leading zeroes in every exact occurrence", () => {
    const name = "ابزار اینسایز کد 0110-1125؛ مدل 0110-1125";
    const html = renderToStaticMarkup(<ProductNameText name={name} code="0110-1125" />);

    expect(html.match(/<bdi dir="ltr">0110-1125<\/bdi>/g)).toHaveLength(2);
    expect(html.replace(/<[^>]+>/g, "")).toBe(name);
  });
});
