import { beforeEach, describe, expect, it, vi } from "vitest";

import { catalogProductEditor, type CatalogContentPatch } from "./catalog-product-editor";

const { get, patch, post, remove } = vi.hoisted(() => ({
  get: vi.fn(), patch: vi.fn(), post: vi.fn(), remove: vi.fn(),
}));
vi.mock("@/lib/api-client", () => ({ apiClient: { get, patch, post, delete: remove } }));

const product = {
  id: 42, sku: "TEST-42", name: "Caliper", description: null, short_description: null,
  meta_title: null, meta_description: null, warranty_text: null, pdf_catalog_url: null,
  technical_specs: { range: "0-150", diameter_mm: 12, flutes: 2 },
};
const images = {
  product_id: 42,
  images: [{ id: 7, url: "https://example.com/image.jpg", is_primary: true, image_role: "exact_model", display_order: 0 }],
};
const base = "/admin/catalog-content/products/42";

beforeEach(() => {
  vi.resetAllMocks();
  get.mockResolvedValue({ data: { ...product, public_price: "PRIVATE", stock_quantity: 2 } });
  patch.mockResolvedValue({ data: product });
});

describe("restricted product editor service", () => {
  it("strips commercial and unneeded content data, writes only explicit content fields", async () => {
    expect(await catalogProductEditor.read(42)).toEqual(product);
    expect(get).toHaveBeenCalledWith(base);
    await catalogProductEditor.patch(42, { name: "New", technical_specs: { diameter_mm: 2.5 } });
    expect(patch).toHaveBeenCalledWith(base, { name: "New", technical_specs: { diameter_mm: 2.5 } });
  });

  it.each([
    { base_price: 10 }, { name: "Valid", stock_quantity: 2 }, { is_available: false },
    { is_active: false }, { sku: "Other" }, { category_id: 3 }, { brand_id: 2 },
    { technical_specs: { price: 2 } }, { technical_specs: { range: { cost: 1 } } },
    { technical_specs: {} }, { pdf_catalog_url: "javascript:alert(1)" }, {},
  ])("rejects unauthorized or malformed patch %j without HTTP", async (input) => {
    await expect(catalogProductEditor.patch(42, input as CatalogContentPatch)).rejects.toThrow();
    expect(patch).not.toHaveBeenCalled();
  });

  it("rejects invalid IDs without a request, and fails closed on a different product response", async () => {
    await expect(catalogProductEditor.read(-1)).rejects.toThrow();
    await expect(catalogProductEditor.read(1.5)).rejects.toThrow();
    expect(get).not.toHaveBeenCalled();
    await expect(catalogProductEditor.read(43)).rejects.toThrow();
  });

  it("uses restricted media routes and exact URL, multipart and ordering fields", async () => {
    get.mockResolvedValue({ data: images });
    patch.mockResolvedValue({ data: images });
    post.mockResolvedValue({ data: images });
    remove.mockResolvedValue({ data: images });
    expect(await catalogProductEditor.images(42)).toEqual(images);
    expect(get).toHaveBeenCalledWith(base + "/images");

    await catalogProductEditor.addImage(42, "https://example.com/image.jpg", "exact_model");
    expect(post).toHaveBeenCalledWith(base + "/images", {
      image_url: "https://example.com/image.jpg", image_role: "exact_model",
    });
    const file = new File(["test"], "image.png", { type: "image/png" });
    await catalogProductEditor.uploadImage(42, file, "family_representative");
    const [path, form] = post.mock.calls[1] as [string, FormData];
    expect(path).toBe(base + "/images/upload");
    expect(form.get("image_role")).toBe("family_representative");
    expect((form.get("file") as File).name).toBe("image.png");

    await catalogProductEditor.reorderImages(42, [7, 8]);
    expect(patch).toHaveBeenCalledWith(base + "/images/reorder", { image_ids: [7, 8] });
    await catalogProductEditor.setPrimary(42, 8);
    expect(patch).toHaveBeenCalledWith(base + "/images/8/primary");
    await catalogProductEditor.deleteImage(42, 7);
    expect(remove).toHaveBeenCalledWith(base + "/images/7");

    patch.mockClear();
    await expect(catalogProductEditor.reorderImages(42, [7, 7])).rejects.toThrow();
    expect(patch).not.toHaveBeenCalled();
    remove.mockClear();
    await expect(catalogProductEditor.deleteImage(42, 0)).rejects.toThrow();
    expect(remove).not.toHaveBeenCalled();
  });
});
