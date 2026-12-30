import { catalogHasRealImage, type WooProduct } from "@/lib/woocommerce";

export type PersonalPricingRule = {
  productId?: string;
  wooProductId?: number;
  /** Match Woo category id, slug, or name (case-insensitive). */
  categoryId?: string;
  categorySlug?: string;
  categoryName?: string;
  percent?: number;
  /** Absolute unit price in EUR (admin Wholesale UI target price). */
  fixedEur?: number;
  /** Euro amount off catalog (API discount_type=fixed). */
  amountOffEur?: number;
};

export type PriceUser = {
  email?: string;
  role?: string;
  accountType?: string;
  isWholesale?: boolean;
  wholesaleStatus?: string;
  /** Flat % off catalog base for this account (admin-set). Replaces dealer tiers. */
  accountDiscountPercent?: number;
  personalPricing?: PersonalPricingRule[];
} | null | undefined;

const BLOCKED_WHOLESALE = new Set(["pending", "rejected", "suspended", "denied", "blocked", "inactive"]);

/** Public retail is visible to everyone. Wholesale still requires approved B2B. */
export function canSeePrices(_user: PriceUser): boolean {
  return true;
}

export function pricingAudience(user: PriceUser): "guest" | "b2c" | "b2b" {
  if (!user) return "guest";
  return seesWholesalePrices(user) ? "b2b" : "b2c";
}

export function seesWholesalePrices(user: PriceUser): boolean {
  if (!user) return false;
  if (user.role === "admin") return true;
  const status = (user.wholesaleStatus || "").trim().toLowerCase();
  if (BLOCKED_WHOLESALE.has(status)) return false;
  if (status === "approved") return true;
  const type = (user.accountType || "").trim().toLowerCase();
  return Boolean(user.isWholesale) && (type === "b2b" || !type) && !status;
}

export function parseMoney(value: string | number | null | undefined): number | null {
  if (value == null || value === "") return null;
  const n = typeof value === "number" ? value : Number.parseFloat(String(value).replace(",", "."));
  if (!Number.isFinite(n) || n <= 0) return null;
  return n;
}

export function formatEuroAmount(value: number, locale = "pt-PT"): string {
  return new Intl.NumberFormat(locale, { style: "currency", currency: "EUR" }).format(value);
}

/** Product price: symbol first, no space — €0.99 */
export function formatEuroTight(value: number): string {
  return new Intl.NumberFormat("en-IE", {
    style: "currency",
    currency: "EUR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

export function retailCatalogAmount(product: WooProduct): number | null {
  return retailAmount(product);
}

export function wholesaleCatalogAmount(product: WooProduct): number | null {
  return wholesaleAmount(product);
}

/** Admin dual-price tools on storefront when signed in as admin. */
export function isStoreAdmin(user: PriceUser): boolean {
  return (user?.role || "").toLowerCase() === "admin";
}

function retailAmount(product: WooProduct): number | null {
  return parseMoney(product.retailPrice) ?? parseMoney(product.price) ?? parseMoney(product.regular_price);
}

function wholesaleAmount(product: WooProduct): number | null {
  return parseMoney(product.wholesalePrice) ?? parseMoney(product.regular_price) ?? retailAmount(product);
}

export function normalizeDiscountPercent(raw: unknown): number | undefined {
  if (typeof raw !== "number" || !Number.isFinite(raw)) return undefined;
  const pct = raw > 100 ? raw / 100 : raw;
  if (pct <= 0) return undefined;
  return Math.min(100, pct);
}

export function parseAccountDiscountPercent(raw: unknown): number | undefined {
  if (raw == null || raw === "") return undefined;
  if (typeof raw === "number") return normalizeDiscountPercent(raw);
  if (typeof raw === "string" && raw.trim()) {
    return normalizeDiscountPercent(Number.parseFloat(raw.replace(",", ".")));
  }
  return undefined;
}

function applyAccountDiscount(unit: number | null, user: PriceUser): number | null {
  if (unit == null) return unit;
  const pct = user?.accountDiscountPercent;
  if (pct == null || !Number.isFinite(pct) || pct <= 0) return unit;
  const next = unit * (1 - Math.min(100, pct) / 100);
  return next > 0 ? next : unit;
}

export function catalogUnitPrice(product: WooProduct, user: PriceUser): number | null {
  const base = seesWholesalePrices(user) ? wholesaleAmount(product) : retailAmount(product);
  // personalPricing from /auth/me already includes account-wide ("all") rules.
  // Do not also apply accountDiscountPercent or the same % is taken twice.
  if (user?.personalPricing?.length) {
    return applyPersonalPricing(base, product, user);
  }
  return applyAccountDiscount(base, user);
}

/** Catalog base (retail/wholesale) before this shopper's personal discount. */
export function catalogBaseUnitPrice(product: WooProduct, user: PriceUser): number | null {
  return seesWholesalePrices(user) ? wholesaleAmount(product) : retailAmount(product);
}

/** Visible −% for this shopper only (0 when no personal discount on this product). */
export function personalDiscountPercent(product: WooProduct, user: PriceUser): number | null {
  if (!user) return null;
  const base = catalogBaseUnitPrice(product, user);
  const final = catalogUnitPrice(product, user);
  if (base == null || final == null || final >= base - 0.001) return null;
  const pct = Math.round(((base - final) / base) * 100);
  return pct > 0 ? pct : null;
}

export function catalogCompareAtPrice(product: WooProduct, user: PriceUser): number | null {
  if (seesWholesalePrices(user)) return null;
  const current = catalogUnitPrice(product, user);
  const base = catalogBaseUnitPrice(product, user);
  const compare = parseMoney(product.compareAtPrice) ?? (base != null && current != null && base > current ? base : null);
  if (current == null || compare == null || compare <= current) return null;
  return compare;
}

export function applyPersonalPricing(
  unit: number | null,
  product: WooProduct,
  user: PriceUser,
): number | null {
  if (unit == null || !user?.personalPricing?.length) return unit;
  let next = unit;
  for (const rule of user.personalPricing) {
    if (!ruleMatchesProduct(rule, product)) continue;
    if (rule.fixedEur != null && rule.fixedEur > 0) {
      next = rule.fixedEur;
      continue;
    }
    if (rule.amountOffEur != null && rule.amountOffEur > 0) {
      next = Math.max(0, next - rule.amountOffEur);
      continue;
    }
    if (rule.percent != null && Number.isFinite(rule.percent)) {
      next = Math.max(0, next * (1 - rule.percent / 100));
    }
  }
  return next > 0 ? next : unit;
}

function ruleMatchesProduct(rule: PersonalPricingRule, product: WooProduct): boolean {
  const hasProductTarget = Boolean(rule.productId || rule.wooProductId);
  const hasCategoryTarget = Boolean(rule.categoryId || rule.categorySlug || rule.categoryName);
  if (!hasProductTarget && !hasCategoryTarget) return true;

  if (hasProductTarget) {
    if (rule.wooProductId && rule.wooProductId === product.id) return true;
    if (rule.productId && (rule.productId === product.cloudId || rule.productId === String(product.id))) {
      return true;
    }
    if (!hasCategoryTarget) return false;
  }

  if (!hasCategoryTarget) return false;
  const cats = product.categories ?? [];
  const idNeedle = (rule.categoryId || "").trim().toLowerCase();
  const slugNeedle = (rule.categorySlug || "").trim().toLowerCase();
  const nameNeedle = (rule.categoryName || "").trim().toLowerCase();
  return cats.some((c) => {
    const id = String(c.id ?? "").toLowerCase();
    const slug = (c.slug || "").toLowerCase();
    const name = (c.name || "").toLowerCase();
    if (idNeedle && (id === idNeedle || slug === idNeedle || name === idNeedle)) return true;
    if (slugNeedle && slug === slugNeedle) return true;
    if (nameNeedle && (name === nameNeedle || name.includes(nameNeedle))) return true;
    return false;
  });
}

export function parsePersonalPricing(raw: unknown): PersonalPricingRule[] {
  if (!Array.isArray(raw)) return [];
  const out: PersonalPricingRule[] = [];
  for (const row of raw) {
    if (!row || typeof row !== "object") continue;
    const o = row as Record<string, unknown>;
    const applies = String(o.appliesTo || o.applies_to || "").toLowerCase();
    const targets = Array.isArray(o.targetIds) ? o.targetIds : Array.isArray(o.target_ids) ? o.target_ids : [];
    const firstTarget = targets.length ? String(targets[0]) : "";
    let productId =
      str(o.productId) ||
      str(o.product_id) ||
      str(o.cloudId) ||
      str(o.cloud_id) ||
      undefined;
    const wooRaw =
      o.wooProductId ??
      o.woo_product_id ??
      o.wc_id ??
      (applies === "product" && /^\d+$/.test(firstTarget) ? firstTarget : undefined);
    const wooProductId = typeof wooRaw === "number" ? wooRaw : Number.parseInt(String(wooRaw ?? ""), 10);
    if (applies === "product" && firstTarget && !productId && !Number.isFinite(wooProductId)) {
      productId = firstTarget;
    }
    const categoryId =
      str(o.categoryId) ||
      str(o.category_id) ||
      (applies === "category" ? firstTarget : "") ||
      undefined;
    const categorySlug = str(o.categorySlug) || str(o.category_slug) || (applies === "category" ? firstTarget : "") || undefined;
    const categoryName = str(o.categoryName) || str(o.category_name) || undefined;
    const percentRaw =
      o.percent ??
      o.discountPercent ??
      o.discount_percent ??
      o.percentBps ??
      o.percent_bps ??
      (o.discountType === "percentage" || o.discount_type === "percentage" ? o.discountValue ?? o.discount_value : undefined);
    let percent: number | undefined;
    if (typeof percentRaw === "number" && Number.isFinite(percentRaw)) {
      percent = percentRaw > 100 ? percentRaw / 100 : percentRaw;
    }
    const dtype = String(o.discountType || o.discount_type || "").toLowerCase();
    const fixedRaw =
      o.fixedEur ??
      o.fixed_eur ??
      o.amount ??
      o.fixedPrice ??
      o.fixed_price ??
      o.price;
    const fixedEur =
      parseMoney(typeof fixedRaw === "number" || typeof fixedRaw === "string" ? fixedRaw : null) ?? undefined;
    const amountOffRaw =
      dtype === "fixed" ? o.discountValue ?? o.discount_value ?? o.amountOffEur ?? o.amount_off_eur : o.amountOffEur ?? o.amount_off_eur;
    const amountOffEur =
      parseMoney(typeof amountOffRaw === "number" || typeof amountOffRaw === "string" ? amountOffRaw : null) ??
      undefined;
    if (
      !productId &&
      !Number.isFinite(wooProductId) &&
      !categoryId &&
      !categorySlug &&
      !categoryName &&
      percent == null &&
      fixedEur == null &&
      amountOffEur == null
    ) {
      continue;
    }
    out.push({
      productId,
      wooProductId: Number.isFinite(wooProductId) && wooProductId > 0 ? wooProductId : undefined,
      categoryId,
      categorySlug,
      categoryName,
      percent,
      fixedEur,
      amountOffEur,
    });
  }
  return out;
}

function str(v: unknown): string {
  return typeof v === "string" && v.trim() ? v.trim() : "";
}

export function isDealerOnlyHidden(product: WooProduct, user: PriceUser): boolean {
  return Boolean(product.dealerOnly) && !seesWholesalePrices(user);
}

export type CatalogCustomerFilterOptions = {
  /**
   * When true, hide Woo placeholder / missing images.
   * Default false — PT-published products stay visible on EU even without photos.
   */
  requireImage?: boolean;
};

export function filterCatalogForCustomer(
  products: WooProduct[],
  user: PriceUser,
  options?: CatalogCustomerFilterOptions,
): WooProduct[] {
  const requireImage = options?.requireImage === true;
  return products.filter(
    (p) => !isDealerOnlyHidden(p, user) && (!requireImage || catalogHasRealImage(p)),
  );
}

export function minOrderQty(product: WooProduct | null | undefined): number {
  const n = product?.minOrderQty;
  return typeof n === "number" && n > 1 ? Math.floor(n) : 1;
}
