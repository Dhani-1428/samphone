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
import { hayMatchesModel, modelAliases, titleConflictsWithBrand } from "@/lib/model-aliases";
import { canonicalMenuLabel, isCatalogDeviceModel, menuBrandsForModel, menuLabelKey } from "@/lib/nav-model-menu";
import type { WooCategory, WooProduct } from "@/lib/woocommerce";
import { WooCommerceFetchError, catalogHasRealImage, normalizeProductGallery, fillColorSwatchImages } from "@/lib/woocommerce";
import { parseAccountDiscountPercent, parsePersonalPricing } from "@/lib/customer-price";
import { sortNewest } from "@/lib/woo-product-filters";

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
  if (/^<!doctype html/i.test(trimmed) || /^<html/i.test(trimmed)) {
    return "The account service is temporarily unavailable. Please try again.";
  }
  try {
    const parsed = JSON.parse(trimmed) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail.trim()) return parsed.detail;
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
    p === "/auth/clerk-sync" ||
    p === "/auth/mfa/setup" ||
    p === "/auth/mfa/verify" ||
    p === "/contact" ||
    p === "/newsletter" ||
    p.startsWith("/leads/") ||
    p === "/translate"
  );
}

function isPublicCatalogPath(path: string): boolean {
  const p = path.split("?")[0];
  return (
    p === "/products" ||
    p === "/products-search" ||
    p === "/featured" ||
    p === "/new-arrivals" ||
    p === "/home-rails" ||
    p === "/categories" ||
    p === "/banners" ||
    p === "/related" ||
    p === "/brands" ||
    p.startsWith("/brands/") ||
    p === "/health"
  );
}

function cloudRequestUrls(path: string): string[] {
  const suffix = path.startsWith("/") ? path : `/${path}`;
  const primary = path.startsWith("http") ? path : `${SAMPHONE_API_BASE}${suffix}`;
  const absolute = `${SAMPHONE_CLOUD_ORIGIN}/api${suffix}`;
  if (primary === absolute) return [primary];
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
  if (jwt && !headers.has("Authorization") && !isPublicAuthPath(path) && !isPublicCatalogPath(path)) {
    headers.set("Authorization", `Bearer ${jwt}`);
  }
  const urls = cloudRequestUrls(path);
  let lastError: WooCommerceFetchError | null = null;
  for (let i = 0; i < urls.length; i += 1) {
    const url = urls[i];
    let res: Response;
    try {
      res = await fetchWithTimeout(url, { ...init, headers });
    } catch {
      lastError = new WooCommerceFetchError(`Network request failed: ${url.split("?")[0]}`);
      if (i === 0) {
        await new Promise((r) => setTimeout(r, 350));
        try {
          res = await fetchWithTimeout(url, { ...init, headers });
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
  const dealerOnly =
    truthyFlag(p.dealerOnly) ||
    truthyFlag(p.dealer_only) ||
    truthyFlag(specs.dealerOnly) ||
    truthyFlag(specs.dealer_only) ||
    truthyFlag(specs["Dealer only"]) ||
    /dealer[\s_-]*only/i.test(JSON.stringify(p));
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
  const retail = money(p.retailPrice) || money(p.b2c_price) || money(p.price);
  const wholesale = money(p.wholesalePrice) || money(p.b2b_price);
  const price = retail || wholesale;
  const extras = dealerFields(p);
  return normalizeProductGallery({
    id: wcId || Math.abs(hashString(uuid)),
    cloudId: uuid || undefined,
    name: p.title || p.name || "",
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
    modelLabel: typeof p.model === "string" && p.model.trim() ? p.model.trim() : undefined,
  });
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

function mapItems(raw: unknown): WooProduct[] {
  const items = Array.isArray(raw)
    ? raw
    : raw && typeof raw === "object" && Array.isArray((raw as ListEnvelope<CloudProduct>).items)
      ? (raw as ListEnvelope<CloudProduct>).items!
      : [];
  const out: WooProduct[] = [];
  const seen = new Set<string>();
  for (const row of items) {
    const p = mapCloudProduct(row as CloudProduct);
    if (!p || !catalogHasRealImage(p)) continue;
    const key = p.cloudId || `wc:${p.id}:${p.slug || p.name}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(p);
  }
  return out;
}

export async function fetchCloudProductsPage(offset: number, limit = 100): Promise<WooProduct[]> {
  const page = await fetchCloudProductList({ offset: String(Math.max(0, offset)) }, limit);
  return page.items;
}

export async function fetchCloudNewArrivals(limit = 100): Promise<WooProduct[]> {
  const want = Math.max(8, Math.min(Math.floor(limit) || 100, 100));
  try {
    const items = mapItems(
      await cloudFetchJson<ListEnvelope<CloudProduct>>(`/new-arrivals?limit=${want}`),
    );
    if (items.length) return sortNewest(items).slice(0, want);
  } catch {
    /* /products still has newest-first when this route is down */
  }
  const page = await fetchCloudProductList({ sort: "date_desc" }, want);
  return sortNewest(page.items).slice(0, want);
}

export async function fetchCloudFeatured(limit = 24): Promise<WooProduct[]> {
  try {
    const data = await cloudFetchJson<ListEnvelope<CloudProduct>>(`/featured?limit=${limit}`);
    const items = mapItems(data);
    if (items.length) return items;
  } catch {
    /* /products still has the catalog when this route is 503 */
  }
  const page = await fetchCloudProductList({ best_seller: "true" }, limit);
  return page.items;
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
}

type CloudModelRow = { name: string; slug: string; brand: string };

function parseCloudModelRows(data: unknown): CloudModelRow[] {
  const rows = Array.isArray(data) ? data : [];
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
  const want = key === "apple" ? "iphone" : key;
  const keys =
    key === "honor"
      ? ["honor", "huawei"]
      : key === "oppo-reno"
        ? ["oppo-reno", "oppo"]
        : key === "iphone" || key === "apple"
          ? [key, key === "iphone" ? "apple" : "iphone"]
          : [key];
  const [batches, catalog] = await Promise.all([
    Promise.all(keys.map((item) => fetchBrandModelRows(item).catch(() => [] as CloudModelRow[]))),
    fetchCloudAllModels().catch(() => [] as CloudModelRow[]),
  ]);
  const seen = new Set<string>();
  const out: CloudModelRow[] = [];
  const push = (row: CloudModelRow) => {
    const label = canonicalMenuLabel(row.name, want);
    if (!isCatalogDeviceModel(label) && !isCatalogDeviceModel(row.name)) return;
    const id = menuLabelKey(label, want);
    if (!id || seen.has(id)) return;
    seen.add(id);
    out.push({ ...row, name: label });
  };
  for (const batch of batches) {
    for (const row of batch) {
      if (key === "honor" && !/\bhonor\b/i.test(row.name) && row.brand.toLowerCase() !== "honor") continue;
      if (!menuBrandsForModel(row.name, row.brand || want).includes(want) && key !== "honor") continue;
      push(row);
    }
  }
  for (const row of catalog) {
    if (!menuBrandsForModel(row.name, row.brand).includes(want)) continue;
    push(row);
  }
  return out;
}

export async function fetchCloudBanners(): Promise<{ id: number; src: string; alt: string }[]> {
  const data = await cloudFetchJson<ListEnvelope<{ id?: string | number; wc_id?: number; src?: string; image?: string; image_url?: string; title?: string }>>(
    "/banners",
  );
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
): Promise<{ items: WooProduct[]; total: number; hasMore: boolean; rawCount: number }> {
  const offset = query.offset ?? "0";
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  params.set("offset", offset);
  for (const [k, v] of Object.entries(query)) {
    if (k === "limit" || k === "offset") continue;
    if (v != null && v !== "") params.set(k, v);
  }
  const data = await cloudFetchJson<ListEnvelope<CloudProduct>>(`/products?${params.toString()}`);
  const rawCount = Array.isArray(data.items) ? data.items.length : 0;
  const items = mapItems(data);
  const total = typeof data.total === "number" ? data.total : items.length;
  const offsetNum = Number.parseInt(offset, 10) || 0;
  const hasMore =
    data.has_more === true || (total > 0 && offsetNum + rawCount < total);
  return { items, total, hasMore, rawCount };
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
    const data = await cloudFetchJson<CloudProduct>(`/products/${encodeURIComponent(String(id))}`);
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

export type ClerkSyncFields = {
  name?: string;
  email?: string;
  account_type?: string;
  phone?: string;
  business_name?: string;
  vat_number?: string;
  business_type?: string;
  company_address?: string;
  address?: string;
  city?: string;
  postal_code?: string;
  country?: string;
};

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

export async function cloudAuth(
  path: "/auth/login" | "/auth/register" | "/auth/clerk-sync" | "/auth/admin-login",
  body: Record<string, string | boolean | number | undefined>,
): Promise<CloudAuthSession> {
  const cleaned = Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined && v !== ""));
  const data = await cloudFetchJson<Record<string, unknown>>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cleaned),
  });
  const email = typeof body.email === "string" ? body.email : "";
  const name = typeof body.name === "string" ? body.name : undefined;

  const mfaRequired = data.mfa_required === true || data.mfaRequired === true;
  const mfaToken =
    (typeof data.mfa_token === "string" && data.mfa_token) ||
    (typeof data.mfaToken === "string" && data.mfaToken) ||
    "";
  if (mfaRequired && mfaToken) {
    throw new CloudMfaRequiredError(mfaToken, email);
  }

  const parsed = parseAuthPayload(data, email, name);
  if (!parsed.token) {
    throw new WooCommerceFetchError("Sign-in did not return a session. Please try again.");
  }
  setStoredApiJwt(parsed.token);
  return parsed;
}

export async function clerkSync(clerkToken: string, extra?: ClerkSyncFields): Promise<CloudAuthSession> {
  return cloudAuth("/auth/clerk-sync", {
    clerk_token: clerkToken,
    name: extra?.name,
    email: extra?.email,
    account_type: extra?.account_type,
    phone: extra?.phone,
    business_name: extra?.business_name,
    vat_number: extra?.vat_number,
    business_type: extra?.business_type,
    company_address: extra?.company_address,
    address: extra?.address,
    city: extra?.city,
    postal_code: extra?.postal_code,
    country: extra?.country,
  });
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

export type CloudHomeRails = {
  best: WooProduct[];
  fresh: WooProduct[];
  sections: { key: string; title: string; group?: string; items: WooProduct[] }[];
};

export async function fetchCloudHomeRails(limit = 10, part: "all" | "priority" | "sections" = "all"): Promise<CloudHomeRails> {
  const data = await cloudFetchJson<{
    best?: CloudProduct[];
    fresh?: CloudProduct[];
    sections?: { key?: string; title?: string; category_group?: string; items?: CloudProduct[] }[];
  }>(`/home-rails?part=${part}&limit=${limit}`);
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

function productDedupeKey(p: WooProduct): string {
  return p.cloudId || `wc:${p.id}:${p.slug || p.name}`;
}

function mergeWooProducts(lists: WooProduct[][]): WooProduct[] {
  const seen = new Set<string>();
  const out: WooProduct[] = [];
  for (const list of lists) {
    for (const p of list) {
      const key = productDedupeKey(p);
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(p);
    }
  }
  return out;
}

/** API caps `limit` at 200 (`backend/server.py`). */
const CLOUD_PAGE_SIZE = 200;
const CLOUD_LIST_MAX_PAGES = 250;

export async function fetchCloudAllProducts(
  query: Record<string, string>,
  maxPages = CLOUD_LIST_MAX_PAGES,
  onProgress?: (items: WooProduct[], total: number) => void,
): Promise<WooProduct[]> {
  const all: WooProduct[] = [];
  const seen = new Set<string>();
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
      seen.add(key);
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

/** Load every query (category_group + Woo categories) and merge unique products. */
export async function fetchCloudMergedProducts(
  queries: Record<string, string>[],
  onProgress?: (items: WooProduct[], total: number) => void,
): Promise<WooProduct[]> {
  const unique = queries.filter((q) => Object.keys(q).length > 0);
  if (unique.length === 0) return [];
  if (unique.length === 1) {
    return fetchCloudAllProducts(unique[0], CLOUD_LIST_MAX_PAGES, onProgress);
  }
  const bags: WooProduct[][] = unique.map(() => []);
  const totals = unique.map(() => 0);
  const emit = () => {
    const merged = mergeWooProducts(bags);
    onProgress?.(merged, Math.max(merged.length, ...totals));
  };
  await Promise.all(
    unique.map(async (query, i) => {
      try {
        const list = await fetchCloudAllProducts(query, CLOUD_LIST_MAX_PAGES, (items, total) => {
          bags[i] = items;
          totals[i] = total;
          emit();
        });
        bags[i] = list;
        totals[i] = Math.max(totals[i], list.length);
        emit();
      } catch {
        emit();
      }
    }),
  );
  return mergeWooProducts(bags);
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

const modelCatalogMemory = new Map<string, WooProduct[]>();

function catalogApiBrand(brand?: string): string {
  const key = (brand || "").trim().toLowerCase();
  if (!key) return "";
  return API_BRAND[key] || brand!.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function isBareGenerationAlias(alias: string): boolean {
  return /^\d{1,2}(?:\s+(?:pro(?:\s+max)?|plus|ultra|max|mini|air|lite|fe))*$/i.test(alias.trim());
}

function scopeModelProducts(
  items: WooProduct[],
  brand: string | undefined,
  modelName: string,
  names: string[],
): WooProduct[] {
  const labels = [...names, modelName].map((n) => n.trim()).filter((n) => n.length >= 3);
  return items.filter((p) => {
    const hay = `${p.name} ${p.brand ?? ""}`;
    if (brand && titleConflictsWithBrand(hay, brand)) return false;
    if (labels.some((n) => hayMatchesModel(hay, brand ?? "", n))) return true;
    return false;
  });
}

export function modelCatalogCacheKey(brand?: string, modelSlug?: string, names: string[] = []): string {
  const slug = (modelSlug || names[0] || "").trim().toLowerCase();
  return `${(brand || "").trim().toLowerCase()}::${slug}`;
}

export function peekModelCatalogMemory(brand?: string, modelSlug?: string, names: string[] = []): WooProduct[] {
  return modelCatalogMemory.get(modelCatalogCacheKey(brand, modelSlug, names)) ?? [];
}

export async function fetchCloudProductsForModel(
  names: string[],
  brand?: string,
  modelSlug?: string,
  onProgress?: (items: WooProduct[], total: number) => void,
): Promise<WooProduct[]> {
  const cacheKey = modelCatalogCacheKey(brand, modelSlug, names);
  const cached = modelCatalogMemory.get(cacheKey);
  if (cached?.length) onProgress?.(cached, cached.length);

  const labels = names.map((n) => n.trim()).filter((n) => n.length >= 3);
  const modelName = [...labels].sort((a, b) => b.length - a.length)[0] || (modelSlug || "").replace(/-/g, " ");
  const apiBrand = catalogApiBrand(brand);
  const modelQuery: Record<string, string> = {};
  if (modelSlug?.trim()) modelQuery.model = modelSlug.trim();
  else if (modelName) modelQuery.model = modelName;
  if (apiBrand) modelQuery.brand = apiBrand;

  const remember = (items: WooProduct[], total: number) => {
    const scoped = scopeModelProducts(items, brand, modelName, labels);
    if (scoped.length) modelCatalogMemory.set(cacheKey, scoped);
    onProgress?.(scoped, scoped.length || total);
  };

  if (modelQuery.model) {
    try {
      const byModel = await fetchCloudAllProducts(modelQuery, CLOUD_LIST_MAX_PAGES, remember);
      const scoped = scopeModelProducts(byModel, brand, modelName, names);
      if (scoped.length > 0) {
        modelCatalogMemory.set(cacheKey, scoped);
        remember(scoped, scoped.length);
        return scoped;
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
      if (alias.length >= 4 && alias.length <= 40 && !isBareGenerationAlias(alias)) expanded.add(alias);
    }
  }
  const unique: string[] = [];
  const seen = new Set<string>();
  for (const n of [...expanded].sort((a, b) => b.length - a.length)) {
    const key = n.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    if (n.length >= 5 && n.length <= 48) unique.push(n);
  }
  const queries = unique.slice(0, 4);
  if (queries.length === 0) return cached ?? [];
  const bags = await Promise.all(
    queries.map(async (q) => {
      try {
        return await fetchCloudAllProducts({ q }, CLOUD_LIST_MAX_PAGES);
      } catch {
        return [] as WooProduct[];
      }
    }),
  );
  const merged = scopeModelProducts(mergeWooProducts(bags), brand, modelName, names);
  if (merged.length) modelCatalogMemory.set(cacheKey, merged);
  onProgress?.(merged, merged.length);
  return merged;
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
const ME_CACHE_MS = 30_000;

export async function fetchCloudMe(): Promise<CloudProfile | null> {
  const jwt = getStoredApiJwt();
  if (!jwt) return null;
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
    } catch {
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

export type CloudOrder = {
  id: string;
  createdAt: string;
  status: string;
  totalEur?: number;
  lines: { name: string; qty: number }[];
};

function mapCloudOrder(raw: unknown): CloudOrder | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  const id = o.id != null ? String(o.id) : o.order_id != null ? String(o.order_id) : "";
  if (!id) return null;
  const items = Array.isArray(o.items) ? o.items : Array.isArray(o.lines) ? o.lines : [];
  const lines = items.map((row) => {
    const r = row && typeof row === "object" ? (row as Record<string, unknown>) : {};
    const qty = typeof r.quantity === "number" ? r.quantity : typeof r.qty === "number" ? r.qty : 1;
    const name =
      (typeof r.title === "string" && r.title) ||
      (typeof r.name === "string" && r.name) ||
      (typeof r.product_name === "string" && r.product_name) ||
      "Item";
    return { name, qty };
  });
  const totalRaw = o.total ?? o.totalEur ?? o.amount ?? o.grand_total;
  const totalEur = typeof totalRaw === "number" ? totalRaw : Number.parseFloat(String(totalRaw ?? ""));
  return {
    id,
    createdAt: typeof o.created_at === "string" ? o.created_at : typeof o.createdAt === "string" ? o.createdAt : new Date().toISOString(),
    status: typeof o.status === "string" ? o.status : "processing",
    totalEur: Number.isFinite(totalEur) ? totalEur : undefined,
    lines,
  };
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
    const n = needle.toLowerCase();
    return all.find((o) => o.id.toLowerCase() === n) ?? null;
  } catch {
    return null;
  }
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
}): Promise<CloudOrder> {
  const data = await cloudFetchJson<unknown>("/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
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
};

export async function startStripeCheckout(
  items: { productId: string; quantity: number }[],
  extra?: { successPath?: string },
): Promise<string> {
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
  const data = await cloudFetchJson<{ url?: string; checkout_url?: string; session_url?: string }>(
    "/payments/stripe/checkout-session",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        success_url: `${origin}${successPath}`,
        cancel_url: `${origin}/cart?checkout=cancel`,
        items: cartItems,
      }),
    },
  );
  const url = data.url || data.checkout_url || data.session_url;
  if (!url) throw new WooCommerceFetchError("Checkout session did not return a URL.");
  return url;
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
  return {
    id: id || email,
    email,
    name: display,
    role: typeof o.role === "string" ? o.role : undefined,
    createdAt,
    accountType: typeof o.accountType === "string" ? o.accountType : typeof o.account_type === "string" ? o.account_type : undefined,
    wholesaleStatus:
      typeof o.wholesaleStatus === "string"
        ? o.wholesaleStatus
        : typeof o.wholesale_status === "string"
          ? o.wholesale_status
          : undefined,
    isWholesale: o.isWholesale === true || o.is_wholesale === true,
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
    source: typeof o.source === "string" ? o.source : undefined,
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
  const data = await cloudFetchJson<unknown>("/admin/users/website?limit=2000", {
    headers: authHeaders(authToken),
  });
  return sortNewestFirst(
    unwrapList(data)
      .map(asAdminUser)
      .filter((u): u is AdminWholesaleUser => u != null && !isPlaceholderAdminUser(u)),
  );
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

export async function fetchAdminUserDiscounts(authToken: string, userId: string): Promise<{ items: unknown[] }> {
  try {
    const data = await cloudFetchJson<unknown>(`/admin/users/${encodeURIComponent(userId)}/discounts`, {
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
  const headers = authToken ? { Authorization: `Bearer ${authToken}` } : undefined;
  const data = await cloudFetchJson<unknown>(`/admin/orders?limit=${limit}`, headers ? { headers } : undefined);
  if (data && typeof data === "object" && Array.isArray((data as { items?: unknown }).items)) {
    return data as { items: Record<string, unknown>[]; counts?: { all?: number; website?: number; app?: number } };
  }
  if (Array.isArray(data)) return { items: data as Record<string, unknown>[] };
  return { items: [] };
}

export async function fetchAdminProductList(q = "", limit = 80, offset = 0): Promise<{
  total?: number;
  has_more?: boolean;
  items: Record<string, unknown>[];
}> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  params.set("sort", "date_desc");
  const qs = params.toString();
  let lastError: unknown = null;
  const jwt = getStoredApiJwt();
  if (jwt) {
    try {
      const page = parseProductPage(await cloudFetchJson<unknown>(`/admin/products?${qs}`));
      if (page.items.length) {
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
  return cloudFetchJson(`/admin/products/${encodeURIComponent(productId)}/edit`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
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
  return cloudFetchJson("/admin/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function deleteAdminProduct(productId: string): Promise<void> {
  await cloudFetchJson(`/admin/products/${encodeURIComponent(productId)}`, {
    method: "DELETE",
  });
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
  await cloudFetchJson("/leads/contact", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function subscribeNewsletter(email: string): Promise<void> {
  await cloudFetchJson("/leads/newsletter", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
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

export { cloudFetchJson };
