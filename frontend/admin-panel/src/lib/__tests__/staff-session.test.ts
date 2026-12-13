// @vitest-environment node
import { describe, expect, it } from "vitest";
import { createAdminSessionValue, readStaffSession, verifyAdminSessionValue } from "../admin-session-token";
import { canAccessStaffPath, staffDestination, staffIdentity } from "../staff-access";
import { sanitizeNextPath } from "../sanitize-next-path";

describe("role-aware staff session", () => {
  it.each(["super_admin", "catalog_manager"] as const)("round-trips signed %s identity", async (role) => {
    const value = await createAdminSessionValue({ id: 21, role });
    expect(await readStaffSession(value)).toEqual({ id: 21, role });
    expect(await verifyAdminSessionValue(value)).toBe(role === "super_admin");
    expect(await readStaffSession(value.replace(".21.", ".22."))).toBeNull();
    expect(await readStaffSession(value.replace(role, role === "super_admin" ? "catalog_manager" : "super_admin"))).toBeNull();
  });
  it("rejects expired, legacy, malformed, or missing session", async () => {
    expect(await readStaffSession(await createAdminSessionValue({ id: 5, role: "super_admin" }, -1))).toBeNull();
    for (const value of [undefined, "1", "123.deadbeef.signature", "v2.abc.1.catalog_manager.abc.abc"]) {
      expect(await readStaffSession(value)).toBeNull();
    }
  });
  it("accepts only active known staff identities from API", () => {
    expect(staffIdentity({ id: 5, role: "catalog_manager", is_active: true })).toEqual({ id: 5, role: "catalog_manager" });
    for (const value of [null, { id: 0, role: "super_admin", is_active: true }, { id: 5, role: "super_admin", is_active: "true" }, { id: 5, role: "b2b_customer", is_active: true }, { id: 5, role: "catalog_manager", is_active: false }]) {
      expect(staffIdentity(value)).toBeNull();
    }
  });
  it.each(["/", "/orders", "/abandoned-carts", "/finance", "/categories", "/knowledge", "/catalog-workspace/categories", "/catalog-workspace/knowledge", "/catalog-workspace/products/1/extra", "/catalog-workspace-evil", "/api/home-layout/publish"])("keeps catalog staff away from %s", (path) => {
    expect(canAccessStaffPath("catalog_manager", path)).toBe(false);
    expect(staffDestination("catalog_manager", path)).toBe("/catalog-workspace");
    expect(canAccessStaffPath("super_admin", path)).toBe(true);
  });
  it.each(["/catalog-workspace", "/catalog-workspace/products", "/catalog-workspace/products/42", "/catalog-workspace/articles"])("allows only workspace %s", (path) => {
    expect(canAccessStaffPath("catalog_manager", path)).toBe(true);
    expect(staffDestination("catalog_manager", path)).toBe(path);
  });
  it("rejects unsafe resume paths and preserves superadmin ordinary routes", () => {
    for (const raw of ["//evil.test", "/\\evil.test", "/%2f%2fevil.test", "/%5cevil.test", "/foo/..//evil.test"]) {
      expect(sanitizeNextPath(raw)).toBe("/");
      expect(staffDestination("catalog_manager", raw)).toBe("/catalog-workspace");
    }
    expect(staffDestination("super_admin", "/orders?state=open")).toBe("/orders?state=open");
    expect(staffDestination("super_admin", "/login")).toBe("/");
  });
});
