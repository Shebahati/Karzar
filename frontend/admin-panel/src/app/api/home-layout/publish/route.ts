import { randomUUID } from "node:crypto";
import { promises as fs } from "node:fs";
import path from "node:path";
import { NextResponse, type NextRequest } from "next/server";

import {
  normalizeHomeLayoutPack,
  validateHomeLayoutPack,
  type HomeLayoutPack,
} from "@/entities/home-layout";
import { matchesPublishedHomeLayout } from "@/features/home-layout/lib/verify-home-layout";
import { ADMIN_SESSION_COOKIE } from "@/lib/session-cookie";
import { verifyAdminSessionValue } from "@/lib/admin-session-token";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function sharedFile(): string | null {
  const dir = process.env.HOME_LAYOUT_SHARED_DIR?.trim();
  if (!dir || !path.isAbsolute(dir)) return null;
  return path.join(dir, "home-layout.json");
}

function verificationUrl(): URL | null {
  try {
    const url = new URL(process.env.HOME_LAYOUT_VERIFY_URL ?? "");
    if (url.pathname !== "/api/storefront/home-layout") return null;
    if (url.protocol !== "https:" &&
        !(process.env.NODE_ENV !== "production" && url.hostname === "localhost")) {
      return null;
    }
    return url;
  } catch {
    return null;
  }
}

/** Never sanitize malformed manually curated data into a green publish. */
function validCuratedInput(sections: unknown[]): boolean {
  for (const value of sections) {
    if (!value || typeof value !== "object") continue;
    const section = value as {
      type?: unknown; selectionMode?: unknown; productIds?: unknown;
    };
    if (section.type !== "category_carousel") continue;
    if (section.selectionMode !== undefined &&
        section.selectionMode !== "category" && section.selectionMode !== "manual") return false;
    if (section.productIds !== undefined) {
      if (!Array.isArray(section.productIds) || section.productIds.length > 48 ||
          section.productIds.some((id) => !Number.isSafeInteger(id) || id <= 0) ||
          new Set(section.productIds).size !== section.productIds.length) return false;
    }
    if (section.selectionMode === "manual" &&
        (!Array.isArray(section.productIds) || section.productIds.length === 0)) return false;
  }
  return true;
}

function noStore(body: unknown, status = 200) {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

/**
 * Publish only through a host-persisted, shared mount. Never treat an admin-local
 * file write as a successful storefront publish. The read-back gate checks the
 * actual public Storefront BFF before reporting success.
 */
export async function POST(request: NextRequest) {
  const signedCookie = request.cookies.get(ADMIN_SESSION_COOKIE)?.value;
  if (!(await verifyAdminSessionValue(signedCookie))) {
    return noStore({ ok: false, error: "unauthorized" }, 401);
  }
  const expectedOrigin = process.env.HOME_LAYOUT_ADMIN_ORIGIN?.trim() ||
    new URL(request.url).origin;
  if (!request.headers.get("origin") ||
      request.headers.get("origin") !== expectedOrigin) {
    return noStore({ ok: false, error: "invalid_origin" }, 403);
  }
  if (!request.headers.get("content-type")?.startsWith("application/json")) {
    return noStore({ ok: false, error: "invalid_content_type" }, 415);
  }

  const target = sharedFile();
  const verifyUrl = verificationUrl();
  if (!target || !verifyUrl) {
    return noStore({
      ok: false,
      error: "publication_not_configured",
      message_fa: "انتشار صفحه اصلی فعال نیست: مسیر مشترک یا آدرس تأیید فروشگاه تنظیم نشده است.",
    }, 503);
  }

  let input: unknown;
  try {
    input = await request.json();
  } catch {
    return noStore({ ok: false, error: "invalid_json" }, 400);
  }
  if (!input || typeof input !== "object" ||
      (input as { version?: unknown }).version !== 1 ||
      !Array.isArray((input as { sections?: unknown }).sections) ||
      !(input as { sections: unknown[] }).sections.length) {
    return noStore({ ok: false, error: "invalid_pack" }, 400);
  }

  if (!validCuratedInput((input as { sections: unknown[] }).sections)) {
    return noStore({ ok: false, error: "invalid_curated_selection" }, 400);
  }

  const pack = normalizeHomeLayoutPack(input);
  if (pack.sections.length !== (input as { sections: unknown[] }).sections.length) {
    return noStore({ ok: false, error: "invalid_sections" }, 400);
  }
  const issues = validateHomeLayoutPack(pack);
  if (issues.length) {
    return noStore({ ok: false, error: "invalid_pack", issues }, 400);
  }

  const published: HomeLayoutPack = {
    ...pack,
    publishedAt: new Date().toISOString(),
  };
  let tempFile: string | null = null;
  try {
    // Refuse first publish until operations has seeded the shared volume with
    // the actual Admin snapshot. This preserves the owner's 2026-11-15 edits.
    const current = await fs.stat(target);
    if (!current.isFile()) throw new Error("shared file not regular");
    tempFile = path.join(path.dirname(target), `.home-layout.${randomUUID()}.tmp`);
    await fs.writeFile(tempFile, JSON.stringify(published, null, 2), { flag: "wx", mode: 0o640 });
    await fs.rename(tempFile, target);
    tempFile = null;
  } catch {
    return noStore({
      ok: false,
      error: "shared_write_failed",
      message_fa: "فایل مشترک صفحه اصلی در دسترس یا قابل نوشتن نیست. انتشار انجام نشد.",
    }, 503);
  } finally {
    if (tempFile) await fs.unlink(tempFile).catch(() => undefined);
  }

  try {
    verifyUrl.searchParams.set("_published", published.publishedAt!);
    const response = await fetch(verifyUrl, {
      cache: "no-store",
      signal: AbortSignal.timeout(8_000),
      headers: { Accept: "application/json" },
    });
    if (!response.ok || !matchesPublishedHomeLayout(published, await response.json())) {
      throw new Error("storefront returned different layout");
    }
  } catch {
    // The shared write MAY have succeeded. Do not report a false green publish;
    // operators must check Storefront BFF before trying again.
    return noStore({
      ok: false,
      error: "storefront_not_verified",
      publishedAt: published.publishedAt,
      message_fa: "تنظیمات در مسیر مشترک نوشته شدند اما نمایش همان نسخه در فروشگاه تأیید نشد؛ وضعیت انتشار نامشخص است.",
    }, 502);
  }

  return noStore({
    ok: true,
    verified: true,
    publishedAt: published.publishedAt,
    sectionCount: published.sections.length,
    enabledCount: published.sections.filter((s) => s.enabled).length,
  });
}

/** Admin reads the shared source after cutover; legacy local snapshot before it. */
export async function GET(request: NextRequest) {
  if (!(await verifyAdminSessionValue(request.cookies.get(ADMIN_SESSION_COOKIE)?.value))) {
    return noStore({ ok: false, error: "unauthorized" }, 401);
  }
  if (process.env.HOME_LAYOUT_SHARED_DIR?.trim() && !sharedFile()) {
    return noStore({ error: "invalid_shared_layout_config" }, 503);
  }
  const target = sharedFile() ??
    path.join(process.cwd(), "public", "home-layout.json");
  try {
    const data: unknown = JSON.parse(await fs.readFile(target, "utf8"));
    if (!data || typeof data !== "object" ||
        (data as { version?: unknown }).version !== 1 ||
        !Array.isArray((data as { sections?: unknown }).sections) ||
        !(data as { sections: unknown[] }).sections.length) {
      throw new Error("invalid layout file");
    }
    return noStore(normalizeHomeLayoutPack(data));
  } catch {
    if (sharedFile()) {
      return noStore({ error: "shared_layout_unavailable" }, 503);
    }
    return noStore(normalizeHomeLayoutPack(null));
  }
}
