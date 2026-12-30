/** Woo import placeholders — not counted warehouse quantities. */
export const PLACEHOLDER_STOCK_QTYS = new Set([999, 9999]);

export function isPlaceholderStockQty(qty: unknown): boolean {
  const n = Number(qty);
  return Number.isFinite(n) && PLACEHOLDER_STOCK_QTYS.has(n);
}

export function adminTrackedStockQty(p: Record<string, unknown>): number | null {
  if (p.stock_tracked === false) {
    if (p.stock_quantity == null || p.stock_quantity === "") return null;
  }
  if (p.stock_quantity == null || p.stock_quantity === "") return null;
  const n = Number(p.stock_quantity);
  if (!Number.isFinite(n)) return null;
  if (isPlaceholderStockQty(n)) return null;
  if (p.manage_stock === false && n <= 0) return 0;
  return n;
}

export function adminStockQtyLabel(p: Record<string, unknown>, inStock: boolean): string {
  const qty = adminTrackedStockQty(p);
  if (qty == null) return inStock ? "Not tracked" : "0";
  return String(qty);
}

export function adminStockFormValue(p: Record<string, unknown>): string {
  const qty = adminTrackedStockQty(p);
  return qty == null ? "" : String(qty);
}
