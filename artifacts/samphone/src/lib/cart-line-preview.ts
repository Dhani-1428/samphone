import { hrefForCartKey, resolveCatalogProduct } from "@/data/catalog";
import { colorCartSlug, getPrimaryImageUrl, parseWooCartKey, type WooProduct } from "@/lib/woocommerce";
import { catalogUnitPrice, type PriceUser } from "@/lib/customer-price";
import { toDisplayedCatalogPrice } from "@/lib/vat-display";

export type CartLinePreview = {
  cartKey: string;
  qty: number;
  name: string;
  img: string | null;
  href: string;
  unitPrice: number | null;
  isWoo: boolean;
  productId: string | null;
  minOrderQty?: number;
  dealerOnly?: boolean;
  sku?: string | null;
  variantLabel?: string | null;
  inStock?: boolean;
  /** Product record is still loading, so name, photo, and price are not ready. */
  pending?: boolean;
};

export type VatDisplayCountries = {
  accountCountry?: string | null;
  deliveryCountry?: string | null;
};

export function buildWooProductMap(products: WooProduct[]): Map<number, WooProduct> {
  return new Map(products.map((p) => [p.id, p]));
}

export function buildCartLinePreview(
  cartKey: string,
  qty: number,
  wooById: Map<number, WooProduct>,
  user?: PriceUser,
  vatCountries?: VatDisplayCountries,
): CartLinePreview {
  const href = hrefForCartKey(cartKey);
  const wooKey = parseWooCartKey(cartKey);
  if (wooKey) {
    const w = wooById.get(wooKey.id);
    const swatch = wooKey.colorSlug
      ? w?.colorSwatches?.find((s) => colorCartSlug(s.label) === wooKey.colorSlug)
      : undefined;
    const gross = w ? catalogUnitPrice(w, user) : null;
    const unit = toDisplayedCatalogPrice(gross, w, {
      accountCountry: vatCountries?.accountCountry,
      deliveryCountry: vatCountries?.deliveryCountry,
    });
    return {
      cartKey,
      qty,
      name: w?.name ?? `Product #${wooKey.id}`,
      img: swatch?.image || (w ? getPrimaryImageUrl(w, { size: "thumb" }) : null),
      href,
      unitPrice: unit,
      isWoo: true,
      productId: String(wooKey.id),
      minOrderQty: w?.minOrderQty,
      dealerOnly: w?.dealerOnly,
      sku: w?.sku || null,
      variantLabel: swatch?.label || null,
      inStock: w?.stock_status !== "outofstock",
    };
  }
  const c = resolveCatalogProduct(cartKey);
  return {
    cartKey,
    qty,
    name: c?.name ?? cartKey,
    img: c?.img ?? null,
    href,
    unitPrice: c?.price ?? null,
    isWoo: false,
    productId: null,
  };
}
