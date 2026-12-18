/**
 * Customer-facing shipping rates.
 *
 * Spain / Portugal: fixed public vs shop (approved B2B) prices.
 * Other countries: DPD international road — public = 1 kg band, shop = 10 kg band.
 * Free shipping: Spain ≥ €500; Portugal & all other countries ≥ €1000.
 *
 * International per-country figures live in `dpd-intl-rates.ts` (from DPD rate card).
 */

import { seesWholesalePrices, type PriceUser } from "./customer-price";
import { dpdIntlRate } from "./dpd-intl-rates";

export type ShippingZone = "spain" | "portugal" | "international";

export const SPAIN_PUBLIC_SHIPPING = 4.99;
export const SPAIN_SHOP_SHIPPING = 5.99;
export const PORTUGAL_PUBLIC_SHIPPING = 2.99;
export const PORTUGAL_SHOP_SHIPPING = 5.99;

export const FREE_SHIP_THRESHOLD_SPAIN = 500;
export const FREE_SHIP_THRESHOLD_OTHER = 1000;

const SPAIN_ALIASES = new Set([
  "es",
  "esp",
  "spain",
  "españa",
  "espana",
  "espanha",
  "es-es",
]);

const PORTUGAL_ALIASES = new Set([
  "pt",
  "prt",
  "portugal",
  "portuguesa",
  "portuguese republic",
  "pt-pt",
]);

function normalizeCountryKey(country: string | null | undefined): string {
  return (country || "")
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .trim()
    .toLowerCase()
    .replace(/[_/]+/g, " ")
    .replace(/\s+/g, " ");
}

/** Portugal delivery is 23% VAT for B2B and B2C. Every other country is 0%. */
export const PORTUGAL_VAT_RATE = 0.23;

export function deliveryVatRate(country: string | null | undefined): number {
  return resolveShippingZone(country) === "portugal" ? PORTUGAL_VAT_RATE : 0;
}

/** VAT already inside a gross goods total. 0% deliveries show €0. */
export function includedVatAmount(gross: number, country: string | null | undefined): number {
  const rate = deliveryVatRate(country);
  if (rate <= 0 || !(gross > 0)) return 0;
  return gross - gross / (1 + rate);
}

export function resolveShippingZone(country: string | null | undefined): ShippingZone {
  const key = normalizeCountryKey(country);
  if (!key) return "portugal";
  if (SPAIN_ALIASES.has(key) || key.startsWith("spain") || key.startsWith("espan")) return "spain";
  if (PORTUGAL_ALIASES.has(key) || key.startsWith("portugal")) return "portugal";
  return "international";
}

export function freeShipThresholdForZone(zone: ShippingZone): number {
  return zone === "spain" ? FREE_SHIP_THRESHOLD_SPAIN : FREE_SHIP_THRESHOLD_OTHER;
}

export function freeShipThreshold(country: string | null | undefined): number {
  return freeShipThresholdForZone(resolveShippingZone(country));
}

export function isShopShippingAccount(user: PriceUser): boolean {
  return seesWholesalePrices(user);
}

/** Base rate before free-shipping / pickup overrides. */
export function baseShippingRate(opts: {
  country?: string | null;
  isShopAccount: boolean;
}): number {
  const zone = resolveShippingZone(opts.country);
  if (zone === "spain") {
    return opts.isShopAccount ? SPAIN_SHOP_SHIPPING : SPAIN_PUBLIC_SHIPPING;
  }
  if (zone === "portugal") {
    return opts.isShopAccount ? PORTUGAL_SHOP_SHIPPING : PORTUGAL_PUBLIC_SHIPPING;
  }
  const intl = dpdIntlRate(opts.country);
  return opts.isShopAccount ? intl.kg10 : intl.kg1;
}

export type ShippingQuoteInput = {
  country?: string | null;
  subtotal: number;
  user?: PriceUser;
  /** Store pickup — always free. `dpd_ponto` uses the paid home-delivery rate. */
  shippingMethod?: string | null;
};

export type ShippingQuote = {
  zone: ShippingZone;
  cost: number;
  free: boolean;
  threshold: number;
  baseRate: number;
  remainToFree: number;
  progressPct: number;
};

export function quoteShipping(input: ShippingQuoteInput): ShippingQuote {
  const zone = resolveShippingZone(input.country);
  const threshold = freeShipThresholdForZone(zone);
  const isShop = isShopShippingAccount(input.user);
  const baseRate = baseShippingRate({ country: input.country, isShopAccount: isShop });
  const method = (input.shippingMethod || "").trim().toLowerCase();
  const storePickup = method === "pickup";
  const free = storePickup || (Number.isFinite(input.subtotal) && input.subtotal >= threshold);
  const cost = free ? 0 : baseRate;
  const remainToFree = Math.max(0, threshold - (Number.isFinite(input.subtotal) ? input.subtotal : 0));
  const progressPct = Math.min(100, ((Number.isFinite(input.subtotal) ? input.subtotal : 0) / threshold) * 100);
  return { zone, cost, free, threshold, baseRate, remainToFree, progressPct };
}
