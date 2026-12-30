import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  fetchCategories,
  WooCommerceFetchError,
  type WooCategory,
  type WooProduct,
} from "@/lib/woocommerce";
import { fetchCloudProductList } from "@/lib/samphone-cloud";
import { hasWooCommerceConfig } from "@/config/woocommerce";
import { useAuth } from "@/contexts/AuthContext";
import { filterCatalogForCustomer, pricingAudience } from "@/lib/customer-price";
import { searchCatalogProducts } from "@/lib/model-search";

/** Bump when product payload shape changes (e.g. gallery normalization for GSMArena viewer). */
const CACHE_KEY = "samphone-products-cache-json-v12-lens-parts";
const CACHE_META_KEY = "samphone-products-cache-meta-v12-lens-parts";
const PER_PAGE = 200;
const CAT_CACHE_KEY = "samphone-woo-categories-cache-v2-cloud";
const CAT_META_KEY = "samphone-woo-categories-meta-v2-cloud";

interface ProductCatalogValue {
  products: WooProduct[];
  categories: WooCategory[];
  loading: boolean;
  error: string | null;
  categoriesError: string | null;
  /** Background pagination still fetching after first page. */
  syncingMore: boolean;
  refreshNow: (opts?: { silent?: boolean; force?: boolean }) => Promise<void>;
  ensureCatalog: (opts?: { silent?: boolean }) => Promise<void>;
  lastUpdated: number | null;
  hasCache: boolean;
  searchProducts: (q: string, limit?: number) => WooProduct[];
}

const DEFAULT_PRODUCT_CATALOG_VALUE: ProductCatalogValue = {
  products: [],
  categories: [],
  loading: false,
  error: null,
  categoriesError: null,
  syncingMore: false,
  refreshNow: async () => {},
  ensureCatalog: async () => {},
  lastUpdated: null,
  hasCache: false,
  searchProducts: () => [],
};

const ProductCatalogContext = createContext<ProductCatalogValue>(DEFAULT_PRODUCT_CATALOG_VALUE);

export function ProductCatalogProvider({ children }: { children: ReactNode }) {
  const { isAuthenticated, user } = useAuth();
  const audience = pricingAudience(user);
  // Personal discounts must never sit in a shared audience cache (other shoppers
  // on the same browser would see that user's prices). Key by email when signed in.
  const catalogCacheAudience = user?.email
    ? `${audience}:${user.email.trim().toLowerCase()}`
    : audience;
  const [products, setProducts] = useState<WooProduct[]>([]);
  const [categories, setCategories] = useState<WooCategory[]>([]);
  /** True until first catalog paint when Woo is configured (avoids empty flash before effect). */
  const [loading, setLoading] = useState(() => hasWooCommerceConfig());
  const [error, setError] = useState<string | null>(null);
  const [categoriesError, setCategoriesError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<number | null>(null);
  const [syncingMore, setSyncingMore] = useState(false);
  const mounted = useRef(true);
  const productsLenRef = useRef(0);
  const fetchAbortRef = useRef<AbortController | null>(null);
  const refreshInflightRef = useRef<Promise<void> | null>(null);

  productsLenRef.current = products.length;

  const readCache = useCallback((): WooProduct[] | null => {
    try {
      const key = `${CACHE_KEY}-${catalogCacheAudience}`;
      const metaKey = `${CACHE_META_KEY}-${catalogCacheAudience}`;
      const raw = sessionStorage.getItem(key) ?? localStorage.getItem(key);
      const metaRaw = sessionStorage.getItem(metaKey) ?? localStorage.getItem(metaKey);
      if (!raw || !metaRaw) return null;
      const meta = JSON.parse(metaRaw) as { at: number };
      const items = JSON.parse(raw) as WooProduct[];
      setLastUpdated(meta.at);
      return Array.isArray(items) ? items : null;
    } catch {
      return null;
    }
  }, [catalogCacheAudience]);

  const writeCache = useCallback((items: WooProduct[]) => {
    const at = Date.now();
    const json = JSON.stringify(items);
    const meta = JSON.stringify({ at });
    const key = `${CACHE_KEY}-${catalogCacheAudience}`;
    const metaKey = `${CACHE_META_KEY}-${catalogCacheAudience}`;
    try {
      sessionStorage.setItem(key, json);
      sessionStorage.setItem(metaKey, meta);
      localStorage.setItem(key, json);
      localStorage.setItem(metaKey, meta);
    } catch {
      /* ignore quota */
    }
    setLastUpdated(at);
  }, [catalogCacheAudience]);

  const readCategoryCache = useCallback((): WooCategory[] | null => {
    try {
      const raw = sessionStorage.getItem(CAT_CACHE_KEY) ?? localStorage.getItem(CAT_CACHE_KEY);
      if (!raw) return null;
      const items = JSON.parse(raw) as WooCategory[];
      return Array.isArray(items) ? items : null;
    } catch {
      return null;
    }
  }, []);

  const writeCategoryCache = useCallback((items: WooCategory[]) => {
    const json = JSON.stringify(items);
    const meta = JSON.stringify({ at: Date.now() });
    try {
      sessionStorage.setItem(CAT_CACHE_KEY, json);
      sessionStorage.setItem(CAT_META_KEY, meta);
      localStorage.setItem(CAT_CACHE_KEY, json);
      localStorage.setItem(CAT_META_KEY, meta);
    } catch {
      /* ignore quota */
    }
  }, []);

  const refreshNow = useCallback(
    (opts?: { silent?: boolean; force?: boolean }): Promise<void> => {
      if (!hasWooCommerceConfig()) return Promise.resolve();
      if (refreshInflightRef.current && opts?.force !== true) return refreshInflightRef.current;

      const run = (async () => {
      const silent = opts?.silent === true;
      const blocking = !silent && productsLenRef.current === 0;

      fetchAbortRef.current?.abort();
      const ac = new AbortController();
      fetchAbortRef.current = ac;

      if (blocking) setLoading(true);
      setError(null);
      setCategoriesError(null);

      let firstBatch: WooProduct[] = [];
      let catalogTotal = 0;
      let firstRaw = 0;
      let firstHasMore = false;

      try {
        const [cr, first] = await Promise.allSettled([
          fetchCategories(),
          fetchCloudProductList({ offset: "0", sort: "date_desc" }, PER_PAGE, undefined, {
            fresh: opts?.force === true,
          }),
        ]);
        if (ac.signal.aborted || !mounted.current) return;

        if (first.status === "fulfilled") {
          firstBatch = first.value.items;
          catalogTotal = first.value.total;
          firstRaw = first.value.rawCount;
          firstHasMore = first.value.hasMore;
          setProducts(firstBatch);
          writeCache(firstBatch);
          setError(null);
        } else {
          // Keep cached products painted — never flash a fetch/network error over a working grid.
          if (productsLenRef.current === 0) {
            const e = first.reason;
            const raw =
              e instanceof WooCommerceFetchError
                ? e.message
                : e instanceof Error
                  ? e.message
                  : "Unknown error";
            const soft =
              /failed to fetch|network|internal server error|temporarily busy|paused after hostinger|load failed/i.test(
                raw,
              )
                ? "Catalog is warming up. Retry in a moment."
                : raw;
            setError(soft);
            setProducts([]);
          } else {
            setError(null);
          }
        }

        if (cr.status === "fulfilled") {
          setCategories(cr.value);
          writeCategoryCache(cr.value);
          setCategoriesError(null);
        } else {
          // Keep last good category list; never surface raw fetch failures.
          setCategoriesError(null);
        }
      } finally {
        if (mounted.current && blocking) setLoading(false);
      }

      const more =
        firstHasMore ||
        (catalogTotal > 0 && firstRaw < catalogTotal) ||
        firstRaw >= PER_PAGE;
      if (ac.signal.aborted || !mounted.current || firstBatch.length === 0 || !more) return;

      setSyncingMore(true);
      try {
        let acc = [...firstBatch];
        const seen = new Set(acc.map((p) => p.id));
        let offset = firstRaw;
        while (!ac.signal.aborted && mounted.current) {
          const page = await fetchCloudProductList({ offset: String(offset), sort: "date_desc" }, PER_PAGE);
          if (ac.signal.aborted || !mounted.current) return;
          if (page.rawCount === 0) break;
          let added = 0;
          for (const p of page.items) {
            if (seen.has(p.id)) continue;
            seen.add(p.id);
            acc.push(p);
            added += 1;
          }
          if (added === 0) break;
          setProducts([...acc]);
          writeCache(acc);
          offset += page.rawCount;
          if (!page.hasMore) break;
          if (catalogTotal > 0 && offset >= catalogTotal) break;
        }
      } finally {
        if (mounted.current) setSyncingMore(false);
      }
      })();
      refreshInflightRef.current = run;
      return run.finally(() => {
        if (refreshInflightRef.current === run) refreshInflightRef.current = null;
      });
    },
    [writeCache, writeCategoryCache, catalogCacheAudience],
  );

  const ensureCatalog = useCallback(
    async (opts?: { silent?: boolean }) => {
      if (!hasWooCommerceConfig()) return;
      if (refreshInflightRef.current) return refreshInflightRef.current;
      if (productsLenRef.current > 0 && opts?.silent !== false) return;
      await refreshNow({ silent: opts?.silent ?? productsLenRef.current > 0 });
    },
    [refreshNow],
  );

  useEffect(() => {
    mounted.current = true;
    const cached = readCache();
    if (cached?.length) {
      setProducts(cached);
      setLoading(false);
    } else if (hasWooCommerceConfig()) {
      setLoading(true);
    } else {
      setLoading(false);
    }
    const catCached = readCategoryCache();
    if (catCached?.length) setCategories(catCached);
    // Paint cached catalog immediately. Delay the full ~16k pagination so listing
    // pages can fetch their own first page without competing with the whole catalog.
    const delayMs = cached?.length ? 1600 : 700;
    const timer = window.setTimeout(() => {
      if (hasWooCommerceConfig()) void ensureCatalog({ silent: Boolean(cached?.length) });
    }, delayMs);
    return () => {
      window.clearTimeout(timer);
      mounted.current = false;
      fetchAbortRef.current?.abort();
    };
  }, [readCache, readCategoryCache, ensureCatalog, isAuthenticated, catalogCacheAudience]);

  const searchProducts = useCallback(
    (q: string, limit = 10): WooProduct[] => {
      const visible = filterCatalogForCustomer(products, user);
      return searchCatalogProducts(q, visible, limit);
    },
    [products, user],
  );

  const visibleProducts = useMemo(() => filterCatalogForCustomer(products, user), [products, user]);
  const hasCache = visibleProducts.length > 0;

  const value = useMemo<ProductCatalogValue>(
    () => ({
      products: visibleProducts,
      categories,
      loading,
      error,
      categoriesError,
      syncingMore,
      refreshNow,
      ensureCatalog,
      lastUpdated,
      hasCache,
      searchProducts,
    }),
    [
      visibleProducts,
      categories,
      loading,
      error,
      categoriesError,
      syncingMore,
      refreshNow,
      ensureCatalog,
      lastUpdated,
      hasCache,
      searchProducts,
    ],
  );

  return <ProductCatalogContext.Provider value={value}>{children}</ProductCatalogContext.Provider>;
}

export function useProductCatalog() {
  return useContext(ProductCatalogContext);
}
