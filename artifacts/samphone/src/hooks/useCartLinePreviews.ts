import { useEffect, useMemo, useRef, useState } from "react";
import { useProductCatalog } from "@/contexts/ProductCatalogContext";
import type { PriceUser } from "@/lib/customer-price";
import {
  buildCartLinePreview,
  buildWooProductMap,
  type CartLinePreview,
  type VatDisplayCountries,
} from "@/lib/cart-line-preview";
import { fetchCloudProductByWcId } from "@/lib/samphone-cloud";
import { parseWooCartKey, type WooProduct } from "@/lib/woocommerce";
import { useVatDisplayCountries } from "@/hooks/useVatDisplayCountries";

/** Cart lines with name, photo, and price, even when the shop list has not loaded that product. */
export function useCartLinePreviews(
  items: Record<string, number>,
  user: PriceUser,
  deliveryOverride?: string | null,
): CartLinePreview[] {
  const { products } = useProductCatalog();
  const vatCountries = useVatDisplayCountries(deliveryOverride);
  const wooById = useMemo(() => buildWooProductMap(products), [products]);
  const [extra, setExtra] = useState<Record<number, WooProduct | null>>({});
  const extraRef = useRef(extra);
  extraRef.current = extra;
  const pendingRef = useRef(new Set<number>());
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const missing: number[] = [];
    for (const [cartKey, qty] of Object.entries(items)) {
      if (qty <= 0) continue;
      const parsed = parseWooCartKey(cartKey);
      if (!parsed) continue;
      if (wooById.has(parsed.id)) continue;
      if (parsed.id in extraRef.current || pendingRef.current.has(parsed.id)) continue;
      missing.push(parsed.id);
    }
    if (!missing.length) return;
    for (const id of missing) pendingRef.current.add(id);
    void Promise.all(
      missing.map(async (id) => {
        try {
          return [id, await fetchCloudProductByWcId(id)] as const;
        } catch {
          return [id, null] as const;
        }
      }),
    ).then((rows) => {
      for (const id of missing) pendingRef.current.delete(id);
      if (!mountedRef.current) return;
      setExtra((prev) => {
        const next = { ...prev };
        for (const [id, product] of rows) next[id] = product;
        return next;
      });
    });
  }, [items, wooById]);

  return useMemo(() => {
    const map = new Map(wooById);
    for (const [id, product] of Object.entries(extra)) {
      if (product) map.set(Number(id), product);
    }
    const countries: VatDisplayCountries = vatCountries;
    return Object.entries(items)
      .filter(([, qty]) => qty > 0)
      .map(([cartKey, qty]) => {
        const line = buildCartLinePreview(cartKey, qty, map, user, countries);
        const parsed = parseWooCartKey(cartKey);
        if (!parsed || map.has(parsed.id) || extra[parsed.id] === null) return line;
        return { ...line, name: "", img: null, unitPrice: null, sku: null, pending: true };
      });
  }, [items, wooById, extra, user, vatCountries]);
}
