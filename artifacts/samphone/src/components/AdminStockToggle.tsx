import { useEffect, useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { isAdminRole } from "@/lib/admin-access";
import { editAdminProduct } from "@/lib/samphone-cloud";
import { cn } from "@/lib/utils";

export default function AdminStockToggle({
  productId,
  inStock,
  stockQuantity = 0,
  className,
  onChanged,
}: {
  productId?: string;
  inStock: boolean;
  stockQuantity?: number;
  className?: string;
  onChanged?: (next: { inStock: boolean; stockQuantity: number }) => void;
}) {
  const { t } = useLang();
  const { user } = useAuth();
  const admin = isAdminRole(user?.role);
  const [on, setOn] = useState(inStock);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setOn(inStock);
  }, [inStock]);

  const inLabel = t("product_in_stock");
  const outLabel = t("pdp_out_of_stock");

  if (!admin || !productId) {
    return (
      <span className={cn("text-[10px] font-semibold uppercase tracking-wide", on ? "text-emerald-700" : "text-amber-700", className)}>
        {on ? inLabel : outLabel}
      </span>
    );
  }

  const choose = async (next: boolean) => {
    if (busy || next === on) return;
    setBusy(true);
    setOn(next);
    // In-stock with no real qty → leave stock unmanaged so buyers can order freely.
    // Exact qty (>1) keeps managed stock. Out-of-stock always zeros qty.
    const keepExact = next && stockQuantity >= 1 && stockQuantity !== 999 && stockQuantity < 9999;
    const qty = next ? (keepExact ? stockQuantity : 0) : 0;
    onChanged?.({ inStock: next, stockQuantity: qty });
    try {
      await editAdminProduct(
        productId,
        keepExact
          ? { in_stock: true, stock_quantity: stockQuantity }
          : next
            ? { in_stock: true }
            : { in_stock: false, stock_quantity: 0 },
      );
    } catch {
      setOn(!next);
      onChanged?.({ inStock: !next, stockQuantity: !next ? Math.max(0, stockQuantity || 0) : 0 });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={cn(
        "admin-seg inline-flex w-fit max-w-full shrink-0 self-start rounded-lg bg-[#EEF1F8] p-0.5",
        className,
      )}
      onClick={(e) => e.stopPropagation()}
      role="group"
      aria-label="Stock status"
    >
      <button
        type="button"
        disabled={busy}
        onClick={() => void choose(true)}
        className={cn(
          "shrink-0 whitespace-nowrap rounded-md px-2 py-1 text-[10px] font-bold uppercase tracking-wide transition-colors disabled:opacity-50",
          on ? "bg-white text-emerald-700 shadow-sm" : "text-neutral-500 hover:text-navy",
        )}
      >
        {inLabel}
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => void choose(false)}
        className={cn(
          "shrink-0 whitespace-nowrap rounded-md px-2 py-1 text-[10px] font-bold uppercase tracking-wide transition-colors disabled:opacity-50",
          !on ? "bg-white text-amber-700 shadow-sm" : "text-neutral-500 hover:text-navy",
        )}
      >
        {outLabel}
      </button>
    </div>
  );
}
