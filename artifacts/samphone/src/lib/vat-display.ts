import { looksLikeFinishedDevice } from "@/lib/catalog-taxonomy";
import { PORTUGAL_VAT_RATE, resolveShippingZone } from "@/lib/shipping-rates";
import type { WooProduct } from "@/lib/woocommerce";

/** Portugal (incl. common aliases) → VAT-included shelf prices. */
export function isPortugalCountry(country: string | null | undefined): boolean {
  return resolveShippingZone(country) === "portugal";
}

/**
 * Shelf/cart prices exclude Portuguese VAT when the shopper's account country
 * is outside Portugal (every page). Portugal account / guests / missing
 * country → VAT included. Delivery address no longer gates this.
 */
export function pricesExcludeVat(opts: {
  accountCountry?: string | null;
  deliveryCountry?: string | null;
}): boolean {
  const account = (opts.accountCountry || "").trim();
  if (!account) return false;
  return !isPortugalCountry(account);
}

/** Finished mobile phones / tablets — keep gross price even when other goods are ex-VAT. */
export function isMobilePhoneProduct(
  product:
    | Pick<WooProduct, "name" | "catalogGroup" | "partType" | "categories" | "subcategory">
    | null
    | undefined,
): boolean {
  if (!product) return false;
  const name = String(product.name || "");
  const group = String(product.catalogGroup || "");
  const cats = (product.categories || [])
    .map((c) => `${c?.name || ""} ${c?.slug || ""}`)
    .join(" ");
  const hay = `${group} ${cats} ${product.partType || ""} ${product.subcategory || ""}`;
  if (looksLikeFinishedDevice(name, hay)) return true;
  if (/\b(smartphones?|telem[oó]veis|mobile phones?|tablets?)\b/i.test(group)) return true;
  if (String(product.subcategory || "").toLowerCase() === "device") return true;
  return false;
}

/** Convert a gross (VAT-included) catalog unit into the amount shown on the shelf. */
export function toDisplayedCatalogPrice(
  grossUnit: number | null | undefined,
  product: Parameters<typeof isMobilePhoneProduct>[0],
  opts: { accountCountry?: string | null; deliveryCountry?: string | null },
): number | null {
  if (grossUnit == null || !Number.isFinite(grossUnit) || !(grossUnit > 0)) {
    return grossUnit == null ? null : grossUnit;
  }
  if (!pricesExcludeVat(opts)) return grossUnit;
  if (isMobilePhoneProduct(product)) return grossUnit;
  return Math.round((grossUnit / (1 + PORTUGAL_VAT_RATE)) * 100) / 100;
}

export function vatShelfNoteKey(opts: {
  accountCountry?: string | null;
  deliveryCountry?: string | null;
}): "pdp_vat_included" | "pdp_vat_excluded" {
  return pricesExcludeVat(opts) ? "pdp_vat_excluded" : "pdp_vat_included";
}
