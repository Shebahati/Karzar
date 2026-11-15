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

/** Exact confirmed marker coordinates from the Neshan iframe URL. */
export const STORE_GEO = {
  latitude: 35.687073995675725,
  longitude: 51.404335992844516,
} as const;

/** Original owner-confirmed shared pin; used by address links and structured data. */
export const STORE_MAPS_URL = "https://nshn.ir/71_bvEA-_xO63F";

/**
 * The owner-confirmed Neshan place URL opens the exact store pin.
 * Do not advertise a fabricated Neshan web directions hash route: Neshan's
 * cross-platform routing deep links are not reliable browser fallbacks.
 * A visitor can choose "Route" from the opened Neshan place page/app.
 */
export const STORE_NESHAN_DIRECTIONS_URL = STORE_MAPS_URL;

/**
 * Google's documented cross-platform directions URL opens a driving route
 * to the identical, owner-confirmed Neshan coordinates. With device location
 * available it can launch navigation; otherwise it asks for an origin.
 * https://developers.google.com/maps/documentation/urls/get-started
 */
export const STORE_GOOGLE_DIRECTIONS_URL =
  `https://www.google.com/maps/dir/?api=1&destination=${STORE_GEO.latitude}%2C${STORE_GEO.longitude}&travelmode=driving&dir_action=navigate`;

/** Embedded map exactly as shared by the store owner. */
export const STORE_NESHAN_EMBED_URL = `https://neshan.org/maps/iframe/places/711a38050ef9c20948d8dc88589869e0#c35.687-51.410-15z-0p/35.687073995675725/51.404335992844516`;

export const STORE_EMAIL = "info@karzartools.com";

/** Live Telegram support — @Karzar_support1 */
export const STORE_TELEGRAM_URL = "https://t.me/Karzar_support1";

/** Live WhatsApp support — +98 991 248 0087 */
export const STORE_WHATSAPP_URL = "https://wa.me/989912480087";

/** Live Instagram — @karzartools */
export const STORE_INSTAGRAM_URL = "https://www.instagram.com/karzartools/";
