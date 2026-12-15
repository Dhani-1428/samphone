import { type MouseEvent, useEffect, useState } from "react";
import { Link, useLocation } from "wouter";
import { Lock, Minus, Plus, ShoppingBag, ShoppingCart } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { useLang } from "@/contexts/LanguageContext";
import { isAdminUser } from "@/lib/admin-access";
import { hideStoreCart } from "@/lib/storefront-preview";
import { loginHref } from "@/lib/safeRedirect";
import { editAdminProduct } from "@/lib/samphone-cloud";
import { cn } from "@/lib/utils";

type Size = "sm" | "md";

function stepperMax(maxQty?: number, _cartKey?: string): number {
  // Managed catalog qty (< 9999). Unmanaged / missing → free order (no demo inventory hash).
  if (typeof maxQty === "number" && Number.isFinite(maxQty)) {
    if (maxQty <= 0) return 0;
    if (maxQty < 9999) return Math.max(0, Math.floor(maxQty));
    return 9999;
  }
  if (hideStoreCart()) return 0;
  return 9999;
}

/** Number between − and + that can also be typed. */
export function QtyInput({
  value,
  max,
  onCommit,
  className,
}: {
  value: number;
  max: number;
  onCommit: (next: number) => void;
  className?: string;
}) {
  const [draft, setDraft] = useState(String(value));

  useEffect(() => {
    setDraft(String(value));
  }, [value]);

  const commit = () => {
    const parsed = Number.parseInt(draft, 10);
    if (!Number.isFinite(parsed)) {
      setDraft(String(value));
      return;
    }
    const clamped = Math.min(Math.max(0, max), Math.max(0, parsed));
    onCommit(clamped);
    setDraft(String(clamped));
  };

  return (
    <input
      type="text"
      inputMode="numeric"
      pattern="[0-9]*"
      aria-label="Quantity"
      value={draft}
      className={cn(
        "qty-input h-7 w-9 shrink-0 border-0 bg-transparent p-0 text-center text-sm font-bold tabular-nums text-inherit outline-none",
        className,
      )}
      onClick={(e) => e.stopPropagation()}
      onChange={(e) => setDraft(e.target.value.replace(/\D/g, "").slice(0, 4))}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          (e.currentTarget as HTMLInputElement).blur();
        }
      }}
    />
  );
}

/** Quantity − / + . In private preview this shows warehouse stock, not cart 0. */
export function CardQtyStepper({
  cartKey,
  minQty = 1,
  iconOnly = false,
  inStock = true,
  maxQty,
  productId,
}: {
  cartKey: string;
  minQty?: number;
  iconOnly?: boolean;
  inStock?: boolean;
  maxQty?: number;
  productId?: string;
}) {
  const { t } = useLang();
  const { user, authReady } = useAuth();
  const [loc] = useLocation();
  const toLogin = loginHref(loc);
  const admin = isAdminUser(user);
  const { getQty, increment, decrement, setQty } = useCart();
  const qty = getQty(cartKey);
  const preview = hideStoreCart();
  // Wait for session restore so logged-in shoppers are not sent to enter email again.
  const guestMustLogin = !preview && authReady && !user?.email;
  const catalogStock = stepperMax(maxQty, cartKey);
  const [stock, setStock] = useState(catalogStock);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setStock(catalogStock);
  }, [catalogStock]);

  const display = preview ? stock : qty;
  const atMax = preview ? false : qty >= (catalogStock || 9999);
  const showStepper = preview || qty > 0;
  const canEditStock = Boolean(preview && admin && productId);

  const persistStock = async (next: number) => {
    if (!productId || busy) return;
    const prev = stock;
    const clamped = Math.max(0, next);
    setStock(clamped);
    setBusy(true);
    try {
      await editAdminProduct(productId, { stock_quantity: clamped, in_stock: clamped > 0 });
    } catch {
      setStock(prev);
    } finally {
      setBusy(false);
    }
  };

  const addToCart = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (canEditStock) {
      void persistStock(stock + 1);
      return;
    }
    if (preview) return;
    if (guestMustLogin) return;
    if (!inStock || atMax || catalogStock <= 0) return;
    const floor = Math.max(1, minQty);
    const next = qty < floor ? floor : 1;
    for (let i = 0; i < next; i += 1) increment(cartKey, catalogStock || 9999);
  };

  const onMinus = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (canEditStock) {
      void persistStock(stock - 1);
      return;
    }
    if (preview) return;
    decrement(cartKey);
  };

  if (!preview && (!inStock || catalogStock <= 0)) {
    return (
      <span className="shrink-0 text-[10px] font-bold uppercase tracking-wide text-amber-700">
        {t("pdp_out_of_stock")}
      </span>
    );
  }

  if (!preview && !authReady && !user?.email && inStock && catalogStock > 0) {
    return (
      <span
        className={cn(
          "product-card-add inline-flex items-center justify-center opacity-60",
          iconOnly ? "h-7 w-7 shrink-0" : "h-9 min-w-0 flex-1 px-3 text-xs",
        )}
        aria-hidden
      >
        …
      </span>
    );
  }

  if (guestMustLogin && inStock && catalogStock > 0) {
    return (
      <Link
        href={toLogin}
        className={cn(
          "product-card-add flex items-center justify-center transition-colors hover:bg-brand-dark",
          iconOnly ? "h-7 w-7 shrink-0" : "h-9 min-w-0 flex-1 px-3 text-xs gap-1.5",
        )}
        aria-label={t("login_to_buy")}
        onClick={(e) => e.stopPropagation()}
      >
        {iconOnly ? (
          <Lock className="h-4 w-4" strokeWidth={2} />
        ) : (
          <>
            <Lock className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
            <span className="truncate">{t("login_to_buy")}</span>
          </>
        )}
      </Link>
    );
  }

  if (!showStepper) {
    return (
      <button
        type="button"
        className={cn(
          "product-card-add flex items-center justify-center transition-colors hover:bg-brand-dark",
          iconOnly ? "h-7 w-7 shrink-0" : "h-9 min-w-0 flex-1 px-3 text-xs",
        )}
        onClick={addToCart}
        data-testid={`add-cart-${cartKey}`}
        aria-label={t("addToCart")}
      >
        {iconOnly ? (
          <ShoppingBag className="h-4 w-4" strokeWidth={2} />
        ) : (
          <span className="truncate">{t("addToCart")}</span>
        )}
      </button>
    );
  }

  return (
    <div
      className={cn(
        "product-card-add flex items-center",
        iconOnly ? "h-7 w-auto shrink-0" : "h-9 min-w-0 flex-1",
      )}
      onClick={(e) => e.stopPropagation()}
    >
      <button
        type="button"
        className="flex h-7 w-7 shrink-0 items-center justify-center disabled:opacity-40"
        onClick={onMinus}
        disabled={busy || (preview ? !canEditStock || stock <= 0 : qty <= 0)}
        aria-label="Decrease quantity"
      >
        <Minus className="h-4 w-4" strokeWidth={2.4} />
      </button>
      <QtyInput
        value={display}
        max={preview ? 9999 : catalogStock || 9999}
        className="flex-1"
        onCommit={(next) => {
          if (canEditStock) {
            void persistStock(next);
            return;
          }
          if (preview) return;
          setQty(cartKey, next, catalogStock || 9999);
        }}
      />
      <button
        type="button"
        className="flex h-7 w-7 shrink-0 items-center justify-center disabled:opacity-40"
        onClick={addToCart}
        disabled={busy || (preview ? !canEditStock : atMax)}
        aria-label="Increase quantity"
      >
        <Plus className="h-4 w-4" strokeWidth={2.4} />
      </button>
    </div>
  );
}

export default function ProductCartControls({
  cartKey,
  buttonClassName,
  size = "sm",
  variant = "default",
  minQty = 1,
  inStock = true,
  maxQty,
}: {
  cartKey: string;
  buttonClassName?: string;
  size?: Size;
  /**
   * - compact: icon-only add; stepper shows qty between +/- .
   * - icon-stepper: icon-only add; after add, − / qty / + — e.g. Woo cards by price.
   */
  variant?: "default" | "compact" | "icon-stepper";
  minQty?: number;
  preview?: { name?: string; img?: string | null };
  inStock?: boolean;
  maxQty?: number;
}) {
  const { user, authReady } = useAuth();
  const [loc] = useLocation();
  const toLogin = loginHref(loc);
  const { getQty, increment, decrement, setQty } = useCart();
  const { t } = useLang();
  const qty = getQty(cartKey);
  const hideCart = hideStoreCart();
  const maxStock = stepperMax(maxQty, cartKey);
  const floor = Math.max(1, minQty ?? 1);
  const atMax = qty >= maxStock;
  const addToCart = () => {
    if (!inStock || maxStock <= 0) return;
    const next = qty < floor ? floor : 1;
    for (let i = 0; i < next; i += 1) increment(cartKey, maxStock);
  };

  // Preview mode has no cart quantity. Stock still follows the product, same as the card.
  if (!inStock || (!hideCart && maxStock <= 0)) {
    return (
      <span className="px-1 text-[10px] font-bold uppercase tracking-wide text-amber-700">
        {t("pdp_out_of_stock")}
      </span>
    );
  }

  if (!authReady && !user?.email && !hideCart) {
    return (
      <span className="inline-flex h-9 min-w-[2.5rem] items-center justify-center px-2 text-xs text-muted-foreground">
        …
      </span>
    );
  }

  if (!user?.email && !hideCart) {
    if (variant === "compact" || variant === "icon-stepper") {
      return (
        <Link
          href={toLogin}
          className={cn(
            "inline-flex shrink-0 items-center justify-center rounded-lg border-0 text-white transition-colors",
            variant === "icon-stepper" ? "h-9 w-9" : "h-10 w-10",
            "bg-brand shadow-sm hover:bg-brand-dark",
          )}
          aria-label={t("login_to_buy")}
          onClick={(e) => e.stopPropagation()}
        >
          <Lock className={variant === "icon-stepper" ? "w-4 h-4" : "w-5 h-5"} />
        </Link>
      );
    }
    return (
      <Button variant="outline" className={cn("w-full", size === "md" && "h-11")} asChild>
        <Link
          href={toLogin}
          className="inline-flex items-center justify-center gap-2"
          onClick={(e) => e.stopPropagation()}
        >
          <Lock className="w-4 h-4 shrink-0" />
          {t("login_to_buy")}
        </Link>
      </Button>
    );
  }

  const iconBtn =
    variant === "compact"
      ? "h-8 w-8 shrink-0 p-0"
      : variant === "icon-stepper"
        ? "h-9 w-9 shrink-0 p-0"
        : size === "sm"
          ? "h-8 w-8 shrink-0 p-0"
          : "h-10 w-10 shrink-0 p-0";
  const stepper = (
    <div
      className={cn(
        "flex items-center justify-center",
        (variant === "compact" || variant === "icon-stepper") && "w-auto shrink-0 gap-0.5",
        variant !== "compact" && variant !== "icon-stepper" && "w-full",
        variant !== "compact" && variant !== "icon-stepper" && (size === "sm" ? "gap-1" : "gap-2"),
      )}
      onClick={(e) => e.stopPropagation()}
    >
      <Button
        type="button"
        variant="outline"
        size="icon"
        className={cn(iconBtn, buttonClassName)}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          decrement(cartKey);
        }}
        disabled={qty <= 0}
        aria-label="Decrease quantity"
      >
        <Minus className="w-3.5 h-3.5" />
      </Button>
      <QtyInput
        value={qty}
        max={maxStock}
        className={cn(
          variant === "icon-stepper" && "w-8 text-xs",
          variant !== "compact" && variant !== "icon-stepper" && "min-w-0 flex-1",
        )}
        onCommit={(next) => setQty(cartKey, next, maxStock)}
      />
      <Button
        type="button"
        variant="outline"
        size="icon"
        className={cn(iconBtn, buttonClassName)}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          if (!atMax) addToCart();
        }}
        aria-label="Increase quantity"
        disabled={atMax}
      >
        <Plus className="w-3.5 h-3.5" />
      </Button>
    </div>
  );

  if (hideCart || qty > 0) return stepper;

  if (variant === "compact" || variant === "icon-stepper") {
    return (
      <Button
        type="button"
        size="icon"
        className={cn(
          variant === "icon-stepper"
            ? "h-9 w-9 shrink-0 rounded-lg bg-brand text-white shadow-sm hover:bg-brand-dark"
            : "h-10 w-10 shrink-0 rounded-lg bg-primary hover:bg-primary/90 text-primary-foreground shadow-sm",
          buttonClassName,
        )}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          addToCart();
        }}
        aria-label={t("addToCart")}
        data-testid={`add-cart-${cartKey}`}
      >
        <ShoppingBag className={variant === "icon-stepper" ? "w-[18px] h-[18px]" : "w-5 h-5"} />
      </Button>
    );
  }
  return (
    <Button
      type="button"
      size={size === "sm" ? "sm" : "default"}
      className={cn("w-full gap-1.5 bg-primary hover:bg-primary/90 text-primary-foreground", buttonClassName)}
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        addToCart();
      }}
      data-testid={`add-cart-${cartKey}`}
    >
      <ShoppingCart className={size === "sm" ? "w-3 h-3" : "w-4 h-4"} /> {t("addToCart")}
    </Button>
  );
}
