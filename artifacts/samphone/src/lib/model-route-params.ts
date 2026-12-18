/**
 * Resolve wouter params for `/model/:brand/:model` and `/model/:brand/:family/:model`.
 * Two-segment URLs put the model slug in `params.model` (not family-only).
 */
export function resolveModelCatalogParams(params: {
  brand?: string;
  family?: string;
  model?: string;
}): { brand: string; family: string; model: string | undefined } {
  const brand = (params.brand || "iphone").trim() || "iphone";
  const model = typeof params.model === "string" && params.model.trim() ? params.model.trim() : undefined;
  const familyRaw =
    typeof params.family === "string" && params.family.trim()
      ? params.family.trim()
      : model || "iphones";
  return { brand, family: familyRaw, model };
}

/** Canonical redirect target for `/brand/:brand/:model` → `/model/...`. */
export function brandModelRedirectPath(brand: string, model: string): string {
  const b = encodeURIComponent(brand.trim());
  const m = encodeURIComponent(model.trim());
  return `/model/${b}/${m}`;
}
