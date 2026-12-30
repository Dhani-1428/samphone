/** Detect Stock hub brand key for a catalog product (matches AdminProductBoard filters). */

const BRAND_RULES: { key: string; re: RegExp }[] = [
  { key: "apple", re: /\b(iphone|ipad|apple\s*watch|iwatch|\bapple\b)\b/i },
  { key: "samsung", re: /\b(samsung|galaxy)\b/i },
  { key: "xiaomi", re: /\b(xiaomi|redmi|poco)\b/i },
  { key: "honor", re: /\bhonor\b/i },
  { key: "oppo", re: /\boppo\b/i },
  { key: "realme", re: /\brealme\b/i },
  { key: "huawei", re: /\bhuawei\b/i },
  { key: "oneplus", re: /\b(one\s*plus|oneplus)\b/i },
  { key: "motorola", re: /\b(motorola|\bmoto\b)\b/i },
  { key: "alcatel", re: /\balcatel\b/i },
  { key: "tcl", re: /\btcl\b/i },
  { key: "zte", re: /\b(zte|nubia)\b/i },
  { key: "vivo", re: /\bvivo\b/i },
  { key: "nokia", re: /\bnokia\b/i },
  { key: "googlepixel", re: /\b(google\s*pixel|pixel\s*\d|\bpixel\b)\b/i },
  { key: "lg", re: /\blg\b/i },
  { key: "repairtools", re: /\b(repair\s*tools?|screwdriver|tweezers|spudger)\b/i },
];

function collectHaystack(p: Record<string, unknown>): string {
  const parts: string[] = [];
  const push = (v: unknown) => {
    if (typeof v === "string" && v.trim()) parts.push(v);
    else if (typeof v === "number" && Number.isFinite(v)) parts.push(String(v));
  };

  push(p.brand);
  push(p.brand_name);
  push(p.manufacturer);
  push(p.name);
  push(p.title);
  push(p.sku);
  push(p.slug);
  push(p.category);
  push(p.category_slug);
  push(p.taxonomy_top);
  push(p.taxonomy_sub);
  push(p.compatible_model);
  push(p.model);

  if (Array.isArray(p.categories)) {
    for (const c of p.categories) {
      if (typeof c === "string") push(c);
      else if (c && typeof c === "object") {
        push((c as { name?: string }).name);
        push((c as { slug?: string }).slug);
      }
    }
  }
  if (Array.isArray(p.tags)) {
    for (const t of p.tags) {
      if (typeof t === "string") push(t);
      else if (t && typeof t === "object") push((t as { name?: string }).name);
    }
  }

  return parts.join(" ").toLowerCase();
}

/** Normalize explicit brand field to Stock hub key. */
function normalizeBrandField(raw: unknown): string | null {
  if (typeof raw !== "string" || !raw.trim()) return null;
  const s = raw.trim().toLowerCase().replace(/[\s_-]+/g, "");
  if (!s) return null;
  if (s === "iphone" || s === "apple" || s === "ipad") return "apple";
  if (s === "oneplus" || s === "one plus") return "oneplus";
  if (s === "google" || s === "pixel" || s === "googlepixel") return "googlepixel";
  if (s === "repairtools" || s === "tools") return "repairtools";
  for (const { key } of BRAND_RULES) {
    if (s === key || s.replace(/-/g, "") === key) return key;
  }
  return null;
}

export function detectStockBrand(p: Record<string, unknown>): string {
  const fromField =
    normalizeBrandField(p.brand) ||
    normalizeBrandField(p.brand_name) ||
    normalizeBrandField(p.manufacturer);
  if (fromField) return fromField;

  const hay = collectHaystack(p);
  for (const { key, re } of BRAND_RULES) {
    if (re.test(hay)) return key;
  }
  return "";
}
