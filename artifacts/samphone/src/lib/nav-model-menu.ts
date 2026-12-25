/** Place samphone.pt catalog models into the nav / repair dropdowns. */

const BRAND_ONLY =
  /^(samsung|galaxy|xiaomi|apple|huawei|oppo|realme|honor|motorola|nokia|vivo|alcatel|tcl|zte|lg|mi|google|pixel|oneplus|one plus)$/i;

export function normalizeModelHay(name: string): string {
  return name
    .toLowerCase()
    .replace(/[’']/g, "")
    .replace(/[-_./+]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/\b([asjm])\s+(\d)/g, "$1$2")
    .trim();
}

/** Category buckets (Batteries, Cases, "S Series") are not phone models. */
export function isCatalogDeviceModel(name: string): boolean {
  const raw = name.trim();
  if (raw.length < 2) return false;
  const h = normalizeModelHay(raw);
  if (!h || BRAND_ONLY.test(h)) return false;
  if (/\b(batteries|battery|cases|parts)\b/.test(h)) return false;
  if (/\b(hdmi|cable)\b/.test(h)) return false;
  if (/\bmah\b/.test(h)) return false;
  if (/touch\s*\+\s*lcd/.test(raw.toLowerCase()) || /\btouch lcd\b/.test(h)) return false;
  if (/\bseries$/.test(h) && !/\d/.test(h)) return false;
  if (/tablets$/.test(h)) return false;
  return true;
}

/**
 * Redmi / Redmi Note / Poco dropdowns: drop leading "Xiaomi " (Mi series keeps it).
 * Safe for any label — only strips when followed by Redmi or Poco.
 */
export function stripXiaomiFromRedmiPocoLabel(name: string): string {
  return name.trim().replace(/\s+/g, " ").replace(/^Xiaomi\s+(?=(Redmi|Poco)\b)/i, "");
}

/** "I PHONE 13 PRO MAX", "13 PRO MAX", and "iPhone 18 Pro MAx" all become one menu label. */
export function canonicalMenuLabel(name: string, brand = ""): string {
  const original = stripXiaomiFromRedmiPocoLabel(name);
  const key = brand.trim().toLowerCase();
  const looksIphone = /\bi\s*phones?\b/i.test(original) || /^(?:iphone\s+)?\d{1,2}s?(?:\s|$)/i.test(original);
  if (!looksIphone || (key && key !== "iphone" && key !== "apple" && !/\bi\s*phones?\b/i.test(original))) {
    return original;
  }
  let text = original.replace(/\bi\s*phones?\b/gi, "iPhone");
  if (/^\d/.test(text)) text = `iPhone ${text}`;
  text = text
    .replace(/\bpro\s*max\b/gi, "Pro Max")
    .replace(/\bpro\b/gi, "Pro")
    .replace(/\bplus\b/gi, "Plus")
    .replace(/\bmini\b/gi, "Mini")
    .replace(/\bair\b/gi, "Air")
    .replace(/\b(\d{2})\s*g\b/gi, "$1G")
    .replace(/\b(\d{2})\s*e\b/gi, "$1E")
    .replace(/\bse\b/gi, "SE");
  return text.replace(/\s+/g, " ").trim();
}

export function menuLabelKey(name: string, brand = ""): string {
  return canonicalMenuLabel(name, brand).toLowerCase();
}

function looksLikeBareIphone(h: string, stored: string): boolean {
  if (stored && stored !== "other" && stored !== "apple" && stored !== "iphone") return false;
  return /^(se\s*20\d{2}|\d{1,2}s?\s*(pro max|pro|plus|mini))$/.test(h);
}

/** Nav group keys used by catalogBrandForModelRoutes (iphone, oppo-reno, google-pixel, …). */
export function menuBrandsForModel(name: string, apiBrand = ""): string[] {
  if (!isCatalogDeviceModel(name)) return [];
  const h = normalizeModelHay(name);
  const stored = apiBrand.trim().toLowerCase();
  const brands: string[] = [];
  const add = (brand: string) => {
    if (!brands.includes(brand)) brands.push(brand);
  };

  if (/\bhonor\b/.test(h)) {
    add("huawei");
    add("honor");
    if (/\b(pad|tab)\b/.test(h)) add("tablets");
    return brands;
  }
  if (/\bipad\b|\bi pad\b/.test(h)) {
    add("iphone");
    add("tablets");
    return brands;
  }
  if (/\b(iphone|i phone)\b/.test(h) || /\bapple watch\b/.test(h) || looksLikeBareIphone(h, stored)) {
    add("iphone");
    return brands;
  }
  if (/\blenovo\b/.test(h) && /\btab\b/.test(h)) {
    add("tablets");
    add("lenovo");
    return brands;
  }
  if (/\b(galaxy|samsung)\b/.test(h) || stored === "samsung") {
    add("samsung");
    if (/\b(tab|tablet|book)\b/.test(h) || /\bnote\s*\(/.test(h)) add("tablets");
    return brands;
  }
  if (/\b(redmi|poco|xiaomi)\b/.test(h) || stored === "xiaomi") {
    add("xiaomi");
    if (/\b(pad|tab)\b/.test(h)) add("tablets");
    return brands;
  }
  if (/\b(oppo|reno)\b/.test(h) || stored === "oppo") {
    add("oppo-reno");
    return brands;
  }
  if (/\brealme\b/.test(h) || stored === "realme") {
    add("realme");
    return brands;
  }
  if (/\b(oneplus|one plus)\b/.test(h) || stored === "oneplus") {
    add("oneplus");
    return brands;
  }
  if (/\b(motorola|moto)\b/.test(h) || stored === "motorola") {
    add("motorola");
    return brands;
  }
  if (/\bhuawei\b/.test(h) || stored === "huawei" || (stored === "other" && /\bp\s*\d{2}\b/.test(h))) {
    add("huawei");
    if (/\b(pad|tab)\b/.test(h)) add("tablets");
    return brands;
  }
  if (/\balcatel\b/.test(h) || stored === "alcatel") {
    add("alcatel");
    return brands;
  }
  if (/\btcl\b/.test(h) || stored === "tcl") {
    add("tcl");
    if (/\btab\b/.test(h)) add("tablets");
    return brands;
  }
  if (/\bzte\b/.test(h) || stored === "zte") {
    add("zte");
    return brands;
  }
  if (/\bvivo\b/.test(h) || stored === "vivo") {
    add("vivo");
    return brands;
  }
  if (/\bnokia\b/.test(h) || stored === "nokia") {
    add("nokia");
    return brands;
  }
  if (/\bpixel\b/.test(h) || stored.includes("pixel") || stored === "google") {
    add("google-pixel");
    return brands;
  }
  if (/\blg\b/.test(h) || stored === "lg") {
    add("lg");
    return brands;
  }
  return brands;
}

export function assignNavFamily(brand: string, name: string): string {
  const key = brand.trim().toLowerCase();
  const h = normalizeModelHay(name);

  if (key === "iphone" || key === "apple") {
    if (/\bipad\b|\bi pad\b/.test(h)) return "ipad";
    if (/\bwatch\b/.test(h)) return "iwatch";
    return "iphones";
  }
  if (key === "samsung") {
    if (/\b(tab|tablet|book)\b/.test(h) || /\bnote\s*\(/.test(h)) return "samsung-tablets";
    if (/\b(fold|flip)\b/.test(h) || /\bz\s*\d/.test(h) || /\bgalaxy z\b/.test(h)) return "z-series";
    if (/\bnote\b/.test(h)) return "note-series";
    if (/\bj\s*\d/.test(h)) return "j-series";
    if (/\bm\s*\d/.test(h)) return "m-series";
    if (/\bs\s*\d/.test(h)) return "s-series";
    if (/\ba\s*\d/.test(h)) return "a-series";
    return "more-models";
  }
  if (key === "xiaomi") {
    if (/\b(pad|tab)\b/.test(h)) return "xiaomi-redmi-tablets";
    if (/\bpoco\b/.test(h)) return "poco-series";
    if (/\bredmi\b/.test(h) && /\bnote\b/.test(h)) return "redmi-note-series";
    if (/\bredmi\b/.test(h)) return "redmi-series";
    return "mi-series";
  }
  if (key === "huawei") {
    if (/\b(pad|tab|tablet)\b/.test(h)) return "huawei-tablets";
    if (/\bhonor\b/.test(h)) return "honor-series";
    if (/\bnova\b/.test(h)) return "nova-series";
    if (/\bmate\b/.test(h)) return "mate-series";
    if (/\by\s*\d/.test(h)) return "y-series";
    if (/\bpura\b/.test(h) || /\bp\s*(smart|\d)/.test(h)) return "p-series";
    return "more-models";
  }
  if (key === "honor") {
    if (/\b(pad|tab)\b/.test(h)) return "honor-pad";
    if (/\bmagic\b/.test(h)) return "magic";
    if (/\bx\s*\d/.test(h)) return "x-series";
    if (/\b(view|play)\b/.test(h)) return "autres";
    return "n-series";
  }
  if (key === "oppo" || key === "oppo-reno") {
    if (/\breno/.test(h)) return "reno-series";
    if (/\bfind\b/.test(h)) return "find-x-series";
    if (/\bf\s*\d/.test(h)) return "f-series";
    if (/\ba\s*\d/.test(h)) return "a-series";
    return "more-models";
  }
  if (key === "realme") {
    if (/\bnarzo\b/.test(h)) return "narzo-series";
    if (/\bc\s*\d/.test(h)) return "c-series";
    return "series";
  }
  if (key === "oneplus" || key === "one-plus") {
    if (/\bnord\b/.test(h)) return "oneplus-nord-series";
    return "oneplus-series";
  }
  if (key === "motorola") {
    if (/\bedge\b/.test(h)) return "edge-series";
    if (/\bone\b/.test(h)) return "one-series";
    if (/\be\s*\d/.test(h)) return "e-series";
    if (/\bg\s*(?:\d|play)/.test(h) || /g\d/.test(h.replace(/\s/g, ""))) return "g-series";
    return "more-models";
  }
  if (key === "tablets") {
    if (/\blenovo\b/.test(h)) return "lenovo-tablets";
    if (/\btcl\b/.test(h)) return "tcl-tablets";
    if (/\bipad\b|\bi pad\b/.test(h)) return "ipads";
    if (/\b(samsung|galaxy)\b/.test(h)) return "samsung-tablets";
    if (/\b(xiaomi|redmi|poco)\b/.test(h)) return "xiaomi-redmi-tablets";
    if (/\b(huawei|honor)\b/.test(h)) return "huawei-tablets";
    return "more-models";
  }
  if (key === "alcatel") return "alcatel-series";
  if (key === "tcl") return "tcl-series";
  if (key === "zte") return "zte-series";
  if (key === "vivo") return "vivo-series";
  if (key === "nokia") return "nokia-series";
  if (key === "google-pixel" || key === "google") return "google-pixel-series";
  if (key === "lg") return "lg-series";
  return "more-models";
}

export function familyMenuLabel(family: string): string {
  const labels: Record<string, string> = {
    "more-models": "More models",
    iphones: "I PHONE",
    ipad: "I PAD",
    iwatch: "APPLE WATCH",
    "a-series": "A series",
    "s-series": "S series",
    "z-series": "Z series",
    "m-series": "M series",
    "j-series": "J series",
    "note-series": "Note series",
    "samsung-tablets": "Samsung Tablets",
    "redmi-series": "Redmi Series",
    "redmi-note-series": "Redmi Note Series",
    "mi-series": "Mi Series",
    "poco-series": "Poco Series",
    "xiaomi-redmi-tablets": "Xiaomi+Redmi Tablets",
    "reno-series": "Reno series",
    "f-series": "F series",
    "find-x-series": "Find X series",
    "c-series": "C series",
    series: "Series",
    "narzo-series": "Narzo series",
    "p-series": "P series",
    "y-series": "Y series",
    "honor-series": "Honor series",
    "mate-series": "Mate series",
    "nova-series": "Nova series",
    "huawei-tablets": "Huawei Tablets",
    magic: "Honor Magic",
    "n-series": "Honor N",
    "x-series": "Honor X",
    autres: "Autres",
    "honor-pad": "Honor Pad",
    "oneplus-series": "One Plus series",
    "oneplus-nord-series": "One Plus Nord series",
    "g-series": "G series",
    "edge-series": "Edge series",
    "e-series": "E series",
    "one-series": "One series",
    ipads: "I Pads",
    "tcl-tablets": "TCL",
    "lenovo-tablets": "Lenovo",
    "alcatel-series": "Alcatel series",
    "tcl-series": "TCL series",
    "zte-series": "ZTE series",
    "vivo-series": "Vivo",
    "nokia-series": "Nokia series",
    "google-pixel-series": "Google Pixel series",
    "lg-series": "LG",
  };
  return labels[family] ?? family.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
