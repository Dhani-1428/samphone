/**
 * Protect brand names, product/model identifiers, and technical tokens
 * from machine translation and accidental glossary damage.
 *
 * Catalog product titles stay identity (WooCommerce data unchanged).
 * UI chrome uses t() keys — not this module.
 */

/** Multi-word brands/products first (longest match). */
export const PROTECTED_MULTIWORD: string[] = [
  "Google Pixel",
  "Apple Watch",
  "MacBook Pro",
  "MacBook Air",
  "AirPods Pro",
  "AirPods Max",
  "Galaxy Tab",
  "Redmi Note",
  "USB-C",
  "USB C",
  "SIM Tray",
  "Soft OLED",
  "JK Soft OLED",
  "JK Incell",
  "DD OLED",
];

/** Single-token brands / trademarks / technical ids (case-insensitive match). */
export const PROTECTED_TOKENS: string[] = [
  "Apple",
  "Samsung",
  "Xiaomi",
  "Google",
  "Huawei",
  "OnePlus",
  "Oppo",
  "Vivo",
  "Motorola",
  "Nokia",
  "Sony",
  "Realme",
  "Honor",
  "Nothing",
  "Alcatel",
  "TCL",
  "ZTE",
  "LG",
  "Hoco",
  "Samphone",
  "iPhone",
  "iPad",
  "iMac",
  "AirPods",
  "MacBook",
  "Galaxy",
  "Pixel",
  "Redmi",
  "POCO",
  "MagSafe",
  "Lightning",
  "OLED",
  "LCD",
  "TFT",
  "Incell",
  "USB",
  "NFC",
  "GPS",
  "WiFi",
  "Bluetooth",
  "Android",
  "iOS",
  "DPD",
  "MB WAY",
  "Multibanco",
  "Stripe",
  "Clerk",
  "WhatsApp",
];

const MULTI_RE = PROTECTED_MULTIWORD.map(
  (s) => new RegExp(s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+"), "gi"),
);

const TOKEN_RE = new RegExp(
  `\\b(?:${PROTECTED_TOKENS.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\b`,
  "gi",
);

/** True when the whole string is a protected brand/product token. */
export function isProtectedIdentity(text: string): boolean {
  const t = text.trim();
  if (!t) return true;
  if (PROTECTED_MULTIWORD.some((b) => t.toLowerCase() === b.toLowerCase())) return true;
  if (PROTECTED_TOKENS.some((b) => t.toLowerCase() === b.toLowerCase())) return true;
  return false;
}

/**
 * Catalog / WooCommerce product titles must not go through Google/cloud MT.
 * Digits+letters (SKU/model lines), protected brands, or typical uppercase SKU titles.
 */
export function isCatalogProductTitle(text: string): boolean {
  const t = text.trim();
  if (!t) return false;
  if (isProtectedIdentity(t)) return true;
  // Model / SKU style: letters + digits
  if (/\d/.test(t) && /[A-Za-z]/.test(t)) return true;
  // Storage / unit specs
  if (/\b(\d+\s?(GB|TB|mm|mAh|W|Hz))\b/i.test(t)) return true;
  // Mostly ALL-CAPS catalog lines (common Woo titles)
  const letters = t.replace(/[^A-Za-z]/g, "");
  if (letters.length >= 8) {
    const upper = letters.replace(/[^A-Z]/g, "").length;
    if (upper / letters.length >= 0.75) return true;
  }
  // Contains a known brand token → treat as product title (keep identity for MT)
  TOKEN_RE.lastIndex = 0;
  if (TOKEN_RE.test(t)) return true;
  MULTI_RE.forEach((re) => {
    re.lastIndex = 0;
  });
  if (MULTI_RE.some((re) => {
    re.lastIndex = 0;
    return re.test(t);
  })) {
    return true;
  }
  return false;
}

/** Mask protected terms so MT/glossary cannot alter them; restore with unmaskProtected. */
export function maskProtected(text: string): { masked: string; tokens: string[] } {
  const tokens: string[] = [];
  let masked = text;
  for (const re of MULTI_RE) {
    masked = masked.replace(re, (m) => {
      const i = tokens.length;
      tokens.push(m);
      return `__SPBRAND${i}__`;
    });
  }
  masked = masked.replace(TOKEN_RE, (m) => {
    const i = tokens.length;
    tokens.push(m);
    return `__SPBRAND${i}__`;
  });
  return { masked, tokens };
}

export function unmaskProtected(text: string, tokens: string[]): string {
  let out = text;
  tokens.forEach((tok, i) => {
    out = out.split(`__SPBRAND${i}__`).join(tok);
  });
  return out;
}
