import { env } from "@/config/env";
import type { AcquisitionCheckoutSnapshot, AcquisitionTouch } from "@/lib/attribution/types";
import { getAttributionCheckoutSnapshot } from "@/lib/attribution/storage";
import type { CheckoutPayload } from "@/types/checkout";

const ALLOWED_SOURCES = new Set([
  "torob",
  "emalls",
  "instagram",
  "google",
  "direct",
  "other",
  "unknown",
]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeTouch(raw: unknown): AcquisitionTouch | null {
  if (!isRecord(raw)) return null;
  const source = typeof raw.source === "string" ? raw.source.trim() : "";
  if (!ALLOWED_SOURCES.has(source)) return null;
  const method = typeof raw.method === "string" && raw.method.trim() ? raw.method.trim() : "unknown";
  const capturedAt = typeof raw.captured_at === "string" ? raw.captured_at.trim() : "";
  if (!capturedAt || Number.isNaN(Date.parse(capturedAt))) return null;

  const landingPath =
    typeof raw.landing_path === "string" && raw.landing_path.trim()
      ? raw.landing_path.trim().slice(0, 256)
      : undefined;

  let sourceSubtype: string | null | undefined;
  if (raw.source_subtype === null || raw.source_subtype === undefined) {
    sourceSubtype = raw.source_subtype ?? null;
  } else if (typeof raw.source_subtype === "string") {
    sourceSubtype = raw.source_subtype.trim() || null;
  } else {
    return null;
  }

  let campaign: AcquisitionTouch["campaign"] = null;
  if (raw.campaign !== null && raw.campaign !== undefined) {
    if (!isRecord(raw.campaign)) return null;
    campaign = {
      utm_source:
        typeof raw.campaign.utm_source === "string" ? raw.campaign.utm_source.trim() || null : null,
      utm_medium:
        typeof raw.campaign.utm_medium === "string" ? raw.campaign.utm_medium.trim() || null : null,
      utm_campaign:
        typeof raw.campaign.utm_campaign === "string"
          ? raw.campaign.utm_campaign.trim() || null
          : null,
    };
  }

  return {
    source: source as AcquisitionTouch["source"],
    source_subtype: sourceSubtype,
    method,
    landing_path: landingPath,
    campaign,
    captured_at: capturedAt,
  };
}

/** Drop stale/invalid cookie snapshots so checkout never fails schema validation. */
export function normalizeAttributionCheckoutSnapshot(
  raw: AcquisitionCheckoutSnapshot | null | undefined,
): AcquisitionCheckoutSnapshot | undefined {
  if (!raw) return undefined;
  const first = raw.first_touch ? normalizeTouch(raw.first_touch) : null;
  const last = raw.last_non_direct_touch ? normalizeTouch(raw.last_non_direct_touch) : null;
  if (!first && !last) return undefined;
  return {
    first_touch: first,
    last_non_direct_touch: last,
  };
}

/**
 * Build optional checkout acquisition field.
 * Omitted entirely unless explicitly enabled — production API must accept `acquisition`.
 */
export function buildCheckoutAcquisitionField(): Pick<CheckoutPayload, "acquisition"> | Record<string, never> {
  if (!env.CHECKOUT_SEND_ACQUISITION) return {};
  const snapshot = normalizeAttributionCheckoutSnapshot(getAttributionCheckoutSnapshot());
  return snapshot ? { acquisition: snapshot } : {};
}
