import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { normalizeAttributionCheckoutSnapshot } from "@/lib/attribution/checkout-payload";

const sampleCheckoutBase = {
  mode: "purchase" as const,
  customer: { full_name: "خریدار", phone: "09125550202", is_guest: false },
  items: [{ product_id: 1, quantity: 1 }],
  note: null,
  shipping: {
    province: "تهران",
    city: "تهران",
    postal_code: "1234567890",
    address_line: "خیابان تست پلاک ۱۰ واحد ۱",
    location_code: null,
  },
  shipping_quote_token: null,
  shipping_method_code: "tipax_standard",
  company_name: null,
};

describe("normalizeAttributionCheckoutSnapshot", () => {
  it("drops invalid legacy source values", () => {
    const result = normalizeAttributionCheckoutSnapshot({
      first_touch: {
        source: "facebook",
        method: "utm",
        captured_at: "2026-11-01T10:00:00.000Z",
      },
      last_non_direct_touch: null,
    });
    expect(result).toBeUndefined();
  });

  it("keeps valid torob touch", () => {
    const result = normalizeAttributionCheckoutSnapshot({
      first_touch: {
        source: "torob",
        method: "utm",
        landing_path: "/",
        captured_at: "2026-11-01T10:00:00.000Z",
      },
      last_non_direct_touch: null,
    });
    expect(result?.first_touch?.source).toBe("torob");
  });
});

describe("buildCheckoutAcquisitionField", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION", "false");
    vi.resetModules();
    vi.doMock("@/lib/attribution/storage", () => ({
      getAttributionCheckoutSnapshot: () => ({
        first_touch: {
          source: "torob",
          method: "utm",
          landing_path: "/",
          captured_at: "2026-11-01T10:00:00.000Z",
        },
        last_non_direct_touch: null,
      }),
    }));
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.doUnmock("@/lib/attribution/storage");
    vi.resetModules();
  });

  it("omits acquisition key when flag is disabled even with attribution cookies", async () => {
    const { buildCheckoutAcquisitionField: buildField } = await import(
      "@/lib/attribution/checkout-payload"
    );
    expect(buildField()).toEqual({});
    const payload = { ...sampleCheckoutBase, ...buildField() };
    expect(Object.prototype.hasOwnProperty.call(payload, "acquisition")).toBe(false);
    expect(JSON.parse(JSON.stringify(payload))).not.toHaveProperty("acquisition");
  });

  it("includes acquisition only when flag is enabled and snapshot is valid", async () => {
    vi.stubEnv("NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION", "true");
    vi.resetModules();
    const { buildCheckoutAcquisitionField: buildField } = await import(
      "@/lib/attribution/checkout-payload"
    );
    const field = buildField();
    expect(field).toHaveProperty("acquisition");
  });
});

describe("env CHECKOUT_SEND_ACQUISITION default", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("defaults to false when NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION is absent at build time", async () => {
    vi.unstubAllEnvs();
    delete process.env.NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION;
    vi.resetModules();
    const { env } = await import("@/config/env");
    expect(env.CHECKOUT_SEND_ACQUISITION).toBe(false);
  });
});
