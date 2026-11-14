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

/** Owner-confirmed Neshan share link (2026-11-14). Do not infer a place ID or coordinates from the short URL. */
export const STORE_MAPS_URL = "https://nshn.ir/71_bvEA-_xO63F";

/** Open the exact owner-shared pin; visitors can request directions inside Neshan. */
export const STORE_NESHAN_DIRECTIONS_URL = STORE_MAPS_URL;

export const STORE_EMAIL = "info@karzartools.com";

/** Live Telegram support — @Karzar_support1 */
export const STORE_TELEGRAM_URL = "https://t.me/Karzar_support1";

/** Live WhatsApp support — +98 991 248 0087 */
export const STORE_WHATSAPP_URL = "https://wa.me/989912480087";

/** Live Instagram — @karzartools */
export const STORE_INSTAGRAM_URL = "https://www.instagram.com/karzartools/";
