import { sanitizeNextPath } from "./sanitize-next-path";

export type StaffRole = "super_admin" | "catalog_manager";
export type StaffIdentity = { id: number; role: StaffRole };
export const CATALOG_HOME = "/catalog-workspace";

export function isStaffRole(role: unknown): role is StaffRole {
  return role === "super_admin" || role === "catalog_manager";
}

export function staffIdentity(value: unknown): StaffIdentity | null {
  if (typeof value !== "object" || value === null) return null;
  const { id, role, is_active } = value as Record<string, unknown>;
  return typeof id === "number" && Number.isSafeInteger(id) && id > 0 &&
    isStaffRole(role) && is_active === true ? { id, role } : null;
}

export function isCatalogPath(pathname: string): boolean {
  return pathname === CATALOG_HOME ||
    pathname === CATALOG_HOME + "/products" ||
    pathname === CATALOG_HOME + "/articles" ||
    /^\/catalog-workspace\/products\/[1-9][0-9]*$/.test(pathname);
}

export function canAccessStaffPath(role: StaffRole, pathname: string): boolean {
  return role === "super_admin" || (role === "catalog_manager" && isCatalogPath(pathname));
}

export function staffDestination(role: StaffRole, raw: string | null): string {
  const next = sanitizeNextPath(raw);
  if (role === "catalog_manager") {
    // Drop query/hash and never follow a path outside the explicit workspace.
    const path = next.split(/[?#]/, 1)[0];
    return isCatalogPath(path) ? path : CATALOG_HOME;
  }
  return next.startsWith("/login") || next.startsWith("/api/") ? "/" : next;
}
