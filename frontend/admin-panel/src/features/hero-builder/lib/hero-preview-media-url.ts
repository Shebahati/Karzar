import { env } from "@/config/env";

const TRUSTED_STOREFRONT_PATH_PREFIXES = [
  "/images/hero/",
  "/static/uploads/hero-studio/",
  "/static/uploads/",
] as const;

function isAbsoluteHttpUrl(value: string): boolean {
  return /^https?:\/\//i.test(value);
}

/**
 * Resolve draft-relative hero media for Admin preview only (does not mutate stored pack URLs).
 * Production Admin host does not ship Storefront reborn-5 assets; load from trusted Storefront origin.
 */
export function resolveHeroPreviewMediaUrl(pathOrUrl: string | null | undefined): string | null {
  if (!pathOrUrl || !pathOrUrl.trim()) {
    return null;
  }
  const trimmed = pathOrUrl.trim();
  if (isAbsoluteHttpUrl(trimmed)) {
    return trimmed;
  }
  if (!trimmed.startsWith("/")) {
    return trimmed;
  }
  const needsStorefrontOrigin = TRUSTED_STOREFRONT_PATH_PREFIXES.some((prefix) =>
    trimmed.startsWith(prefix),
  );
  if (!needsStorefrontOrigin) {
    return trimmed;
  }
  const origin = (
    env.STOREFRONT_MEDIA_ORIGIN ?? "https://www.karzartools.com"
  ).replace(/\/$/, "");
  return `${origin}${trimmed}`;
}
