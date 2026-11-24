/** Presentation only: never change catalog storage or convert magnitudes. */
const UNIT_LABELS: Readonly<Record<string, string>> = {
  mm: "میلی‌متر", MM: "میلی‌متر", cm: "سانتی‌متر", CM: "سانتی‌متر", m: "متر", km: "کیلومتر",
  nm: "نانومتر", "µm": "میکرومتر", "μm": "میکرومتر", um: "میکرومتر",
  "mm²": "میلی‌متر مربع", "mm³": "میلی‌متر مکعب", "cm²": "سانتی‌متر مربع", "cm³": "سانتی‌متر مکعب",
  "m²": "متر مربع", "m³": "متر مکعب",
  in: "اینچ", inch: "اینچ", inches: "اینچ", '"': "اینچ", "″": "اینچ", ft: "فوت", feet: "فوت",
  "°": "درجه", deg: "درجه", degree: "درجه", degrees: "درجه",
  "°C": "درجه سانتی‌گراد", "°c": "درجه سانتی‌گراد", "℃": "درجه سانتی‌گراد",
  "°F": "درجه فارنهایت", "°f": "درجه فارنهایت", "℉": "درجه فارنهایت",
  kg: "کیلوگرم", kgf: "کیلوگرم‌نیرو", g: "گرم", mg: "میلی‌گرم", lb: "پوند", lbs: "پوند",
  N: "نیوتن", kN: "کیلونیوتن", Nm: "نیوتن‌متر", "N·m": "نیوتن‌متر", "N.m": "نیوتن‌متر",
  V: "ولت", v: "ولت", mV: "میلی‌ولت", A: "آمپر", mA: "میلی‌آمپر", "µA": "میکروآمپر", "μA": "میکروآمپر",
  W: "وات", w: "وات", mW: "میلی‌وات", mw: "میلی‌وات", kW: "کیلووات", MW: "مگاوات",
  Hz: "هرتز", hz: "هرتز", kHz: "کیلوهرتز", khz: "کیلوهرتز", MHz: "مگاهرتز", GHz: "گیگاهرتز",
  "Ω": "اهم", "Ω": "اهم", "kΩ": "کیلو‌اهم", "MΩ": "مگااهم",
  rpm: "دور بر دقیقه", RPM: "دور بر دقیقه", mph: "مایل بر ساعت", MPH: "مایل بر ساعت",
  "km/h": "کیلومتر بر ساعت", "m/s": "متر بر ثانیه", "mm/s": "میلی‌متر بر ثانیه",
  "m/s²": "متر بر مجذور ثانیه", "m/s2": "متر بر مجذور ثانیه", "mm/m": "میلی‌متر بر متر",
  "ft/min": "فوت بر دقیقه", "m/min": "متر بر دقیقه", "in/ft": "اینچ بر فوت", "in/s": "اینچ بر ثانیه",
  s: "ثانیه", sec: "ثانیه", second: "ثانیه", seconds: "ثانیه", ms: "میلی‌ثانیه",
  min: "دقیقه", mins: "دقیقه", minute: "دقیقه", minutes: "دقیقه", h: "ساعت", hour: "ساعت", hours: "ساعت",
  bar: "بار", Pa: "پاسکال", kPa: "کیلوپاسکال", MPa: "مگاپاسکال", GPa: "گیگاپاسکال", psi: "پوند بر اینچ مربع",
};

const protectedKeys = new Set(["standard", "model", "series", "grade", "coating", "insert_shape", "battery", "battery_type", "thread", "sku", "code", "مدل", "کد", "کد محصول", "استاندارد", "نوع باتری", "رزوه", "گرید"]);
export function isProtectedMeasurementKey(key: string): boolean {
  return protectedKeys.has(key.toLowerCase()) || /(?:^|_)(?:sku|code|id|model|standard|series|grade|battery_type|thread)$/i.test(key);
}

const tokens = Object.keys(UNIT_LABELS).sort((a, b) => b.length - a.length)
  .map((token) => token.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
const digit = "[0-9۰-۹٠-٩]";
// Explicit numeric context. Longest unit first; preserve unknown compound units,
// identifiers and SI prefix case (nm ≠ Nm, mW ≠ MW). No global letter replacement.
const measure = new RegExp(
  `(?<![\\p{L}\\p{N}_.])((?:[Ø⌀])?${digit}+(?:[.٫]${digit}+)?(?:/${digit}+(?:[.٫]${digit}+)?)?|\\((?=[^()]*${digit})[0-9۰-۹٠-٩.٫+±*/ TtLl-]+\\))\\s*(${tokens})(?![\\p{L}\\p{N}_]|\\s*/\\s*[\\p{L}])`,
  "gu",
);

export function localizeMeasurementUnits(text: string): string {
  return text.replace(measure, (match: string, number: string, token: string, offset: number, input: string) => {
    // English "in" can be a preposition, not an inch unit.
    if (token === "in" && /^\s+[A-Za-z]/.test(input.slice(offset + match.length))) return match;
    return `${number} ${UNIT_LABELS[token]}`;
  });
}
