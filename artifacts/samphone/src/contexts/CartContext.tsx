import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

const CART_STORAGE_KEY = "samphone-cart-items-v1";

function loadCartFromStorage(): Record<string, number> {
  try {
    const raw = localStorage.getItem(CART_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const out: Record<string, number> = {};
    for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
      if (typeof k === "string" && k.length > 0) {
        const n = typeof v === "number" ? v : Number(v);
        if (Number.isFinite(n) && n > 0) out[k] = Math.floor(n);
      }
    }
    return out;
  } catch {
    return {};
  }
}

export type CartAddedNotice = {
  cartKey: string;
  nonce: number;
  name?: string;
  img?: string | null;
};

interface CartContextValue {
  items: Record<string, number>;
  getQty: (cartKey: string) => number;
  totalItems: number;
  /** Side cart is shown only when this is true. */
  railVisible: boolean;
  /** When `maxQty` is set (e.g. stock), quantity will not exceed it. */
  increment: (cartKey: string, maxQty?: number) => void;
  decrement: (cartKey: string) => void;
  /** Set an exact quantity. Zero or less removes the line. */
  setQty: (cartKey: string, qty: number, maxQty?: number) => void;
  removeLine: (cartKey: string) => void;
  clearCart: () => void;
  isOpen: boolean;
  openCart: () => void;
  closeCart: () => void;
  setCartOpen: (open: boolean) => void;
  lastAdded: CartAddedNotice | null;
  announceAdded: (notice: { cartKey: string; name?: string; img?: string | null }) => void;
  dismissAdded: () => void;
}

const CartContext =
  (import.meta.hot?.data as { cartContext?: ReturnType<typeof createContext<CartContextValue | null>> } | undefined)
    ?.cartContext ?? createContext<CartContextValue | null>(null);

if (import.meta.hot) {
  import.meta.hot.data.cartContext = CartContext;
}

export function CartProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Record<string, number>>(() =>
    typeof window !== "undefined" ? loadCartFromStorage() : {},
  );
  const [lastAdded, setLastAdded] = useState<CartAddedNotice | null>(null);

  useEffect(() => {
    try {
      if (Object.keys(items).length === 0) {
        localStorage.removeItem(CART_STORAGE_KEY);
      } else {
        localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
      }
    } catch {
      /* ignore quota */
    }
    // Sync to cloud when logged in so abandoned-cart emails fire (website + app share API).
    const t = window.setTimeout(() => {
      void import("@/lib/engagement-sync").then(({ pushCartToCloud }) => pushCartToCloud(items));
    }, 800);
    return () => window.clearTimeout(t);
  }, [items]);

  const increment = useCallback((cartKey: string, maxQty?: number) => {
    setItems((prev) => {
      const cur = prev[cartKey] ?? 0;
      let next = cur + 1;
      if (maxQty != null) next = Math.min(next, maxQty);
      if (next <= 0) {
        const copy = { ...prev };
        delete copy[cartKey];
        return copy;
      }
      return { ...prev, [cartKey]: next };
    });
  }, []);

  const decrement = useCallback((cartKey: string) => {
    setItems((prev) => {
      const q = (prev[cartKey] ?? 0) - 1;
      if (q <= 0) {
        const next = { ...prev };
        delete next[cartKey];
        return next;
      }
      return { ...prev, [cartKey]: q };
    });
  }, []);

  const setQty = useCallback((cartKey: string, qty: number, maxQty?: number) => {
    setItems((prev) => {
      let next = Math.floor(qty);
      if (!Number.isFinite(next)) return prev;
      if (maxQty != null) next = Math.min(next, maxQty);
      if (next <= 0) {
        if (!(cartKey in prev)) return prev;
        const copy = { ...prev };
        delete copy[cartKey];
        return copy;
      }
      if (prev[cartKey] === next) return prev;
      return { ...prev, [cartKey]: next };
    });
  }, []);

  const getQty = useCallback(
    (cartKey: string) => items[cartKey] ?? 0,
    [items],
  );

  const removeLine = useCallback((cartKey: string) => {
    setItems((prev) => {
      if (!(cartKey in prev)) return prev;
      const next = { ...prev };
      delete next[cartKey];
      return next;
    });
  }, []);

  const clearCart = useCallback(() => {
    setItems({});
  }, []);

  const announceAdded = useCallback((notice: { cartKey: string; name?: string; img?: string | null }) => {
    setLastAdded({
      cartKey: notice.cartKey,
      name: notice.name,
      img: notice.img,
      nonce: Date.now(),
    });
  }, []);

  const dismissAdded = useCallback(() => {
    setLastAdded(null);
  }, []);

  const totalItems = useMemo(
    () => Object.values(items).reduce((a, n) => a + n, 0),
    [items],
  );
  /** Side cart stays closed — adding items does not open a rail. */
  const railVisible = false;
  const openCart = useCallback(() => {}, []);
  const closeCart = useCallback(() => {}, []);
  const setCartOpen = useCallback((_open: boolean) => {}, []);

  const value = useMemo(
    () => ({
      items,
      getQty,
      totalItems,
      railVisible,
      increment,
      decrement,
      setQty,
      removeLine,
      clearCart,
      isOpen: railVisible,
      openCart,
      closeCart,
      setCartOpen,
      lastAdded,
      announceAdded,
      dismissAdded,
    }),
    [
      items,
      getQty,
      totalItems,
      railVisible,
      increment,
      decrement,
      setQty,
      removeLine,
      clearCart,
      openCart,
      closeCart,
      setCartOpen,
      lastAdded,
      announceAdded,
      dismissAdded,
    ],
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart() {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used within CartProvider");
  return ctx;
}
