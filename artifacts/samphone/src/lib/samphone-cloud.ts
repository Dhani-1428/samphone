import {
  SAMPHONE_API_BASE,
  SAMPHONE_CLOUD_ORIGIN,
  SITE_HOME_BANNERS,
  catalogImageReferrerPolicy,
  getStoredApiJwt,
  normalizeCatalogImageUrl,
  preferOriginalUpload,
  setStoredApiJwt,
} from "@/config/samphone";
import { isBareGenerationAlias, modelAliases, slugifyModelLabel } from "@/lib/model-aliases";
import type { WooCategory, WooProduct } from "@/lib/woocommerce";
import { WooCommerceFetchError, normalizeProductGallery, fillColorSwatchImages } from "@/lib/woocommerce";
import { parseAccountDiscountPercent, parsePersonalPricing, pricingAudience } from "@/lib/customer-price";
import { capitalizeGalaxyJ } from "@/lib/galaxy-j-casing";
import { sortNewest } from "@/lib/woo-product-filters";
import {
  clearNewArrivalsRequestState,
  createNewArrivalsRequestState,
  fetchNewArrivalsShared,
} from "./new-arrivals-request";
import { createRequestCoalescer } from "./request-coalesce";

const productListCoalescer = createRequestCoalescer<{
  items: WooProduct[];
  total: number;
  hasMore: boolean;
  rawCount: number;
}>(5_000);
const categoriesCoalescer = createRequestCoalescer<WooCategory[]>(30_000);
const homeReadCoalescer = createRequestCoalescer<unknown>(15_000);

export { catalogImageReferrerPolicy };

type CloudCategory = {
  wc_id?: number;
  name?: string;
  slug?: string;
  count?: number;
  parent?: number;
};

type CloudProduct = {
  id?: string;
  wc_id?: number;
  slug?: string;
  title?: string;
  name?: string;
  permalink?: string;
  price?: number | string | null;
  regularPrice?: number | string | null;
  salePrice?: number | string | null;
  retailPrice?: number | string | null;
  wholesalePrice?: number | string | null;
  b2c_price?: number | string | null;
  b2b_price?: number | string | null;
  compareAtPrice?: number | string | null;
  dealerOnly?: boolean | string | number | null;
  dealer_only?: boolean | string | number | null;
  moq?: number | string | null;
  minOrderQty?: number | string | null;
  min_order_qty?: number | string | null;
  attributes?: unknown;
  image?: string | null;
  images?: string[] | { src?: string }[];
  sku?: string;
  description?: string;
  categories?: { wc_id?: number; id?: number; name?: string; slug?: string }[];
  category?: string;
  subcategory?: string;
  model?: string;
  brand?: string;
  part_type?: string;
  leaf_category?: string;
  taxonomy_top?: string;
  taxonomy_sub?: string;
  color_variants?: unknown[];
  variants?: unknown[];
  in_stock?: boolean;
  on_sale?: boolean;
  created_at?: string;
  createdAt?: string;
  date_created?: string;
  new_arrival?: boolean;
  specs?: Record<string, string>;
  rating?: number;
  reviews?: number;
  stock_quantity?: number;
};

type ListEnvelope<T> = { items?: T[]; total?: number; has_more?: boolean };

function formatFastApiError(text: string, status: number): string {
  const trimmed = text.trim();
  if (status === 429) return "Too many attempts. Please wait a minute and try again.";
  if (status === 502 || status === 503 || status === 504) {
    return "Service is temporarily busy. Please try again in a moment.";
  }
  if (status >= 500 || /^internal server error$/i.test(trimmed)) {
    return "Something went wrong on the server. Please try again.";
  }
  if (/^<!doctype html/i.test(trimmed) || /^<html/i.test(trimmed)) {
    return "The account service is temporarily unavailable. Please try again.";
  }
  try {
    const parsed = JSON.parse(trimmed) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail.trim()) {
      const d = parsed.detail.trim();
      if (/paused after hostinger|max_connections_per_hour|temporarily busy/i.test(d)) {
        return "Service is temporarily busy. Please try again in a moment.";
      }
      return d;
    }
    if (Array.isArray(parsed.detail)) {
      return parsed.detail
        .map((row) => {
          if (typeof row === "string") return row;
          if (row && typeof row === "object" && "msg" in row) return String((row as { msg: unknown }).msg);
          return "";
        })
        .filter(Boolean)
        .join("; ");
    }
  } catch {
    /* not JSON */
  }
  if (/failed to fetch|networkrequestfailed|load failed|network error/i.test(trimmed)) {
    return "Network hiccup. Please try again.";
  }
  return trimmed || `Request failed with status ${status}`;
}

function looksLikeHtml(text: string): boolean {
  const t = text.trim();
  return /^<!doctype html/i.test(t) || /^<html/i.test(t);
}

function isPublicAuthPath(path: string): boolean {
  const p = path.split("?")[0];
  return (
    p === "/auth/login" ||
    p === "/auth/register" ||
    p === "/auth/admin-login" ||
    p === "/auth/mfa/setup" ||
    p === "/auth/mfa/verify" ||
    p === "/auth/verify-email" ||
    p === "/auth/resend-verification" ||
    p === "/auth/password-reset/request" ||
    p === "/auth/password-reset/verify" ||
    p === "/auth/password-reset/confirm" ||
    p === "/orders/track" ||
    p === "/contact" ||
    p === "/newsletter" ||
    p.startsWith("/leads/") ||
    p === "/translate" ||
    p === "/payments/qr/intent" ||
    p.startsWith("/payments/qr/") ||
    p === "/payments/stripe/config"
  );
}

/** Paths that stay anonymous even when a JWT is stored (no user-specific payload). */
function isAnonymousCatalogPath(path: string): boolean {
  const p = path.split("?")[0];
  return p === "/categories" || p === "/banners" || p === "/brands" || p === "/health";
}

function cloudRequestUrls(path: string): string[] {
  const suffix = path.startsWith("/") ? path : `/${path}`;
  const primary = path.startsWith("http") ? path : `${SAMPHONE_API_BASE}${suffix}`;
  const absolute = `${SAMPHONE_CLOUD_ORIGIN}/api${suffix}`;
  if (primary === absolute) return [primary];
  // Auth reads/writes are same-origin via /cloud-api. Skipping the absolute
  // /api fallback avoids CORS preflight doubling that trips nginx auth limits.
  const bare = suffix.split("?")[0];
  if (bare === "/auth/me" || bare.startsWith("/auth/")) return [primary];
  return [primary, absolute];
}

const CLOUD_FETCH_TIMEOUT_MS = 20_000;

async function fetchWithTimeout(url: string, init: RequestInit, ms = CLOUD_FETCH_TIMEOUT_MS): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  if (init.signal) {
    if (init.signal.aborted) ctrl.abort();
    else init.signal.addEventListener("abort", () => ctrl.abort(), { once: true });
  }
  try {
    return await fetch(url, { ...init, signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function cloudFetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  const existingAuth = (headers.get("Authorization") || "").trim();
  if (!existingAuth || /^Bearer\s*$/i.test(existingAuth)) {
    headers.delete("Authorization");
  }
  const jwt = getStoredApiJwt();
  // Always send JWT on product catalog calls so approved B2B get wholesale-sanitized prices.
  // (Previously catalog paths skipped auth and always returned guest/retail prices.)
  if (jwt && !headers.has("Authorization") && !isPublicAuthPath(path) && !isAnonymousCatalogPath(path)) {
    headers.set("Authorization", `Bearer ${jwt}`);
  }
  const urls = cloudRequestUrls(path);
  let lastError: WooCommerceFetchError | null = null;
  // A guest list is cached as public. Reuse it for an admin and both card
  // prices become the shelf price, because wholesale was stripped.
  const requestInit: RequestInit = {
    ...init,
    headers,
    cache: headers.has("Authorization") ? "no-store" : init?.cache,
  };
  for (let i = 0; i < urls.length; i += 1) {
    const url = urls[i];
    let res: Response;
    try {
      res = await fetchWithTimeout(url, requestInit);
    } catch {
      lastError = new WooCommerceFetchError(`Network request failed: ${url.split("?")[0]}`);
      if (i === 0) {
        await new Promise((r) => setTimeout(r, 350));
        try {
          res = await fetchWithTimeout(url, requestInit);
        } catch {
          continue;
        }
      } else {
        continue;
      }
    }
    const text = await res.text().catch(() => "");
    const html = looksLikeHtml(text);
    const canRetry = i < urls.length - 1 && (html || res.status === 404 || res.status >= 502);
    if (!res.ok) {
      lastError = new WooCommerceFetchError(formatFastApiError(text, res.status), res.status);
      if (canRetry) continue;
      throw lastError;
    }
    if (html) {
      lastError = new WooCommerceFetchError("Unexpected response from the server. Please try again.");
      if (canRetry) continue;
      throw lastError;
    }
    try {
      return JSON.parse(text) as T;
    } catch {
      lastError = new WooCommerceFetchError("Could not read the server response. Please try again.");
      if (canRetry) continue;
      throw lastError;
    }
  }
  throw lastError ?? new WooCommerceFetchError("Network request failed.");
}

function money(v: number | string | null | undefined): string {
  if (v == null || v === "") return "";
  const n = typeof v === "number" ? v : Number.parseFloat(String(v));
  if (!Number.isFinite(n) || n <= 0) return "";
  return String(n);
}

function truthyFlag(v: unknown): boolean {
  if (v === true || v === 1) return true;
  if (typeof v === "string") return /^(1|true|yes|dealer)$/i.test(v.trim());
  return false;
}

function positiveInt(v: unknown): number | undefined {
  const n = typeof v === "number" ? v : Number.parseFloat(String(v ?? ""));
  if (!Number.isFinite(n) || n <= 1) return undefined;
  return Math.floor(n);
}

function dealerFields(p: CloudProduct): { dealerOnly?: boolean; minOrderQty?: number } {
  const specs = p.specs && typeof p.specs === "object" ? p.specs : {};
  // Explicit flags only — never scan the whole payload (false positives emptied model pages).
  const dealerOnly =
    truthyFlag(p.dealerOnly) ||
    truthyFlag(p.dealer_only) ||
    truthyFlag(specs.dealerOnly) ||
    truthyFlag(specs.dealer_only) ||
    truthyFlag(specs["Dealer only"]);
  const minOrderQty =
    positiveInt(p.moq) ||
    positiveInt(p.minOrderQty) ||
    positiveInt(p.min_order_qty) ||
    positiveInt(specs.MOQ) ||
    positiveInt(specs.moq) ||
    positiveInt(specs.min_order_qty);
  return {
    dealerOnly: dealerOnly || undefined,
    minOrderQty,
  };
}

function imageList(p: CloudProduct): WooProduct["images"] {
  const raw: string[] = [];
  if (Array.isArray(p.images)) {
    for (const img of p.images) {
      if (typeof img === "string") raw.push(img);
      else if (img && typeof img.src === "string") raw.push(img.src);
    }
  }
  if (typeof p.image === "string") raw.unshift(p.image);
  if (Array.isArray(p.color_variants)) {
    for (const row of p.color_variants) {
      if (row && typeof row === "object" && typeof (row as { image?: string }).image === "string") {
        raw.push((row as { image: string }).image);
      }
    }
  }
  const out: WooProduct["images"] = [];
  const seen = new Set<string>();
  let i = 0;
  for (const src of raw) {
    const n = normalizeCatalogImageUrl(src);
    if (!n || seen.has(n)) continue;
    seen.add(n);
    out.push({ id: i++, src: n, name: "", alt: p.title || p.name || "" });
  }
  // Placeholder-only / missing images → empty list; WooProductCard renders SVG fallback.
  // Do not drop the product from model membership for lacking a real photo.
  return out;
}

function parsePositiveInt(v: unknown): number {
  const n = typeof v === "number" ? v : Number.parseInt(String(v ?? "").trim(), 10);
  return Number.isFinite(n) && n > 0 ? n : 0;
}

function isoDate(v: unknown): string | undefined {
  if (v == null || v === "") return undefined;
  if (typeof v === "string") {
    const s = v.trim();
    return s && !s.startsWith("0000") ? s : undefined;
  }
  if (typeof v === "number" && Number.isFinite(v)) {
    const d = new Date(v);
    return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
  }
  return undefined;
}

export function mapCloudProduct(p: CloudProduct): WooProduct | null {
  const wcId = parsePositiveInt(p.wc_id);
  const uuid = typeof p.id === "string" ? p.id : "";
  if (!wcId && !uuid) return null;
  const cats = Array.isArray(p.categories)
    ? p.categories.map((c) => ({
        id: parsePositiveInt(c.wc_id) || parsePositiveInt(c.id),
        name: c.name || p.category || p.brand || "",
        slug: c.slug || "",
      }))
    : p.category
      ? [{ id: 0, name: p.category, slug: "" }]
      : [];
  const wholesale = money(p.wholesalePrice) || money(p.b2b_price);
  const retail = money(p.retailPrice) || money(p.b2c_price);
  // Prefer wholesale when the API exposed it (approved B2B). Do not let a leftover
  // retail field win over wholesale on dual-price / partially cached rows.
  const price = wholesale || retail || money(p.price);
  const extras = dealerFields(p);
  const rawName = p.title || p.name || "";
  const rawModel = typeof p.model === "string" && p.model.trim() ? p.model.trim() : undefined;
  return normalizeProductGallery({
    id: wcId || Math.abs(hashString(uuid)),
    cloudId: uuid || undefined,
    name: capitalizeGalaxyJ(rawName),
    slug: p.slug || "",
    permalink: p.permalink || "",
    price,
    regular_price: wholesale || price,
    sale_price: money(p.salePrice),
    retailPrice: retail || undefined,
    wholesalePrice: wholesale || undefined,
    compareAtPrice: money(p.compareAtPrice) || undefined,
    dealerOnly: extras.dealerOnly,
    minOrderQty: extras.minOrderQty,
    categories: cats,
    images: imageList(p),
    sku: p.sku,
    description: p.description,
    date_created: isoDate(p.created_at || p.createdAt || p.date_created),
    on_sale: Boolean(money(p.compareAtPrice)),
    stock_status: p.in_stock === false ? "outofstock" : "instock",
    stock_quantity: typeof p.stock_quantity === "number" && Number.isFinite(p.stock_quantity) ? p.stock_quantity : undefined,
    specs: p.specs && typeof p.specs === "object" ? p.specs : undefined,
    attributes: mapCloudAttributes(p.attributes),
    colorVariants: colorNames(p.color_variants),
    colorSwatches: fillColorSwatchImages(parseColorSwatches(p.color_variants), imageList(p)),
    brand: p.brand,
    partType: (p.part_type || p.leaf_category || p.specs?.Type || "").trim() || undefined,
    rating: typeof p.rating === "number" ? p.rating : undefined,
    reviewCount: typeof p.reviews === "number" ? p.reviews : undefined,
    catalogGroup: typeof p.category === "string" ? p.category : undefined,
    taxonomyTop: typeof p.taxonomy_top === "string" ? p.taxonomy_top : undefined,
    taxonomySub: typeof p.taxonomy_sub === "string" ? p.taxonomy_sub : undefined,
    subcategory: typeof p.subcategory === "string" ? p.subcategory : undefined,
    modelLabel: rawModel ? capitalizeGalaxyJ(rawModel) : undefined,
    newArrival: Boolean(p.new_arrival),
  });
}

function mapCloudAttributes(raw: unknown): WooProduct["attributes"] {
  if (!Array.isArray(raw) || raw.length === 0) return undefined;
  const out: NonNullable<WooProduct["attributes"]> = [];
  for (const row of raw) {
    if (!row || typeof row !== "object") continue;
    const o = row as {
      id?: number | string;
      name?: string;
      slug?: string;
      options?: unknown;
      visible?: boolean;
      variation?: boolean;
      position?: number;
    };
    const name = typeof o.name === "string" ? o.name.trim() : "";
    const options = Array.isArray(o.options)
      ? o.options.map((x) => String(x).trim()).filter(Boolean)
      : [];
    if (!name && options.length === 0) continue;
    out.push({
      id: typeof o.id === "number" && Number.isFinite(o.id) ? o.id : 0,
      name: name || o.slug || "Attribute",
      slug: typeof o.slug === "string" ? o.slug : undefined,
      options,
      visible: o.visible,
      variation: o.variation,
      position: typeof o.position === "number" ? o.position : undefined,
    });
  }
  return out.length ? out : undefined;
}

function parseColorSwatches(raw: unknown): WooProduct["colorSwatches"] {
  if (!Array.isArray(raw) || raw.length === 0) return undefined;
  const out: NonNullable<WooProduct["colorSwatches"]> = [];
  const seen = new Set<string>();
  for (const row of raw) {
    if (typeof row === "string" && row.trim()) {
      const label = row.trim();
      const key = label.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({ label, hex: hexFromLabel(label), image: null });
      continue;
    }
    if (!row || typeof row !== "object") continue;
    const o = row as {
      label?: string;
      name?: string;
      color?: string;
      title?: string;
      image?: string;
      src?: string;
      url?: string;
      img?: string;
    };
    const label = (o.label || o.name || o.title || o.color || "").trim();
    if (!label) continue;
    const key = label.toLowerCase();
    const hex = /^#?[0-9a-f]{3,8}$/i.test(o.color || "")
      ? o.color!.startsWith("#")
        ? o.color!
        : `#${o.color}`
      : hexFromLabel(label);
    const image = normalizeCatalogImageUrl(o.image || o.src || o.url || o.img) || o.image || o.src || o.url || o.img || null;
    const normalizedImage = typeof image === "string" && image.trim() ? (normalizeCatalogImageUrl(image) || image) : null;
    const existing = out.find((s) => s.label.toLowerCase() === key);
    if (existing) {
      if (!existing.image && normalizedImage) existing.image = normalizedImage;
      continue;
    }
    seen.add(key);
    out.push({ label, hex, image: normalizedImage });
  }
  return out.length ? out : undefined;
}

function hexFromLabel(label: string): string {
  const n = label.toLowerCase();
  if (/\b(black|blk)\b/.test(n)) return "#1a1a1a";
  if (/\b(white|wht)\b/.test(n)) return "#f5f5f5";
  if (/\bred\b/.test(n)) return "#e53935";
  if (/\b(pink|pnk)\b/.test(n)) return "#f48fb1";
  if (/\b(blue|blu)\b/.test(n)) return "#2196f3";
  if (/\b(green|grn|pista)\b/.test(n) || /sea\s*green/.test(n)) return "#4caf50";
  if (/\byellow\b/.test(n)) return "#fdd835";
  if (/\b(purple|lavender)\b/.test(n)) return "#9c27b0";
  if (/\bmagenta\b/.test(n)) return "#4c2a4a";
  if (/\b(transparent|clear)\b/.test(n)) return "#e8e8e8";
  if (/\bgold\b/.test(n)) return "#d4af37";
  if (/\bsilver\b/.test(n)) return "#c0c0c0";
  if (/\borange\b/.test(n)) return "#fb8c00";
  if (/\bbrown\b/.test(n)) return "#6d4c41";
  if (/\b(grey|gray)\b/.test(n)) return "#9e9e9e";
  return "#9ca3af";
}

function colorNames(raw: unknown): string[] | undefined {
  return parseColorSwatches(raw)?.map((s) => s.label);
}

function hashString(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return h === 0 ? 1 : h;
}

function normalizeTitleKey(name: string): string {
  return String(name || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");
}

function mapItems(raw: unknown): WooProduct[] {
  const items = Array.isArray(raw)
    ? raw
    : raw && typeof raw === "object" && Array.isArray((raw as ListEnvelope<CloudProduct>).items)
      ? (raw as ListEnvelope<CloudProduct>).items!
      : [];
  const out: WooProduct[] = [];
  const seen = new Set<string>();
  const seenTitle = new Set<string>();
  for (const row of items) {
    const p = mapCloudProduct(row as CloudProduct);
    if (!p) continue;
    const key = p.cloudId || `wc:${p.id}:${p.slug || p.name}`;
    if (seen.has(key)) continue;
    const titleKey = normalizeTitleKey(p.name || "");
    if (titleKey && seenTitle.has(titleKey)) continue;
    seen.add(key);
    if (titleKey) seenTitle.add(titleKey);
    out.push(p);
  }
  return out;
}

export async function fetchCloudProductsPage(offset: number, limit = 100): Promise<WooProduct[]> {
  const page = await fetchCloudProductList({ offset: String(Math.max(0, offset)) }, limit);
  return page.items;
}

/** Shared in-flight + short TTL cache so dual Navbar SmartSearch mounts share one request. */
const newArrivalsRequestState = createNewArrivalsRequestState<WooProduct>();

export function clearNewArrivalsClientCache(): void {
  clearNewArrivalsRequestState(newArrivalsRequestState);
}

export async function fetchCloudNewArrivals(limit = 200): Promise<WooProduct[]> {
  /** Newest accessories/tools/cards auto; parts only when admin marks New. */
  try {
    return await fetchNewArrivalsShared(newArrivalsRequestState, limit, async (want) => {
      const items = mapItems(
        await cloudFetchJson<ListEnvelope<CloudProduct>>(`/new-arrivals?limit=${want}`),
      );
      return sortNewest(items).slice(0, want);
    }, getStoredApiJwt() ? "auth" : "guest");
  } catch {
    // Allow a later caller to retry after a failed attempt (no sticky empty cache).
    return [];
  }
}

function catalogAudienceKey(): string {
  return getStoredApiJwt() ? "auth" : "guest";
}

function takeGuestPrefetch(key: "rails" | "banners" | "featured"): Promise<unknown> | null {
  if (typeof window === "undefined" || getStoredApiJwt()) return null;
  const bag = window.__SAMPHONE_PREFETCH__;
  const pending = bag?.[key];
  if (!bag || !pending) return null;
  return pending;
}

async function readGuestPrefetch(key: "rails" | "banners" | "featured"): Promise<unknown | null> {
  const pending = takeGuestPrefetch(key);
  if (!pending) return null;
  try {
    const value = await pending;
    return value && typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

export async function fetchCloudFeatured(limit = 24): Promise<WooProduct[]> {
  const cached = await homeReadCoalescer.run(`featured:${catalogAudienceKey()}:${limit}`, async () => {
    try {
      let data: ListEnvelope<CloudProduct> | null = null;
      if (limit === 18) {
        const prefetched = await readGuestPrefetch("featured");
        if (prefetched && typeof prefetched === "object") data = prefetched as ListEnvelope<CloudProduct>;
      }
      if (!data) data = await cloudFetchJson<ListEnvelope<CloudProduct>>(`/featured?limit=${limit}`);
      const items = mapItems(data);
      if (items.length) return items;
    } catch {
      /* /products still has the catalog when this route is 503 */
    }
    const page = await fetchCloudProductList({ best_seller: "true" }, limit);
    return page.items;
  });
  return cached as WooProduct[];
}

export async function fetchCloudHomeSeed(limit = 24): Promise<WooProduct[]> {
  const [featured, news, rails] = await Promise.allSettled([
    cloudFetchJson<ListEnvelope<CloudProduct>>(`/featured?limit=${limit}`),
    cloudFetchJson<ListEnvelope<CloudProduct>>(`/new-arrivals?limit=${limit}`),
    cloudFetchJson<{ best?: CloudProduct[]; items?: CloudProduct[] }>(`/home-rails?part=all&limit=${limit}`),
  ]);
  const bag: CloudProduct[] = [];
  if (featured.status === "fulfilled") bag.push(...(featured.value.items ?? []));
  if (news.status === "fulfilled") bag.push(...(news.value.items ?? []));
  if (rails.status === "fulfilled") {
    const r = rails.value;
    if (Array.isArray(r.best)) bag.push(...r.best);
    if (Array.isArray(r.items)) bag.push(...r.items);
    for (const v of Object.values(r)) {
      if (Array.isArray(v)) bag.push(...(v as CloudProduct[]));
    }
  }
  return mapItems(bag);
}

export async function fetchCloudCategories(): Promise<WooCategory[]> {
  return categoriesCoalescer.run("categories", async () => {
  const data = await cloudFetchJson<ListEnvelope<CloudCategory>>("/categories");
  const items = data.items ?? [];
  return items
    .filter((c) => typeof c.wc_id === "number")
    .map((c) => ({
      id: c.wc_id as number,
      name: c.name || "",
      slug: c.slug || "",
      parent: typeof c.parent === "number" ? c.parent : 0,
      count: typeof c.count === "number" ? c.count : 0,
    }));
  });
}


type CloudModelRow = { name: string; slug: string; brand: string };

function parseCloudModelRows(data: unknown): CloudModelRow[] {
  const rows = Array.isArray(data) ? data : Array.isArray((data as { items?: unknown })?.items) ? (data as { items: unknown[] }).items : [];
  const out: CloudModelRow[] = [];
  const seen = new Set<string>();
  for (const row of rows) {
    if (!row || typeof row !== "object") continue;
    const name = String((row as { name?: string }).name || "").trim();
    if (!name) continue;
    const id = name.toLowerCase();
    if (seen.has(id)) continue;
    seen.add(id);
    out.push({
      name,
      slug: String((row as { slug?: string }).slug || "").trim(),
      brand: String((row as { brand?: string }).brand || "").trim(),
    });
  }
  return out;
}

async function fetchBrandModelRows(brand: string): Promise<CloudModelRow[]> {
  const data = await cloudFetchJson<unknown>(`/brands/${encodeURIComponent(brand)}/models`);
  return parseCloudModelRows(data);
}

/** Every phone model category on samphone.pt, including count-0 listings. */
export async function fetchCloudAllModels(): Promise<CloudModelRow[]> {
  const data = await cloudFetchJson<unknown>("/brands/all/models");
  return parseCloudModelRows(data);
}

export async function fetchCloudBrandModels(brand: string): Promise<{ name: string; slug: string; brand: string }[]> {
  const key = brand.trim().toLowerCase();
  if (!key) return [];
  const keys =
    key === "honor"
      ? ["honor", "huawei"]
      : key === "oppo-reno"
        ? ["oppo-reno", "oppo"]
        : key === "iphone" || key === "apple"
          ? [key, key === "iphone" ? "apple" : "iphone"]
          : [key];
  const batches = await Promise.all(keys.map((item) => fetchBrandModelRows(item).catch(() => [] as CloudModelRow[])));
  const seen = new Set<string>();
  const out: CloudModelRow[] = [];
  for (const batch of batches) {
    for (const row of batch) {
      if (key === "honor" && !/\bhonor\b/i.test(row.name) && row.brand.toLowerCase() !== "honor") continue;
      const id = row.name.toLowerCase();
      if (seen.has(id)) continue;
      seen.add(id);
      out.push(row);
    }
  }
  return out;
}

export async function fetchCloudBanners(): Promise<{ id: number; src: string; alt: string }[]> {
  type BannerRow = { id?: string | number; wc_id?: number; src?: string; image?: string; image_url?: string; title?: string };
  const data = (await homeReadCoalescer.run(`banners:${catalogAudienceKey()}`, async () => {
    let payload: ListEnvelope<BannerRow> | null = null;
    const prefetched = await readGuestPrefetch("banners");
    if (prefetched && typeof prefetched === "object") payload = prefetched as ListEnvelope<BannerRow>;
    if (!payload) {
      payload = await cloudFetchJson<ListEnvelope<BannerRow>>("/banners");
    }
    return payload;
  })) as ListEnvelope<BannerRow>;
  const items = data.items ?? [];
  const out: { id: number; src: string; alt: string }[] = [];
  const seen = new Set<string>();
  for (const b of items) {
    const src = preferOriginalUpload(
      normalizeCatalogImageUrl(b.src || b.image_url || b.image) || "",
    );
    if (!src || seen.has(src)) continue;
    seen.add(src);
    const id = typeof b.wc_id === "number" ? b.wc_id : Number(b.id) || out.length;
    out.push({ id, src, alt: b.title || "SAMPHONE" });
  }
  if (out.length > 0) return out;
  return SITE_HOME_BANNERS.map((src, i) => ({ id: i + 1, src, alt: "SAMPHONE" }));
}

export function firstCatalogImage(products: WooProduct[]): string | null {
  for (const p of products) {
    for (const img of p.images ?? []) {
      const src = preferOriginalUpload(img.src);
      if (src) return src;
    }
  }
  return null;
}

export async function fetchCloudProductList(
  query: Record<string, string>,
  limit = 16,
  init?: RequestInit,
  opts?: { fresh?: boolean },
): Promise<{ items: WooProduct[]; total: number; hasMore: boolean; rawCount: number }> {
  const offset = query.offset ?? "0";
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  params.set("offset", offset);
  for (const [k, v] of Object.entries(query)) {
    if (k === "limit" || k === "offset") continue;
    if (v != null && v !== "") params.set(k, v);
  }
  const load = async () => {
    const data = await cloudFetchJson<ListEnvelope<CloudProduct>>(`/products?${params.toString()}`, init);
    const rawCount = Array.isArray(data.items) ? data.items.length : 0;
    const items = mapItems(data);
    const total = typeof data.total === "number" ? data.total : items.length;
    const offsetNum = Number.parseInt(offset, 10) || 0;
    const hasMore =
      data.has_more === true || (total > 0 && offsetNum + rawCount < total);
    return { items, total, hasMore, rawCount };
  };
  // Abortable callers keep their own request. Shared reads coalesce identical queries.
  if (init) return load();
  return productListCoalescer.run(
    `${catalogAudienceKey()}:${params.toString()}`,
    load,
    opts?.fresh ? { fresh: true } : undefined,
  );
}

export async function searchCloudProductsPage(
  query: string,
  limit = 24,
): Promise<{ items: WooProduct[]; total: number }> {
  const q = query.trim();
  if (!q) return { items: [], total: 0 };
  const data = await cloudFetchJson<ListEnvelope<CloudProduct>>(
    `/products-search?q=${encodeURIComponent(q)}&sort=date_desc`,
  );
  const items = mapItems(data);
  return { items: items.slice(0, limit), total: typeof data.total === "number" ? data.total : items.length };
}

export async function fetchCloudProductByWcId(wcId: number | string): Promise<WooProduct | null> {
  const id = typeof wcId === "number" ? wcId : wcId.trim();
  if (id === "" || (typeof id === "number" && (!Number.isFinite(id) || id <= 0))) return null;
  try {
    const data = await cloudFetchJson<CloudProduct>(`/products/${encodeURIComponent(String(id))}`, {
      cache: "no-store",
    });
    return mapCloudProduct(data);
  } catch (e) {
    if (e instanceof WooCommerceFetchError && e.status === 404) return null;
    throw e;
  }
}

export async function fetchCloudProductsByCategory(categoryId: number, categoryName?: string): Promise<WooProduct[]> {
  if (!Number.isFinite(categoryId) || categoryId <= 0) {
    throw new WooCommerceFetchError("Invalid category ID.");
  }
  const byModel = await fetchCloudAllProducts({ model_wc_id: String(categoryId) });
  if (byModel.length > 0) return byModel;
  const name = categoryName?.trim();
  if (!name) return [];
  return fetchCloudAllProducts({ category: name });
}

export async function searchCloudProducts(query: string, limit = 20): Promise<WooProduct[]> {
  const q = query.trim();
  if (!q) return [];
  const data = await cloudFetchJson<ListEnvelope<CloudProduct>>(
    `/products-search?q=${encodeURIComponent(q)}&limit=${limit}&sort=date_desc`,
  );
  return mapItems(data).slice(0, limit);
}

function parseAuthPayload(data: Record<string, unknown>, fallbackEmail: string, fallbackName?: string) {
  const token =
    (typeof data.access_token === "string" && data.access_token) ||
    (typeof data.token === "string" && data.token) ||
    (typeof data.jwt === "string" && data.jwt) ||
    null;
  const user = (data.user && typeof data.user === "object" ? data.user : data) as Record<string, unknown>;
  const str = (...keys: string[]) => {
    for (const k of keys) {
      const v = user[k];
      if (typeof v === "string" && v.trim()) return v.trim();
    }
    return "";
  };
  return {
    token,
    email: str("email") || fallbackEmail,
    name: str("name") || fallbackName || fallbackEmail.split("@")[0],
    role: str("role") || undefined,
    isWholesale: user.isWholesale === true,
    wholesaleStatus: str("wholesaleStatus", "wholesale_status") || undefined,
    accountType: str("accountType", "account_type") || undefined,
    accountDiscountPercent: parseAccountDiscountPercent(
      user.accountDiscountPercent ??
        user.account_discount_percent ??
        user.discountPercent ??
        user.discount_percent,
    ),
    phone: str("phone") || undefined,
    vatNumber: str("vatNumber", "vat_number") || undefined,
    businessName: str("businessName", "business_name") || undefined,
    companyAddress: str("companyAddress", "company_address") || undefined,
    businessType: str("businessType", "business_type") || undefined,
    address: str("address") || undefined,
    city: str("city") || undefined,
    postalCode: str("postal_code", "postalCode") || undefined,
    country: str("country") || undefined,
    language: str("language") || undefined,
    rejectionReason: str("rejectionReason", "rejection_reason") || undefined,
    personalPricing: parsePersonalPricing(user.personalPricing ?? user.personal_pricing),
  };
}

export type CloudAuthSession = ReturnType<typeof parseAuthPayload>;

export class CloudMfaRequiredError extends Error {
  readonly mfaToken: string;
  readonly email: string;

  constructor(mfaToken: string, email: string) {
    super("mfa_required");
    this.name = "CloudMfaRequiredError";
    this.mfaToken = mfaToken;
    this.email = email;
  }
}

/** Register/login finished without an app JWT because the inbox is unverified. */
export class CloudEmailVerificationRequiredError extends Error {
  readonly email: string;

  constructor(email: string) {
    super("email_verification_required");
    this.name = "CloudEmailVerificationRequiredError";
    this.email = email;
  }
}

function emailOnRecord(source: Record<string, unknown> | null, fallback: string): string {
  const email = source?.email;
  return typeof email === "string" && email.trim() ? email.trim() : fallback;
}

function emailVerificationRequiredFlag(source: Record<string, unknown> | null): boolean {
  if (!source) return false;
  return (
    source.email_verification_required === true ||
    source.emailVerificationRequired === true ||
    source.code === "email_verification_required"
  );
}

/** Reads a 200 body or a FastAPI `{ detail: { email_verification_required } }` 403. */
function emailFromVerificationPayload(data: unknown, fallbackEmail: string): string | null {
  if (!data || typeof data !== "object") return null;
  const rec = data as Record<string, unknown>;
  const detail =
    rec.detail && typeof rec.detail === "object" && !Array.isArray(rec.detail)
      ? (rec.detail as Record<string, unknown>)
      : null;
  if (!emailVerificationRequiredFlag(detail) && !emailVerificationRequiredFlag(rec)) return null;
  return emailOnRecord(detail, emailOnRecord(rec, fallbackEmail));
}

function emailFromVerificationError(error: unknown, fallbackEmail: string): string | null {
  if (!(error instanceof WooCommerceFetchError)) return null;
  const message = error.message.trim();
  if (message.startsWith("{") || message.startsWith("[")) {
    try {
      const parsed = emailFromVerificationPayload(JSON.parse(message) as unknown, fallbackEmail);
      if (parsed) return parsed;
    } catch {
      /* message was not JSON */
    }
  }
  if (error.status === 403 && /email_verification_required/i.test(message)) return fallbackEmail;
  return null;
}

export async function cloudAuth(
  path: "/auth/login" | "/auth/register" | "/auth/admin-login",
  body: Record<string, string | boolean | number | undefined>,
): Promise<CloudAuthSession> {
  const cleaned = Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined && v !== ""));
  const email = typeof body.email === "string" ? body.email : "";
  const name = typeof body.name === "string" ? body.name : undefined;
  const { getRecaptchaToken } = await import("@/lib/recaptcha");
  const recaptcha_token = await getRecaptchaToken(path === "/auth/register" ? "register" : "login");

  let data: Record<string, unknown>;
  try {
    data = await cloudFetchJson<Record<string, unknown>>(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...cleaned, recaptcha_token }),
    });
  } catch (error) {
    const pendingEmail = emailFromVerificationError(error, email);
    if (pendingEmail !== null) throw new CloudEmailVerificationRequiredError(pendingEmail || email);
    throw error;
  }

  const mfaRequired = data.mfa_required === true || data.mfaRequired === true;
  const mfaToken =
    (typeof data.mfa_token === "string" && data.mfa_token) ||
    (typeof data.mfaToken === "string" && data.mfaToken) ||
    "";
  if (mfaRequired && mfaToken) {
    throw new CloudMfaRequiredError(mfaToken, email);
  }

  const parsed = parseAuthPayload(data, email, name);
  const pendingEmail = emailFromVerificationPayload(data, email);
  if (pendingEmail !== null && !parsed.token) {
    throw new CloudEmailVerificationRequiredError(pendingEmail || email);
  }
  if (!parsed.token) {
    throw new WooCommerceFetchError("Sign-in did not return a session. Please try again.");
  }
  setStoredApiJwt(parsed.token);
  return parsed;
}

export async function cloudMfaVerify(opts: {
  mfaToken: string;
  code: string;
  email?: string;
}): Promise<CloudAuthSession> {
  const data = await cloudFetchJson<Record<string, unknown>>("/auth/mfa/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mfa_token: opts.mfaToken,
      code: opts.code.trim(),
      email: opts.email,
    }),
  });
  const parsed = parseAuthPayload(data, opts.email ?? "");
  if (!parsed.token) {
    throw new WooCommerceFetchError("MFA verification did not return a session.");
  }
  setStoredApiJwt(parsed.token);
  return parsed;
}

/** Exchange the emailed 6-digit code for an app JWT. Does not grant wholesale. */
export async function verifyEmailOwnership(opts: {
  email: string;
  code: string;
}): Promise<CloudAuthSession> {
  const email = opts.email.trim().toLowerCase();
  const code = opts.code.replace(/\D/g, "");
  const data = await cloudFetchJson<Record<string, unknown>>("/auth/verify-email", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, code }),
  });
  const parsed = parseAuthPayload(data, email);
  if (!parsed.token) {
    throw new WooCommerceFetchError("Email verification did not return a session.");
  }
  setStoredApiJwt(parsed.token);
  return parsed;
}

/** Always `{ ok: true }` on success so the client cannot tell whether the inbox exists. */
export async function resendEmailVerification(opts: { email: string }): Promise<{ ok: true }> {
  await cloudFetchJson("/auth/resend-verification", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: opts.email.trim().toLowerCase() }),
  });
  return { ok: true };
}

/** Result of asking the API to revoke the current app JWT. */
export type ServerLogoutResult = {
  /** True only when the API confirmed revocation, or there was no JWT to revoke. */
  serverRevoked: boolean;
  /** Set when a JWT existed but the logout request failed (network/API). */
  error?: string;
};

/**
 * Revoke the current FastAPI JWT via POST /auth/logout **before** clearing storage.
 * Does not clear local state — callers must clear after this returns.
 * Never reports serverRevoked=true unless the API succeeded or no token existed.
 * Website auth is JWT-only (Clerk is mobile-app only).
 */
export async function revokeApiSession(): Promise<ServerLogoutResult> {
  const jwt = getStoredApiJwt();
  if (!jwt) return { serverRevoked: true };
  try {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Authorization: `Bearer ${jwt}`,
    };
    const data = await cloudFetchJson<{ ok?: boolean; revoked?: boolean }>("/auth/logout", {
      method: "POST",
      headers,
      body: JSON.stringify({}),
    });
    if (data && data.revoked === false) {
      return {
        serverRevoked: false,
        error: "Server did not confirm session revocation",
      };
    }
    return { serverRevoked: true };
  } catch (e) {
    const message =
      e instanceof Error && e.message.trim()
        ? e.message.trim()
        : "Server logout failed";
    return { serverRevoked: false, error: message };
  }
}

export async function requestPasswordReset(email: string): Promise<void> {
  await cloudFetchJson("/auth/password-reset/request", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim().toLowerCase() }),
  });
}

export async function verifyPasswordResetOtp(opts: {
  email: string;
  code: string;
}): Promise<{ email: string }> {
  await cloudFetchJson<Record<string, unknown>>("/auth/password-reset/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: opts.email.trim().toLowerCase(),
      code: opts.code.trim(),
    }),
  });
  return { email: opts.email.trim().toLowerCase() };
}

export async function confirmPasswordReset(opts: {
  email: string;
  code: string;
  password: string;
}): Promise<void> {
  await cloudFetchJson("/auth/password-reset/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: opts.email.trim().toLowerCase(),
      code: opts.code.trim(),
      password: opts.password,
    }),
  });
}

export type CloudHomeRails = {
  best: WooProduct[];
  fresh: WooProduct[];
  sections: { key: string; title: string; group?: string; items: WooProduct[] }[];
};

type HomeRailsJson = {
  best?: CloudProduct[];
  fresh?: CloudProduct[];
  sections?: { key?: string; title?: string; category_group?: string; items?: CloudProduct[] }[];
};

export function mapCloudHomeRails(data: HomeRailsJson): CloudHomeRails {
  return {
    best: mapItems(data.best ?? []),
    fresh: mapItems(data.fresh ?? []),
    sections: (data.sections ?? []).map((s) => ({
      key: s.key || s.title || "",
      title: s.title || s.key || "",
      group: s.category_group,
      items: mapItems(s.items ?? []),
    })),
  };
}

export async function fetchCloudHomeRails(limit = 10, part: "all" | "priority" | "sections" = "all"): Promise<CloudHomeRails> {
  const data = (await homeReadCoalescer.run(`rails:${catalogAudienceKey()}:${part}:${limit}`, async () => {
    if (part === "all" && limit === 18) {
      const prefetched = await readGuestPrefetch("rails");
      if (prefetched && typeof prefetched === "object") return prefetched;
    }
    return cloudFetchJson<HomeRailsJson>(`/home-rails?part=${part}&limit=${limit}`);
  })) as HomeRailsJson;
  return mapCloudHomeRails(data);
}

function productDedupeKey(p: WooProduct): string {
  return p.cloudId || `wc:${p.id}:${p.slug || p.name}`;
}

function mergeWooProducts(lists: WooProduct[][]): WooProduct[] {
  const seen = new Set<string>();
  const seenTitle = new Set<string>();
  const out: WooProduct[] = [];
  for (const list of lists) {
    for (const p of list) {
      const key = productDedupeKey(p);
      if (seen.has(key)) continue;
      const titleKey = normalizeTitleKey(p.name || "");
      if (titleKey && seenTitle.has(titleKey)) continue;
      seen.add(key);
      if (titleKey) seenTitle.add(titleKey);
      out.push(p);
    }
  }
  return out;
}

/** API caps `limit` at 200 (`backend/server.py`). Prefer smaller pages so first paint is fast. */
const CLOUD_PAGE_SIZE = 48;
const CLOUD_LIST_MAX_PAGES = 40;

export async function fetchCloudAllProducts(
  query: Record<string, string>,
  maxPages = CLOUD_LIST_MAX_PAGES,
  onProgress?: (items: WooProduct[], total: number) => void,
): Promise<WooProduct[]> {
  const all: WooProduct[] = [];
  const seen = new Set<string>();
  const seenTitle = new Set<string>();
  let offset = 0;
  const pageSize = CLOUD_PAGE_SIZE;
  let catalogTotal = 0;
  let emptyAdds = 0;
  for (let i = 0; i < maxPages; i += 1) {
    const before = all.length;
    const { items, total, hasMore, rawCount } = await fetchCloudProductList(
      { sort: "date_desc", ...query, offset: String(offset) },
      pageSize,
    );
    if (total > 0) catalogTotal = total;
    for (const p of items) {
      const key = productDedupeKey(p);
      if (seen.has(key)) continue;
      const titleKey = normalizeTitleKey(p.name || "");
      if (titleKey && seenTitle.has(titleKey)) continue;
      seen.add(key);
      if (titleKey) seenTitle.add(titleKey);
      all.push(p);
    }
    onProgress?.(all, catalogTotal || all.length);
    if (rawCount === 0) break;
    emptyAdds = all.length === before ? emptyAdds + 1 : 0;
    offset += pageSize;
    if (!hasMore) break;
    if (catalogTotal > 0 && offset >= catalogTotal) break;
    if (emptyAdds >= 3) break;
  }
  return all;
}

const mergedProductInflight = new Map<string, Promise<WooProduct[]>>();
const mergedProductListeners = new Map<string, Set<(items: WooProduct[], total: number) => void>>();
const mergedProductLatest = new Map<string, { items: WooProduct[]; total: number }>();

function mergedQueryKey(queries: Record<string, string>[]): string {
  return `${catalogAudienceKey()}:${JSON.stringify(queries)}`;
}

/** Load every query (category_group + Woo categories) and merge unique products. */
export async function fetchCloudMergedProducts(
  queries: Record<string, string>[],
  onProgress?: (items: WooProduct[], total: number) => void,
): Promise<WooProduct[]> {
  const unique: Record<string, string>[] = [];
  const seen = new Set<string>();
  for (const query of queries) {
    if (Object.keys(query).length === 0) continue;
    const sig = JSON.stringify(query);
    if (seen.has(sig)) continue;
    seen.add(sig);
    unique.push(query);
  }
  if (unique.length === 0) return [];

  const key = mergedQueryKey(unique);
  if (onProgress) {
    const listeners = mergedProductListeners.get(key) ?? new Set();
    listeners.add(onProgress);
    mergedProductListeners.set(key, listeners);
  }
  const emit = (items: WooProduct[], total: number) => {
    mergedProductLatest.set(key, { items, total });
    for (const listener of mergedProductListeners.get(key) ?? []) listener(items, total);
  };

  const pending = mergedProductInflight.get(key);
  if (pending) {
    const latest = mergedProductLatest.get(key);
    if (latest && onProgress) onProgress(latest.items, latest.total);
    try {
      return await pending;
    } finally {
      if (onProgress) mergedProductListeners.get(key)?.delete(onProgress);
    }
  }

  const run = (async () => {
    if (unique.length === 1) {
      return fetchCloudAllProducts(unique[0], CLOUD_LIST_MAX_PAGES, emit);
    }
    const bags: WooProduct[][] = unique.map(() => []);
    const totals = unique.map(() => 0);
    const publish = () => {
      const merged = mergeWooProducts(bags);
      emit(merged, Math.max(merged.length, ...totals));
    };
    const loadQuery = async (query: Record<string, string>, i: number) => {
      try {
        const list = await fetchCloudAllProducts(query, CLOUD_LIST_MAX_PAGES, (items, total) => {
          bags[i] = items;
          totals[i] = total;
          publish();
        });
        bags[i] = list;
        totals[i] = Math.max(totals[i], list.length);
        publish();
      } catch {
        publish();
      }
    };

    // Show the primary category page first, then fill any Woo fallbacks that add missing products.
    try {
      bags[0] = await fetchCloudAllProducts(unique[0], CLOUD_LIST_MAX_PAGES, (items, total) => {
        bags[0] = items;
        totals[0] = total;
        if (items.length > 0) publish();
      });
      totals[0] = Math.max(totals[0], bags[0].length);
      if (bags[0].length > 0) publish();
    } catch {
      publish();
    }

    await Promise.all(unique.slice(1).map((query, index) => loadQuery(query, index + 1)));
    publish();
    return mergeWooProducts(bags);
  })();

  mergedProductInflight.set(key, run);
  try {
    return await run;
  } finally {
    if (mergedProductInflight.get(key) === run) mergedProductInflight.delete(key);
    if (onProgress) mergedProductListeners.get(key)?.delete(onProgress);
    if ((mergedProductListeners.get(key)?.size ?? 0) === 0) mergedProductListeners.delete(key);
  }
}

export async function fetchCloudProductsByGroup(group: string, limit = 48): Promise<WooProduct[]> {
  const g = group.trim();
  if (!g) return [];
  if (limit <= 50) {
    const page = await fetchCloudProductList({ category_group: g }, limit);
    return page.items;
  }
  return fetchCloudAllProducts({ category_group: g });
}

const API_BRAND: Record<string, string> = {
  iphone: "Apple",
  apple: "Apple",
  samsung: "Samsung",
  xiaomi: "Xiaomi",
  honor: "Honor",
  motorola: "Motorola",
  oneplus: "OnePlus",
  oppo: "Oppo",
  realme: "Realme",
  vivo: "Vivo",
  huawei: "Huawei",
  alcatel: "Alcatel",
  tcl: "TCL",
  zte: "ZTE",
  nokia: "Nokia",
  lg: "LG",
  "google-pixel": "Google Pixel",
  google: "Google Pixel",
};

type ModelCatalogCacheEntry = { items: WooProduct[]; savedAt: number };
const modelCatalogMemory = new Map<string, ModelCatalogCacheEntry>();
/** Keep model lists warm briefly; admin catalog edits must not stick for a whole tab session. */
const MODEL_CATALOG_TTL_MS = 60_000;
const MODEL_CACHE_PREFIX = "samphone-model-catalog-v10-dedupe:";
const MODEL_CACHE_LEGACY_PREFIXES = [
  "samphone-model-catalog-v1:",
  "samphone-model-catalog-v2:",
  "samphone-model-catalog-v3:",
  "samphone-model-catalog-v4:",
  "samphone-model-catalog-v5:",
  "samphone-model-catalog-v6:",
  "samphone-model-catalog-v7:",
  "samphone-model-catalog-v9-lens:",
];

function readModelSessionCache(cacheKey: string): WooProduct[] {
  try {
    const raw = sessionStorage.getItem(`${MODEL_CACHE_PREFIX}${cacheKey}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ModelCatalogCacheEntry | WooProduct[];
    if (Array.isArray(parsed)) return []; // discard pre-TTL shape
    if (!parsed || !Array.isArray(parsed.items)) return [];
    if (Date.now() - (parsed.savedAt || 0) > MODEL_CATALOG_TTL_MS) {
      sessionStorage.removeItem(`${MODEL_CACHE_PREFIX}${cacheKey}`);
      return [];
    }
    return parsed.items;
  } catch {
    return [];
  }
}

function writeModelSessionCache(cacheKey: string, items: WooProduct[]) {
  if (!items.length) return;
  try {
    const entry: ModelCatalogCacheEntry = { items, savedAt: Date.now() };
    sessionStorage.setItem(`${MODEL_CACHE_PREFIX}${cacheKey}`, JSON.stringify(entry));
  } catch {
    /* ignore quota */
  }
}

function catalogApiBrand(brand?: string): string {
  const key = (brand || "").trim().toLowerCase();
  if (!key) return "";
  return API_BRAND[key] || brand!.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Price lane for model caches — pending retail must not stick after B2B approval. */
export function storedPricingAudience(): string {
  try {
    const raw = localStorage.getItem("samphone-auth-user");
    if (!raw) return getStoredApiJwt() ? "b2c" : "guest";
    const parsed = JSON.parse(raw) as {
      accountType?: string;
      wholesaleStatus?: string;
      isWholesale?: boolean;
    };
    return pricingAudience(parsed);
  } catch {
    return getStoredApiJwt() ? "b2c" : "guest";
  }
}

export function modelCatalogCacheKey(
  brand?: string,
  modelSlug?: string,
  names: string[] = [],
  audience?: string,
): string {
  const slug = (modelSlug || names[0] || "").trim().toLowerCase();
  const aud = (audience || storedPricingAudience() || "guest").trim().toLowerCase() || "guest";
  return `${(brand || "").trim().toLowerCase()}::${slug}::${aud}`;
}

/** Drop in-memory + session model lists (call on logout / B2B approval so prices re-fetch). */
export function clearModelCatalogCaches(): void {
  modelCatalogMemory.clear();
  try {
    const keys: string[] = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i);
      if (
        k &&
        (k.startsWith(MODEL_CACHE_PREFIX) || MODEL_CACHE_LEGACY_PREFIXES.some((p) => k.startsWith(p)))
      ) {
        keys.push(k);
      }
    }
    for (const k of keys) sessionStorage.removeItem(k);
  } catch {
    /* ignore */
  }
}

export function peekModelCatalogMemory(
  brand?: string,
  modelSlug?: string,
  names: string[] = [],
  audience?: string,
): WooProduct[] {
  const cacheKey = modelCatalogCacheKey(brand, modelSlug, names, audience);
  const mem = modelCatalogMemory.get(cacheKey);
  if (mem?.items?.length && Date.now() - mem.savedAt <= MODEL_CATALOG_TTL_MS) {
    return mem.items;
  }
  if (mem) modelCatalogMemory.delete(cacheKey);
  const session = readModelSessionCache(cacheKey);
  if (session.length) {
    modelCatalogMemory.set(cacheKey, { items: session, savedAt: Date.now() });
    return session;
  }
  return [];
}

function rememberModelCatalog(cacheKey: string, items: WooProduct[]) {
  if (!items.length) return;
  modelCatalogMemory.set(cacheKey, { items, savedAt: Date.now() });
  writeModelSessionCache(cacheKey, items);
}

/** Prefer the catalog name for this URL, not a longer shop alias such as "F19 Pro". */
function modelQueryLabel(names: string[], modelSlug?: string): string {
  const labels = names.map((n) => n.trim()).filter((n) => n.length >= 2);
  const slug = (modelSlug || "").trim().toLowerCase();
  if (slug) {
    const exact = labels.find((n) => slugifyModelLabel(n) === slug);
    if (exact) return exact;
  }
  const best = [...labels].sort((a, b) => b.length - a.length)[0];
  if (best) return best;
  return (modelSlug || "").trim().replace(/[-_]+/g, " ").replace(/\s+/g, " ").trim();
}

/** Colours used in Woo slugs for BACK COVER+FRAME SKUs (e.g. iphone-17e-back-coverframe-black). */
const MODEL_COVER_FRAME_SLUG_COLORS = [
  "black",
  "white",
  "gold",
  "silver",
  "blue",
  "red",
  "green",
  "pink",
  "soft-pink",
  "deep-blue",
  "space-black",
  "space-grey",
  "space-gray",
  "natural-titanium",
  "desert-titanium",
  "black-titanium",
  "white-titanium",
  "cosmic-orange",
  "alpine-green",
  "sky-blue",
  "light-gold",
  "cloud-white",
] as const;

/** Common accessory slug suffixes that live model lists sometimes omit (incl. Woo __trashed). */
const MODEL_ACCESSORY_SLUG_SUFFIXES = [
  "touch-display-hd-plus",
  "touch-display-hd-plus__trashed",
  "touch-lcd-hd-plus",
  "touch-lcd-hd-plus__trashed",
  "display-hd-plus",
  "display-hd-plus__trashed",
] as const;

async function fetchWooProductBySlug(slug: string): Promise<WooProduct | null> {
  const s = slug.trim().toLowerCase();
  if (!s) return null;
  try {
    const data = await cloudFetchJson<CloudProduct>(`/woo/products/slug/${encodeURIComponent(s)}`, {
      cache: "no-store",
    });
    return mapCloudProduct(data);
  } catch {
    return null;
  }
}

/** Known published PT members omitted from live model membership (iPhone 17E). */
const MODEL_KNOWN_GAP_WC_IDS: Record<string, number[]> = {
  "iphone-17e": [50652, 50653, 50654, 50655],
};

/**
 * Production model lists sometimes omit published PT members (placeholders / odd
 * titles / __trashed slugs). Pull common COVER+FRAME + display SKUs by Woo slug
 * (and known wc_ids) and merge them into the model catalogue client-side.
 */
async function supplementModelCoverFrameSkus(
  modelSlug: string | undefined,
  existing: WooProduct[],
): Promise<WooProduct[]> {
  const base = (modelSlug || "").trim().toLowerCase().replace(/^\/+|\/+$/g, "");
  if (!base || base.length < 4) return existing;
  const have = new Set(existing.map((p) => p.id));
  const slugs = [
    ...MODEL_COVER_FRAME_SLUG_COLORS.flatMap((color) => [
      `${base}-back-coverframe-${color}`,
      `${base}-back-cover-frame-${color}`,
    ]),
    ...MODEL_ACCESSORY_SLUG_SUFFIXES.map((suffix) => `${base}-${suffix}`),
  ];
  const knownIds = MODEL_KNOWN_GAP_WC_IDS[base] || [];
  const [slugHits, idHits] = await Promise.all([
    Promise.all(slugs.map((slug) => fetchWooProductBySlug(slug))),
    Promise.all(knownIds.map((id) => fetchCloudProductByWcId(id))),
  ]);
  const extras = [...slugHits, ...idHits].filter(
    (p): p is WooProduct => Boolean(p && !have.has(p.id)),
  );
  if (!extras.length) return existing;
  return mergeWooProducts([existing, extras]);
}

export async function fetchCloudProductsForModel(
  names: string[],
  brand?: string,
  modelSlug?: string,
  onProgress?: (items: WooProduct[], total: number) => void,
  audience?: string,
): Promise<WooProduct[]> {
  const aud = audience || storedPricingAudience();
  const cacheKey = modelCatalogCacheKey(brand, modelSlug, names, aud);
  const cached = peekModelCatalogMemory(brand, modelSlug, names, aud);
  if (cached.length) {
    onProgress?.(cached, cached.length);
  }

  const modelName = modelQueryLabel(names, modelSlug);
  const apiBrand = catalogApiBrand(brand);
  const modelQuery: Record<string, string> = {};
  if (modelName) modelQuery.model = modelName;
  if (apiBrand) modelQuery.brand = apiBrand;

  const remember = (items: WooProduct[], total: number) => {
    // Never wipe a warm cache / first paint with an empty interim page.
    if (!items.length) return;
    rememberModelCatalog(cacheKey, items);
    onProgress?.(items, total);
  };

  const finish = async (items: WooProduct[]) => {
    const merged = await supplementModelCoverFrameSkus(modelSlug, items);
    if (merged.length) remember(merged, merged.length);
    return peekModelCatalogMemory(brand, modelSlug, names, aud);
  };

  if (modelQuery.model) {
    try {
      // The API returns category products and title-matched accessories together.
      // Cap per request is 200 — page through until complete so large models
      // never silently truncate client-side.
      const first = await fetchCloudProductList(
        { sort: "date_desc", ...modelQuery, offset: "0" },
        200,
        { cache: "no-store" },
      );
      if (first.items.length > 0) {
        remember(first.items, first.total || first.items.length);
        let all = first.items;
        if (first.hasMore) {
          all = await fetchCloudAllProducts(modelQuery, CLOUD_LIST_MAX_PAGES, remember);
          remember(all, Math.max(first.total || 0, all.length));
        }
        return finish(all);
      }
    } catch {
      /* fall back to title search */
    }
  }

  const expanded = new Set<string>();
  for (const n of names) {
    const trimmed = n.trim();
    if (trimmed.length >= 3 && !isBareGenerationAlias(trimmed)) expanded.add(trimmed);
    for (const alias of modelAliases(brand ?? "", n)) {
      // Never search the API with bare generation aliases ("17 Pro Max") —
      // those collide across Note / iPhone / Xiaomi lines.
      if (isBareGenerationAlias(alias)) continue;
      if (alias.length >= 4 && alias.length <= 40) expanded.add(alias);
    }
  }
  if (modelName) expanded.add(modelName);
  const unique: string[] = [];
  const seen = new Set<string>();
  for (const n of [...expanded].sort((a, b) => b.length - a.length)) {
    const key = n.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    if (n.length >= 5 && n.length <= 48) unique.push(n);
  }
  const queries = unique.slice(0, 2);
  if (queries.length === 0) {
    return finish(cached.length ? cached : []);
  }

  // Cap fallback to 2 pages per query so empty-slug recovery still feels instant.
  const bags = await Promise.all(
    queries.map(async (q) => {
      try {
        return await fetchCloudAllProducts({ q }, 2, remember);
      } catch {
        return [] as WooProduct[];
      }
    }),
  );
  const merged = mergeWooProducts(bags);
  return finish(merged.length ? merged : cached.length ? cached : []);
}

export async function fetchCloudRelated(productId: string): Promise<WooProduct[]> {
  const id = productId.trim();
  if (!id) return [];
  const data = await cloudFetchJson<ListEnvelope<CloudProduct>>(`/related/${encodeURIComponent(id)}`);
  return mapItems(data);
}

export async function notifyStock(productId: string, email: string): Promise<void> {
  await cloudFetchJson("/notify-stock", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ product_id: productId, email }),
  });
}

export async function translateCloudTexts(texts: string[], target: string): Promise<string[]> {
  const clean = texts.map((s) => (typeof s === "string" ? s : "")).slice(0, 40);
  if (clean.length === 0) return [];
  const data = await cloudFetchJson<{ texts?: string[] }>("/translate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texts: clean, target }),
  });
  const out = Array.isArray(data.texts) ? data.texts : [];
  return clean.map((s, i) => (typeof out[i] === "string" && out[i].trim() ? out[i] : s));
}

export type CloudNotificationPrefs = {
  orderUpdates: boolean;
  orders?: boolean;
  promotions: boolean;
  newArrivals: boolean;
  restock: boolean;
  push?: boolean;
  cartReminders?: boolean;
};

export async function fetchNotificationPrefs(): Promise<CloudNotificationPrefs | null> {
  try {
    return await cloudFetchJson<CloudNotificationPrefs>("/notifications/prefs");
  } catch {
    return null;
  }
}

export async function patchNotificationPrefs(
  body: Partial<CloudNotificationPrefs>,
): Promise<CloudNotificationPrefs | null> {
  return cloudFetchJson<CloudNotificationPrefs>("/notifications/prefs", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export type CloudStockAlert = {
  product_id: string;
  title: string;
  created_at?: string;
};

export async function fetchStockAlerts(): Promise<CloudStockAlert[]> {
  try {
    const data = await cloudFetchJson<{ items?: CloudStockAlert[] }>("/stock-alerts");
    return Array.isArray(data.items) ? data.items : [];
  } catch {
    return [];
  }
}

export async function deleteStockAlert(productId: string): Promise<void> {
  await cloudFetchJson(`/stock-alerts/${encodeURIComponent(productId)}`, { method: "DELETE" });
}

export type CloudProfile = {
  email: string;
  name: string;
  token?: string | null;
  role?: string;
  phone?: string;
  address?: string;
  city?: string;
  postalCode?: string;
  postal_code?: string;
  country?: string;
  vatNumber?: string;
  businessName?: string;
  companyAddress?: string;
  businessType?: string;
  accountType?: string;
  isWholesale?: boolean;
  wholesaleStatus?: string;
  accountDiscountPercent?: number;
  language?: string;
  rejectionReason?: string;
  personalPricing?: import("@/lib/customer-price").PersonalPricingRule[];
};

let meInflight: Promise<CloudProfile | null> | null = null;
let meCache: { jwt: string; at: number; profile: CloudProfile | null } | null = null;
/** Short TTL so B2B approval shows up quickly after admin action / tab focus. */
const ME_CACHE_MS = 5_000;

export function clearCloudMeCache(): void {
  meCache = null;
  meInflight = null;
}

export async function fetchCloudMe(opts?: { force?: boolean }): Promise<CloudProfile | null> {
  const jwt = getStoredApiJwt();
  if (!jwt) return null;
  if (opts?.force) {
    meCache = null;
    meInflight = null;
  }
  if (meCache && meCache.jwt === jwt && Date.now() - meCache.at < ME_CACHE_MS) {
    return meCache.profile;
  }
  if (meInflight) return meInflight;
  meInflight = (async () => {
    try {
      const data = await cloudFetchJson<Record<string, unknown>>("/auth/me");
      const parsed = parseAuthPayload(data, "");
      const profile: CloudProfile = {
        ...parsed,
        postal_code: parsed.postalCode,
      };
      meCache = { jwt, at: Date.now(), profile };
      return profile;
    } catch (e) {
      if (e instanceof WooCommerceFetchError && (e.status === 401 || e.status === 403)) {
        setStoredApiJwt(null);
        throw e;
      }
      return null;
    } finally {
      meInflight = null;
    }
  })();
  return meInflight;
}

export async function patchCloudProfile(body: Record<string, string | boolean | number | undefined>): Promise<CloudProfile | null> {
  const cleaned = Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined && v !== ""));
  const data = await cloudFetchJson<Record<string, unknown>>("/auth/profile", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cleaned),
  });
  const parsed = parseAuthPayload(data, "");
  return { ...parsed, postal_code: parsed.postalCode };
}

export async function exportCloudAccount(): Promise<unknown> {
  return cloudFetchJson("/auth/export");
}

export async function deleteCloudAccount(): Promise<void> {
  await cloudFetchJson("/auth/account", { method: "DELETE" });
}

export type CloudTrackingStep = {
  step: string;
  label: string;
  state: "done" | "current" | "pending" | string;
  at?: string | null;
  location?: string;
  detail?: string;
};

export type CloudOrderLine = {
  name: string;
  qty: number;
  productId?: string;
  price?: number;
  image?: string | null;
  lineTotal?: number;
};

export type CloudOrder = {
  id: string;
  orderNumber?: string;
  createdAt: string;
  status: string;
  totalEur?: number;
  lines: CloudOrderLine[];
  trackingNumber?: string | null;
  carrier?: string | null;
  trackingUrl?: string | null;
  trackingTimeline?: CloudTrackingStep[];
  trackingProgress?: number;
  fullName?: string;
  phone?: string;
  address?: string;
  city?: string;
  postalCode?: string;
  paymentMethod?: string;
};

function mapCloudOrder(raw: unknown): CloudOrder | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  const id = o.id != null ? String(o.id) : o.order_id != null ? String(o.order_id) : "";
  if (!id) return null;
  const items = Array.isArray(o.items) ? o.items : Array.isArray(o.lines) ? o.lines : [];
  const lines = items.map((row): CloudOrderLine => {
    const r = row && typeof row === "object" ? (row as Record<string, unknown>) : {};
    const qty = typeof r.quantity === "number" ? r.quantity : typeof r.qty === "number" ? r.qty : 1;
    const name =
      (typeof r.title === "string" && r.title) ||
      (typeof r.name === "string" && r.name) ||
      (typeof r.product_name === "string" && r.product_name) ||
      "Item";
    const productIdRaw = r.product_id ?? r.productId ?? r.wc_id ?? r.woo_id;
    const productId =
      productIdRaw != null && String(productIdRaw).trim() ? String(productIdRaw).trim() : undefined;
    const priceRaw = r.price ?? r.unit_price;
    const price = typeof priceRaw === "number" ? priceRaw : Number.parseFloat(String(priceRaw ?? ""));
    const lineRaw = r.line_total ?? r.lineTotal ?? r.total;
    const lineTotal = typeof lineRaw === "number" ? lineRaw : Number.parseFloat(String(lineRaw ?? ""));
    const image =
      (typeof r.image === "string" && r.image) ||
      (typeof r.image_url === "string" && r.image_url) ||
      null;
    return {
      name,
      qty,
      productId,
      price: Number.isFinite(price) ? price : undefined,
      lineTotal: Number.isFinite(lineTotal) ? lineTotal : undefined,
      image,
    };
  });
  const totalRaw = o.total ?? o.totalEur ?? o.amount ?? o.grand_total ?? o.subtotal;
  const totalEur = typeof totalRaw === "number" ? totalRaw : Number.parseFloat(String(totalRaw ?? ""));
  const timelineRaw = Array.isArray(o.tracking_timeline)
    ? o.tracking_timeline
    : Array.isArray(o.trackingTimeline)
      ? o.trackingTimeline
      : [];
  const trackingTimeline = timelineRaw
    .map((row): CloudTrackingStep | null => {
      if (!row || typeof row !== "object") return null;
      const r = row as Record<string, unknown>;
      const step = typeof r.step === "string" ? r.step : "";
      const label = typeof r.label === "string" ? r.label : step;
      if (!step && !label) return null;
      return {
        step,
        label,
        state: typeof r.state === "string" ? r.state : "pending",
        at: typeof r.at === "string" ? r.at : null,
        location: typeof r.location === "string" ? r.location : undefined,
        detail: typeof r.detail === "string" ? r.detail : undefined,
      };
    })
    .filter((x): x is CloudTrackingStep => x != null);

  const trackingNumber =
    typeof o.tracking_number === "string"
      ? o.tracking_number
      : typeof o.trackingNumber === "string"
        ? o.trackingNumber
        : null;
  const trackingUrl =
    typeof o.tracking_url === "string"
      ? o.tracking_url
      : typeof o.trackingUrl === "string"
        ? o.trackingUrl
        : null;
  const progressRaw = o.tracking_progress ?? o.trackingProgress;
  const trackingProgress =
    typeof progressRaw === "number" && Number.isFinite(progressRaw) ? progressRaw : undefined;

  const str = (v: unknown) => (typeof v === "string" && v.trim() ? v.trim() : undefined);

  return {
    id,
    orderNumber:
      typeof o.order_number === "string"
        ? o.order_number
        : typeof o.orderNumber === "string"
          ? o.orderNumber
          : undefined,
    createdAt:
      typeof o.created_at === "string"
        ? o.created_at
        : typeof o.createdAt === "string"
          ? o.createdAt
          : new Date().toISOString(),
    status: typeof o.status === "string" ? o.status : "processing",
    totalEur: Number.isFinite(totalEur) ? totalEur : undefined,
    lines,
    trackingNumber,
    carrier: typeof o.carrier === "string" ? o.carrier : null,
    trackingUrl,
    trackingTimeline: trackingTimeline.length ? trackingTimeline : undefined,
    trackingProgress,
    fullName: str(o.full_name) || str(o.fullName),
    phone: str(o.phone),
    address: str(o.delivery_address) || str(o.address),
    city: str(o.delivery_city) || str(o.city),
    postalCode: str(o.delivery_postal_code) || str(o.postal_code) || str(o.postalCode),
    paymentMethod: str(o.payment_method) || str(o.paymentMethod),
  };
}

/** Resolve a stored product id to a storefront cart key (prefer live WC id for UUIDs). */
export async function resolveReorderCartKey(productId: string): Promise<string | null> {
  const raw = productId.trim();
  if (!raw || raw.startsWith("api:")) return null;
  if (raw.startsWith("woo:")) return raw;
  if (/^\d+$/.test(raw)) return `woo:${raw}`;
  try {
    const product = await fetchCloudProductByWcId(raw);
    if (product?.id && Number.isFinite(product.id) && product.id > 0) {
      return `woo:${product.id}`;
    }
  } catch {
    /* fall through to hash */
  }
  let h = 0;
  for (let i = 0; i < raw.length; i++) h = (h * 31 + raw.charCodeAt(i)) | 0;
  return `woo:${Math.abs(h === 0 ? 1 : h)}`;
}

export async function fetchCloudOrders(): Promise<CloudOrder[]> {
  const data = await cloudFetchJson<unknown>("/orders");
  const list = Array.isArray(data)
    ? data
    : data && typeof data === "object" && Array.isArray((data as { items?: unknown[] }).items)
      ? (data as { items: unknown[] }).items
      : [];
  return list.map(mapCloudOrder).filter((o): o is CloudOrder => o != null);
}

export async function fetchCloudOrderLookup(orderId: string): Promise<CloudOrder | null> {
  const needle = orderId.trim();
  if (!needle) return null;
  try {
    const mapped = mapCloudOrder(await cloudFetchJson<unknown>(`/orders/${encodeURIComponent(needle)}`));
    if (mapped) return mapped;
  } catch (e) {
    if (!(e instanceof WooCommerceFetchError) || (e.status !== 401 && e.status !== 403 && e.status !== 404)) {
      throw e;
    }
  }
  if (!getStoredApiJwt()) return null;
  try {
    const all = await fetchCloudOrders();
    const n = needle.toLowerCase().replace(/^#/, "");
    return (
      all.find((o) => {
        const id = o.id.toLowerCase();
        const num = (o.orderNumber || "").toLowerCase().replace(/^#/, "");
        const track = (o.trackingNumber || "").toLowerCase();
        return id === needle.toLowerCase() || id === `wc-${n}` || num === n || track === needle.toLowerCase();
      }) ?? null
    );
  } catch {
    return null;
  }
}

/** Guest tracking: order number + checkout email (no login required). */
export async function trackCloudOrder(opts: {
  orderNumber: string;
  email: string;
}): Promise<CloudOrder | null> {
  const orderNumber = opts.orderNumber.trim();
  const email = opts.email.trim().toLowerCase();
  if (!orderNumber || !email) return null;
  try {
    return mapCloudOrder(
      await cloudFetchJson<unknown>("/orders/track", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ order_number: orderNumber, email }),
      }),
    );
  } catch (e) {
    if (e instanceof WooCommerceFetchError && (e.status === 404 || e.status === 400)) return null;
    throw e;
  }
}

export type DpdPonto = {
  id: string;
  name: string;
  street: string;
  house_number?: string;
  city: string;
  postcode: string;
  latitude?: number | null;
  longitude?: number | null;
  distance_km?: number | null;
  network_type?: string | null;
};

export async function fetchDpdPontos(query: {
  address?: string;
  postalCode?: string;
  city?: string;
  country?: string;
  limit?: number;
}): Promise<DpdPonto[]> {
  const params = new URLSearchParams();
  if (query.address?.trim()) params.set("address", query.address.trim());
  if (query.postalCode?.trim()) params.set("postal_code", query.postalCode.trim());
  if (query.city?.trim()) params.set("city", query.city.trim());
  if (query.country?.trim()) params.set("country", query.country.trim());
  params.set("limit", String(query.limit ?? 10));
  const data = await cloudFetchJson<{ items?: DpdPonto[] }>(`/shipping/dpd-pontos?${params.toString()}`);
  return Array.isArray(data.items) ? data.items : [];
}

export async function createCloudOrder(payload: {
  items: { product_id: string; quantity: number }[];
  full_name: string;
  phone: string;
  address: string;
  city: string;
  postal_code: string;
  country?: string;
  company_name?: string;
  vat_number?: string;
  payment_method: string;
  shipping_method?: string;
  notes?: string;
  dpd_ponto?: DpdPonto;
  stripe_payment_intent_id?: string;
  stripe_checkout_session_id?: string;
  /** Order channel: samphone.eu | mobile-app | website */
  source?: string;
}): Promise<CloudOrder> {
  const data = await cloudFetchJson<unknown>("/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source: "samphone.eu", ...payload }),
  });
  return mapCloudOrder(data) ?? { id: "ok", createdAt: new Date().toISOString(), status: "processing", lines: [] };
}

export async function cancelCloudOrder(orderId: string): Promise<void> {
  await cloudFetchJson(`/orders/${encodeURIComponent(orderId)}/cancel`, { method: "POST" });
}

export const CHECKOUT_DRAFT_KEY = "samphone-checkout-draft";

export type CheckoutDraft = {
  items: { productId: string; quantity: number }[];
  full_name: string;
  phone: string;
  address: string;
  city: string;
  postal_code: string;
  country: string;
  company_name?: string;
  vat_number?: string;
  shipping_method: string;
  payment_method: string;
  notes: string;
  dpd_ponto?: DpdPonto;
  stripe_checkout_session_id?: string;
};

export type QrShopIntentResponse = {
  payment_id: string;
  status_token: string;
  client_secret: string;
  amount_cents: number;
  amount_eur: number;
  currency: string;
  status: string;
  publishable_key: string;
  purpose: string;
  payment_method_types?: string[];
};

export type QrShopStatusResponse = {
  payment_id: string;
  amount_cents: number;
  amount_eur: number;
  currency: string;
  status: string;
  raw_status?: string;
  message: string;
  customer_name?: string;
  customer_email?: string;
  payment_reference?: string;
  purpose?: string;
};

/** Create a customer-entered-amount PaymentIntent for the shop QR /pay page. */
export async function createQrShopPaymentIntent(input: {
  amount: string | number;
  customerName?: string;
  customerEmail?: string;
  paymentReference?: string;
}): Promise<QrShopIntentResponse> {
  return cloudFetchJson<QrShopIntentResponse>("/payments/qr/intent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      amount: input.amount,
      customer_name: input.customerName || "",
      customer_email: input.customerEmail || "",
      payment_reference: input.paymentReference || "",
    }),
  });
}

/** Poll QR payment status. Requires the opaque status_token from create. */
export async function fetchQrShopPaymentStatus(
  paymentId: string,
  statusToken: string,
): Promise<QrShopStatusResponse> {
  const id = encodeURIComponent(String(paymentId || "").trim());
  const token = encodeURIComponent(String(statusToken || "").trim());
  return cloudFetchJson<QrShopStatusResponse>(`/payments/qr/${id}?token=${token}`);
}

export async function fetchAdminQrPayments(
  limit = 100,
  authToken?: string,
): Promise<{ items: Record<string, unknown>[]; count?: number }> {
  const data = await cloudFetchJson<unknown>(`/admin/qr-payments?limit=${limit}`, {
    headers: authHeaders(authToken),
  });
  if (data && typeof data === "object" && Array.isArray((data as { items?: unknown }).items)) {
    return data as { items: Record<string, unknown>[]; count?: number };
  }
  return { items: [] };
}

export async function startStripeCheckout(
  items: { productId: string; quantity: number }[],
  extra?: {
    successPath?: string;
    shippingMethod?: string;
    country?: string;
    paymentMethod?: string;
    fullName?: string;
    phone?: string;
    address?: string;
    city?: string;
    postalCode?: string;
  },
): Promise<{ url: string; sessionId: string }> {
  if (items.length === 0) throw new WooCommerceFetchError("Cart is empty.");
  const cartItems = items.map((row) => ({ product_id: row.productId, quantity: row.quantity }));
  try {
    await cloudFetchJson("/cart", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: cartItems }),
    });
  } catch {
    /* Checkout session still recalculates amounts server-side. */
  }
  const origin = window.location.origin;
  const successPath = extra?.successPath ?? "/checkout?checkout=success";
  const data = await cloudFetchJson<{
    url?: string;
    checkout_url?: string;
    session_url?: string;
    session_id?: string;
    checkout_session_id?: string;
  }>("/payments/stripe/checkout-session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      success_url: `${origin}${successPath}`,
      cancel_url: `${origin}/cart?checkout=cancel`,
      items: cartItems,
      shipping_method: extra?.shippingMethod || "",
      country: extra?.country || "",
      payment_method: extra?.paymentMethod || "",
      full_name: extra?.fullName || "",
      phone: extra?.phone || "",
      address: extra?.address || "",
      city: extra?.city || "",
      postal_code: extra?.postalCode || "",
    }),
  });
  const url = data.url || data.checkout_url || data.session_url;
  const sessionId = data.session_id || data.checkout_session_id || "";
  if (!url) throw new WooCommerceFetchError("Checkout session did not return a URL.");
  return { url, sessionId };
}

export type AdminWholesaleUser = {
  id: string;
  email: string;
  name: string;
  role?: string;
  createdAt?: string;
  accountType?: string;
  wholesaleStatus?: string;
  isWholesale?: boolean;
  isWholesaleRole?: boolean;
  accountDiscountPercent?: number;
  personalPricing?: import("@/lib/customer-price").PersonalPricingRule[];
  businessName?: string;
  vatNumber?: string;
  businessType?: string;
  companyAddress?: string;
  phone?: string;
  source?: string;
};

const PLACEHOLDER_EMAIL_RE =
  /@(example\.(com|org|net)|test\.com|mailinator\.com|faker\.local)$/i;
const PLACEHOLDER_NAME_RE = /^(example|test|demo|sample)(\s+user)?$/i;

export function isPlaceholderAdminUser(
  row: Partial<AdminWholesaleUser> | Record<string, unknown> | null | undefined,
): boolean {
  if (!row) return true;
  const rec = row as Record<string, unknown>;
  const email = String(rec.email || "").trim().toLowerCase();
  const name = String(rec.name || rec.display_name || "").trim();
  const login = String(rec.login || rec.user_login || "").trim().toLowerCase();
  if (!email && !name && !login) return true;
  if (PLACEHOLDER_EMAIL_RE.test(email)) return true;
  if (PLACEHOLDER_NAME_RE.test(name) || PLACEHOLDER_NAME_RE.test(login)) return true;
  if (login === "example" || login === "demo" || login === "testuser") return true;
  return false;
}

function asIsoDate(raw: unknown): string | undefined {
  if (typeof raw === "string" && raw.trim()) {
    const d = new Date(raw);
    return Number.isNaN(d.getTime()) ? raw.trim() : d.toISOString();
  }
  if (typeof raw === "number" && Number.isFinite(raw) && raw > 0) {
    const ms = raw > 1e12 ? raw : raw * 1000;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
  }
  return undefined;
}

/** Milliseconds for newest-first admin lists. Dates win; otherwise Woo/WP numeric ids. */
export function recencyMs(row: Record<string, unknown> | AdminWholesaleUser | null | undefined): number {
  if (!row) return 0;
  const rec = row as Record<string, unknown>;
  const catalogId = Number(rec.wc_id ?? rec.ID);
  const looksLikeProduct = rec.sku != null || rec.title != null || rec.stock_quantity != null || rec.taxonomy_top != null;
  if (looksLikeProduct && Number.isFinite(catalogId) && catalogId > 0) return catalogId;
  const candidates = [
    rec.createdAt,
    rec.created_at,
    rec.date_created,
    rec.dateCreated,
    rec.date_modified,
    rec.updated_at,
    rec.post_date,
    rec.post_modified,
    rec.user_registered,
    rec.joinedAt,
    rec.approvedAt,
    rec.created,
  ];
  for (const raw of candidates) {
    if (raw == null || raw === "") continue;
    if (typeof raw === "number" && Number.isFinite(raw) && raw > 0) {
      return raw > 1e12 ? raw : raw > 1e9 ? raw * 1000 : raw;
    }
    if (typeof raw === "string") {
      const t = Date.parse(raw.includes(" ") && !raw.includes("T") ? raw.replace(" ", "T") : raw);
      if (Number.isFinite(t) && t > 0) return t;
    }
  }
  const wp = Number(rec.wp_id ?? rec.ID);
  if (Number.isFinite(wp) && wp > 0) return wp;
  const digits = Number(String(rec.id ?? "").replace(/\D/g, "").slice(-12));
  return Number.isFinite(digits) ? digits : 0;
}

export function sortNewestFirst<T extends Record<string, unknown> | AdminWholesaleUser>(rows: T[]): T[] {
  return [...rows].sort((a, b) => {
    const diff = recencyMs(b as Record<string, unknown>) - recencyMs(a as Record<string, unknown>);
    if (diff !== 0) return diff;
    const ea = String((a as { email?: string }).email || (a as { title?: string }).title || "");
    const eb = String((b as { email?: string }).email || (b as { title?: string }).title || "");
    return ea.localeCompare(eb);
  });
}

function asAdminUser(raw: unknown): AdminWholesaleUser | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  const email = typeof o.email === "string" ? o.email.trim() : "";
  const id = o.id != null ? String(o.id) : email;
  if (!id && !email) return null;
  const createdAt = asIsoDate(
    o.createdAt ?? o.created_at ?? o.joinedAt ?? o.date_created ?? o.user_registered ?? o.created,
  );
  const phone =
    typeof o.phone === "string"
      ? o.phone.trim()
      : typeof o.phone_number === "string"
        ? o.phone_number.trim()
        : "";
  const display =
    (typeof o.name === "string" && o.name.trim()) ||
    (typeof o.display_name === "string" && o.display_name.trim()) ||
    email.split("@")[0] ||
    id;
  const source = typeof o.source === "string" ? o.source : undefined;
  const websiteAccount = source === "website" || id.startsWith("wp-");
  const rawAccountType =
    typeof o.accountType === "string" ? o.accountType : typeof o.account_type === "string" ? o.account_type : undefined;
  const rawWholesale =
    typeof o.wholesaleStatus === "string"
      ? o.wholesaleStatus
      : typeof o.wholesale_status === "string"
        ? o.wholesale_status
        : undefined;
  const accountTypeNorm = (rawAccountType || (websiteAccount ? "b2c" : undefined) || "").trim().toLowerCase();
  const businessSignal = Boolean(
    (typeof o.businessName === "string" && o.businessName.trim()) ||
      (typeof o.business_name === "string" && o.business_name.trim()) ||
      (typeof o.vatNumber === "string" && o.vatNumber.trim()) ||
      (typeof o.vat_number === "string" && o.vat_number.trim()),
  );
  // Normalize empty status for EU B2B so admin Approve matches formatStatus("pending").
  let wholesaleStatus = rawWholesale;
  if (!wholesaleStatus && (accountTypeNorm === "b2b" || businessSignal) && o.isWholesale !== true) {
    wholesaleStatus = "pending";
  }
  return {
    id: id || email,
    email,
    name: display,
    role: typeof o.role === "string" ? o.role : undefined,
    createdAt,
    accountType: rawAccountType || (websiteAccount ? "b2c" : undefined),
    wholesaleStatus,
    isWholesale: (() => {
      const st =
        typeof o.wholesaleStatus === "string"
          ? o.wholesaleStatus
          : typeof o.wholesale_status === "string"
            ? o.wholesale_status
            : "";
      if (String(st).toLowerCase() === "approved") return true;
      if (["pending", "rejected", "suspended"].includes(String(st).toLowerCase())) return false;
      return o.isWholesale === true || o.is_wholesale === true;
    })(),
    accountDiscountPercent: parseAccountDiscountPercent(
      o.accountDiscountPercent ?? o.account_discount_percent ?? o.discountPercent ?? o.discount_percent,
    ),
    personalPricing: parsePersonalPricing(o.personalPricing ?? o.personal_pricing),
    businessName: typeof o.businessName === "string" ? o.businessName : typeof o.business_name === "string" ? o.business_name : undefined,
    vatNumber: typeof o.vatNumber === "string" ? o.vatNumber : typeof o.vat_number === "string" ? o.vat_number : undefined,
    businessType: typeof o.businessType === "string" ? o.businessType : typeof o.business_type === "string" ? o.business_type : undefined,
    companyAddress:
      typeof o.companyAddress === "string"
        ? o.companyAddress
        : typeof o.company_address === "string"
          ? o.company_address
          : undefined,
    phone: phone || undefined,
    source: websiteAccount ? "website" : source,
    isWholesaleRole: o.isWholesaleRole === true || o.is_wholesale_role === true,
  };
}

function unwrapList(data: unknown): unknown[] {
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object") {
    const o = data as Record<string, unknown>;
    if (Array.isArray(o.items)) return o.items;
    if (Array.isArray(o.users)) return o.users;
    if (Array.isArray(o.requests)) return o.requests;
    if (Array.isArray(o.data)) return o.data;
    if (Array.isArray(o.customers)) return o.customers;
    if (Array.isArray(o.products)) return o.products;
  }
  return [];
}

function authHeaders(authToken?: string): HeadersInit {
  const token = (authToken || getStoredApiJwt() || "").trim();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function parseProductPage(data: unknown): {
  total?: number;
  has_more?: boolean;
  items: Record<string, unknown>[];
} {
  const items = unwrapList(data).filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object");
  const o = data && typeof data === "object" ? (data as Record<string, unknown>) : {};
  return {
    items,
    total: typeof o.total === "number" ? o.total : undefined,
    has_more: typeof o.has_more === "boolean" ? o.has_more : undefined,
  };
}

export async function fetchAdminUsers(authToken: string): Promise<AdminWholesaleUser[]> {
  const data = await cloudFetchJson<unknown>("/admin/users", {
    headers: { Authorization: `Bearer ${authToken}` },
  });
  return sortNewestFirst(
    unwrapList(data)
      .map(asAdminUser)
      .filter((u): u is AdminWholesaleUser => u != null && !isPlaceholderAdminUser(u)),
  );
}

export async function fetchAdminWebsiteCustomers(authToken?: string): Promise<AdminWholesaleUser[]> {
  const headers = authHeaders(authToken);
  const pageSize = 2000;
  const all: AdminWholesaleUser[] = [];
  let offset = 0;
  // Keep paging until the API says there are no more WP rows (do not stop early when
  // staff/placeholder filtering shrinks a page below pageSize).
  for (let page = 0; page < 100; page += 1) {
    const data = await cloudFetchJson<unknown>(`/admin/users/website?limit=${pageSize}&offset=${offset}`, {
      headers,
    });
    const chunk = unwrapList(data)
      .map(asAdminUser)
      .filter((u): u is AdminWholesaleUser => u != null && !isPlaceholderAdminUser(u));
    all.push(...chunk);
    const o = data && typeof data === "object" ? (data as { has_more?: boolean; total?: number; limit?: number }) : {};
    const step = typeof o.limit === "number" && o.limit > 0 ? o.limit : pageSize;
    offset += step;
    if (o.has_more === false) break;
    if (typeof o.total === "number" && offset >= o.total) break;
    // Empty page with unknown has_more → stop; otherwise keep going.
    if (chunk.length === 0 && o.has_more !== true) break;
  }
  return sortNewestFirst(all);
}

export async function fetchAdminWholesaleRequests(authToken: string): Promise<AdminWholesaleUser[]> {
  const data = await cloudFetchJson<unknown>("/admin/wholesale-requests", {
    headers: { Authorization: `Bearer ${authToken}` },
  });
  return sortNewestFirst(
    unwrapList(data)
      .map(asAdminUser)
      .filter((u): u is AdminWholesaleUser => u != null && !isPlaceholderAdminUser(u)),
  );
}

export async function fetchAdminUserDiscounts(
  authToken: string,
  userId: string,
  email?: string,
): Promise<{ items: unknown[] }> {
  try {
    const q = email && email.includes("@") ? `?email=${encodeURIComponent(email)}` : "";
    const data = await cloudFetchJson<unknown>(`/admin/users/${encodeURIComponent(userId)}/discounts${q}`, {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (data && typeof data === "object" && Array.isArray((data as { items?: unknown }).items)) {
      return { items: (data as { items: unknown[] }).items };
    }
    if (Array.isArray(data)) return { items: data };
  } catch {
    /* optional */
  }
  return { items: [] };
}

export async function createAdminUserDiscount(
  authToken: string,
  userId: string,
  body: Record<string, unknown>,
): Promise<void> {
  await cloudFetchJson(`/admin/users/${encodeURIComponent(userId)}/discounts`, {
    method: "POST",
    headers: { Authorization: `Bearer ${authToken}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** Site-wide discount for every signed-in customer (`user_id=__all__`). */
export async function createAdminGlobalDiscount(
  authToken: string,
  body: Record<string, unknown>,
): Promise<void> {
  return createAdminUserDiscount(authToken, "__all__", {
    ...body,
    reason: body.reason || "Site-wide discount (all customers)",
  });
}

export async function fetchAdminProductRecord(productId: string): Promise<Record<string, unknown> | null> {
  try {
    const data = await cloudFetchJson<Record<string, unknown>>(`/admin/products/${encodeURIComponent(productId)}`);
    return data && typeof data === "object" ? data : null;
  } catch (e) {
    if (e instanceof WooCommerceFetchError && e.status === 404) return null;
    throw e;
  }
}

export async function patchAdminWholesaleUser(
  authToken: string,
  userId: string,
  body: Record<string, string | boolean | number | null | import("@/lib/customer-price").PersonalPricingRule[]>,
): Promise<void> {
  const headers = { Authorization: `Bearer ${authToken}`, "Content-Type": "application/json" };
  const payload = JSON.stringify(body);
  const paths = [`/admin/users/${encodeURIComponent(userId)}`, `/admin/wholesale-requests/${encodeURIComponent(userId)}`];
  let last: unknown = null;
  for (const path of paths) {
    try {
      await cloudFetchJson(path, { method: "PATCH", headers, body: payload });
      return;
    } catch (e) {
      last = e;
      if (e instanceof WooCommerceFetchError && e.status === 404) continue;
      throw e;
    }
  }
  throw last instanceof Error ? last : new WooCommerceFetchError("Could not update wholesale account.");
}

export async function deleteAdminUser(authToken: string, userId: string, email?: string): Promise<void> {
  const headers = { Authorization: `Bearer ${authToken}` };
  const qs = email ? `?email=${encodeURIComponent(email)}` : "";
  await cloudFetchJson(`/admin/users/${encodeURIComponent(userId)}${qs}`, {
    method: "DELETE",
    headers,
  });
}

export async function fetchAdminStats(authToken?: string): Promise<{
  total_orders?: number;
  total_revenue?: number;
  total_customers?: number;
  total_products?: number;
  low_stock?: number;
  out_of_stock?: number;
}> {
  const headers = authToken ? { Authorization: `Bearer ${authToken}` } : undefined;
  return cloudFetchJson("/admin/stats", headers ? { headers } : undefined);
}

export async function fetchAdminOrders(
  limit = 80,
  authToken?: string,
): Promise<{
  items: Record<string, unknown>[];
  counts?: { all?: number; website?: number; app?: number };
}> {
  const data = await cloudFetchJson<unknown>(`/admin/orders?limit=${limit}`, {
    headers: authHeaders(authToken),
  });
  if (data && typeof data === "object" && Array.isArray((data as { items?: unknown }).items)) {
    return data as { items: Record<string, unknown>[]; counts?: { all?: number; website?: number; app?: number } };
  }
  if (Array.isArray(data)) return { items: data as Record<string, unknown>[] };
  return { items: [] };
}

export async function returnAdminOrderAmount(
  orderId: string,
  authToken?: string,
): Promise<Record<string, unknown>> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  return cloudFetchJson<Record<string, unknown>>(
    `/admin/orders/${encodeURIComponent(id)}/return-amount`,
    { method: "POST", headers: authHeaders(authToken) },
  );
}

export async function fetchAdminOrder(
  orderId: string,
  authToken?: string,
): Promise<Record<string, unknown>> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  return cloudFetchJson<Record<string, unknown>>(`/admin/orders/${encodeURIComponent(id)}`, {
    headers: authHeaders(authToken),
  });
}

export async function editAdminOrder(
  orderId: string,
  body: Record<string, unknown>,
  authToken?: string,
): Promise<Record<string, unknown>> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  return cloudFetchJson<Record<string, unknown>>(`/admin/orders/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { ...authHeaders(authToken), "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function deleteAdminOrder(
  orderId: string,
  authToken?: string,
): Promise<{ ok?: boolean; id?: string }> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  return cloudFetchJson<{ ok?: boolean; id?: string }>(`/admin/orders/${encodeURIComponent(id)}`, {
    method: "DELETE",
    headers: authHeaders(authToken),
  });
}

export type CreateDpdShipmentInput = {
  order_id: string;
  recipient_name: string;
  recipient_address: string;
  recipient_zip_code: string;
  recipient_city: string;
  recipient_country?: string;
  recipient_phone: string;
  recipient_email?: string;
  weight_kg: number;
  num_volumes?: number;
  reference?: string;
  instructions?: string;
  pickup_store_number?: string;
  use_pickup_store?: boolean;
  pickup_store_name?: string;
};

export type DpdShipmentResult = {
  id: string;
  order_id: string;
  num_guia?: string | null;
  label_url?: string | null;
  tracking_url?: string | null;
  status: string;
  carrier?: string;
};

export async function createDpdShipment(
  body: CreateDpdShipmentInput,
  authToken?: string,
): Promise<DpdShipmentResult> {
  return cloudFetchJson<DpdShipmentResult>("/shipments", {
    method: "POST",
    headers: { ...authHeaders(authToken), "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function fetchDpdShipment(
  orderId: string,
  authToken?: string,
): Promise<DpdShipmentResult | null> {
  try {
    return await cloudFetchJson<DpdShipmentResult>(`/shipments/${encodeURIComponent(orderId)}`, {
      headers: authHeaders(authToken),
    });
  } catch (e) {
    if (e instanceof WooCommerceFetchError && e.status === 404) return null;
    throw e;
  }
}

/** Download the DPD label PDF for an order (authenticated). */
export async function downloadDpdLabel(orderId: string, authToken?: string, filename?: string): Promise<void> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  const headers = new Headers(authHeaders(authToken));
  headers.set("Accept", "application/pdf");
  const urls = cloudRequestUrls(`/shipments/${encodeURIComponent(id)}/label`);
  let lastErr: Error | null = null;
  for (const url of urls) {
    try {
      const res = await fetchWithTimeout(url, { headers });
      if (!res.ok) {
        lastErr = new WooCommerceFetchError(await res.text().catch(() => "Label download failed"), res.status);
        continue;
      }
      const blob = await res.blob();
      const objectUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = objectUrl;
      a.download = filename || `dpd-label-${id}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(objectUrl);
      return;
    } catch (e) {
      lastErr = e instanceof Error ? e : new Error("Label download failed");
    }
  }
  throw lastErr || new Error("Label download failed");
}

async function fetchAdminFaturaBlob(orderId: string, authToken?: string): Promise<{ blob: Blob; filename: string }> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  const headers = new Headers(authHeaders(authToken));
  headers.set("Accept", "application/pdf");
  const urls = cloudRequestUrls(`/admin/orders/${encodeURIComponent(id)}/fatura.pdf`);
  let lastErr: Error | null = null;
  for (const url of urls) {
    try {
      const res = await fetchWithTimeout(url, { headers });
      if (!res.ok) {
        lastErr = new WooCommerceFetchError(await res.text().catch(() => "Fatura download failed"), res.status);
        continue;
      }
      const cd = res.headers.get("Content-Disposition") || "";
      const match = /filename="?([^";]+)"?/i.exec(cd);
      const filename = match?.[1]?.trim() || `fatura-${id}.pdf`;
      return { blob: await res.blob(), filename };
    } catch (e) {
      lastErr = e instanceof Error ? e : new Error("Fatura download failed");
    }
  }
  throw lastErr || new Error("Fatura download failed");
}

/** Download Portuguese-style ORIGINAL fatura PDF (provisional until AT API). */
export async function downloadAdminFatura(orderId: string, authToken?: string, filename?: string): Promise<void> {
  const { blob, filename: serverName } = await fetchAdminFaturaBlob(orderId, authToken);
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = filename || serverName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objectUrl);
}

/** Open fatura PDF in a new tab ready to print. */
export async function printAdminFatura(orderId: string, authToken?: string): Promise<void> {
  const { blob } = await fetchAdminFaturaBlob(orderId, authToken);
  const objectUrl = URL.createObjectURL(blob);
  const win = window.open(objectUrl, "_blank", "noopener,noreferrer");
  if (!win) {
    URL.revokeObjectURL(objectUrl);
    throw new Error("Pop-up blocked — allow pop-ups to print the fatura.");
  }
  // Revoke after the tab has time to load the blob URL.
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
}

/** Email the fatura PDF to the customer. */
export async function emailAdminFatura(
  orderId: string,
  authToken?: string,
): Promise<{ ok: boolean; email: string; filename: string }> {
  const id = String(orderId || "").trim();
  if (!id) throw new Error("Missing order id");
  return cloudFetchJson<{ ok: boolean; email: string; filename: string }>(
    `/admin/orders/${encodeURIComponent(id)}/fatura/email`,
    { method: "POST", headers: authHeaders(authToken) },
  );
}

export async function fetchAdminCheckoutDrafts(
  limit = 200,
  authToken?: string,
): Promise<{ items: Record<string, unknown>[]; counts?: { checkout_drafts?: number } }> {
  const data = await cloudFetchJson<unknown>(`/admin/checkout-drafts?limit=${limit}`, {
    headers: authHeaders(authToken),
  });
  if (data && typeof data === "object" && Array.isArray((data as { items?: unknown }).items)) {
    return data as { items: Record<string, unknown>[]; counts?: { checkout_drafts?: number } };
  }
  return { items: [] };
}

/** Sync cart to cloud so abandoned-cart emails work (website + app). */
export async function syncCloudCart(
  items: { productId: string; quantity: number; title?: string; price?: number }[],
  subtotal = 0,
): Promise<void> {
  if (!getStoredApiJwt()) return;
  const payload = {
    items: items.map((row) => ({
      product_id: row.productId,
      quantity: row.quantity,
      title: row.title || "",
      price: row.price || 0,
    })),
    subtotal,
  };
  if (items.length === 0) {
    await cloudFetchJson("/cart", { method: "DELETE" }).catch(() => undefined);
    return;
  }
  await cloudFetchJson("/cart", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

/** Sync wishlist + recently viewed for engagement emails (website + app). */
export async function syncEngagementActivity(payload: {
  wishlist?: { product_id: string; title?: string; image?: string }[];
  viewed?: { product_id: string; title?: string; image?: string }[];
}): Promise<void> {
  if (!getStoredApiJwt()) return;
  await cloudFetchJson("/engagement/activity", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function fetchAdminProductList(
  q = "",
  limit = 80,
  offset = 0,
  opts?: { inStock?: boolean | null; newArrival?: boolean | null },
): Promise<{
  total?: number;
  has_more?: boolean;
  items: Record<string, unknown>[];
}> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  params.set("sort", "date_desc");
  if (opts?.inStock === true) params.set("in_stock", "true");
  if (opts?.inStock === false) params.set("in_stock", "false");
  if (opts?.newArrival === true) params.set("new_arrival", "true");
  if (opts?.newArrival === false) params.set("new_arrival", "false");
  const qs = params.toString();
  let lastError: unknown = null;
  const jwt = getStoredApiJwt();
  if (jwt) {
    try {
      const page = parseProductPage(await cloudFetchJson<unknown>(`/admin/products?${qs}`));
      // Empty exact filter (e.g. no OOS) is still a valid admin response — don't fall back to public catalog.
      if (page.items.length || page.total != null || opts?.inStock != null || opts?.newArrival != null) {
        const more =
          Boolean(page.has_more) ||
          (page.total != null && offset + page.items.length < page.total) ||
          (page.has_more == null && page.total == null && page.items.length >= limit);
        return {
          items: sortNewestFirst(page.items),
          total: page.total,
          has_more: more,
        };
      }
    } catch (err) {
      lastError = err;
    }
  }
  const catalogPage = parseProductPage(
    await cloudFetchJson<unknown>(`/products?${qs}`).catch(() => ({ items: [] })),
  );
  if (!catalogPage.items.length && lastError instanceof Error) throw lastError;
  const more =
    Boolean(catalogPage.has_more) ||
    (catalogPage.total != null && offset + catalogPage.items.length < catalogPage.total) ||
    (catalogPage.has_more == null && catalogPage.total == null && catalogPage.items.length >= limit);
  return {
    items: sortNewestFirst(catalogPage.items),
    total: catalogPage.total,
    has_more: more,
  };
}

export async function editAdminProduct(
  productId: string,
  body: Record<string, string | boolean | number | null>,
): Promise<Record<string, unknown>> {
  const updated = await cloudFetchJson<Record<string, unknown>>(
    `/admin/products/${encodeURIComponent(productId)}/edit`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    },
  );
  clearModelCatalogCaches();
  return updated;
}

/** Admin-curated New Arrivals toggle — drives /new + home New Arrivals carousel. */
export async function setAdminNewArrival(
  productId: string,
  newArrival: boolean,
): Promise<{ id?: string; new_arrival?: boolean }> {
  const updated = await cloudFetchJson<{ id?: string; new_arrival?: boolean }>(
    `/admin/products/${encodeURIComponent(productId)}/new-arrival`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_arrival: newArrival }),
      cache: "no-store",
    },
  );
  clearModelCatalogCaches();
  return updated;
}

export const NEW_ARRIVAL_CHANGED_EVENT = "samphone:new-arrival-changed";

export function notifyNewArrivalChanged(productId: string, newArrival: boolean) {
  clearNewArrivalsClientCache();
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent(NEW_ARRIVAL_CHANGED_EVENT, { detail: { productId, newArrival } }),
  );
}

export async function createAdminProduct(body: {
  name: string;
  sku?: string;
  b2b_price?: number | null;
  b2c_price?: number | null;
  image_url?: string;
  stock_quantity?: number | null;
  description?: string;
  taxonomy_top?: string;
  taxonomy_sub?: string;
}): Promise<Record<string, unknown>> {
  const created = await cloudFetchJson<Record<string, unknown>>("/admin/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  clearModelCatalogCaches();
  return created;
}

export async function deleteAdminProduct(productId: string): Promise<void> {
  await cloudFetchJson(`/admin/products/${encodeURIComponent(productId)}`, {
    method: "DELETE",
    cache: "no-store",
  });
  clearModelCatalogCaches();
}

/** Upload a product image file (admin edit). Returns public image_url override. */
export async function uploadAdminProductImage(
  productId: string,
  file: File,
  authToken?: string,
): Promise<{ ok: boolean; image_url: string; product?: Record<string, unknown> }> {
  const id = String(productId || "").trim();
  if (!id) throw new Error("Missing product id");
  if (!file) throw new Error("Choose an image file");
  const fd = new FormData();
  fd.append("file", file);
  const headers: Record<string, string> = { Accept: "application/json" };
  const jwt = (authToken || getStoredApiJwt() || "").trim();
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  return cloudFetchJson<{ ok: boolean; image_url: string; product?: Record<string, unknown> }>(
    `/admin/products/${encodeURIComponent(id)}/image`,
    { method: "POST", headers, body: fd },
  );
}

export async function patchAdminProduct(
  authToken: string,
  productId: string,
  body: Record<string, string | boolean | number | null>,
): Promise<void> {
  await cloudFetchJson(`/admin/products/${encodeURIComponent(productId)}`, {
    method: "PATCH",
    headers: { Authorization: `Bearer ${authToken}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function submitContactLead(body: {
  name: string;
  email: string;
  subject?: string;
  message: string;
}): Promise<void> {
  const { getRecaptchaToken } = await import("@/lib/recaptcha");
  const recaptcha_token = await getRecaptchaToken("contact");
  await cloudFetchJson("/leads/contact", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, recaptcha_token }),
  });
}

export async function subscribeNewsletter(
  email: string,
  opts?: { marketingOptIn?: boolean; recaptchaToken?: string },
): Promise<void> {
  const { getRecaptchaToken } = await import("@/lib/recaptcha");
  const recaptcha_token = opts?.recaptchaToken ?? (await getRecaptchaToken("newsletter"));
  await cloudFetchJson("/leads/newsletter", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      marketing_opt_in: opts?.marketingOptIn === true,
      recaptcha_token,
    }),
  });
}

export async function submitRepairLead(body: Record<string, unknown>): Promise<void> {
  await cloudFetchJson("/leads/repair", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function submitTradeInLead(body: Record<string, unknown>): Promise<void> {
  await cloudFetchJson("/leads/trade-in", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/* —— Admin: automatic product image finder —— */

function adminAuthHeaders(token?: string | null): HeadersInit {
  const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/json" };
  const jwt = (token || getStoredApiJwt() || "").trim();
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  return headers;
}

export async function fetchImageFinderStatus(token?: string | null) {
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/status", {
    headers: adminAuthHeaders(token),
  });
}

export async function fetchImageFinderMissing(
  opts: { q?: string; limit?: number; offset?: number; token?: string | null } = {},
) {
  const params = new URLSearchParams();
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  params.set("limit", String(opts.limit ?? 40));
  params.set("offset", String(opts.offset ?? 0));
  return cloudFetchJson<{
    items: Record<string, unknown>[];
    total?: number;
    has_more?: boolean;
  }>(`/admin/image-finder/missing?${params}`, { headers: adminAuthHeaders(opts.token) });
}

export async function fetchImageFinderItems(
  opts: { status?: string; jobId?: number; limit?: number; offset?: number; token?: string | null } = {},
) {
  const params = new URLSearchParams();
  if (opts.status) params.set("status", opts.status);
  if (opts.jobId != null) params.set("job_id", String(opts.jobId));
  params.set("limit", String(opts.limit ?? 40));
  params.set("offset", String(opts.offset ?? 0));
  return cloudFetchJson<{
    items: { item: Record<string, unknown>; top_candidate?: Record<string, unknown> | null }[];
    total?: number;
  }>(`/admin/image-finder/items?${params}`, { headers: adminAuthHeaders(opts.token) });
}

export async function fetchImageFinderItemDetail(itemId: number, token?: string | null) {
  return cloudFetchJson<{
    item: Record<string, unknown>;
    candidates: Record<string, unknown>[];
    logs: Record<string, unknown>[];
  }>(`/admin/image-finder/items/${itemId}`, { headers: adminAuthHeaders(token) });
}

export async function fetchImageFinderLogs(
  opts: { jobId?: number; itemId?: number; limit?: number; token?: string | null } = {},
) {
  const params = new URLSearchParams();
  if (opts.jobId != null) params.set("job_id", String(opts.jobId));
  if (opts.itemId != null) params.set("item_id", String(opts.itemId));
  params.set("limit", String(opts.limit ?? 100));
  return cloudFetchJson<{ items: Record<string, unknown>[] }>(`/admin/image-finder/logs?${params}`, {
    headers: adminAuthHeaders(opts.token),
  });
}

export async function startImageFinderBatch(
  body: {
    dry_run?: boolean;
    batch_size?: number;
    auto_apply?: boolean;
    product_ids?: string[];
    download_images?: boolean;
    custom_query?: string;
  },
  token?: string | null,
) {
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/batch", {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify({
      dry_run: body.dry_run ?? true,
      batch_size: body.batch_size ?? 5,
      auto_apply: body.auto_apply ?? false,
      product_ids: body.product_ids,
      download_images: body.download_images ?? true,
      custom_query: body.custom_query,
    }),
  });
}

export async function retryImageFinderItem(
  itemId: number,
  body: { dry_run?: boolean | null; auto_apply?: boolean } = {},
  token?: string | null,
) {
  return cloudFetchJson<Record<string, unknown>>(`/admin/image-finder/items/${itemId}/retry`, {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify(body),
  });
}

export async function approveImageFinderCandidate(
  candidateId: number,
  opts: {
    dry_run?: boolean;
    acknowledge_uncertain?: boolean;
    token?: string | null;
  } = {},
) {
  return cloudFetchJson<Record<string, unknown>>(`/admin/image-finder/candidates/${candidateId}/approve`, {
    method: "POST",
    headers: adminAuthHeaders(opts.token),
    body: JSON.stringify({
      dry_run: opts.dry_run ?? false,
      acknowledge_uncertain: opts.acknowledge_uncertain ?? false,
    }),
  });
}

export async function rejectImageFinderCandidate(candidateId: number, token?: string | null) {
  return cloudFetchJson<Record<string, unknown>>(`/admin/image-finder/candidates/${candidateId}/reject`, {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify({}),
  });
}

export async function previewSupplierCatalogue(
  file: File,
  opts: { companionImages?: File[]; token?: string | null } = {},
) {
  const fd = new FormData();
  fd.append("file", file);
  for (const img of opts.companionImages || []) fd.append("images", img);
  const headers: Record<string, string> = { Accept: "application/json" };
  const jwt = (opts.token || getStoredApiJwt() || "").trim();
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/supplier-catalogue/preview", {
    method: "POST",
    headers,
    body: fd,
  });
}

export async function previewLocalImages(
  images: File[],
  opts: { mapping?: File | null; token?: string | null } = {},
) {
  const fd = new FormData();
  for (const img of images) fd.append("files", img);
  if (opts.mapping) fd.append("mapping", opts.mapping);
  const headers: Record<string, string> = { Accept: "application/json" };
  const jwt = (opts.token || getStoredApiJwt() || "").trim();
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/local-images/preview", {
    method: "POST",
    headers,
    body: fd,
  });
}

export async function applyStagedImageFinderRows(
  body: {
    session_id: string;
    row_keys: string[];
    confirm: boolean;
    confirm_commercial_permission: boolean;
    dry_run?: boolean;
  },
  token?: string | null,
) {
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/staged/apply", {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify({
      session_id: body.session_id,
      row_keys: body.row_keys,
      confirm: body.confirm,
      confirm_commercial_permission: body.confirm_commercial_permission,
      dry_run: body.dry_run ?? true,
    }),
  });
}

export async function fetchCatalogueImageInventory(token?: string | null) {
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/catalogue-images", {
    headers: adminAuthHeaders(token),
  });
}

export async function runImageFinderAutoFind(
  body: {
    mode?: "scan_only" | "validate" | "auto_apply";
    batch_size?: number;
    offset?: number;
    max_products?: number;
    download_validate?: boolean;
    include_web?: boolean;
    confirm_auto_apply?: boolean;
    admin_confirmed_permission?: boolean;
    q?: string;
    min_auto_score?: number;
    refresh_index?: boolean;
  } = {},
  token?: string | null,
) {
  return cloudFetchJson<Record<string, unknown>>("/admin/image-finder/auto-find", {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify({
      mode: body.mode ?? "scan_only",
      batch_size: body.batch_size ?? 10,
      offset: body.offset ?? 0,
      max_products: body.max_products ?? 25,
      download_validate: body.download_validate ?? false,
      include_web: body.include_web ?? true,
      confirm_auto_apply: body.confirm_auto_apply ?? false,
      admin_confirmed_permission: body.admin_confirmed_permission ?? false,
      q: body.q?.trim() || undefined,
      min_auto_score: body.min_auto_score ?? 0.5,
      refresh_index: body.refresh_index ?? false,
    }),
  });
}

/* —— Admin: image rights evidence register (not live catalogue) —— */

export async function fetchImageRightsMeta(token?: string | null) {
  return cloudFetchJson<{
    statuses: { id: string; label: string }[];
    verified_statuses: string[];
    evidence_types: string[];
    catalogue_apply_enabled: boolean;
    disclaimer: string;
  }>("/admin/image-rights/meta", { headers: adminAuthHeaders(token) });
}

export async function fetchImageRightsSummary(token?: string | null) {
  return cloudFetchJson<{
    total_groups: number;
    by_status: Record<string, number>;
    pending_products_affected: number;
    verified_products_affected: number;
    evidence_records: number;
    catalogue_apply_enabled: boolean;
    note: string;
  }>("/admin/image-rights/summary", { headers: adminAuthHeaders(token) });
}

export async function fetchImageRightsGroups(
  opts: {
    status?: string;
    q?: string;
    limit?: number;
    offset?: number;
    token?: string | null;
  } = {},
) {
  const params = new URLSearchParams();
  if (opts.status) params.set("status", opts.status);
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  params.set("limit", String(opts.limit ?? 40));
  params.set("offset", String(opts.offset ?? 0));
  return cloudFetchJson<{
    items: Record<string, unknown>[];
    total: number;
    limit: number;
    offset: number;
    has_more: boolean;
    status_labels: Record<string, string>;
  }>(`/admin/image-rights/groups?${params}`, { headers: adminAuthHeaders(opts.token) });
}

export async function fetchImageRightsGroupDetail(groupId: number, token?: string | null) {
  return cloudFetchJson<{
    item: Record<string, unknown>;
    status_labels: Record<string, string>;
  }>(`/admin/image-rights/groups/${groupId}`, { headers: adminAuthHeaders(token) });
}

export async function syncImageRightsRegister(
  body: { max_groups?: number } = {},
  token?: string | null,
) {
  return cloudFetchJson<Record<string, unknown>>("/admin/image-rights/sync", {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify(body),
  });
}

export async function addImageRightsEvidence(
  groupId: number,
  body: { evidence_type: string; summary: string; reference_url?: string },
  token?: string | null,
) {
  return cloudFetchJson<{
    ok: boolean;
    evidence: Record<string, unknown>;
    item: Record<string, unknown>;
  }>(`/admin/image-rights/groups/${groupId}/evidence`, {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify(body),
  });
}

export async function setImageRightsStatus(
  groupId: number,
  body: { status: string; notes?: string },
  token?: string | null,
) {
  return cloudFetchJson<{
    ok: boolean;
    item: Record<string, unknown>;
    catalogue_apply_enabled: boolean;
    message: string;
  }>(`/admin/image-rights/groups/${groupId}/status`, {
    method: "POST",
    headers: adminAuthHeaders(token),
    body: JSON.stringify(body),
  });
}

export { cloudFetchJson };
