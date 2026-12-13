import { tokenStorage } from "@/lib/api-client";

/** Send the current in-memory API credential only to same-origin admin routes. */
export function internalAdminHeaders(): Record<string, string> {
  const token = tokenStorage.getAccessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}
