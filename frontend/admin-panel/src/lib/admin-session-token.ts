/**
 * HMAC-signed admin edge session (HttpOnly cookie on the admin origin).
 * Not a substitute for API auth — AuthGate + /auth/me remain authoritative.
 */

import { isStaffRole, type StaffIdentity } from "./staff-access";

const encoder = new TextEncoder();
export const ADMIN_SESSION_TTL = 60 * 5;

function bufferToHex(buffer: ArrayBuffer): string {
  return Array.from(new Uint8Array(buffer))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export function getAdminSessionSecret(): string {
  const secret =
    process.env.ADMIN_SESSION_SECRET?.trim() ||
    process.env.SESSION_SIGNING_SECRET?.trim() ||
    "";
  if (secret.length >= 32) return secret;
  if (process.env.NODE_ENV === "production") {
    throw new Error("ADMIN_SESSION_SECRET (min 32 chars) is required in production");
  }
  // Dev-only fallback — still blocks trivial `=1` forgery.
  return "karzar-admin-dev-session-secret-change-me!!";
}

async function importKey(secret: string): Promise<CryptoKey> {
  return crypto.subtle.importKey(
    "raw",
    encoder.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
}

export async function createAdminSessionValue(identity: StaffIdentity, ttlSeconds = ADMIN_SESSION_TTL): Promise<string> {
  if (!Number.isSafeInteger(identity.id) || identity.id <= 0 || !isStaffRole(identity.role)) throw new Error("Invalid staff identity");
  const exp = Math.floor(Date.now() / 1000) + ttlSeconds;
  const nonce = crypto.randomUUID().replace(/-/g, "");
  const payload = `v2.${exp}.${identity.id}.${identity.role}.${nonce}`;
  const key = await importKey(getAdminSessionSecret());
  const sig = bufferToHex(await crypto.subtle.sign("HMAC", key, encoder.encode(payload)));
  return `${payload}.${sig}`;
}

export async function readStaffSession(value: string | undefined | null): Promise<StaffIdentity | null> {
  if (!value) return null;
  const parts = value.split(".");
  if (parts.length !== 6) return null;
  const [version, expRaw, idRaw, role, nonce, sig] = parts;
  if (version !== "v2" || !/^\d+$/.test(expRaw) || !/^[1-9]\d*$/.test(idRaw) || !isStaffRole(role)) return null;
  const exp = Number(expRaw);
  const id = Number(idRaw);
  if (!Number.isSafeInteger(exp) || !Number.isSafeInteger(id) || exp * 1000 <= Date.now()) return null;
  if (!/^[a-f0-9]{64}$/.test(sig) || !/^[a-f0-9]{32}$/.test(nonce)) return null;
  const key = await importKey(getAdminSessionSecret());
  const bytes = Uint8Array.from(sig.match(/.{2}/g) ?? [], (pair) => Number.parseInt(pair, 16));
  const ok = await crypto.subtle.verify("HMAC", key, bytes, encoder.encode(parts.slice(0, -1).join(".")));
  return ok ? { id, role } : null;
}

/** Legacy privileged internal routes must never accept a catalog staff cookie. */
export async function verifyAdminSessionValue(value: string | undefined | null): Promise<boolean> {
  return (await readStaffSession(value))?.role === "super_admin";
}
