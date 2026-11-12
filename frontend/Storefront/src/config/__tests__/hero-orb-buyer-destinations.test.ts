import { describe, expect, it } from "vitest";
import {
  findOrbMarketing,
  orbHref,
  orbsFromRoots,
  featuredOrbs,
} from "@/config/hero-orbs";

describe("legacy hero dock labels with buyer-centric destinations", () => {
  const roots = [
    { id: 11, name: "اندازه‌گیری", slug: "andaze-giri", product_count: 12 },
    { id: 12, name: "ابزار اینسرتی", slug: "abzar-inserti", product_count: 10 },
    { id: 13, name: "اینسرت", slug: "insert", product_count: 20 },
    { id: 14, name: "فرز انگشتی", slug: "farz-angoshti", product_count: 11 },
    { id: 15, name: "دستگاه‌های صنعتی", slug: "dastgah-sanati", product_count: 5 },
  ];

  it("matches inserts exactly instead of treating the word as insert-tools", () => {
    expect(findOrbMarketing("اینسرت", "insert")?.key).toBe("inserts");
    expect(findOrbMarketing("ابزار اینسرتی", "abzar-inserti")?.key).toBe("insert-tools");
  });

  it("keeps old labels while mapping featured four orbs to the new buyer navigation", () => {
    const featured = featuredOrbs(orbsFromRoots(roots));
    const map = new Map(featured.map((orb) => [orb.key, orb]));
    expect(featured.map((orb) => orb.key)).toEqual([
      "discounts",
      "metrology",
      "inserts",
      "endmills",
      "industrial-machines",
    ]);
    expect(map.get("inserts")?.name).toBe("اینسرت و ابزارهای اینسرتی");
    expect(orbHref(map.get("discounts")!)).toBe("/catalog?on_sale=1");
    expect(orbHref(map.get("metrology")!)).toBe(
      "/catalog?buyer_group=KZ.CAT.BUYER_METROLOGY",
    );
    expect(orbHref(map.get("inserts")!)).toBe(
      "/catalog?buyer_group=KZ.CAT.BUYER_CUTTING_TOOLS&buyer_section=KZ.CAT.CUTTING_FAMILY_INSERTS",
    );
    expect(orbHref(map.get("endmills")!)).toBe(
      "/catalog?buyer_group=KZ.CAT.BUYER_CUTTING_TOOLS&buyer_section=KZ.CAT.CUTTING_FAMILY_ENDMILLS",
    );
    expect(orbHref(map.get("industrial-machines")!)).toBe(
      "/catalog?buyer_group=KZ.CAT.BUYER_MACHINES",
    );
  });
});
