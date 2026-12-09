import { describe, expect, it } from "vitest";
import {
  SITE_URL,
  buildBrandHubJsonLd,
  buildCategoryHubJsonLd,
  buildProductNode,
  buildProductPageJsonLd,
  buildSitewideJsonLd,
  catalogTomanToJsonLdIrr,
  hasPresentPrice,
  resolveProductImages,
} from "@/lib/json-ld";
import type { Brand, CategoryFlat } from "@/types/category";
import type { ProductDetail, ProductSummary } from "@/types/product";

function baseProduct(overrides: Partial<ProductDetail> = {}): ProductDetail {
  return {
    id: 42,
    sku: "INS-1108",
    slug: "ins-1108-digital-caliper",
    name: "کولیس دیجیتال اینسایز",
    category_id: 1,
    brand_id: 1,
    category: { id: 1, name: "کولیس", slug: "caliper" },
    brand: { id: 1, name: "INSIZE", slug: "insize" },
    base_price: "1250000",
    original_price: null,
    discount_percent: null,
    stock_quantity: "1",
    stock_unit: "piece",
    stock_status: "in_stock",
    low_stock: false,
    availability: true,
    warranty_text: null,
    weight_grams: null,
    is_original: true,
    tax_percent: "9",
    is_active: true,
    pdf_catalog_url: null,
    thumbnail: "https://cdn.example/thumb.jpg",
    images: [],
    short_description: "کولیس دیجیتال دقت ۰٫۰۱ میلی‌متر",
    description: "توضیحات بلند محصول برای تست.",
    meta_title: null,
    meta_description: null,
    specifications: { technical_specs: [], dimensions: [], features: {} },
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

describe("hasPresentPrice", () => {
  it("accepts non-empty catalog prices", () => {
    expect(hasPresentPrice("1250000")).toBe(true);
    expect(hasPresentPrice("0")).toBe(true);
  });

  it("rejects null/empty inquiry prices", () => {
    expect(hasPresentPrice(null)).toBe(false);
    expect(hasPresentPrice(undefined)).toBe(false);
    expect(hasPresentPrice("")).toBe(false);
    expect(hasPresentPrice("   ")).toBe(false);
  });
});

describe("catalogTomanToJsonLdIrr", () => {
  it("multiplies integer Toman strings by 10 without float arithmetic", () => {
    expect(catalogTomanToJsonLdIrr("1250000")).toBe("12500000");
    expect(catalogTomanToJsonLdIrr("480000")).toBe("4800000");
    expect(catalogTomanToJsonLdIrr("100")).toBe("1000");
    expect(catalogTomanToJsonLdIrr("0")).toBe("0");
  });

  it("shifts decimal Toman strings exactly (no IEEE-754 rounding)", () => {
    expect(catalogTomanToJsonLdIrr("100.50")).toBe("1005.0");
    expect(catalogTomanToJsonLdIrr("100.5")).toBe("1005");
    expect(catalogTomanToJsonLdIrr("1.13")).toBe("11.3");
    expect(catalogTomanToJsonLdIrr(".5")).toBe("5");
    expect(String(Number("1.13") * 10)).not.toBe("11.3");
  });

  it("returns null for malformed non-empty catalog strings", () => {
    expect(catalogTomanToJsonLdIrr("12abc")).toBeNull();
    expect(catalogTomanToJsonLdIrr("1,000")).toBeNull();
    expect(catalogTomanToJsonLdIrr("")).toBeNull();
  });
});

describe("resolveProductImages", () => {
  it("prefers gallery with primary first", () => {
    const images = resolveProductImages({
      thumbnail: "https://cdn.example/thumb.jpg",
      images: [
        { url: "https://cdn.example/b.jpg", is_primary: false },
        { url: "https://cdn.example/a.jpg", is_primary: true },
      ],
    });
    expect(images).toEqual([
      "https://cdn.example/a.jpg",
      "https://cdn.example/b.jpg",
    ]);
  });

  it("falls back to thumbnail when gallery empty", () => {
    expect(
      resolveProductImages({
        thumbnail: "https://cdn.example/thumb.jpg",
        images: [],
      }),
    ).toEqual(["https://cdn.example/thumb.jpg"]);
  });
});

describe("buildProductNode / Offer gating", () => {
  it("emits Offer with IRR price converted from Toman base_price", () => {
    const node = buildProductNode(baseProduct());
    expect(node["@type"]).toBe("Product");
    expect(node.url).toBe(`${SITE_URL}/product/ins-1108-digital-caliper`);
    expect(node.offers).toMatchObject({
      "@type": "Offer",
      priceCurrency: "IRR",
      price: "12500000",
      availability: "https://schema.org/InStock",
    });
    expect(node).not.toHaveProperty("aggregateRating");
    expect(node).not.toHaveProperty("review");
  });

  it("converts the production-style 480000 Toman example to 4800000 IRR", () => {
    const node = buildProductNode(baseProduct({ base_price: "480000" }));
    expect(node.offers).toMatchObject({
      priceCurrency: "IRR",
      price: "4800000",
      availability: "https://schema.org/InStock",
    });
  });

  it("maps unavailable to OutOfStock without changing the IRR conversion", () => {
    const node = buildProductNode(
      baseProduct({ base_price: "480000", availability: false }),
    );
    expect(node.offers).toMatchObject({
      priceCurrency: "IRR",
      price: "4800000",
      availability: "https://schema.org/OutOfStock",
    });
  });

  it("omits Offer for inquiry SKUs (null base_price)", () => {
    const node = buildProductNode(baseProduct({ base_price: null }));
    expect(node["@type"]).toBe("Product");
    expect(node.url).toBe(`${SITE_URL}/product/ins-1108-digital-caliper`);
    expect(node.offers).toBeUndefined();
  });

  it("omits Offer for empty/whitespace inquiry prices", () => {
    expect(buildProductNode(baseProduct({ base_price: "" })).offers).toBeUndefined();
    expect(
      buildProductNode(baseProduct({ base_price: "   " })).offers,
    ).toBeUndefined();
  });

  it("omits an Offer for zero and negative prices, without hiding Product identity", () => {
    for (const base_price of ["0", "0.00", "-0", "-0.00", "-125", "-0.01"]) {
      const node = buildProductNode(baseProduct({ base_price, availability: false }));
      expect(node["@type"]).toBe("Product");
      expect(node.sku).toBe("INS-1108");
      expect(node.offers).toBeUndefined();
    }
  });

  it("retains an Offer for a genuinely positive tiny decimal price", () => {
    const node = buildProductNode(baseProduct({ base_price: "0.1", availability: false }));
    expect(node.offers).toMatchObject({
      "@type": "Offer",
      price: "1",
      priceCurrency: "IRR",
      availability: "https://schema.org/OutOfStock",
    });
  });

  it("omits Offer when base_price is present but not a valid Toman decimal", () => {
    const node = buildProductNode(baseProduct({ base_price: "not-a-price" }));
    expect(node["@type"]).toBe("Product");
    expect(node.offers).toBeUndefined();
    expect(node).not.toMatchObject({
      offers: { price: "not-a-price" },
    });
  });

  it("uses gallery images on Product when available", () => {
    const node = buildProductNode(
      baseProduct({
        images: [
          { id: 1, url: "https://cdn.example/g1.jpg", is_primary: true },
          { id: 2, url: "https://cdn.example/g2.jpg", is_primary: false },
        ],
      }),
    );
    expect(node.image).toEqual([
      "https://cdn.example/g1.jpg",
      "https://cdn.example/g2.jpg",
    ]);
  });
});

describe("buildProductPageJsonLd", () => {
  it("includes Product + BreadcrumbList graph", () => {
    const doc = buildProductPageJsonLd(baseProduct());
    const graph = doc["@graph"] as Record<string, unknown>[];
    expect(doc["@context"]).toBe("https://schema.org");
    expect(graph.map((n) => n["@type"])).toEqual(["Product", "BreadcrumbList"]);
    const crumbs = (graph[1].itemListElement as { name: string }[]).map(
      (c) => c.name,
    );
    expect(crumbs).toEqual(["خانه", "کولیس", "کولیس دیجیتال اینسایز"]);
  });
});

describe("buildSitewideJsonLd", () => {
  it("emits Organization+LocalBusiness + WebSite with SearchAction", () => {
    const doc = buildSitewideJsonLd();
    const graph = doc["@graph"] as Record<string, unknown>[];
    expect(graph.map((n) => n["@type"])).toEqual([
      ["Organization", "LocalBusiness"],
      "WebSite",
    ]);
    const org = graph[0];
    expect(org).toMatchObject({
      logo: {
        "@type": "ImageObject",
        url: `${SITE_URL}/icon.svg`,
        width: 289,
        height: 289,
      },
      hasMap: "https://nshn.ir/71_bvEA-_xO63F",
      telephone: ["+982166479477", "+989912480087"],
      email: "info@karzartools.com",
      address: {
        "@type": "PostalAddress",
        addressLocality: "تهران",
        addressCountry: "IR",
      },
      geo: {
        "@type": "GeoCoordinates",
        latitude: 35.6873,
        longitude: 51.40428,
      },
    });
    expect(org).not.toHaveProperty("openingHours");
    expect(org).not.toHaveProperty("openingHoursSpecification");
    const website = graph[1];
    expect(website.potentialAction).toMatchObject({
      "@type": "SearchAction",
      target: {
        urlTemplate: `${SITE_URL}/catalog?search={search_term_string}`,
      },
    });
  });
});

describe("buildCategoryHubJsonLd", () => {
  it("emits CollectionPage with ItemList + breadcrumbs", () => {
    const category: CategoryFlat = {
      id: 10,
      name: "کولیس دیجیتال",
      slug: "digital-caliper",
      parent_id: 1,
      depth: 2,
      is_leaf: true,
      is_selectable: true,
      breadcrumb: ["ابزار اندازه‌گیری", "کولیس", "کولیس دیجیتال"],
      ancestor_ids: [1, 2],
      meta_description: "مجموعه کولیس دیجیتال صنعتی",
    };
    const ancestors: CategoryFlat[] = [
      {
        id: 1,
        name: "ابزار اندازه‌گیری",
        slug: "metrology",
        parent_id: null,
        depth: 0,
        is_leaf: false,
        is_selectable: false,
        breadcrumb: ["ابزار اندازه‌گیری"],
        ancestor_ids: [],
      },
      {
        id: 2,
        name: "کولیس",
        slug: "caliper",
        parent_id: 1,
        depth: 1,
        is_leaf: false,
        is_selectable: false,
        breadcrumb: ["ابزار اندازه‌گیری", "کولیس"],
        ancestor_ids: [1],
      },
    ];
    const products: ProductSummary[] = [
      {
        id: 42,
        sku: "A",
        name: "محصول الف",
        thumbnail: null,
        base_price: "100",
        stock_status: "in_stock",
        availability: true,
        is_original: true,
        category: null,
        brand: null,
      },
    ];

    const doc = buildCategoryHubJsonLd({ category, ancestors, products });
    const graph = doc["@graph"] as Record<string, unknown>[];
    expect(graph.map((n) => n["@type"])).toEqual([
      "CollectionPage",
      "BreadcrumbList",
    ]);
    const collection = graph[0];
    expect(collection.url).toBe(`${SITE_URL}/categories/digital-caliper`);
    const main = collection.mainEntity as Record<string, unknown>;
    expect(main["@type"]).toBe("ItemList");
    expect(main.numberOfItems).toBe(1);
  });
});

describe("buildBrandHubJsonLd", () => {
  it("emits Brand + CollectionPage with absolute /brands/{slug} @id", () => {
    const brand: Brand = {
      id: 3,
      name: "INSIZE",
      slug: "insize",
      meta_description: "کولیس و میکرومتر صنعتی",
      product_count: 10,
    };
    const products: ProductSummary[] = [
      {
        id: 1,
        sku: "X",
        slug: "p-1",
        name: "Product 1",
        thumbnail: null,
        base_price: "100",
        stock_status: "in_stock",
        availability: true,
        is_original: true,
        category: null,
        brand: { id: 3, name: "INSIZE", slug: "insize" },
      },
    ];
    const doc = buildBrandHubJsonLd({ brand, products });
    const graph = doc["@graph"] as Record<string, unknown>[];
    expect(graph.map((n) => n["@type"])).toEqual([
      "Brand",
      "CollectionPage",
      "BreadcrumbList",
    ]);
    const collection = graph[1];
    expect(collection["@id"]).toBe(`${SITE_URL}/brands/insize`);
    expect(collection.url).toBe(`${SITE_URL}/brands/insize`);
  });
});


describe("Image role structured-data protection", () => {
  it("excludes a family-only product image", () => {
    expect(resolveProductImages({
      thumbnail: "https://cdn.example/family.webp",
      thumbnail_image_role: "family_representative",
      images: [{
        url: "https://cdn.example/family.webp",
        is_primary: true,
        image_role: "family_representative",
      }],
    })).toBeUndefined();
  });

  it("preserves exact and legacy images", () => {
    expect(resolveProductImages({
      thumbnail: "https://cdn.example/family.webp",
      thumbnail_image_role: "family_representative",
      images: [
        {
          url: "https://cdn.example/family.webp",
          is_primary: true,
          image_role: "family_representative",
        },
        {
          url: "https://cdn.example/exact.webp",
          is_primary: false,
          image_role: "exact_model",
        },
        {
          url: "https://cdn.example/legacy.webp",
          is_primary: false,
        },
      ],
    })).toEqual([
      "https://cdn.example/exact.webp",
      "https://cdn.example/legacy.webp",
    ]);
  });

  it("blocks a representative thumbnail without a gallery", () => {
    expect(resolveProductImages({
      thumbnail: "https://cdn.example/family.webp",
      thumbnail_image_role: "family_representative",
    })).toBeUndefined();
  });

  it("cannot fall back to a known family image", () => {
    expect(resolveProductImages({
      thumbnail: "https://cdn.example/family.webp",
      images: [{
        url: "https://cdn.example/family.webp",
        is_primary: true,
        image_role: "family_representative",
      }],
    })).toBeUndefined();
  });
});
