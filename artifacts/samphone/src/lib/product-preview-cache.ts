import { fetchProductById, type WooProduct } from "@/lib/woocommerce";

const memory = new Map<number, WooProduct>();
const inflight = new Map<number, Promise<WooProduct | null>>();

export function rememberWooPreview(product: WooProduct | null | undefined): void {
  if (!product?.id) return;
  memory.set(product.id, product);
}

export function peekRememberedWooPreview(id: number): WooProduct | null {
  return memory.get(id) ?? null;
}

export function prefetchWooProduct(id: number): void {
  if (!Number.isFinite(id) || id <= 0) return;
  if (memory.has(id) || inflight.has(id)) return;
  const run = fetchProductById(id)
    .then((product) => {
      if (product) memory.set(id, product);
      return product;
    })
    .catch(() => null)
    .finally(() => {
      inflight.delete(id);
    });
  inflight.set(id, run);
}
