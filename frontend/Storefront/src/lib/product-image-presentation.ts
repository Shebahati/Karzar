/**
 * Shared Tailwind classes for catalog product photography (not hero/editorial art).
 * Policy: full product visible at default zoom; use object-contain inside fixed frames.
 */

/** Primary product photo in cards, PDP stage, and lightbox at rest (scale 1). */
export const productPhotoContainClassName =
  "object-contain object-center p-[6%] sm:p-[5%] md:p-[4%]";

/** Gallery strip thumbnails — slight inset so long tools remain readable. */
export const productPhotoThumbContainClassName =
  "object-contain object-center p-[12%] sm:p-[10%]";

/** Uniform white field behind contained product photos (cards, PDP stage). */
export const productPhotoMediaSurfaceClassName = "bg-white";
