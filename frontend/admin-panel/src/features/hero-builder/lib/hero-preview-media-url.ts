import { env } from "@/config/env";

const STOREFRONT_HERO_PREFIX = "/images/hero/";
const BACKEND_UPLOAD_PREFIX = "/static/uploads/";

const DEFAULT_STOREFRONT_ORIGIN = "https://www.karzartools.com";
const DEFAULT_BACKEND_ORIGIN = "http://localhost:8000";

/** Bundled on Admin; resolved via Storefront origin for preview when slide art is missing/invalid. */
export const HERO_PREVIEW_SAFE_FALLBACK_PATH = "/images/hero/karzar-metrology-lab.jpg" as const;

function isAllowedAbsoluteUrl(value: string): boolean {
  return /^https:\/\//i.test(value) || /^http:\/\//i.test(value);
}

function stripTrailingSlash(origin: string): string {
  return origin.replace(/\/$/, "");
}

function resolveStorefrontMediaOrigin(): string {
  return stripTrailingSlash(env.STOREFRONT_MEDIA_ORIGIN ?? DEFAULT_STOREFRONT_ORIGIN);
}

/** FastAPI mounts `/static/uploads` on the API host (`app/main.py`), not the Shop origin. */
function resolveBackendMediaOrigin(): string {
  return stripTrailingSlash(env.BACKEND_MEDIA_ORIGIN ?? DEFAULT_BACKEND_ORIGIN);
}

function splitPathAndSuffix(relativeUrl: string): { path: string; suffix: string } {
  let cut = relativeUrl.length;
  const queryIdx = relativeUrl.indexOf("?");
  const hashIdx = relativeUrl.indexOf("#");
  if (queryIdx >= 0) cut = Math.min(cut, queryIdx);
  if (hashIdx >= 0) cut = Math.min(cut, hashIdx);
  return { path: relativeUrl.slice(0, cut), suffix: relativeUrl.slice(cut) };
}

function prefixTrustedOrigin(origin: string, relativeUrl: string): string {
  const { path, suffix } = splitPathAndSuffix(relativeUrl);
  return `${origin}${path}${suffix}`;
}

/**
 * Resolve draft-relative hero media for Admin preview only (does not mutate stored pack URLs).
 */
export function resolveHeroPreviewMediaUrl(pathOrUrl: string | null | undefined): string | null {
  if (!pathOrUrl || !pathOrUrl.trim()) {
    return null;
  }
  const trimmed = pathOrUrl.trim();
  if (trimmed.startsWith("//")) {
    return null;
  }
  if (/^[a-z][a-z0-9+.-]*:/i.test(trimmed)) {
    return isAllowedAbsoluteUrl(trimmed) ? trimmed : null;
  }
  if (!trimmed.startsWith("/")) {
    return trimmed;
  }
  const { path } = splitPathAndSuffix(trimmed);
  if (path.startsWith(STOREFRONT_HERO_PREFIX)) {
    return prefixTrustedOrigin(resolveStorefrontMediaOrigin(), trimmed);
  }
  if (path.startsWith(BACKEND_UPLOAD_PREFIX)) {
    return prefixTrustedOrigin(resolveBackendMediaOrigin(), trimmed);
  }
  return trimmed;
}
