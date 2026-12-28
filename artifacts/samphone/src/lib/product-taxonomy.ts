/** Canonical Parts vs Accessories vs Tools browse taxonomy. Do not use free-text category strings. */
export const TOP_CATEGORIES = ["parts", "accessories", "tools"] as const;
export type TopCategory = (typeof TOP_CATEGORIES)[number];

export const PARTS_SUBCATEGORIES = [
  "screens",
  "batteries",
  "charging-ports",
  "housing",
  "cameras",
  "small-components",
] as const;
export type PartsSubcategory = (typeof PARTS_SUBCATEGORIES)[number];

export const ACCESSORIES_SUBCATEGORIES = [
  "cases",
  "screen-protectors",
  "chargers-cables",
  "audio",
  "holders",
  "power-banks",
] as const;
export type AccessoriesSubcategory = (typeof ACCESSORIES_SUBCATEGORIES)[number];

export const TOOLS_SUBCATEGORIES = ["repair-tools"] as const;
export type ToolsSubcategory = (typeof TOOLS_SUBCATEGORIES)[number];

export type BrowseSubcategory = PartsSubcategory | AccessoriesSubcategory | ToolsSubcategory;

export const TOP_CATEGORY_LABELS: Record<TopCategory, string> = {
  parts: "Parts",
  accessories: "Accessories",
  tools: "Tools",
};

export const SUBCATEGORY_LABELS: Record<BrowseSubcategory, string> = {
  screens: "Screens / Displays",
  batteries: "Batteries",
  "charging-ports": "Charging Ports / Flex Cables",
  housing: "Back Glass / Housing",
  cameras: "Cameras",
  "small-components": "Small components",
  cases: "Cases & Covers",
  "screen-protectors": "Screen Protectors / Tempered Glass",
  "chargers-cables": "Chargers & Cables",
  audio: "Earphones / Audio",
  holders: "Holders & Mounts",
  "power-banks": "Power Banks",
  "repair-tools": "Repair Tools",
};

export function subsForTop(top: TopCategory): readonly BrowseSubcategory[] {
  if (top === "parts") return PARTS_SUBCATEGORIES;
  if (top === "tools") return TOOLS_SUBCATEGORIES;
  return ACCESSORIES_SUBCATEGORIES;
}

export function isTopCategory(v: string | null | undefined): v is TopCategory {
  return v === "parts" || v === "accessories" || v === "tools";
}

export function isBrowseSubcategory(top: TopCategory, sub: string | null | undefined): sub is BrowseSubcategory {
  return Boolean(sub && (subsForTop(top) as readonly string[]).includes(sub));
}

export function validateBrowseTaxonomy(top: string, sub: string): void {
  if (!isTopCategory(top)) throw new Error(`Invalid top-level category: ${top}`);
  if (!isBrowseSubcategory(top, sub)) throw new Error(`Invalid ${top} subcategory: ${sub}`);
}

export function browseHref(top: TopCategory): string {
  if (top === "parts") return "/smartphone";
  if (top === "tools") return "/tools";
  return "/accessories";
}
