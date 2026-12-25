import { smartphonesColumns } from "@/data/categories";
import {
  APPLE_IPHONE_MODELS,
  APPLE_WATCH_MODELS,
  APPLE_IPAD_MODELS,
} from "@/data/nav-apple";
import {
  SAMSUNG_A_SERIES_MODELS,
  SAMSUNG_S_SERIES_MODELS,
  SAMSUNG_Z_SERIES_MODELS,
  SAMSUNG_M_SERIES_MODELS,
  SAMSUNG_J_SERIES_MODELS,
  SAMSUNG_NOTE_SERIES_MODELS,
  XIAOMI_REDMI_SERIES_MODELS,
  XIAOMI_POCO_SERIES_MODELS,
  XIAOMI_REDMI_NOTE_SERIES_MODELS,
  XIAOMI_MI_SERIES_MODELS,
  OPPO_RENO_SERIES_MODELS,
  OPPO_A_SERIES_MODELS,
  OPPO_F_SERIES_MODELS,
  OPPO_FIND_X_SERIES_MODELS,
  REALME_C_SERIES_MODELS,
  REALME_NUMBER_SERIES_MODELS,
  REALME_NARZO_SERIES_MODELS,
  HUAWEI_P_SERIES_MODELS,
  HUAWEI_Y_SERIES_MODELS,
  HUAWEI_HONOR_SERIES_MODELS,
  HUAWEI_MATE_SERIES_MODELS,
  HUAWEI_NOVA_SERIES_MODELS,
  ONEPLUS_SERIES_MODELS,
  ONEPLUS_NORD_SERIES_MODELS,
  MOTOROLA_G_SERIES_MODELS,
  MOTOROLA_EDGE_SERIES_MODELS,
  MOTOROLA_E_SERIES_MODELS,
  MOTOROLA_ONE_SERIES_MODELS,
  ALCATEL_SERIES_MODELS,
  TCL_SERIES_MODELS,
  ZTE_SERIES_MODELS,
  VIVO_SERIES_MODELS,
  NOKIA_SERIES_MODELS,
  GOOGLE_PIXEL_SERIES_MODELS,
  TABLET_IPADS_MODELS,
  TABLET_TCL_MODELS,
  TABLET_LENOVO_MODELS,
  TABLET_SAMSUNG_MODELS,
  TABLET_XIAOMI_MODELS,
  TABLET_HUAWEI_MODELS,
  LG_SERIES_MODELS,
} from "@/data/nav-brand-models";
import type { NavBrandGroup } from "@/lib/woo-category-nav";

function slugifyModelLabel(label: string): string {
  return label
    .toLowerCase()
    .replace(/[()]/g, " ")
    .replace(/[/+,]/g, " ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .replace(/-{2,}/g, "-");
}

/** Map Woo / nav category slug (e.g. iphone-parts) to :brand segment used by ModelCatalogPage. */
function catalogBrandForModelRoutes(partsSlug: string): string {
  const s = partsSlug.toLowerCase();
  if (s === "iphone-parts") return "iphone";
  if (s === "samsung-parts") return "samsung";
  if (s === "honor-parts") return "honor";
  return s.replace(/-parts$/i, "") || s;
}

function makeFamilyChildren(brandPartsSlug: string, family: string, labels: string[]) {
  const brand = catalogBrandForModelRoutes(brandPartsSlug);
  const isJSeries = family === "j-series";
  // Strip "Xiaomi " for Redmi, Redmi Note, and Poco (Mi keeps the brand prefix).
  const stripPrefix =
    family === "redmi-series" || family === "redmi-note-series" || family === "poco-series"
      ? /^Xiaomi\s+/i
      : family === "honor-series" || family === "nova-series"
        ? /^Huawei\s+/i
        : family === "reno-series" || family === "f-series" || family === "find-x-series"
          ? /^Oppo\s+/i
          : null;
  // Keep samphone.pt menu serial as authored for every family.
  const ordered = [...labels];
  return ordered.map((label) => {
    let display = isJSeries ? label.replace(/(^|[^A-Za-z])j(?=\d)/g, "$1J") : label;
    if (stripPrefix) display = display.replace(stripPrefix, "");
    // Keep "Redmi" before Note in the Xiaomi Note series dropdown.
    const slug = slugifyModelLabel(stripPrefix ? label : display);
    return {
      label: display,
      slug,
      href: `/model/${brand}/${family}/${slug}`,
    };
  });
}

const HONOR_MAGIC_MODELS = [
  "Honor Magic",
  "Honor Magic8 Pro",
  "Honor Magic8 Lite",
  "Honor Magic7 Pro",
  "Honor Magic7 Lite",
  "Honor Magic6 Pro",
  "Honor Magic6 Lite",
  "Honor Magic5 Pro",
  "Honor Magic5 Lite",
  "Honor Magic4 Pro",
  "Honor Magic4 Lite 5G",
  "Honor Magic4 Lite 4G",
  "Honor Magic V5",
  "Honor Magic V3",
];

const HONOR_N_MODELS = [
  "Honor 600 Smart",
  "Honor 600 Lite",
  "Honor 600 Pro",
  "Honor 600",
  "Honor 400 Smart 5G",
  "Honor 400 Smart 4G",
  "Honor 400 Pro",
  "Honor 400 Lite",
  "Honor 400",
  "Honor 200 Pro",
  "Honor 200",
  "Honor 200 Smart",
  "Honor 200 Lite",
  "Honor 90",
  "Honor 90 Smart",
  "Honor 90 Lite",
  "Honor 70",
  "Honor 70 Lite",
  "Honor 50",
  "Honor 50 Lite",
  "Honor 20 Pro",
  "Honor 20",
  "Honor 20 Lite",
  "Honor 10",
  "Honor 10 Lite",
  "Honor 9X Pro",
  "Honor 9X Lite",
  "Honor 9X",
  "Honor 9A",
  "Honor 9",
  "Honor 9 Lite",
  "Honor 8X",
  "Honor 8S",
  "Honor 8A",
  "Honor 8",
  "Honor 8 Lite",
  "Honor 7X",
  "Honor 7S",
  "Honor 6X",
];

const HONOR_X_MODELS = [
  "Honor X",
  "Honor X8b",
  "Honor X8a",
  "Honor X8 5G",
  "Honor X8",
  "Honor X7b",
  "Honor X7a",
  "Honor X7",
  "Honor X6b",
  "Honor X6a",
  "Honor X6",
];

const HONOR_AUTRES_MODELS = [
  "Honor View 20",
  "Honor View 10",
  "Honor Play",
];

const HONOR_PAD_MODELS = TABLET_HUAWEI_MODELS.filter((label) => /honor/i.test(label));


export function buildFallbackBrandGroups(): NavBrandGroup[] {
    const brands = smartphonesColumns.flatMap((col) => col.items);
    return brands.map((b) => {
      const base = b.label.replace(/\s*Parts$/i, "").trim();
      const isIphone = base.toLowerCase() === "iphone";
      return {
        brand: { label: base, slug: b.slug },
            items: isIphone
          ? [
              {
                label: "iPhone",
                slug: "iphones",
                children: makeFamilyChildren(b.slug, "iphones", APPLE_IPHONE_MODELS),
              },
              {
                label: "iPad",
                slug: "ipad",
                children: makeFamilyChildren(b.slug, "ipad", APPLE_IPAD_MODELS),
              },
              {
                label: "Apple Watch",
                slug: "iwatch",
                children: makeFamilyChildren(b.slug, "iwatch", APPLE_WATCH_MODELS),
              },
            ]
          : base.toLowerCase() === "samsung"
            ? [
                {
                  label: "A series",
                  slug: "a-series",
                  children: makeFamilyChildren(b.slug, "a-series", SAMSUNG_A_SERIES_MODELS),
                },
                {
                  label: "S series",
                  slug: "s-series",
                  children: makeFamilyChildren(b.slug, "s-series", SAMSUNG_S_SERIES_MODELS),
                },
                {
                  label: "Z series",
                  slug: "z-series",
                  children: makeFamilyChildren(b.slug, "z-series", SAMSUNG_Z_SERIES_MODELS),
                },
                {
                  label: "M series",
                  slug: "m-series",
                  children: makeFamilyChildren(b.slug, "m-series", SAMSUNG_M_SERIES_MODELS),
                },
                {
                  label: "Note series",
                  slug: "note-series",
                  children: makeFamilyChildren(b.slug, "note-series", SAMSUNG_NOTE_SERIES_MODELS),
                },
                {
                  label: "J Series",
                  slug: "j-series",
                  children: makeFamilyChildren(b.slug, "j-series", SAMSUNG_J_SERIES_MODELS),
                },
                {
                  label: "Samsung Tablets",
                  slug: "samsung-tablets",
                  children: makeFamilyChildren(b.slug, "samsung-tablets", TABLET_SAMSUNG_MODELS),
                },
              ]
          : base.toLowerCase() === "xiaomi"
            ? [
                {
                  label: "Redmi Series",
                  slug: "redmi-series",
                  children: makeFamilyChildren(b.slug, "redmi-series", XIAOMI_REDMI_SERIES_MODELS),
                },
                {
                  label: "Poco Series",
                  slug: "poco-series",
                  children: makeFamilyChildren(b.slug, "poco-series", XIAOMI_POCO_SERIES_MODELS),
                },
                {
                  label: "Redmi Note Series",
                  slug: "redmi-note-series",
                  children: makeFamilyChildren(b.slug, "redmi-note-series", XIAOMI_REDMI_NOTE_SERIES_MODELS),
                },
                {
                  label: "Mi Series",
                  slug: "mi-series",
                  children: makeFamilyChildren(b.slug, "mi-series", XIAOMI_MI_SERIES_MODELS),
                },
                {
                  label: "Xiaomi+Redmi Tablets",
                  slug: "xiaomi-redmi-tablets",
                  children: makeFamilyChildren(b.slug, "xiaomi-redmi-tablets", TABLET_XIAOMI_MODELS),
                },
              ]
          : base.toLowerCase().includes("oppo")
            ? [
                {
                  label: "Reno series",
                  slug: "reno-series",
                  children: makeFamilyChildren(b.slug, "reno-series", OPPO_RENO_SERIES_MODELS),
                },
                {
                  label: "A series",
                  slug: "a-series",
                  children: makeFamilyChildren(b.slug, "a-series", OPPO_A_SERIES_MODELS),
                },
                {
                  label: "F series",
                  slug: "f-series",
                  children: makeFamilyChildren(b.slug, "f-series", OPPO_F_SERIES_MODELS),
                },
                {
                  label: "Find X series",
                  slug: "find-x-series",
                  children: makeFamilyChildren(b.slug, "find-x-series", OPPO_FIND_X_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "realme"
            ? [
                {
                  label: "C series",
                  slug: "c-series",
                  children: makeFamilyChildren(b.slug, "c-series", REALME_C_SERIES_MODELS),
                },
                {
                  label: "Series",
                  slug: "series",
                  children: makeFamilyChildren(b.slug, "series", REALME_NUMBER_SERIES_MODELS),
                },
                {
                  label: "Narzo series",
                  slug: "narzo-series",
                  children: makeFamilyChildren(b.slug, "narzo-series", REALME_NARZO_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "honor"
            ? [
                {
                  label: "Honor Magic",
                  slug: "magic",
                  children: makeFamilyChildren(b.slug, "magic", HONOR_MAGIC_MODELS),
                },
                {
                  label: "Honor N",
                  slug: "n-series",
                  children: makeFamilyChildren(b.slug, "n-series", HONOR_N_MODELS),
                },
                {
                  label: "Honor X",
                  slug: "x-series",
                  children: makeFamilyChildren(b.slug, "x-series", HONOR_X_MODELS),
                },
                {
                  label: "Autres",
                  slug: "autres",
                  children: makeFamilyChildren(b.slug, "autres", HONOR_AUTRES_MODELS),
                },
                {
                  label: "Honor Pad",
                  slug: "honor-pad",
                  children: makeFamilyChildren(b.slug, "honor-pad", HONOR_PAD_MODELS),
                },
              ]
          : base.toLowerCase() === "huawei"
            ? [
                {
                  label: "P series",
                  slug: "p-series",
                  children: makeFamilyChildren(b.slug, "p-series", HUAWEI_P_SERIES_MODELS),
                },
                {
                  label: "Y series",
                  slug: "y-series",
                  children: makeFamilyChildren(b.slug, "y-series", HUAWEI_Y_SERIES_MODELS),
                },
                {
                  label: "Honor series",
                  slug: "honor-series",
                  children: makeFamilyChildren(b.slug, "honor-series", HUAWEI_HONOR_SERIES_MODELS),
                },
                {
                  label: "Mate series",
                  slug: "mate-series",
                  children: makeFamilyChildren(b.slug, "mate-series", HUAWEI_MATE_SERIES_MODELS),
                },
                {
                  label: "Nova series",
                  slug: "nova-series",
                  children: makeFamilyChildren(b.slug, "nova-series", HUAWEI_NOVA_SERIES_MODELS),
                },
                {
                  label: "Huawei Tablets",
                  slug: "huawei-tablets",
                  children: makeFamilyChildren(b.slug, "huawei-tablets", TABLET_HUAWEI_MODELS),
                },
              ]
          : base.toLowerCase() === "one plus" || base.toLowerCase() === "oneplus"
            ? [
                {
                  label: "One Plus series",
                  slug: "oneplus-series",
                  children: makeFamilyChildren(b.slug, "oneplus-series", ONEPLUS_SERIES_MODELS),
                },
                {
                  label: "One Plus Nord series",
                  slug: "oneplus-nord-series",
                  children: makeFamilyChildren(b.slug, "oneplus-nord-series", ONEPLUS_NORD_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "motorola"
            ? [
                {
                  label: "G series",
                  slug: "g-series",
                  children: makeFamilyChildren(b.slug, "g-series", MOTOROLA_G_SERIES_MODELS),
                },
                {
                  label: "Edge series",
                  slug: "edge-series",
                  children: makeFamilyChildren(b.slug, "edge-series", MOTOROLA_EDGE_SERIES_MODELS),
                },
                {
                  label: "E series",
                  slug: "e-series",
                  children: makeFamilyChildren(b.slug, "e-series", MOTOROLA_E_SERIES_MODELS),
                },
                {
                  label: "One series",
                  slug: "one-series",
                  children: makeFamilyChildren(b.slug, "one-series", MOTOROLA_ONE_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "alcatel"
            ? [
                {
                  label: "Alcatel series",
                  slug: "alcatel-series",
                  children: makeFamilyChildren(b.slug, "alcatel-series", ALCATEL_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "tcl"
            ? [
                {
                  label: "TCL series",
                  slug: "tcl-series",
                  children: makeFamilyChildren(b.slug, "tcl-series", TCL_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "zte"
            ? [
                {
                  label: "ZTE series",
                  slug: "zte-series",
                  children: makeFamilyChildren(b.slug, "zte-series", ZTE_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "vivo"
            ? [
                {
                  label: "Vivo",
                  slug: "vivo-series",
                  children: makeFamilyChildren(b.slug, "vivo-series", VIVO_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "tablets"
            ? [
                {
                  label: "I Pads",
                  slug: "ipads",
                  children: makeFamilyChildren(b.slug, "ipads", TABLET_IPADS_MODELS),
                },
                {
                  label: "TCL",
                  slug: "tcl-tablets",
                  children: makeFamilyChildren(b.slug, "tcl-tablets", TABLET_TCL_MODELS),
                },
                {
                  label: "Lenovo",
                  slug: "lenovo-tablets",
                  children: makeFamilyChildren(b.slug, "lenovo-tablets", TABLET_LENOVO_MODELS),
                },
                {
                  label: "Samsung Tablets",
                  slug: "samsung-tablets",
                  children: makeFamilyChildren(b.slug, "samsung-tablets", TABLET_SAMSUNG_MODELS),
                },
                {
                  label: "Xiaomi+Redmi Tablets",
                  slug: "xiaomi-redmi-tablets",
                  children: makeFamilyChildren(b.slug, "xiaomi-redmi-tablets", TABLET_XIAOMI_MODELS),
                },
                {
                  label: "Huawei",
                  slug: "huawei-tablets",
                  children: makeFamilyChildren(b.slug, "huawei-tablets", TABLET_HUAWEI_MODELS),
                },
              ]
          : base.toLowerCase() === "nokia"
            ? [
                {
                  label: "Nokia series",
                  slug: "nokia-series",
                  children: makeFamilyChildren(b.slug, "nokia-series", NOKIA_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "google pixel"
            ? [
                {
                  label: "Google Pixel series",
                  slug: "google-pixel-series",
                  children: makeFamilyChildren(b.slug, "google-pixel-series", GOOGLE_PIXEL_SERIES_MODELS),
                },
              ]
          : base.toLowerCase() === "lg"
            ? [
                {
                  label: "LG",
                  slug: "lg-series",
                  children: makeFamilyChildren(b.slug, "lg-series", LG_SERIES_MODELS),
                },
              ]
          : [
              { label: `${base} Parts`, slug: b.slug },
              { label: `${base} Accessories`, slug: `accessories-${b.slug}` },
              { label: `${base} Chargers`, slug: `chargers-${b.slug}` },
              { label: `${base} Screens`, slug: `screens-${b.slug}` },
            ],
      };
    });

}
