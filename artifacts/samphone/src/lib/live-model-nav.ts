import { familiesForBrandSlug, type BrandNavFamily, type BrandNavModel } from "@/data/brand-nav-families";
import type { NavOtherBrand } from "@/data/nav-others";
import { comparePhoneModelLabels, modelIdentityKey, slugifyModelLabel } from "@/lib/model-aliases";
import { stripXiaomiFromRedmiPocoLabel } from "@/lib/nav-model-menu";
import type { NavBrandGroup } from "@/lib/woo-category-nav";
import type { WooCategory } from "@/lib/woocommerce";

/** Part-type categories are not phone models. */
const PART_RE =
  /\b(lcd|oled|incell|tft|battery|batteries|glass|cover|case|cases|cable|cables|charger|chargers|screen|touch|frame|speaker|flex|lens|housing|tempered|magsafe|antishock|hdmi|earphone|earphones|headphone|headphones|headset|adapter|adapters|tools|jelly|wallet|power bank)\b/i;

const TABLET_RE = /\b(ipad|tab|tablet|matepad|mediapad)\b/i;

export type LiveModel = {
  name: string;
  id: number;
  targets: string[];
};

function catalogBrandForModelRoutes(partsSlug: string): string {
  const s = partsSlug.toLowerCase();
  if (s === "iphone-parts") return "iphone";
  if (s === "samsung-parts") return "samsung";
  if (s === "honor-parts") return "honor";
  return s.replace(/-parts$/i, "") || s;
}

/** Nav brand key used to file a Woo category under one shop menu. */
export function navBrandKey(slug: string, label = ""): string {
  const s = slug.toLowerCase();
  const l = label.toLowerCase();
  if (s.startsWith("iphone") || l === "iphone" || l === "apple") return "apple";
  if (s.startsWith("samsung") || l === "samsung") return "samsung";
  if (s.startsWith("xiaomi")) return "xiaomi";
  if (s.startsWith("honor")) return "honor";
  if (s.startsWith("oppo")) return "oppo";
  if (s.startsWith("realme")) return "realme";
  if (s.startsWith("huawei")) return "huawei";
  if (s.startsWith("oneplus") || l.includes("one plus")) return "oneplus";
  if (s.startsWith("motorola")) return "motorola";
  if (s.startsWith("alcatel")) return "alcatel";
  if (s.startsWith("tcl") && !s.includes("tablet")) return "tcl";
  if (s.startsWith("zte")) return "zte";
  if (s.startsWith("vivo")) return "vivo";
  if (s === "tablets" || l === "tablets") return "tablets";
  if (s.startsWith("nokia")) return "nokia";
  if (s.includes("pixel") || s.startsWith("google")) return "google";
  if (s.startsWith("lg")) return "lg";
  return s.replace(/-parts$/, "");
}

function modelBrandKey(name: string, slug = ""): string | null {
  const h = name.toLowerCase();
  const s = slug.toLowerCase();
  // Slug first — PT often names cats "12 mini" with slug iphone-12-mini.
  if (s.startsWith("iphone") || s.includes("iphone-") || s.startsWith("ipad") || s.includes("ipad-")) {
    return "apple";
  }
  if (s.startsWith("samsung") || s.includes("galaxy")) return "samsung";
  if (s.startsWith("xiaomi") || s.includes("redmi") || s.includes("poco")) return "xiaomi";
  if (s.startsWith("honor")) return "honor";
  if (s.startsWith("huawei")) return "huawei";
  if (s.startsWith("oppo")) return "oppo";
  if (s.startsWith("realme")) return "realme";
  if (s.startsWith("vivo")) return "vivo";
  if (s.startsWith("oneplus") || s.includes("one-plus")) return "oneplus";
  if (s.startsWith("motorola") || s.startsWith("moto-")) return "motorola";
  if (s.startsWith("zte") || s.includes("nubia")) return "zte";
  if (s.startsWith("nokia")) return "nokia";
  if (s.startsWith("pixel") || s.startsWith("google")) return "google";
  if (s.startsWith("alcatel")) return "alcatel";
  if (s.startsWith("tcl")) return "tcl";
  if (s.startsWith("lg")) return "lg";

  if (/\b(iphone|i\s*phones?|apple watch)\b/.test(h) || /\bipad\b/.test(h)) return "apple";
  // Bare iPhone generation labels used as category names on PT ("13 PRO MAX", "18").
  if (/^\d{1,2}g?\s*(pro\s*max|pro|plus|mini|air)?$/i.test(h.trim())) return "apple";
  if (/\bhonor\b/.test(h) && !/\bhuawei\b/.test(h)) return "honor";
  if (/\bhuawei\b/.test(h)) return "huawei";
  if (/\b(redmi|poco|xiaomi)\b/.test(h)) return "xiaomi";
  if (/\b(samsung|galaxy)\b/.test(h)) return "samsung";
  if (/\b(motorola|moto)\b/.test(h)) return "motorola";
  if (/\boppo\b/.test(h)) return "oppo";
  if (/\brealme\b/.test(h)) return "realme";
  if (/\bvivo\b/.test(h)) return "vivo";
  if (/\b(oneplus|one plus)\b/.test(h)) return "oneplus";
  if (/\b(zte|nubia)\b/.test(h)) return "zte";
  if (/\bnokia\b/.test(h)) return "nokia";
  if (/\b(pixel|google)\b/.test(h)) return "google";
  if (/\balcatel\b/.test(h)) return "alcatel";
  if (/\btcl\b/.test(h)) return "tcl";
  if (/\blg\b/.test(h)) return "lg";
  return null;
}

function targetsFor(name: string, slug = ""): string[] {
  const out: string[] = [];
  const brand = modelBrandKey(name, slug);
  if (brand) out.push(brand);
  if ((TABLET_RE.test(name) || /ipad/i.test(slug)) && !out.includes("tablets")) out.push("tablets");
  return out;
}

function familyBrandKey(slug: string): string {
  return navBrandKey(slug.replace(/\s+/g, ""), slug);
}

/** Prefer cleaner shop labels when collapsing duplicates. */
function preferModelLabel(a: string, b: string): string {
  const aParen = /\([^)]*\)/.test(a);
  const bParen = /\([^)]*\)/.test(b);
  if (aParen !== bParen) return aParen ? b : a;
  if (a.length !== b.length) return a.length <= b.length ? a : b;
  return a;
}

function dedupeByIdentity<T>(items: T[], labelOf: (item: T) => string): T[] {
  const best = new Map<string, T>();
  for (const item of items) {
    const label = labelOf(item);
    const key = modelIdentityKey(label);
    if (!key) continue;
    const prev = best.get(key);
    if (!prev) {
      best.set(key, item);
      continue;
    }
    const prevLabel = labelOf(prev);
    if (preferModelLabel(prevLabel, label) === label) best.set(key, item);
  }
  return [...best.values()];
}

/** Series column for a live model name inside one brand menu. */
export function pickModelFamily(brand: string, name: string, available: string[]): string | null {
  const h = name.toLowerCase();
  if (TABLET_RE.test(h)) {
    if (/\bipad\b/.test(h)) {
      if (available.includes("ipads")) return "ipads";
      if (available.includes("ipad")) return "ipad";
    }
    if (/\b(samsung|galaxy)\b/.test(h) && available.includes("samsung-tablets")) return "samsung-tablets";
    if (/\b(xiaomi|redmi|poco)\b/.test(h) && available.includes("xiaomi-redmi-tablets")) return "xiaomi-redmi-tablets";
    if (/\b(huawei|honor)\b/.test(h) && available.includes("huawei-tablets")) return "huawei-tablets";
    if (/\btcl\b/.test(h) && available.includes("tcl-tablets")) return "tcl-tablets";
    if (/\blenovo\b/.test(h) && available.includes("lenovo-tablets")) return "lenovo-tablets";
    if (brand === "tablets" && available.length === 1) return available[0];
  }
  const families = familiesForBrandSlug(brand === "apple" ? "apple" : brand);
  const hit = families.find((f) => f.test(h));
  if (hit && available.includes(hit.id)) return hit.id;
  if ((brand === "apple" || brand === "iphone") && /^\d{1,2}/.test(h) && available.includes("iphones")) {
    return "iphones";
  }
  if (!TABLET_RE.test(h) && available.length === 1) return available[0];
  return null;
}

/** "I PHONE 13 PRO MAX" and "13 PRO MAX" become the same shop label as the menu. */
function canonicalIphoneLabel(name: string, slug: string): string {
  let label = name.replace(/\bi\s*phones?\b/gi, "iPhone").replace(/\s+/g, " ").trim();
  if (/^\d/.test(label) && (/^iphone-/i.test(slug) || /^\d{1,2}/.test(label))) {
    label = `iPhone ${label}`;
  }
  if (/^iphone\b/i.test(label)) {
    label = label
      .replace(/\bpro\s*max\b/gi, "Pro Max")
      .replace(/\bpro\b/gi, "Pro")
      .replace(/\bplus\b/gi, "Plus")
      .replace(/\bmini\b/gi, "Mini")
      .replace(/\bair\b/gi, "Air")
      .replace(/\biphone\b/i, "iPhone");
  }
  return label.replace(/\s+/g, " ").trim();
}

/**
 * Every phone model category from the live catalog, including listings with no
 * counted products (iPhone 18 and older iPhone 13 names still belong in the menu).
 */
export function selectLiveModels(categories: WooCategory[]): LiveModel[] {
  const raw: LiveModel[] = [];
  for (const cat of categories) {
    const name = (cat.name || "").trim();
    const slug = (cat.slug || "").trim();
    if (name.length < 2 || name.length > 80) continue;
    if (PART_RE.test(name) || PART_RE.test(slug)) continue;
    if (!/\d/.test(name) && !/\b(air|neo|focus|edge|magic|nord|nubia)\b/i.test(name) && !/\d/.test(slug)) {
      continue;
    }
    const targets = targetsFor(name, slug);
    if (!targets.length) continue;
    const label = targets.includes("apple") ? canonicalIphoneLabel(name, slug) : name;
    raw.push({ name: label, id: Number(cat.id) || 0, targets });
  }
  const deduped = dedupeByIdentity(raw, (m) => m.name);
  deduped.sort((a, b) => b.id - a.id);
  return deduped;
}

/** Outros menu (Alcatel, ZTE, TCL, …) uses its own fixed list, separate from the main brand bar. */
export function otherBrandsWithLiveModels(brands: NavOtherBrand[], categories: WooCategory[]): NavOtherBrand[] {
  const sortModels = (list: NavOtherBrand["models"]) =>
    [...list].sort((a, b) => comparePhoneModelLabels(a.label, b.label));
  if (!categories.length) {
    return brands.map((brand) => ({ ...brand, models: sortModels(dedupeByIdentity(brand.models, (m) => m.label)) }));
  }
  const live = selectLiveModels(categories);
  return brands.map((brand) => {
    const key = navBrandKey(brand.slug, brand.name);
    const kept = brand.models;
    const known = new Set(kept.map((m) => modelIdentityKey(m.label)));
    const extra: NavOtherBrand["models"] = [];
    for (const model of live) {
      if (!model.targets.includes(key)) continue;
      const idKey = modelIdentityKey(model.name);
      if (!idKey || known.has(idKey)) continue;
      known.add(idKey);
      const slug = slugifyModelLabel(model.name);
      extra.push({
        label: model.name,
        href: `/model/${brand.slug}/models/${slug}`,
      });
    }
    return {
      ...brand,
      models: sortModels(dedupeByIdentity([...extra, ...kept], (m) => m.label)),
    };
  });
}

export function mergeLiveModelsIntoGroups(groups: NavBrandGroup[], categories: WooCategory[]): NavBrandGroup[] {
  if (!categories.length) {
    return groups.map((group) => ({
      ...group,
      items: group.items.map((item) =>
        item.children
          ? {
              ...item,
              // Keep curated samphone.pt serial order (do not re-rank).
              children: dedupeByIdentity(item.children, (c) => c.label),
            }
          : item,
      ),
    }));
  }
  const live = selectLiveModels(categories);
  return groups.map((group) => {
    const key = navBrandKey(group.brand.slug, group.brand.label);
    const familySlugs = group.items.filter((item) => (item.children?.length ?? 0) > 0).map((item) => item.slug);
    if (!familySlugs.length) return group;
    const brand = catalogBrandForModelRoutes(group.brand.slug);
    const additions = new Map<string, { label: string; slug: string; href: string }[]>();
    const known = new Set<string>();

    const items = group.items.map((item) => {
      if (!item.children?.length) return item;
      for (const child of item.children) known.add(modelIdentityKey(child.label));
      return item;
    });

    for (const model of live) {
      if (!model.targets.includes(key)) continue;
      const idKey = modelIdentityKey(model.name);
      if (!idKey || known.has(idKey)) continue;
      const family = pickModelFamily(key, model.name, familySlugs);
      if (!family) continue;
      known.add(idKey);
      const slug = slugifyModelLabel(model.name);
      const list = additions.get(family) ?? [];
      list.push({
        label: stripXiaomiFromRedmiPocoLabel(model.name),
        slug,
        href: `/model/${brand}/${family}/${slug}`,
      });
      additions.set(family, list);
    }

    return {
      ...group,
      items: items.map((item) => {
        if (!item.children) return item;
        // Curated children already follow samphone.pt serial — keep order; only append unknowns.
        const extra = additions.get(item.slug) ?? [];
        const curated = dedupeByIdentity(item.children, (c) => c.label);
        if (item.slug === "iphones") {
          // iPhone menu is fixed to the PT list (no live extras interleaved).
          return { ...item, children: curated };
        }
        const curatedKeys = new Set(curated.map((c) => modelIdentityKey(c.label)));
        const extrasOnly = dedupeByIdentity(extra, (c) => c.label).filter(
          (c) => !curatedKeys.has(modelIdentityKey(c.label)),
        );
        extrasOnly.sort((a, b) => comparePhoneModelLabels(a.label, b.label));
        return { ...item, children: [...curated, ...extrasOnly] };
      }),
    };
  });
}

/** Keep brand-page series in sync with live catalog (drop deleted, add new, dedupe). */
export function familiesWithLiveModels(slug: string, categories: WooCategory[]): BrandNavFamily[] {
  const base = familiesForBrandSlug(slug);
  if (!categories.length) {
    return base.map((f) => ({
      ...f,
      models: dedupeByIdentity(f.models, (m) => m.label),
    }));
  }
  if (!base.some((f) => f.models.length > 0)) return base;
  const key = familyBrandKey(slug);
  const live = selectLiveModels(categories).filter((m) => m.targets.includes(key));
  const families = base.map((f) => ({
    ...f,
    models: [...f.models],
  }));
  const available = families.map((f) => f.id);
  const known = new Set<string>();
  for (const family of families) {
    for (const model of family.models) known.add(modelIdentityKey(model.label));
  }
  const extras = new Map<string, BrandNavModel[]>();
  for (const model of live) {
    const idKey = modelIdentityKey(model.name);
    if (!idKey || known.has(idKey)) continue;
    const familyId = pickModelFamily(key, model.name, available);
    if (!familyId) continue;
    const family = families.find((f) => f.id === familyId);
    if (!family || family.models.length === 0) continue;
    known.add(idKey);
    const list = extras.get(familyId) ?? [];
    list.push({
      id: slugifyModelLabel(model.name),
      label: stripXiaomiFromRedmiPocoLabel(model.name),
    });
    extras.set(familyId, list);
  }
  return families.map((family) => {
    const curated = dedupeByIdentity(family.models, (m) => m.label);
    if (family.id === "iphones") {
      // iPhone menu is fixed to the PT list (no live extras interleaved).
      return { ...family, models: curated };
    }
    const extra = extras.get(family.id) ?? [];
    const curatedKeys = new Set(curated.map((m) => modelIdentityKey(m.label)));
    const extrasOnly = dedupeByIdentity(extra, (m) => m.label).filter(
      (m) => !curatedKeys.has(modelIdentityKey(m.label)),
    );
    // Keep curated PT serial; append any brand-new live models after.
    extrasOnly.sort((a, b) => comparePhoneModelLabels(a.label, b.label));
    return { ...family, models: [...curated, ...extrasOnly] };
  });
}
