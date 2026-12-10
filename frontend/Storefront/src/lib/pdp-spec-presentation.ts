/** Read-only, section-aware projection. Never rewrite catalog storage. */
import registry from "@/lib/pdp-spec-registry.json";
import valueReview from "@/lib/pdp-value-review.json";
const auditedTranslations: Record<string,string> = valueReview.translations;
const auditedReview = new Set(valueReview.source_review);
function auditValueKey(label: string, value: string): string {
  return label + "\0" + value.replace(/\s+/g, " ").trim();
}
import type { ProductSpecifications } from "@/types/product";

type Section = "technical_specs" | "dimensions" | "features";
type Entry = (typeof registry.entries)[number];
type SourcePair = { key: string; value: string };
export type PdpSpecRow = {
  key: string; label: string; value: string; section: Section; sourcePairs: SourcePair[];
};
export type PdpSpecIssue = { section: Section; key: string; reason: "unmapped" | "source_review" | "legacy_zero" | "unverified_negative" | "conflict" | "invalid_value" };
const entryMap = new Map(registry.entries.map((e) => [e.section + "\0" + e.key.normalize("NFC"), e]));
const entryFor = (section: Section, key: string) => entryMap.get(section + "\0" + key.normalize("NFC"));

const VALUES: Record<string, string> = {
  "stainless steel": "فولاد ضدزنگ",
  "hardened alloy steel": "فولاد آلیاژی سخت‌کاری‌شده",
  "steel": "فولاد",
  "carbon steel": "فولاد کربنی",
  "carbide": "کاربید",
  "hardened stainless steel": "فولاد ضدزنگ سخت‌کاری‌شده",
  "resin lens": "عدسی رزینی",
  "metric and inch graduation on front": "درجه‌بندی میلی‌متری و اینچی در روی ابزار",
  "on/off": "روشن/خاموش",
  "zero": "صفر",
  "mm/inch": "تغییر واحد میلی‌متر/اینچ",
  "non waterproof": "فاقد مقاومت در برابر آب",
  "with fine adjustment": "دارای تنظیم دقیق",
  "without fine adjustment": "بدون تنظیم دقیق",
  "with fine adjustment and dovetail groove": "دارای تنظیم دقیق و شیار دم‌چلچله‌ای",
  "metric graduation on front and inch graduation on back": "درجه‌بندی متریک در رو و اینچی در پشت",
  "cr2032 battery": "CR2032",
  "2×aaa batteries": "۲ باتری AAA",
  "3 pcs aaa batteries": "۳ باتری AAA",
  "2×aaa batteries, power adapter": "۲ باتری AAA، آداپتور برق",
  "2×1.5v aaa batteries": "۲ باتری AAA با ولتاژ ۱٫۵ ولت",
  "2×3v cr2032 batteries": "۲ باتری CR2032 با ولتاژ ۳ ولت",
  "9v battery": "باتری ۹ ولت",
  "supplied with manufacturer inspection certificate": "همراه گواهی بازرسی سازنده",
  "bluetooth 4.0": "بلوتوث 4.0",
  "10 minutes": "۱۰ دقیقه",
  "10 groups": "۱۰ گروه",
  "30000 times": "۳۰٬۰۰۰ بار",
  "2 pcs": "۲ عدد",
  "1 pc": "۱ عدد",
  "12/24 hour format": "قالب نمایش ۱۲/۲۴ ساعته",
};
const UNIT_LABELS: Record<string,string> = {
  mm: "میلی‌متر", cm: "سانتی‌متر", m: "متر", nm: "نانومتر", "µm": "میکرومتر",
  kg: "کیلوگرم", kgf: "کیلوگرم‌نیرو", g: "گرم",
  rpm: "دور بر دقیقه", mph: "مایل بر ساعت", "km/h": "کیلومتر بر ساعت",
  "m/s": "متر بر ثانیه", "ft/min": "فوت بر دقیقه", "m/min": "متر بر دقیقه",
  "°c": "درجه سلسیوس", "°f": "درجه فارنهایت", v: "ولت", mw: "میلی‌وات",
  khz: "کیلوهرتز", hz: "هرتز", '"': "اینچ",
};
const blank = /^(?:none|null|undefined|nan|n\/a|not available|unknown|نامشخص|ثبت نشده|[-–—])$/i;
function plain(value: unknown): string | null {
  if (typeof value === "number") return Number.isFinite(value) ? String(value) : null;
  if (typeof value !== "string") return null;
  const text = value.trim();
  return text && !blank.test(text) ? text : null;
}
function normalizeDigits(s: string): string {
  return s.replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 1776))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 1632))
    .replace(/٫/g, ".").replace(/[−–—]/g, "-");
}
function norm(s: string): string {
  return normalizeDigits(s).normalize("NFC").replace(/\s+/g," ").trim().toLocaleLowerCase("fa");
}
function isLegacyZero(text: string): boolean {
  return /^[-+]?0+(?:\.0+)?(?:\s*(?:mm|میلی[\s‌-]*متر))?$/i.test(normalizeDigits(text));
}
// Keep the legacy formatter exclusively for matching frozen audit keys.
function legacyFormatScalar(text: string, unit: string | null, key: string): string {
  const translated = Object.prototype.hasOwnProperty.call(VALUES,text.toLowerCase()) ? VALUES[text.toLowerCase()] : undefined;
  if (translated) return translated;
  if (["standard","model","series","grade","coating","insert_shape","battery","battery_type"].includes(key)) return text;
  // Unit tokens adjacent to numbers, not arbitrary substrings or code letters.
  let value = text.replace(/([0-9۰-۹٠-٩])\s*(kgf|kg|mm|cm|nm|µm|rpm|mph|km\/h|ft\/min|m\/min|m\/s|°c|°f|mw|khz|hz|v|g|m|")(?=$|[\s\/×,،؛;)\]~])/gi,
    (_match, digit: string, token: string) => digit + " " + (UNIT_LABELS[token.toLowerCase()] ?? token));
  if (unit && /^[-+±]?\d+(?:\.\d+)?(?:\s*[-~]\s*\d+(?:\.\d+)?)?$/.test(normalizeDigits(value))) {
    value += " " + (UNIT_LABELS[unit.toLowerCase()] ?? unit);
  }
  return value;
}

const DISPLAY_UNITS: Record<string, string> = {
  mm: "میلی‌متر", cm: "سانتی‌متر", m: "متر", nm: "نانومتر",
  "µm": "میکرومتر", "μm": "میکرومتر", um: "میکرومتر",
  in: "اینچ", inch: "اینچ", inches: "اینچ", '"': "اینچ", "″": "اینچ",
  "°": "درجه", deg: "درجه", degree: "درجه", degrees: "درجه",
  kg: "کیلوگرم", kgf: "کیلوگرم‌نیرو", g: "گرم", mg: "میلی‌گرم",
  N: "نیوتن", kN: "کیلونیوتن", "N·m": "نیوتن‌متر", "N⋅m": "نیوتن‌متر",
  Pa: "پاسکال", kPa: "کیلوپاسکال", MPa: "مگاپاسکال", bar: "بار",
  V: "ولت", v: "ولت", mV: "میلی‌ولت", A: "آمپر", mA: "میلی‌آمپر",
  W: "وات", mW: "میلی‌وات", kW: "کیلووات", MW: "مگاوات",
  Hz: "هرتز", kHz: "کیلوهرتز", MHz: "مگاهرتز", GHz: "گیگاهرتز",
  hz: "هرتز", khz: "کیلوهرتز",
  rpm: "دور بر دقیقه", mph: "مایل بر ساعت", "km/h": "کیلومتر بر ساعت",
  "m/s": "متر بر ثانیه", "mm/s": "میلی‌متر بر ثانیه",
  "ft/min": "فوت بر دقیقه", "m/min": "متر بر دقیقه",
  "°C": "درجه سلسیوس", "°F": "درجه فارنهایت", "°c": "درجه سلسیوس", "°f": "درجه فارنهایت",
};
const unitPattern = Object.keys(DISPLAY_UNITS).sort((a,b)=>b.length-a.length)
  .map(token=>token.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("|");
// Unicode digit support; never match inside an identifier or a partial compound unit.
const measuredUnit = new RegExp(
  "(?<![\\p{L}\\p{N}_])([0-9۰-۹٠-٩]+(?:[.٫/][0-9۰-۹٠-٩]+)*)\\s*(" + unitPattern +
  ")(?=$|[\\s×,،؛;()\\]~+-]|/(?:[0-9۰-۹٠-٩]))", "gu",
);
function formatScalar(text: string, unit: string | null, key: string): string {
  const translated = Object.prototype.hasOwnProperty.call(VALUES,text.toLowerCase()) ? VALUES[text.toLowerCase()] : undefined;
  if (translated) return translated;
  if (["standard","model","series","grade","coating","insert_shape","battery","battery_type","thread"].includes(key)) return text;
  const value = text.replace(measuredUnit, (_match, number: string, token: string) =>
    token === "A" && !/\s/.test(_match) && /\d-\d/.test(text) ? _match : number + " " + DISPLAY_UNITS[token]);
  if (unit && /^[-+±]?\d+(?:\.\d+)?(?:\s*[-~]\s*\d+(?:\.\d+)?)?$/.test(normalizeDigits(value))) {
    return value + " " + (DISPLAY_UNITS[unit] ?? unit);
  }
  return value;
}
function invalidKnownValue(section: Section, key: string, value: string): boolean {
  if (section !== "technical_specs") return false;
  if (key === "material" && /^(?:ژاپن|چین|آلمان|سوئیس|japan|china|germany|switzerland)$/i.test(value)) return true;
  if (key === "graduation" && /^(?:of blade:\s*1mm and)$|\(m$/i.test(value)) return true;
  if ((key === "battery" || key === "battery_type") && /automatic power off/i.test(value)) return true;
  return false;
}
const priority = ["range", "accuracy", "resolution", "graduation", "material", "body_material", "standard", "battery_type"];
const sectionRank: Record<Section,number> = { technical_specs: 0, dimensions: 1, features: 2 };
export function buildPdpSpecPresentation(specs: ProductSpecifications | null | undefined): { rows: PdpSpecRow[]; issues: PdpSpecIssue[] } {
  const issues: PdpSpecIssue[] = [];
  if (!specs) return { rows: [], issues };
  const verified = new Set(Array.isArray(specs.pdp_verified_feature_keys) ? specs.pdp_verified_feature_keys : []);
  // Catalog-reviewed scalar assertions: exact section, key and value.
  const reviewable = new Set([
    "dimensions\0d1", "dimensions\0d2", "dimensions\0A", "dimensions\0B",
    "technical_specs\0repeatability", "technical_specs\0منبع تغذیه",
  ]);
  const verifiedValues = Array.isArray(specs.pdp_verified_spec_values)
    ? specs.pdp_verified_spec_values : [];
  const hasVerifiedScalar = (section: Section, key: string, raw: unknown): boolean =>
    reviewable.has(section + "\0" + key) &&
    typeof raw === "string" &&
    verifiedValues.some(v => v != null && v.section === section &&
      v.key === key && v.value === raw);

  const groups = new Map<string, PdpSpecRow[]>();
  const issue = (section: Section, key: string, reason: PdpSpecIssue["reason"]) => issues.push({ section,key,reason });
  const add = (section: Section, keyRaw: string, raw: unknown) => {
    const key = String(keyRaw ?? "").trim();
    if (!key) return;
    let entry: Entry | undefined = entryFor(section,key);
    if (!entry) {
      if (plain(raw) !== null || typeof raw === "boolean" || Array.isArray(raw)) issue(section,key,"unmapped");
      // A human-authored Persian label is already a display label; preserve it
      // without inventing a unit or meaning. Machine keys still fail closed.
      if (!/[\u0600-\u06ff]/.test(key) || /[_<>\/\\]/.test(key) || key.length > 100 ||
          /منبع|استخراج|داخلی.*کاتالوگ/i.test(key)) return;
      entry = { section, key, label: key, policy: "DISPLAY_LABEL", alias: null, unit: null, observed: false };
    }
    if (entry.policy === "INTERNAL_ONLY") return;
    if (entry.policy === "SOURCE_REVIEW" && !hasVerifiedScalar(section,key,raw)) { if (plain(raw) !== null || Array.isArray(raw)) issue(section,key,"source_review"); return; }
    let value: string;
    let rawText: string;
    let legacyValue: string;
    if (typeof raw === "boolean") {
      if (section !== "features") return;
      if (!raw && !verified.has(key)) { issue(section,key,"unverified_negative"); return; }
      rawText = raw ? "true" : "false";
      value = raw ? "دارد" : "ندارد";
      legacyValue = value;
    } else if (Array.isArray(raw)) {
      const items = raw.map(plain).filter((v): v is string => v !== null);
      if (!items.length) return;
      rawText = items.join("، ");
      value = items.map((v) => formatScalar(v,entry?.unit ?? null,key)).join("، ");
      legacyValue = items.map((v) => legacyFormatScalar(v,entry?.unit ?? null,key)).join("، ");
    } else {
      const scalar = plain(raw);
      if (scalar === null) return;
      if (entry.policy === "ZERO_PLACEHOLDER_CONTEXTUAL" && isLegacyZero(scalar)) { issue(section,key,"legacy_zero"); return; }
      if (invalidKnownValue(section,key,scalar)) { issue(section,key,"invalid_value"); return; }
      if (section === "features" && /^(?:true|false|yes|no)$/i.test(scalar)) {
        issue(section,key,"source_review"); return;
      }
      rawText = scalar;
      value = formatScalar(scalar,entry.unit,key);
      legacyValue = legacyFormatScalar(scalar,entry.unit,key);
    }
    const canonical = entry.alias ?? key;
    const label = entryFor(section,canonical)?.label ?? entry.label;
    const reviewedKey = auditValueKey(label,legacyValue);
    if (auditedReview.has(reviewedKey)) {
      issue(section,key,"source_review");
      return;
    }
    if (Object.prototype.hasOwnProperty.call(auditedTranslations, reviewedKey)) {
      value = auditedTranslations[reviewedKey]!;
    }
    const id = section + "\0" + canonical;
    const row: PdpSpecRow = { key: canonical, label, value, section, sourcePairs: [{key,value:rawText}] };
    const existing = groups.get(id) ?? [];
    existing.push(row);
    groups.set(id,existing);
  };
  for (const item of specs.technical_specs ?? []) add("technical_specs",item.key,item.value);
  for (const item of specs.dimensions ?? []) add("dimensions",item.key,item.value);
  for (const [key,value] of Object.entries(specs.features ?? {})) add("features",key,value);
  const rows: PdpSpecRow[] = [];
  const displaySeen = new Map<string,PdpSpecRow>();
  for (const group of groups.values()) {
    const first = group[0]!;
    if (new Set(group.map((r) => norm(r.value))).size > 1) { for (const r of group) issue(r.section,r.sourcePairs[0]!.key,"conflict"); continue; }
    first.sourcePairs = group.flatMap((r) => r.sourcePairs);
    const signature = norm(first.label) + "\0" + norm(first.value);
    const duplicate = displaySeen.get(signature);
    if (duplicate) { duplicate.sourcePairs.push(...first.sourcePairs); continue; }
    displaySeen.set(signature,first);
    rows.push(first);
  }
  rows.sort((a,b) => {
    const rank = (r: PdpSpecRow) => {const i=priority.indexOf(r.key);return i<0?100:i;};
    return sectionRank[a.section]-sectionRank[b.section] || rank(a)-rank(b);
  });
  return { rows, issues };
}
