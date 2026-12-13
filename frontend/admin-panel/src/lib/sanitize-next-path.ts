/** Allow only same-origin relative paths (block open redirects). */
export function sanitizeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) return "/";
  if (raw.includes("\\") || Array.from(raw).some((char) => char.charCodeAt(0) <= 32 || char.charCodeAt(0) === 127)) return "/";
  const url = new URL(raw, "https://admin.invalid");
  if (url.origin !== "https://admin.invalid" || url.pathname.startsWith("//") || /%(2f|5c|2e)/i.test(url.pathname)) return "/";
  return url.pathname + url.search + url.hash;
}
