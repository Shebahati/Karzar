/**
 * Single source of truth for KarZar Tools storefront contact / map identity.
 * STORE_ADDRESS_FA is the company/seller street address for UI + PDFs + JSON-LD.
 * Map identity: owner-confirmed Neshan (نشان) share link.
 */

export const STORE_NAME = "KarZar Tools";
export const STORE_NAME_FA = "کارزار";

/** Visible Persian street address (contact, footer, invoice/proforma PDFs, JSON-LD). */
export const STORE_ADDRESS_FA =
  "تهران، خیابان امام خمینی، حدفاصل میدان حسن‌آباد و تقاطع ولی‌عصر، مجتمع تجاری فجر، پلاک ۱۰۸";

/** Landline (office) — display and tel link per approved contact spec. */
export const STORE_LANDLINE_DISPLAY = "۰۲۱ ۶۶۴۷ ۹۴۷۷";
export const STORE_LANDLINE_E164 = "+982166479477";

/** Mobile support line — display and tel link per approved contact spec. */
export const STORE_PHONE_DISPLAY = "۰۹۹۱ ۲۴۸ ۰۰۸۷";
export const STORE_PHONE_E164 = "+989912480087";

/** Short map-panel caption (building + plaque + map provider). */
export const STORE_ADDRESS_MAP_CAPTION_FA =
  "مجتمع تجاری فجر، پلاک ۱۰۸ · نشان";

export const STORE_ADDRESS_LOCALITY = "تهران";
export const STORE_ADDRESS_COUNTRY = "IR";

/** Neshan place ID supplied by the owner via the official iframe embed. */
export const STORE_NESHAN_PLACE_ID = "711a38050ef9c20948d8dc88589869e0";

/**
 * KarZar Tools business location, owner-corrected from the Google Maps
 * "KarZar Tools" listing on 2026-11-15. The previous Neshan iframe
 * coordinates were associated with the neighboring "Abzar moghiim" listing
 * in Google Maps and MUST NOT be used for direct Google directions.
 *
 * Owner-provided listing feature key:
 * 0x3f8e01002501921b:0xf1af8e0b47b31b9f
 * This Google feature key is NOT a Google Maps URL API destination_place_id.
 */
export const STORE_GEO = {
  latitude: 35.6873,
  longitude: 51.40428,
} as const;

/**
 * Exact original coordinates encoded in the owner-supplied Neshan iframe.
 * Kept separately so the iframe is not silently rewritten to coordinates
 * inconsistent with its Neshan place ID. Verify the Neshan place separately.
 */
export const STORE_NESHAN_EMBED_GEO = {
  latitude: 35.687073995675725,
  longitude: 51.404335992844516,
} as const;

/** Original owner-supplied Neshan share link; exact alignment with the corrected Google listing is pending confirmation. */
export const STORE_MAPS_URL = "https://nshn.ir/71_bvEA-_xO63F";

/**
 * Opens the previously provided Neshan place pin. Whether it matches
 * the corrected Google business location requires separate confirmation.
 * Do not advertise a fabricated Neshan web directions hash route: Neshan's
 * cross-platform routing deep links are not reliable browser fallbacks.
 * A visitor can choose "Route" from the opened Neshan place page/app.
 */
export const STORE_NESHAN_DIRECTIONS_URL = STORE_MAPS_URL;

/**
 * Google Maps feature ID of the exact KarZar Tools BUSINESS listing.
 * Verified against the owner-supplied /maps/place/KarZar+Tools/ URL.
 * This is a Maps feature identifier (0x...:0x...), NOT an API place_id.
 */
export const STORE_GOOGLE_MAPS_FEATURE_ID =
  "0x3f8e01002501921b:0xf1af8e0b47b31b9f";

/**
 * Google Maps place-specific directions link using its documented directionsUri
 * structure ("/maps/dir//''/data=!4m7!...!1s<feature-id>!3e0").
 * It targets KarZar Tools as a named business rather than asking Google to
 * reverse-geocode raw coordinates to a potentially adjacent business.
 *
 * Reference: https://developers.google.com/maps/documentation/places/web-service/maps-links
 * The browser/app must still be verified manually before release.
 */
export const STORE_GOOGLE_DIRECTIONS_URL =
  `https://www.google.com/maps/dir//''/data=!4m7!4m6!1m1!4e2!1m2!1m1!1s${STORE_GOOGLE_MAPS_FEATURE_ID}!3e0`;

/** Embedded map exactly as shared by the store owner. */
export const STORE_NESHAN_EMBED_URL = `https://neshan.org/maps/iframe/places/${STORE_NESHAN_PLACE_ID}#c35.687-51.410-15z-0p/${STORE_NESHAN_EMBED_GEO.latitude}/${STORE_NESHAN_EMBED_GEO.longitude}`;

export const STORE_EMAIL = "info@karzartools.com";

/** Live Telegram support — @Karzar_support1 */
export const STORE_TELEGRAM_URL = "https://t.me/Karzar_support1";

/** Live WhatsApp support — +98 991 248 0087 */
export const STORE_WHATSAPP_URL = "https://wa.me/989912480087";

/** Live Instagram — @karzartools */
export const STORE_INSTAGRAM_URL = "https://www.instagram.com/karzartools/";
