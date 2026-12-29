/** Minimal product shape used by taxonomy + search tests (WooProduct is compatible). */
import type {
  AccessoriesSubcategory as BrowseAcc,
  BrowseSubcategory,
  PartsSubcategory as BrowsePart,
  TopCategory,
} from "./product-taxonomy.ts";
import { PACKED_CAMERA_LENS_IDS, isPackedCameraLensImage } from "./camera-lens-packaging.ts";

export type TaxonomyProduct = {
  id?: number;
  name: string;
  partType?: string;
  catalogGroup?: string;
  subcategory?: string;
  taxonomyTop?: string;
  specs?: Record<string, string>;
  categories?: { name: string }[];
  images?: { src?: string }[];
};

/** Top-level catalog split on model pages. */
export type CatalogTopCategory = "parts" | "accessories";

export type PartsSubcategory =
  | "screen"
  | "battery"
  | "charging-port"
  | "camera"
  | "speaker"
  | "flex-cable"
  | "housing"
  | "other-parts";

export type AccessoriesSubcategory =
  | "case"
  | "back-cover"
  | "screen-protector"
  | "charger"
  | "cable"
  | "earphones"
  | "device"
  | "other-accessories";

export type CatalogSubcategory = PartsSubcategory | AccessoriesSubcategory;

export type CatalogClassification = {
  category: CatalogTopCategory;
  subcategory: CatalogSubcategory;
  browseTop: TopCategory;
  browseSub: BrowseSubcategory;
  /** Existing model-page chip id. */
  typeId: string;
  issues: string[];
};

const PART_SUBS = new Set<string>([
  "screen",
  "battery",
  "charging-port",
  "camera",
  "speaker",
  "flex-cable",
  "housing",
  "other-parts",
]);

const ACC_SUBS = new Set<string>([
  "case",
  "back-cover",
  "screen-protector",
  "charger",
  "cable",
  "earphones",
  "device",
  "other-accessories",
]);

function nameHay(p: TaxonomyProduct): string {
  return (p.name || "").toLowerCase();
}

function hay(p: TaxonomyProduct): string {
  return [
    p.name,
    p.partType,
    p.catalogGroup,
    p.subcategory,
    p.specs?.Type,
    ...(p.categories ?? []).map((c) => c.name),
  ]
    .filter((v): v is string => typeof v === "string" && v.length > 0)
    .join(" ")
    .toLowerCase();
}

const ACCESSORY_RE =
  /\b(jelly|silicone?|magsafe|tempered|full glue|privacy glass|screen protect|protector|wallet|flip cover|antishock|popsocket|holder|earphones?|headset|earbuds|tws|charger|carregador|adaptador|wall charg|power bank|usb-c cable|lightning cable|data cable|capa|capas|capinha|funda|covers?|cases?|design cover|soft jelly|pel[ií]cula|3[\s-]*in[\s-]*1|lens complete|camera\s*lens\s*(?:protector|kit|box|complete)|(?:camera|lens)\s*cover)\b/i;

/** Soft protective cases worn on the outside of the phone — always accessories. */
const OUTER_CASE_RE =
  /\b(jelly|soft jelly|silicone?|silicon soft|antishock|flip\s*(cover|case)|design\s*(cover|case)|magsafe\s*(cover|case)|ring\s*(cover|case)|tpu|wallet|phone case|bumper|capa|capinha|funda)\b/i;

/** OEM / replacement rear housing panel (spare part), not a silicone/jelly case. */
function isReplacementBackCoverName(n: string): boolean {
  if (OUTER_CASE_RE.test(n)) return false;
  if (/\b(tempered|protector|full glue|privacy glass|pel[ií]cula)\b/i.test(n)) return false;
  return /\b(back\s*cover|rear\s*cover|battery\s*cover|tampa(\s*traseira)?)\b/i.test(n);
}

/** Internal repair hardware — never an accessory, even if the title starts with a phone model.
 *  Open ``CAMERA LENS`` rings and ``CAMERA LENS PACK`` are Parts; boxed/protector kits are Accessories.
 */
const PART_RE =
  /\b(touch\s*\+|lcd|oled|incell|tft|digitizer|service pack|display assembly|replacement screen|\bscreen\b|battery(?!\s*cover)|front camera|rear camera|back camera|camera module|(?:camera|c[aâ]mara|c[aâ]mera)\s*lens(?:\s*pack)?|charging (flex|port|board)|charge flex|usb flex|dock flex|sim tray|sim reader|housing|chassis|middle frame|sub[\s-]?board|charging coil|power button|volume button|home button|face id|buzzer|ringer|vibrat(?:or|er|ion)|taptic|earpiece|ear[\s-]?speaker|loud[\s-]?speaker|\bspeaker\b|flashlight|flash[\s-]?light|flash (?:flex|lamp)|motherboard|logic board|mainboard|back glass|rear glass|(?:main|volume|power|antenna|fingerprint|finger)\s*flex|\bflex\b|proximity|\bmic\b|microphone|peças?)\b/i;

const AUDIO_ACCESSORY_RE =
  /\b(bluetooth\s*speaker|bt\s*speaker|portable\s*speaker|soundbar|earphones?|headset|earbuds|\btws\b|handsfree|neck earphone)\b/i;

const ACCESSORY_GROUP_RE = /original accessor|\baccessories\b|\bhoco\b|charger|cables?|headphone|power ?bank|\bcards\b/i;
const PART_GROUP_RE = /phone part|peças?|pecas?|spare part/i;
const DEVICE_GROUP_RE = /\b(smartphones?|telem[oó]veis|mobile phones?|cell phones?)\b/i;

const OEM_HOUSING_RE =
  /\b(back\s*cover|rear\s*cover|battery\s*cover)\b[\s+]*((with\s+)?(magnet|wireless\s*flash|\bflash\b)|\+?\s*frame|\bframe\b)/i;

function isOemHousingName(n: string): boolean {
  if (OUTER_CASE_RE.test(n)) return false;
  if (OEM_HOUSING_RE.test(n)) return true;
  if (/\b(back\s*cover|rear\s*cover|battery\s*cover)\b/i.test(n) && /\b(frame|magnet|wireless\s*flash|\bflash\b|housing|chassis)\b/i.test(n)) {
    return true;
  }
  // Plain OEM/replacement back cover (no jelly/silicone/case signals) is a spare part.
  return isReplacementBackCoverName(n);
}

/** Replacement jack module on a phone. A 3.5mm adapter, cable, or earbuds stay accessories. */
function isInternalJackPart(n: string): boolean {
  const jack =
    /\b((head|ear)\s*phones?|audio)\s*jack\b/i.test(n) || /\bjack\s*(flex|connector|module|board)\b/i.test(n);
  if (!jack) return false;
  if (/\b(adapter|adaptor|adaptador|cable|cabo|earbuds?|headset|converter|splitter|dongle)\b/i.test(n)) return false;
  if (
    /\baudio\s*jack\b/i.test(n) &&
    !/\b((head|ear)\s*phones?\s*jack|jack\s*(flex|connector|module|board))\b/i.test(n) &&
    !/\b(iphone|galaxy|samsung|xiaomi|redmi|poco|huawei|honor|oppo|realme|vivo|motorola|nokia|pixel|oneplus|tcl|zte|alcatel|lenovo)\b/i.test(n)
  ) {
    return false;
  }
  return true;
}

/** Match ``camera`` / Portuguese ``câmara`` / ``câmera`` before ``lens``. */
const CAMERA_WORD = String.raw`(?:camera|c[aâ]mara|c[aâ]mera)`;

/** Spare-part ``CAMERA LENS PACK`` (Parts). */
export function isCameraLensPackPart(n: string): boolean {
  if (/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(n)) return false;
  return new RegExp(String.raw`\b${CAMERA_WORD}\s*lens\s*pack\b`, "i").test(n);
}

/** Retail packaging / cover / kit signals (not spare ``CAMERA LENS PACK``). */
const CAMERA_LENS_PACKAGED_RE = new RegExp(
  String.raw`\b(?:` +
    String.raw`3[\s-]*in[\s-]*1|lens\s*complete|${CAMERA_WORD}\s*lens\s*complete|lens\s*protect|protector|` +
    String.raw`${CAMERA_WORD}\s*lens\s*(?:protector|kit|box|packaging)|` +
    String.raw`${CAMERA_WORD}\s*lens\s*(?:with\s*)?(?:box|cover|packaging)|` +
    String.raw`(?:camera|lens)\s*cover|lens\s*box|lens\s*kit|` +
    String.raw`(?:with|in)\s*(?:box|cover|packaging)|boxed|packaging|embalagem` +
    String.raw`)\b`,
  "i",
);

/**
 * Packaged retail camera-lens accessories: 3-in-1 / complete / protector / cover / box kits.
 * Open ``CAMERA LENS`` rings and ``CAMERA LENS PACK`` are Parts — not accessories.
 */
export function isExternalCameraLensProtector(n: string): boolean {
  if (/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(n)) return false;
  if (isCameraLensPackPart(n)) return false;
  const lensToken = String.raw`(?:${CAMERA_WORD}\s*lens|lente\s*c[aâ]mara|lens\s*ring|camera\s*glass|lens\s*glass)`;
  if (!CAMERA_LENS_PACKAGED_RE.test(n)) return false;
  return (
    new RegExp(String.raw`\b${lensToken}\b`, "i").test(n) ||
    /\b(?:camera|lens)\s*cover\b/i.test(n) ||
    /\bprotector\b/i.test(n)
  );
}

/** Open OEM camera lens rings / packs (Parts). Excludes boxed retail kits and protectors. */
export function isOemCameraLensPart(n: string): boolean {
  if (/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(n)) return false;
  if (isExternalCameraLensProtector(n)) return false;
  if (isCameraLensPackPart(n)) return true;
  const lensToken = String.raw`(?:${CAMERA_WORD}\s*lens|lente\s*c[aâ]mara|lens\s*ring|camera\s*glass|lens\s*glass)`;
  return new RegExp(String.raw`\b${lensToken}\b`, "i").test(n);
}

/** Retail blister or box camera lens. Bare glass stays a repair part. */
export function isPackedCameraLensAccessory(p: TaxonomyProduct): boolean {
  const n = p.name || "";
  if (!isOemCameraLensPart(n) && !isCameraLensPackPart(n)) return false;
  if (isExternalCameraLensProtector(n)) return false;
  if ((p.taxonomyTop || "").trim().toLowerCase() === "accessories") return true;
  if (typeof p.id === "number" && PACKED_CAMERA_LENS_IDS.has(p.id)) return true;
  if ((p.images || []).some((img) => isPackedCameraLensImage(img?.src))) return true;
  return false;
}

/** Bare camera lens glass with no retail packaging. */
export function isBareCameraLensPart(p: TaxonomyProduct): boolean {
  const n = p.name || "";
  if (!isOemCameraLensPart(n)) return false;
  return !isPackedCameraLensAccessory(p);
}

function isPartName(n: string): boolean {
  if (isInternalJackPart(n)) return true;
  if (isOemHousingName(n) || isReplacementBackCoverName(n)) return true;
  if (isOemCameraLensPart(n)) return true;
  if (isExternalCameraLensProtector(n)) return false;
  if (/\b(3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*complete)\b/i.test(n)) return false;
  if (OUTER_CASE_RE.test(n)) return false;
  if (/\b(tempered|protector|full glue|privacy glass|pel[ií]cula|magsafe)\b/i.test(n) && !/\b(lcd|oled|flex|housing|battery)\b/i.test(n)) {
    return false;
  }
  // Generic "cover/case" without OEM back-cover wording stays an accessory.
  if (/\b(cover|case|capa|capinha)\b/i.test(n) && !/\b(back glass|rear glass|lcd|oled|housing|flex|frame|magnet|flash|back\s*cover|rear\s*cover|battery\s*cover)\b/i.test(n)) {
    return false;
  }
  if (/\bscreen\b/i.test(n) && /\bprotect/i.test(n)) return false;
  if (/\bpower bank\b/i.test(n)) return false;
  if (AUDIO_ACCESSORY_RE.test(n) && !/\b(ear[\s-]?speaker|earpiece|loud[\s-]?speaker)\b/i.test(n)) return false;
  return PART_RE.test(n) || /\b(housing|chassis)\b/i.test(n) || (/\bframe\b/i.test(n) && !/\b(case|bumper)\b/i.test(n));
}

/**
 * Complete phones / tablets / watches sold as-is (not a spare part or case).
 */
/** Accessory / glass / lens titles that include a phone model name are not finished devices. */
const FINISHED_DEVICE_BLOCK_RE =
  /\b(cover|case|jelly|capa|capinha|funda|tempered|protector|full glue|privacy glass|charger|carregador|cable|cabo|earphone|headset|earbuds|tws|power bank|camera lens|lens complete|lens 3|3[\s-]*in[\s-]*1|(?:cam(?:era)?|c[aâ]mara|c[aâ]mera)\s*lens|back glass|rear glass|housing|digitizer|incell|oled|lcd)\b/i;

export function looksLikeFinishedDevice(name: string, extraHay = ""): boolean {
  const h = `${name} ${extraHay}`.toLowerCase();
  if (isPartName(h) || PART_RE.test(h)) return false;
  if (FINISHED_DEVICE_BLOCK_RE.test(h)) return false;
  if (/\b(sd|microsd|micro-sd|memory card|tf card|pendrive)\b/i.test(h)) return false;
  if (DEVICE_GROUP_RE.test(h) && !PART_GROUP_RE.test(h) && !PART_RE.test(h) && !FINISHED_DEVICE_BLOCK_RE.test(h)) {
    return true;
  }
  if (!/\b(iphone|ipad|apple watch|iwatch|galaxy|pixel|redmi|poco|xiaomi|oppo|realme|huawei|honor|motorola|oneplus|nokia|vivo|alcatel|smartphone|telem[oó]vel|mobile phone|tablet)\b/i.test(h)) {
    return false;
  }
  return !PART_RE.test(h) && !FINISHED_DEVICE_BLOCK_RE.test(h);
}

function isAccessoryName(n: string): boolean {
  if (isOemHousingName(n) || isReplacementBackCoverName(n)) return false;
  if (isPartName(n) && !OUTER_CASE_RE.test(n) && !/\b(magsafe|tempered|protector|full glue|privacy glass|charger|earphones?)\b/i.test(n)) {
    return false;
  }
  if (!ACCESSORY_RE.test(n) && !OUTER_CASE_RE.test(n)) return false;
  if (OUTER_CASE_RE.test(n) || /\b(tempered|protector|full glue|privacy|pel[ií]cula|magsafe|case|capa|capinha)\b/i.test(n)) {
    if (/\b(lcd|oled|incell|digitizer|service pack|flex|ear[\s-]?speaker)\b/i.test(n)) return false;
    return true;
  }
  if (/\b(charging (port|flex|board)|housing|chassis|back glass|rear glass|back\s*cover|rear\s*cover|battery\s*cover|\bflex\b|ear[\s-]?speaker|vibrat)\b/i.test(n)) {
    return false;
  }
  return true;
}

function accessorySub(h: string): AccessoriesSubcategory {
  // Lens colour rings / protectors before finished-device heuristic (titles still contain iPhone/Samsung).
  if (isExternalCameraLensProtector(h)) {
    return "screen-protector";
  }
  if (looksLikeFinishedDevice(h)) return "device";
  if (/\b(tempered|privacy glass|full glue|screen protect|normal glass|curved glass|pel[ií]cula|vidro templado)\b/i.test(h) && !/\b(lcd|oled|digitizer)\b/i.test(h)) {
    return "screen-protector";
  }
  if (OUTER_CASE_RE.test(h)) {
    return "case";
  }
  if (/\b(charger|carregador|adaptador|wall charg|gan charg|pd\s*\d{2,3}w)\b/i.test(h) && !/\bcharging\s*(port|flex|board)\b/i.test(h)) {
    return "charger";
  }
  if (/\b(usb[-\s]*c|lightning|hdmi|micro usb|data cable|charging cable|\bcable\b|\bcabo\b)\b/i.test(h) && !/\bflex\b/i.test(h)) {
    return "cable";
  }
  if (/\b(earphone|headset|earbuds|tws|auscult|handsfree|neck earphone)\b/i.test(h)) {
    return "earphones";
  }
  return "other-accessories";
}

function partSub(h: string): PartsSubcategory {
  if (/\b(touch\s*\+|lcd|oled|incell|digitizer|service pack|display)\b/i.test(h) && !/\b(tempered|protector|full glue)\b/i.test(h)) {
    return "screen";
  }
  if (/\bbattery\b/i.test(h) && !/\b(power bank|battery\s*cover)\b/i.test(h)) return "battery";
  if (/\b(charging (port|flex|board)|charge flex|usb flex)\b/i.test(h)) return "charging-port";
  if (/\b(front camera|rear camera|back camera|camera module)\b/i.test(h) || isOemCameraLensPart(h)) {
    return "camera";
  }
  if (/\b(earpiece|ear[\s-]?speaker|loud[\s-]?speaker|buzzer|ringer|vibrat(?:or|er)|taptic|\bspeaker\b)\b/i.test(h) && !AUDIO_ACCESSORY_RE.test(h)) {
    return "speaker";
  }
  if (/\b(flex|volume flex|power flex|main flex|side button)\b/i.test(h)) return "flex-cable";
  if (
    /\b(housing|chassis)\b/i.test(h) ||
    isOemHousingName(h) ||
    isReplacementBackCoverName(h) ||
    (/\bframe\b/i.test(h) && !/\b(case|bumper)\b/i.test(h))
  ) {
    return "housing";
  }
  return "other-parts";
}

function browseSubFor(category: CatalogTopCategory, subcategory: CatalogSubcategory, h: string): BrowseSubcategory {
  if (category === "parts") {
    if (subcategory === "screen") return "screens";
    if (subcategory === "battery") return "batteries";
    if (subcategory === "charging-port") return "charging-ports";
    if (subcategory === "camera") return "cameras";
    if (subcategory === "housing") return "housing";
    return "small-components";
  }
  if (subcategory === "screen-protector") return "screen-protectors";
  if (subcategory === "case" || subcategory === "back-cover") return "cases";
  if (subcategory === "charger" || subcategory === "cable") return "chargers-cables";
  if (subcategory === "earphones") return "audio";
  if (/\bpower bank\b/i.test(h)) return "power-banks";
  if (/\b(holder|mount|car support)\b/i.test(h)) return "holders";
  return "holders";
}

function typeIdFor(category: CatalogTopCategory, subcategory: CatalogSubcategory, h: string): string {
  if (category === "parts" && (subcategory === "camera" || isOemCameraLensPart(h))) {
    if (isOemCameraLensPart(h)) return "camera-lens";
  }
  if (category === "accessories") {
    if (subcategory === "screen-protector") {
      if (isExternalCameraLensProtector(h)) {
        if (/\b(3[\s-]*in[\s-]*1|lens complete)\b/i.test(h)) return "lens-3in1";
        return "camera-lens-protector";
      }
      if (/\bcurved\b/i.test(h) && /\bfull glue\b/i.test(h)) return "curved-full-glue";
      if (/\bfull glue\b/i.test(h)) return "full-glue";
      if (/\bprivacy\b/i.test(h)) return "privacy";
      return "normal-glass";
    }
    if (subcategory === "case") {
      if (/\bmagsafe\b/i.test(h)) return "magsafe";
      if (/\bjelly|silicone?\b/i.test(h)) return "jelly";
      if (/\bantishock\b/i.test(h)) return "antishock";
      if (/\bflip|wallet\b/i.test(h)) return "flip";
      if (/\bring (cover|case)\b/i.test(h)) return "ring";
      return "design";
    }
    if (subcategory === "charger") return "charger";
    if (subcategory === "cable") return "cable";
    if (subcategory === "earphones") return "earphones";
    if (subcategory === "device") return "phone";
    return "other-accessories";
  }
  if (subcategory === "screen") return "screen";
  if (subcategory === "battery") return "battery";
  if (subcategory === "charging-port") return "charging-flex";
  if (subcategory === "camera") {
    if (/\bfront camera\b/i.test(h)) return "front-cam";
    return "rear-cam";
  }
  if (subcategory === "speaker") return "speaker";
  if (subcategory === "flex-cable") return /\bcharging\b/i.test(h) ? "charging-flex" : "main-flex";
  if (subcategory === "housing") {
    if (/\bback glass|rear glass\b/i.test(h)) return "back-glass";
    if (isReplacementBackCoverName(h) && !/\b(frame|magnet|flash|housing|chassis)\b/i.test(h)) return "back-cover";
    return "housing";
  }
  if (/\bback glass|rear glass\b/i.test(h)) return "back-glass";
  return "other-parts";
}

/**
 * Name-first classification. API `partType` / Phone Parts tags are hints only —
 * jelly/silicone outer cases must never land in Parts; OEM back covers stay Parts.
 */
export function classifyCatalogProduct(p: TaxonomyProduct): CatalogClassification {
  const h = hay(p);
  const issues: string[] = [];
  const group = (p.catalogGroup || "").toLowerCase();
  const apiType = (p.partType || p.specs?.Type || "").trim();

  const n = nameHay(p);
  const accessoryNamed = isAccessoryName(n);
  const partNamed = isPartName(n) && !/\bpower bank\b/i.test(n);
  const finishedDevice = looksLikeFinishedDevice(n, h);

  const apiTop = (p.taxonomyTop || "").trim().toLowerCase();
  let category: CatalogTopCategory;
  if (isPackedCameraLensAccessory(p)) {
    category = "accessories";
  } else if (isOemCameraLensPart(n)) {
    category = "parts";
  } else if (isExternalCameraLensProtector(n)) {
    category = "accessories";
  } else if (accessoryNamed && partNamed) {
    category = /\b(lcd|oled|incell|digitizer|charging (port|flex)|back glass|rear glass|housing|frame|magnet|flash|back\s*cover|rear\s*cover|battery\s*cover)\b/i.test(n) &&
      !OUTER_CASE_RE.test(n)
      ? "parts"
      : "accessories";
  } else if (partNamed && !finishedDevice) category = "parts";
  else if (accessoryNamed) category = "accessories";
  else if (p.partType && isPartName(p.partType)) category = "parts";
  else if (finishedDevice) category = "accessories";
  else if (apiTop === "parts") category = "parts";
  else if (PART_GROUP_RE.test(group) && !finishedDevice) category = "parts";
  else if (ACCESSORY_GROUP_RE.test(group) || DEVICE_GROUP_RE.test(group)) category = "accessories";
  else if (isPartName(h) && !isAccessoryName(h) && !finishedDevice) category = "parts";
  else if (apiTop === "accessories") category = "accessories";
  else category = "accessories";

  const subcategory = category === "parts" ? partSub(h) : accessorySub(h);

  if (!p.catalogGroup && !p.partType && !p.subcategory) {
    issues.push("missing-category");
  }
  if (accessoryNamed && /phone part/i.test(group)) {
    issues.push("invalid-combo:accessory-in-phone-parts");
  }
  if (partNamed && /accessor/i.test(group) && category === "parts") {
    issues.push("invalid-combo:part-in-accessories-group");
  }
  if (category === "parts" && !PART_SUBS.has(subcategory)) issues.push("invalid-subcategory");
  if (category === "accessories" && !ACC_SUBS.has(subcategory)) issues.push("invalid-subcategory");
  if (apiType && /screen|lcd/i.test(apiType) && category === "accessories" && subcategory === "screen-protector") {
    issues.push("api-type-conflict:lcd-vs-glass");
  }

  const storedTop = (p.taxonomyTop || "").trim().toLowerCase();
  const browseTop: TopCategory = storedTop === "tools" ? "tools" : category;
  const browseSub = storedTop === "tools" ? "repair-tools" : browseSubFor(category, subcategory, h);

  return {
    category,
    subcategory,
    browseTop,
    browseSub,
    typeId: typeIdFor(category, subcategory, h),
    issues,
  };
}

export function isRepairPartProduct(p: TaxonomyProduct): boolean {
  return classifyCatalogProduct(p).category === "parts";
}

/** Customer-use add-ons (cases, glass, chargers). Not spare parts and not complete phones. */
export function isCustomerAccessoryProduct(p: TaxonomyProduct): boolean {
  const cls = classifyCatalogProduct(p);
  return cls.category === "accessories" && cls.subcategory !== "device";
}

export function productMatchesSubcategory(p: TaxonomyProduct, subcategory: CatalogSubcategory): boolean {
  return classifyCatalogProduct(p).subcategory === subcategory;
}

export function auditCatalogProduct(p: TaxonomyProduct): CatalogClassification {
  return classifyCatalogProduct(p);
}

export function suggestedTaxonomyFields(p: TaxonomyProduct): {
  category: CatalogTopCategory;
  subcategory: CatalogSubcategory;
  browseTop: TopCategory;
  browseSub: BrowseSubcategory;
} {
  const cls = classifyCatalogProduct(p);
  return { category: cls.category, subcategory: cls.subcategory, browseTop: cls.browseTop, browseSub: cls.browseSub };
}
