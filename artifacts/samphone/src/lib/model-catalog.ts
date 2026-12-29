import {
  classifyCatalogProduct,
  isBareCameraLensPart,
  isExternalCameraLensProtector,
  isOemCameraLensPart,
  isPackedCameraLensAccessory,
  isRepairPartProduct,
  looksLikeFinishedDevice,
} from "@/lib/catalog-taxonomy";
import { brandsCompatible, hayMatchesModel, modelSearchNames, titleConflictsWithBrand } from "@/lib/model-aliases";
import { getPrimaryImageUrl, type WooProduct } from "@/lib/woocommerce";
import { sortByPrice } from "@/lib/woo-product-filters";

export { extractHardwareCodes, modelSearchNames } from "@/lib/model-aliases";

export function displayBrandName(slug: string): string {
  const key = slug.toLowerCase();
  const map: Record<string, string> = {
    iphone: "iPhone",
    apple: "Apple",
    samsung: "Samsung",
    xiaomi: "Xiaomi",
    honor: "Honor",
    motorola: "Motorola",
    oneplus: "OnePlus",
    oppo: "Oppo",
    realme: "Realme",
    vivo: "Vivo",
    huawei: "Huawei",
    alcatel: "Alcatel",
    tcl: "TCL",
    zte: "ZTE",
    nokia: "Nokia",
    lg: "LG",
    "google-pixel": "Google Pixel",
    google: "Google Pixel",
  };
  return map[key] ?? slug.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function productHaystack(p: WooProduct): string {
  return `${p.name} ${p.brand ?? ""} ${p.modelLabel ?? ""} ${p.sku ?? ""} ${p.catalogGroup ?? ""} ${p.subcategory ?? ""} ${p.specs?.Model ?? ""} ${(p.categories ?? []).map((c) => c.name).join(" ")}`;
}

/** Collapse whitespace / case so duplicate SKUs with the same title merge. */
export function normalizeCatalogTitle(name: string): string {
  return String(name || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");
}

function catalogRowScore(p: WooProduct): number {
  let score = 0;
  if (p.cloudId) score += 8;
  if ((p.sku || "").trim()) score += 4;
  if (getPrimaryImageUrl(p)) score += 2;
  if (p.stock_status === "instock") score += 1;
  return score;
}

/**
 * Drop duplicate catalog rows that share the same id/cloudId or the same
 * normalized title (common for re-imported CAMERA LENS colour SKUs).
 */
export function dedupeCatalogProducts(products: WooProduct[]): WooProduct[] {
  const byId = new Set<string>();
  const byTitle = new Map<string, WooProduct>();
  const order: string[] = [];
  for (const p of products) {
    const idKey = String(p.cloudId || p.id || "");
    if (idKey && byId.has(idKey)) continue;
    if (idKey) byId.add(idKey);
    const titleKey = normalizeCatalogTitle(p.name || "");
    if (!titleKey) {
      order.push(idKey || `anon:${order.length}`);
      byTitle.set(order[order.length - 1], p);
      continue;
    }
    const prev = byTitle.get(titleKey);
    if (!prev) {
      byTitle.set(titleKey, p);
      order.push(titleKey);
      continue;
    }
    if (catalogRowScore(p) > catalogRowScore(prev)) {
      byTitle.set(titleKey, p);
    }
  }
  return order.map((k) => byTitle.get(k)!).filter(Boolean);
}

/** Keep iPhone 15 from matching iPhone 15 Pro / Plus / Pro Max. Short Galaxy/Redmi titles still match. */
export function productBelongsToModel(p: WooProduct, modelLabel: string, brand = ""): boolean {
  if (brand && p.brand && !brandsCompatible(brand, p.brand) && titleConflictsWithBrand(`${p.name} ${p.brand}`, brand)) {
    return false;
  }
  // Note guard on the product title only — never on categories/SKU/haystack
  // (those false-drop Oppo Reno / Samsung LCDs when an unrelated field contains "note").
  const title = String(p.name || "");
  const titleNote = /\bnote\b/i.test(title);
  const modelNote = /\bnote\b/i.test(modelLabel || "");
  if (titleNote !== modelNote) return false;
  const hay = productHaystack(p);
  if (hayMatchesModel(hay, brand, modelLabel)) return true;
  const names = modelSearchNames(brand, modelLabel);
  return names.some((n) => n !== modelLabel && hayMatchesModel(hay, brand, n));
}

/**
 * Soft gate for products already returned by `/products?model=…`.
 * The API has already applied model matching; only drop clear Note/brand conflicts.
 */
export function productConflictsWithModelPage(p: WooProduct, modelLabel: string, brand = ""): boolean {
  const title = String(p.name || "");
  const titleNote = /\bnote\b/i.test(title);
  const modelNote = /\bnote\b/i.test(modelLabel || "");
  if (titleNote !== modelNote) return true;
  if (brand && titleConflictsWithBrand(title, brand)) return true;
  if (brand && p.brand && !brandsCompatible(brand, p.brand) && titleConflictsWithBrand(`${title} ${p.brand}`, brand)) {
    return true;
  }
  return false;
}

export type ModelTypeKind = "part" | "accessory";

export type ModelTypeBucket = {
  id: string;
  label: string;
  kind: ModelTypeKind;
  match: (name: string) => boolean;
};

export const MODEL_PART_TYPES: ModelTypeBucket[] = [
  {
    id: "screen",
    label: "Screen / LCD Assembly",
    kind: "part",
    match: (h) =>
      /\b(touch\s*\+|lcd|oled|incell|digitizer|service pack|display)\b/i.test(h) &&
      !/\b(full glue|privacy|tempered|protector|normal glass|curved)\b/i.test(h),
  },
  {
    id: "battery",
    label: "Battery",
    kind: "part",
    match: (h) => /\bbattery\b/i.test(h) && !/\bpower bank\b/i.test(h),
  },
  {
    id: "back-glass",
    label: "Back Glass",
    kind: "part",
    match: (h) =>
      /\b(back glass|rear glass)\b/i.test(h) &&
      !/\b(jelly|silicon|silicone|antishock|flip|magsafe|ring cover|design cover|case|tempered)\b/i.test(h),
  },
  {
    id: "back-cover",
    label: "Back Cover",
    kind: "part",
    match: (h) =>
      /\b(back cover|rear cover|battery cover|tampa(\s*traseira)?)\b/i.test(h) &&
      !/\b(jelly|soft jelly|silicon|silicone|antishock|flip|magsafe|ring cover|design cover|tpu|wallet|case|capa|capinha|tempered|bumper)\b/i.test(h) &&
      !/\b(frame|magnet|wireless\s*flash|\bflash\b|housing|chassis)\b/i.test(h),
  },
  {
    id: "housing",
    label: "Housing / Frame",
    kind: "part",
    match: (h) =>
      /\b(housing|chassis)\b/i.test(h) ||
      (/\b(back cover|rear cover|battery cover)\b/i.test(h) &&
        /\b(frame|magnet|flash)\b/i.test(h) &&
        !/\b(jelly|silicon|silicone|antishock|flip|design cover|tpu|wallet)\b/i.test(h)) ||
      (/\bframe\b/i.test(h) && !/\b(case|jelly|silicone?|bumper)\b/i.test(h)),
  },
  {
    id: "front-cam",
    label: "Front Camera",
    kind: "part",
    match: (h) => /\bfront camera\b/i.test(h),
  },
  {
    id: "rear-cam",
    label: "Rear Camera",
    kind: "part",
    match: (h) => /\b(rear camera|back camera)\b/i.test(h),
  },
  {
    id: "camera-lens",
    label: "Camera Lens",
    kind: "part",
    // Open CAMERA LENS rings + CAMERA LENS PACK — boxed/protector kits are Accessories.
    match: (h) => isOemCameraLensPart(h),
  },
  {
    id: "charging-flex",
    label: "Charging Port Flex",
    kind: "part",
    match: (h) =>
      /\b(charging (port|flex|board)|charge flex|usb flex|flash[\s-]?light flex|flashlight flex)\b/i.test(h),
  },
  {
    id: "headphone-jack",
    label: "Headphone Jack",
    kind: "part",
    match: (h) =>
      !/\b(adapter|adaptor|adaptador|cable|cabo|earbuds?|headset|converter|splitter|dongle)\b/i.test(h) &&
      (/\b((head|ear)\s*phones?)\s*jack\b/i.test(h) ||
        /\bjack\s*(flex|connector|module|board)\b/i.test(h) ||
        (/\baudio\s*jack\b/i.test(h) &&
          /\b(iphone|galaxy|samsung|xiaomi|redmi|poco|huawei|honor|oppo|realme|vivo|motorola|nokia|pixel|oneplus|tcl|zte|alcatel|lenovo)\b/i.test(h))),
  },
  {
    id: "speaker",
    label: "Speaker / Earpiece",
    kind: "part",
    match: (h) =>
      /\b(earpiece|ear[\s-]?speaker|loud[\s-]?speaker|buzzer|ringer)\b/i.test(h) ||
      (/\bspeaker\b/i.test(h) && !/\b(bluetooth|bt speaker|headset|earphone|headphone|tws|soundbar|portable)\b/i.test(h)),
  },
  {
    id: "fingerprint",
    label: "Fingerprint Flex",
    kind: "part",
    match: (h) => /\b(fingerprint|home button flex)\b/i.test(h),
  },
  {
    id: "side-buttons",
    label: "Side Buttons Flex",
    kind: "part",
    match: (h) => /\b(volume flex|power flex|side button|power \+ volume|volumeflex)\b/i.test(h),
  },
  {
    id: "main-flex",
    label: "Main Flex",
    kind: "part",
    match: (h) => /\bmain flex\b/i.test(h),
  },
  {
    id: "vibrator",
    label: "Vibrator Motor",
    kind: "part",
    match: (h) => /\b(vibrator|vibrater|vibration motor|taptic)\b/i.test(h),
  },
  {
    id: "sim-tray",
    label: "SIM Tray",
    kind: "part",
    match: (h) => /\bsim tray\b/i.test(h),
  },
  {
    id: "sim-reader",
    label: "SIM Reader",
    kind: "part",
    match: (h) => /\bsim (reader|flex|card reader)\b/i.test(h),
  },
  {
    id: "antenna",
    label: "Antenna Flex",
    kind: "part",
    match: (h) => /\bantenna\b/i.test(h),
  },
];

export const MODEL_ACCESSORY_TYPES: ModelTypeBucket[] = [
  {
    id: "full-glue",
    label: "Full Glue Glass",
    kind: "accessory",
    match: (h) => /\bfull glue\b/i.test(h) && !/\bcurved\b/i.test(h),
  },
  {
    id: "privacy",
    label: "Privacy Glass",
    kind: "accessory",
    match: (h) => /\bprivacy\b/i.test(h),
  },
  {
    id: "normal-glass",
    label: "Normal Glass",
    kind: "accessory",
    match: (h) =>
      /\b(normal glass|tempered glass|screen protect|protector)\b/i.test(h) &&
      !/\b(privacy|full glue|curved)\b/i.test(h),
  },
  {
    id: "camera-lens-protector",
    label: "Camera Lens Protector",
    kind: "accessory",
    // Boxed / cover / protector retail kits only (not open CAMERA LENS parts).
    match: (h) => isExternalCameraLensProtector(h) && !/\b(3[\s-]*in[\s-]*1|lens complete|camera lens complete)\b/i.test(h),
  },
  {
    id: "lens-3in1",
    label: "Camera Lens 3-IN-1 / Complete",
    kind: "accessory",
    match: (h) => /\b(3[\s-]*in[\s-]*1|lens complete|camera lens complete)\b/i.test(h),
  },
  {
    id: "curved-full-glue",
    label: "Curved Full Glue Glass",
    kind: "accessory",
    match: (h) => /\bcurved\b/i.test(h) && /\bfull glue\b/i.test(h),
  },
  {
    id: "watch-glass",
    label: "Smart Watch Glass",
    kind: "accessory",
    match: (h) => /\b(watch glass|iwatch glass|smart watch glass)\b/i.test(h),
  },
  {
    id: "jelly",
    label: "Silicon Soft Jelly",
    kind: "accessory",
    match: (h) => /\b(jelly|silicone? soft)\b/i.test(h),
  },
  {
    id: "antishock",
    label: "Antishock Cover",
    kind: "accessory",
    match: (h) => /\bantishock\b/i.test(h),
  },
  {
    id: "flip",
    label: "Flip Cover",
    kind: "accessory",
    match: (h) => /\b(flip (cover|case)|wallet)\b/i.test(h),
  },
  {
    id: "ring",
    label: "Ring Cover",
    kind: "accessory",
    match: (h) => /\bring (cover|case|holder)\b/i.test(h),
  },
  {
    id: "magsafe",
    label: "Magsafe Cover",
    kind: "accessory",
    match: (h) => /\bmagsafe\b/i.test(h),
  },
  {
    id: "design",
    label: "Design cover",
    kind: "accessory",
    match: (h) => /\bdesign (cover|case)\b/i.test(h),
  },
  {
    id: "charger",
    label: "Charger",
    kind: "accessory",
    match: (h) => /\b(charger|carregador)\b/i.test(h) && !/\bcharging\s*(port|flex|board)\b/i.test(h),
  },
  {
    id: "cable",
    label: "Cable",
    kind: "accessory",
    match: (h) => /\b(usb[-\s]*c|lightning|data cable|charging cable|\bcable\b)\b/i.test(h) && !/\bflex\b/i.test(h),
  },
  {
    id: "earphones",
    label: "Earphones",
    kind: "accessory",
    match: (h) => /\b(earphone|headset|earbuds|tws)\b/i.test(h),
  },
  {
    id: "phone",
    label: "Mobile phones",
    kind: "accessory",
    match: (h) => looksLikeFinishedDevice(h),
  },
];

export const OTHER_PARTS_TYPE: ModelTypeBucket = {
  id: "other-parts",
  label: "Other parts",
  kind: "part",
  match: () => false,
};

export const OTHER_ACCESSORIES_TYPE: ModelTypeBucket = {
  id: "other-accessories",
  label: "Other accessories",
  kind: "accessory",
  match: () => false,
};

/** Consumer add-ons — boxed lens kits/protectors are Accessories; open CAMERA LENS is a Part. */
const ADD_ON =
  /\b(jelly|soft jelly|magsafe|silicon|silicone|tempered|full glue|privacy glass|screen protect|protector|wallet|flip cover|antishock|popsocket|holder|lens\s*3|3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*(?:protector|kit|box|complete)|(?:camera|lens)\s*cover|capa|capinha)\b/i;
const REPAIR =
  /\b(touch\s*\+|lcd|oled|incell|digitizer|service pack|battery|front camera|back camera|rear camera|camera\s*module|camera\s*lens(?:\s*pack)?|flex|charging (flex|port|board)|sim tray|frame|housing|buzzer|vibrat(?:or|er)|earpiece|ear[\s-]?speaker|loudspeaker|\bspeaker\b|motherboard|back cover|rear cover|battery cover|tampa(\s*traseira)?|back glass|flashlight|flash[\s-]?light|wireless\s*flash)\b/i;

export function isModelRepairPart(name: string): boolean {
  if (isOemCameraLensPart(name)) return true;
  // Boxed / cover / 3-in-1 / protector kits are accessories.
  if (isExternalCameraLensProtector(name)) return false;
  if (/\b(3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*complete)\b/i.test(name)) {
    return false;
  }
  if (ADD_ON.test(name) && !/\b(touch\s*\+|lcd|oled|incell|flex|charging flex|back cover|rear cover|battery cover)\b/i.test(name)) {
    return false;
  }
  // Outer protective cases stay accessories even if the title also says "cover".
  if (/\b(jelly|soft jelly|silicone?|antishock|flip\s*(cover|case)|design\s*(cover|case)|magsafe\s*(cover|case)|capa|capinha)\b/i.test(name)) {
    return false;
  }
  return REPAIR.test(name);
}

const API_TYPE_ALIASES: Record<string, string> = {
  "camera lens complete": "lens-3in1",
  "camera lens 3-in-1": "lens-3in1",
  "camera lens 3 in 1": "lens-3in1",
  "camera lens": "camera-lens",
  "full glue glass": "full-glue",
  "privacy glass": "privacy",
  "normal glass": "normal-glass",
  "curved full glue glass": "curved-full-glue",
  "smart watch glass": "watch-glass",
  "silicon soft jelly": "jelly",
  "antishock cover": "antishock",
  "flip cover": "flip",
  "ring cover": "ring",
  "magsafe cover": "magsafe",
  "design cover": "design",
  "screen / lcd assembly": "screen",
  "screen": "screen",
  "lcd assembly": "screen",
  "battery": "battery",
  "back glass / cover": "back-cover",
  "back cover": "back-cover",
  "charger": "charger",
  "cable": "cable",
  "earphones": "earphones",
  "mobile phones": "phone",
  "smartphone": "phone",
  "housing / frame": "housing",
  "front camera": "front-cam",
  "rear camera": "rear-cam",
  "charging port flex": "charging-flex",
  "speaker / earpiece": "speaker",
  "fingerprint flex": "fingerprint",
  "side buttons flex": "side-buttons",
  "main flex": "main-flex",
  "vibrator motor": "vibrator",
  "sim tray": "sim-tray",
  "sim reader": "sim-reader",
  "antenna flex": "antenna",
};

function catalogTypeLabel(p: WooProduct): string {
  return (p.partType || p.specs?.Type || "").trim();
}

function bucketFromApiLabel(label: string): { kind: ModelTypeKind; typeId: string } | null {
  const key = label.toLowerCase().replace(/\s+/g, " ").trim();
  if (!key) return null;
  const aliased = API_TYPE_ALIASES[key];
  if (aliased) {
    if (MODEL_ACCESSORY_TYPES.some((t) => t.id === aliased)) return { kind: "accessory", typeId: aliased };
    if (MODEL_PART_TYPES.some((t) => t.id === aliased)) return { kind: "part", typeId: aliased };
  }
  const acc = MODEL_ACCESSORY_TYPES.find((t) => t.label.toLowerCase() === key);
  if (acc) return { kind: "accessory", typeId: acc.id };
  const part = MODEL_PART_TYPES.find((t) => t.label.toLowerCase() === key);
  if (part) return { kind: "part", typeId: part.id };
  return null;
}

const ACCESSORY_MATCH_ORDER = [
  "curved-full-glue",
  "full-glue",
  "privacy",
  "lens-3in1",
  "camera-lens-protector",
  "watch-glass",
  "jelly",
  "antishock",
  "flip",
  "ring",
  "magsafe",
  "design",
  "charger",
  "cable",
  "earphones",
  "normal-glass",
  "phone",
];

export function classifyModelProduct(p: WooProduct): { kind: ModelTypeKind; typeId: string } {
  const h = p.name || "";

  // Packed retail camera lenses are Accessories; bare glass stays Parts.
  if (isPackedCameraLensAccessory(p)) {
    return { kind: "accessory", typeId: "camera-lens-protector" };
  }
  if (isBareCameraLensPart(p) || isOemCameraLensPart(h)) {
    return { kind: "part", typeId: "camera-lens" };
  }
  if (isExternalCameraLensProtector(h) || /\b(3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*complete)\b/i.test(h)) {
    if (/\b(3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*complete)\b/i.test(h)) {
      return { kind: "accessory", typeId: "lens-3in1" };
    }
    return { kind: "accessory", typeId: "camera-lens-protector" };
  }
  // Hard gate — OEM spare back covers stay Parts (not jelly/silicone cases).
  if (
    /\b(back\s*cover|rear\s*cover|battery\s*cover|tampa(\s*traseira)?)\b/i.test(h) &&
    !/\b(jelly|soft jelly|silicone?|silicon soft|antishock|flip\s*(cover|case)|design\s*(cover|case)|magsafe\s*(cover|case)|tpu|wallet|bumper|capa|capinha|funda|\bcase\b)\b/i.test(
      h,
    )
  ) {
    if (/\b(frame|magnet|wireless\s*flash|\bflash\b|housing|chassis)\b/i.test(h)) {
      return { kind: "part", typeId: "housing" };
    }
    return { kind: "part", typeId: "back-cover" };
  }

  const cls = classifyCatalogProduct(p);
  if (cls.category === "parts" || isRepairPartProduct(p) || isModelRepairPart(h)) {
    for (const bucket of MODEL_PART_TYPES) {
      if (bucket.match(h)) return { kind: "part", typeId: bucket.id };
    }
    const fromApi = bucketFromApiLabel(catalogTypeLabel(p));
    if (fromApi?.kind === "part") return fromApi;
    return { kind: "part", typeId: cls.typeId || "other-parts" };
  }
  for (const id of ACCESSORY_MATCH_ORDER) {
    if (id === "phone") continue;
    const bucket = MODEL_ACCESSORY_TYPES.find((t) => t.id === id);
    if (bucket?.match(h)) return { kind: "accessory", typeId: id };
  }
  const fromApi = bucketFromApiLabel(catalogTypeLabel(p));
  // Stale API "cam-lens" / "camera-lens" labels: open lenses/packs → Parts; kits → Accessories.
  if (fromApi?.typeId === "cam-lens" || fromApi?.typeId === "camera-lens") {
    if (isPackedCameraLensAccessory(p) || isExternalCameraLensProtector(h)) {
      return { kind: "accessory", typeId: "camera-lens-protector" };
    }
    return { kind: "part", typeId: "camera-lens" };
  }
  if (fromApi?.kind === "accessory") return fromApi;
  if (looksLikeFinishedDevice(h)) return { kind: "accessory", typeId: "phone" };
  return { kind: "accessory", typeId: cls.typeId || "other-accessories" };
}

function typeIndex(typeId: string, buckets: ModelTypeBucket[]): number {
  const i = buckets.findIndex((t) => t.id === typeId);
  return i >= 0 ? i : buckets.length;
}

function sortByTypeThenPrice(products: WooProduct[], kind: ModelTypeKind): WooProduct[] {
  const buckets = kind === "part" ? MODEL_PART_TYPES : MODEL_ACCESSORY_TYPES;
  const priced = sortByPrice(products, kind === "part" ? "desc" : "asc");
  return [...priced].sort((a, b) => {
    const ia = typeIndex(classifyModelProduct(a).typeId, buckets);
    const ib = typeIndex(classifyModelProduct(b).typeId, buckets);
    if (ia !== ib) return ia - ib;
    return 0;
  });
}

export function typesWithCounts(
  products: WooProduct[],
  kind: ModelTypeKind,
): { id: string; label: string; count: number }[] {
  const buckets = kind === "part" ? [...MODEL_PART_TYPES, OTHER_PARTS_TYPE] : [...MODEL_ACCESSORY_TYPES, OTHER_ACCESSORIES_TYPE];
  const counts = new Map<string, number>();
  for (const p of products) {
    const c = classifyModelProduct(p);
    if (c.kind !== kind) continue;
    counts.set(c.typeId, (counts.get(c.typeId) ?? 0) + 1);
  }
  return buckets
    .map((b) => ({ id: b.id, label: b.label, count: counts.get(b.id) ?? 0 }))
    .filter((b) => b.count > 0);
}

export function groupProductsByType(
  products: WooProduct[],
  kind: ModelTypeKind,
): { id: string; label: string; count: number; items: WooProduct[] }[] {
  return typesWithCounts(products, kind).map((chip) => ({
    ...chip,
    items: products.filter((p) => {
      const c = classifyModelProduct(p);
      return c.kind === kind && c.typeId === chip.id;
    }),
  }));
}

export function splitModelCatalog(products: WooProduct[]): { parts: WooProduct[]; accessories: WooProduct[] } {
  const parts: WooProduct[] = [];
  const accessories: WooProduct[] = [];
  for (const p of products) {
    // Packed retail camera lenses → Accessories; bare lens glass → Parts.
    const kind = classifyModelProduct(p).kind;
    const name = p.name || "";
    if (isPackedCameraLensAccessory(p) || (isExternalCameraLensProtector(name) && !isBareCameraLensPart(p))) {
      accessories.push(p);
    } else if (kind === "part" || isRepairPartProduct(p) || isModelRepairPart(name) || isBareCameraLensPart(p)) {
      parts.push(p);
    } else {
      accessories.push(p);
    }
  }
  return {
    parts: sortByTypeThenPrice(parts, "part"),
    accessories: sortByTypeThenPrice(accessories, "accessory"),
  };
}

const HERO_TYPE_PREF = ["housing", "back-glass"];
const HERO_FALLBACK_SKIP = new Set([
  "charging-flex",
  "side-buttons",
  "main-flex",
  "speaker",
  "vibrator",
  "sim-reader",
  "antenna",
  "fingerprint",
  "screen",
]);

/** Prefer housing / back-glass shots so the banner shows the device, not LCD/flex crops. */
export function pickModelHeroImages(products: WooProduct[], max = 2): string[] {
  const ranked = products
    .map((p) => {
      const url = getPrimaryImageUrl(p);
      if (!url) return null;
      const { kind, typeId } = classifyModelProduct(p);
      const pref = HERO_TYPE_PREF.indexOf(typeId);
      const score = pref >= 0 ? 200 - pref * 15 : kind === "part" ? 50 : 10;
      return { url, typeId, score };
    })
    .filter((x): x is { url: string; typeId: string; score: number } => x != null)
    .sort((a, b) => b.score - a.score);

  const urls: string[] = [];
  const usedTypes = new Set<string>();
  for (const item of ranked) {
    if (!HERO_TYPE_PREF.includes(item.typeId)) continue;
    if (urls.includes(item.url) || usedTypes.has(item.typeId)) continue;
    urls.push(item.url);
    usedTypes.add(item.typeId);
    if (urls.length >= max) return urls;
  }
  if (urls.length > 0) return urls;

  for (const item of ranked) {
    if (HERO_FALLBACK_SKIP.has(item.typeId)) continue;
    if (urls.includes(item.url)) continue;
    urls.push(item.url);
    if (urls.length >= 1) return urls;
  }
  return ranked[0] ? [ranked[0].url] : [];
}
