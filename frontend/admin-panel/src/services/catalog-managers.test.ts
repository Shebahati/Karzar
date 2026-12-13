import { beforeEach, describe, expect, it, vi } from "vitest";
import { catalogManagers, type CatalogManagerCreate } from "./catalog-managers";
import { customersService } from "./customers";

const { get, post, patch, mode } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), mode: { USE_MOCK: false } }));
vi.mock("@/config/env", () => ({ env: mode }));
vi.mock("@/lib/api-client", () => ({ apiClient: { get, post, patch }, withStepUp: (token: string) => ({ headers: { "X-Step-Up-Token": token } }) }));
vi.mock("@/lib/get-mock-api", () => ({ getMockApi: vi.fn() }));
const payload = { phone_number: "09120000000", full_name: "Catalog test", password: "Sample-only-password!" };
const saved = { id: 21, phone_number: payload.phone_number, full_name: payload.full_name, role: "catalog_manager", is_active: false };
const headers = { headers: { "X-Step-Up-Token": "one-time" } };

beforeEach(() => { get.mockReset(); post.mockReset(); patch.mockReset(); mode.USE_MOCK = false; });

describe("catalog manager write boundary", () => {
  it("preserves staff role in the existing account projection", async () => {
    get.mockResolvedValue({ data: saved });
    expect((await customersService.get(21)).role).toBe("catalog_manager");
    expect(get).toHaveBeenCalledWith("/users/21");
  });
  it("creates inactive staff with explicit payload and fresh step-up header", async () => {
    post.mockResolvedValue({ data: { ...saved, hashed_password: "unexpected" } });
    expect(await catalogManagers.create(payload, "one-time")).toEqual(saved);
    expect(post).toHaveBeenCalledWith("/users/catalog-managers", payload, headers);
  });
  it.each([{ role: "super_admin" }, { is_active: true }, { password: "آ".repeat(37) }])("rejects forbidden create data", async (extra) => {
    await expect(catalogManagers.create({ ...payload, ...extra } as CatalogManagerCreate, "one-time")).rejects.toThrow();
    expect(post).not.toHaveBeenCalled();
  });
  it("rejects unexpected role, active creation or incorrect ID", async () => {
    post.mockResolvedValueOnce({ data: { ...saved, role: "super_admin" } });
    await expect(catalogManagers.create(payload, "one-time")).rejects.toThrow();
    post.mockResolvedValueOnce({ data: { ...saved, is_active: true } });
    await expect(catalogManagers.create(payload, "one-time")).rejects.toThrow();
    patch.mockResolvedValueOnce({ data: { ...saved, id: 99 } });
    await expect(catalogManagers.setStatus(21, false, "one-time")).rejects.toThrow();
  });
  it("sends only status to the dedicated route and requires a token", async () => {
    patch.mockResolvedValue({ data: saved });
    expect(await catalogManagers.setStatus(21, false, "one-time")).toEqual(saved);
    expect(patch).toHaveBeenCalledWith("/users/catalog-managers/21", { is_active: false }, headers);
    patch.mockClear();
    await expect(catalogManagers.setStatus(21, true, "")).rejects.toThrow();
    await expect(catalogManagers.setStatus(-1, false, "one-time")).rejects.toThrow();
    expect(patch).not.toHaveBeenCalled();
  });
  it("does not make live writes in mock mode", async () => {
    mode.USE_MOCK = true;
    await expect(catalogManagers.create(payload, "one-time")).rejects.toThrow();
    await expect(catalogManagers.setStatus(21, false, "one-time")).rejects.toThrow();
    expect(post).not.toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
  });
});
