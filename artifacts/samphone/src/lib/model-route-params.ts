/**
 * Resolve wouter params for `/model/:brand/:model` and `/model/:brand/:family/:model`.
 * Two-segment URLs put the model slug in `params.model` (not family-only).
 *
 * Optional `pathname` recovers brand/model when a stale router build leaves
 * `params.model` undefined on `/model/apple/iphone-17e` (empty catalogue).
 */
export function resolveModelCatalogParams(params: {
  brand?: string;
  family?: string;
  model?: string;
}, pathname?: string): { brand: string; family: string; model: string | undefined } {
  let brand = (params.brand || "").trim();
  let model = typeof params.model === "string" && params.model.trim() ? params.model.trim() : undefined;
  let family =
    typeof params.family === "string" && params.family.trim() ? params.family.trim() : undefined;

  if ((!brand || !model) && pathname) {
    const path = pathname.split(/[?#]/)[0] || "";
    const parts = path.split("/").filter(Boolean);
    const modelIdx = parts.findIndex((p) => p === "model");
    if (modelIdx >= 0) {
      const seg = parts.slice(modelIdx + 1);
      if (seg.length >= 1 && !brand) brand = decodeURIComponent(seg[0] || "").trim();
      if (seg.length === 2 && !model) {
        model = decodeURIComponent(seg[1] || "").trim() || undefined;
      } else if (seg.length >= 3) {
        if (!family) family = decodeURIComponent(seg[1] || "").trim() || undefined;
        if (!model) model = decodeURIComponent(seg[2] || "").trim() || undefined;
      }
    }
  }

  brand = brand || "iphone";
  const familyRaw = family || model || "iphones";
  return { brand, family: familyRaw, model };
}

/** Canonical redirect target for `/brand/:brand/:model` → `/model/...`. */
export function brandModelRedirectPath(brand: string, model: string): string {
  const b = encodeURIComponent(brand.trim());
  const m = encodeURIComponent(model.trim());
  return `/model/${b}/${m}`;
}
