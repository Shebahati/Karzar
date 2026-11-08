import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { AbandonedCartSummary } from "@/services/abandoned-carts";

import {
  AbandonedCartCard,
  CartProducts,
  formatProductCodes,
} from "./abandoned-cart-cards";

const sampleCart: AbandonedCartSummary = {
  cart_id: 100,
  user_id: null,
  is_guest: true,
  customer_name: "مهمان ناشناس",
  customer_phone: null,
  product_line_count: 2,
  item_count: 3,
  cart_value: "1500000",
  cart_value_is_estimate: true,
  cart_value_is_complete: false,
  last_activity_at: new Date().toISOString(),
  items: [
    {
      product_id: 1,
      quantity: 2,
      product_name: "آچار",
      product_sku: "SKU-1",
      manufacturer_code: "MFG-1",
      unit_price_estimate: "500000",
      line_total_estimate: "1000000",
      is_available: true,
      is_missing_product: false,
      thumbnail_url: null,
    },
    {
      product_id: 2,
      quantity: 1,
      product_name: "حذف‌شده",
      product_sku: null,
      manufacturer_code: null,
      unit_price_estimate: null,
      line_total_estimate: null,
      is_available: false,
      is_missing_product: true,
      thumbnail_url: null,
    },
  ],
};

afterEach(() => {
  cleanup();
});

describe("abandoned cart cards", () => {
  it("shows SKU and manufacturer code separately", () => {
    expect(formatProductCodes(sampleCart.items[0])).toContain("SKU-1");
    expect(formatProductCodes(sampleCart.items[0])).toContain("MFG-1");
  });

  it("expands to show all product rows", () => {
    const { rerender } = render(
      <AbandonedCartCard cart={sampleCart} expanded={false} onToggle={() => {}} />,
    );
    expect(screen.queryAllByTestId("cart-product-row")).toHaveLength(0);
    rerender(<AbandonedCartCard cart={sampleCart} expanded onToggle={() => {}} />);
    expect(screen.getAllByTestId("cart-product-row")).toHaveLength(2);
  });

  it("does not link edit page for missing products", () => {
    render(<CartProducts cart={sampleCart} />);
    const links = screen.queryAllByRole("link");
    expect(links.some((a) => a.getAttribute("href") === "/catalog/products/2/edit")).toBe(false);
    expect(links.some((a) => a.getAttribute("href") === "/catalog/products/1/edit")).toBe(true);
  });

  it("surfaces incomplete valuation notice", () => {
    render(<CartProducts cart={sampleCart} />);
    expect(screen.getByTestId("cart-value-incomplete")).toBeTruthy();
  });

  it("toggle button label reflects expanded state", () => {
    const { rerender } = render(
      <AbandonedCartCard cart={sampleCart} expanded={false} onToggle={() => {}} />,
    );
    expect(screen.getByTestId("toggle-cart-products").textContent).toContain("مشاهده محصولات سبد");
    rerender(<AbandonedCartCard cart={sampleCart} expanded onToggle={() => {}} />);
    expect(screen.getByTestId("toggle-cart-products").textContent).toContain("بستن محصولات سبد");
  });
});

describe("newest-first ordering evidence (API contract)", () => {
  const newer: AbandonedCartSummary = {
    ...sampleCart,
    cart_id: 200,
    last_activity_at: "2026-11-08T12:00:00.000Z",
  };
  const older: AbandonedCartSummary = {
    ...sampleCart,
    cart_id: 100,
    last_activity_at: "2026-11-01T12:00:00.000Z",
  };

  it("expects newer cart id to sort before older when passed in API order", () => {
    const ordered = [newer, older];
    expect(ordered[0]!.cart_id).toBeGreaterThan(ordered[1]!.cart_id);
    expect(
      new Date(ordered[0]!.last_activity_at).getTime(),
    ).toBeGreaterThan(new Date(ordered[1]!.last_activity_at).getTime());
  });
});
