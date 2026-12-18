/** Public Samphone website FastAPI (samphone-main/backend). App/Expo uses myapi / samphone.cloud. */

export const SAMPHONE_CLOUD_ORIGIN = (
  import.meta.env.VITE_SAMPHONE_CLOUD_ORIGIN ?? "https://samphone.eu"
).replace(/\/$/, "");

/** Absolute origin for shared hero images (website + Android app via /banners API). */
export const SITE_PUBLIC_ORIGIN = (
  import.meta.env.VITE_SITE_PUBLIC_ORIGIN ?? "https://samphone.eu"
).replace(/\/$/, "");

function resolveSamphoneApiBase(): string {
  const raw = String(import.meta.env.VITE_SAMPHONE_API_URL ?? "/cloud-api").trim();
  if (!raw) return "/cloud-api";
  const noSlash = raw.replace(/\/$/, "");
  if (noSlash.startsWith("/")) return noSlash;
  try {
    const u = new URL(noSlash);
    // Pasting https://samphone.cloud (no /api) would 404 /products.
    if (u.pathname === "/" || u.pathname === "") {
      u.pathname = "/api";
    }
    return `${u.origin}${u.pathname}`.replace(/\/$/, "");
  } catch {
    return "/cloud-api";
  }
}

/** Same-origin `/cloud-api` on samphone.eu (website backend), or absolute `https://samphone.eu/api`. */
export const SAMPHONE_API_BASE = resolveSamphoneApiBase();

export const CLERK_JS_URL =
  import.meta.env.VITE_CLERK_JS_URL ??
  undefined;

export const CLERK_PUBLISHABLE_KEY =
  import.meta.env.VITE_CLERK_PUBLISHABLE_KEY ??
  import.meta.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY ??
  "pk_live_Y2xlcmsuc2FtcGhvbmUuZXUk";

export const CLERK_FRONTEND_API =
  import.meta.env.VITE_CLERK_FRONTEND_API ?? "https://clerk.samphone.eu";

/** @deprecated Satellite mode removed — samphone.eu is the primary Clerk app. */
export const CLERK_IS_SATELLITE = false;

export const CLERK_SIGN_IN_URL = "/login";
export const CLERK_SIGN_UP_URL = "/register";

export const STRIPE_PUBLISHABLE_KEY =
  import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY ??
  "pk_live_51TsRh0IFNHslwSxObrZX8Fx7eneUwyjSeSj0QmbJJKB39lmLDrwNzGOjfk646Y4hacs0jyT9bJSPpGuk4hlojYTy00Ir71HQaq";

export const LEGAL_LINKS = {
  privacy: "/privacy-policy",
  terms: "/terms-conditions",
  refunds: "/refund-return-policy",
  shipping: "/shipping-policy",
  cookies: "/cookie-policy",
  warranty: "/warranty",
  legal: "/legal-information",
  complaints: "/complaints",
  b2bTerms: "/b2b-terms",
  livro: "https://www.livroreclamacoes.pt/Inicio",
} as const;

export const SITE_URL = (import.meta.env.VITE_SITE_URL ?? "https://samphone.eu").replace(/\/$/, "");
/** App Store / Play listing page — no public APK sideload. */
export const ANDROID_APP_VERSION = import.meta.env.VITE_ANDROID_APP_VERSION ?? "2.1.0";
export const ANDROID_DOWNLOAD_PAGE = "/download/android";
/** App backend (Expo). Website storefront uses samphone.eu /cloud-api separately. */
export const APP_API_ORIGIN = "https://samphone.cloud";

export const STORE_EMAIL = "samphone.pt@gmail.com";
export const STORE_PHONE = "+351 937 119 295";
export const STORE_ADDRESS = "Rua da Palma N.221-223, 1100-391 Lisboa, Portugal";
export const STORE_SOCIAL = {
  tiktok: "https://www.tiktok.com/@samphone.pt",
  instagram: "https://www.instagram.com/samphone.pt",
  facebook: "https://www.facebook.com/",
} as const;

/** Opens Gmail compose with Samphone as the recipient so customers can write an email. */
export function storeEmailComposeHref(opts?: { subject?: string; body?: string }): string {
  const params = new URLSearchParams({
    view: "cm",
    fs: "1",
    to: STORE_EMAIL,
  });
  if (opts?.subject) params.set("su", opts.subject);
  if (opts?.body) params.set("body", opts.body);
  return `https://mail.google.com/mail/?${params.toString()}`;
}

export const JWT_STORAGE_KEY = "samphone-api-jwt";

function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const padded = part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "=");
    return JSON.parse(atob(padded)) as Record<string, unknown>;
  } catch {
    return null;
  }
}

/** Clerk session JWTs cannot call FastAPI /admin — they 401 and empty the lists. */
export function isClerkSessionJwt(token: string): boolean {
  const payload = decodeJwtPayload(token);
  if (!payload) return false;
  const iss = String(payload.iss || "").toLowerCase();
  return iss.includes("clerk") || iss.includes("accounts.dev");
}

function isJwtExpired(token: string): boolean {
  const payload = decodeJwtPayload(token);
  if (!payload) return false;
  const exp = payload.exp;
  if (typeof exp !== "number" || !Number.isFinite(exp)) return false;
  // Small skew so we drop tokens before the API starts rejecting them.
  return exp * 1000 <= Date.now() + 5_000;
}

export function getStoredApiJwt(): string | null {
  try {
    let t = sessionStorage.getItem(JWT_STORAGE_KEY);
    // One-time migrate legacy localStorage JWT into sessionStorage, then clear it.
    if (!t) {
      const legacy = localStorage.getItem(JWT_STORAGE_KEY);
      if (legacy?.trim()) {
        sessionStorage.setItem(JWT_STORAGE_KEY, legacy.trim());
        localStorage.removeItem(JWT_STORAGE_KEY);
        t = legacy.trim();
      }
    } else {
      localStorage.removeItem(JWT_STORAGE_KEY);
    }
    const token = t?.trim() ? t.trim() : null;
    if (!token) return null;
    if (isClerkSessionJwt(token) || isJwtExpired(token)) {
      sessionStorage.removeItem(JWT_STORAGE_KEY);
      localStorage.removeItem(JWT_STORAGE_KEY);
      return null;
    }
    return token;
  } catch {
    return null;
  }
}

/** Email embedded in the FastAPI JWT (`sub`) — used to keep cart unlocked while /auth/me loads. */
export function emailFromApiJwt(token?: string | null): string {
  const raw = (token || getStoredApiJwt() || "").trim();
  if (!raw || isClerkSessionJwt(raw)) return "";
  const payload = decodeJwtPayload(raw);
  const sub = String(payload?.sub || "").trim().toLowerCase();
  return sub.includes("@") ? sub : "";
}

/** FastAPI admin JWT only — never a Clerk session token. */
export function adminBearerToken(userToken?: string | null): string {
  const stored = getStoredApiJwt();
  if (stored) return stored;
  const t = (userToken || "").trim();
  if (!t || isClerkSessionJwt(t)) return "";
  return t;
}

export function setStoredApiJwt(token: string | null): void {
  try {
    // Prefer sessionStorage only — reduces XSS persistence across browser restarts.
    // Clear any legacy localStorage copy.
    localStorage.removeItem(JWT_STORAGE_KEY);
    if (!token || isClerkSessionJwt(token)) {
      sessionStorage.removeItem(JWT_STORAGE_KEY);
      return;
    }
    sessionStorage.setItem(JWT_STORAGE_KEY, token);
  } catch {
    /* ignore quota */
  }
}

export function isPlaceholderImage(src: string): boolean {
  return /woocommerce-placeholder|display-banner-samphone/i.test(src);
}

export type { CatalogImageSize } from "@/lib/catalog-image-url";
export { preferOriginalUpload, preferSizedUpload } from "@/lib/catalog-image-url";
import {
  preferSizedUpload as preferSizedUploadImpl,
  type CatalogImageSize,
} from "@/lib/catalog-image-url";

/** Shared hero slides — same paths for website + app (`GET /banners`). */
export const SITE_HOME_LOCAL_BANNERS = [
  {
    key: "site-featured-18-pro-max",
    file: "hero-18-pro-max.webp",
    altEn: "18 Pro Max — SAMPHONE",
    altPt: "18 Pro Max — SAMPHONE",
  },
  {
    key: "site-screens-desde-790",
    file: "hero-screens-desde-790.webp",
    altEn: "Screens from €7.90 — SAMPHONE",
    altPt: "Ecrãs desde 7,90€ — SAMPHONE",
  },
  {
    key: "site-glass-cable-offer",
    file: "hero-glass-cable-offer.webp",
    altEn: "Full glue glass + free Type-C cable — SAMPHONE",
    altPt: "Full glue glass + cabo Type-C grátis — SAMPHONE",
  },
  {
    key: "site-iphone17-promo",
    file: "hero-iphone17-promo.webp",
    altEn: "iPhone 17 Pro Max — SAMPHONE",
    altPt: "iPhone 17 Pro Max — SAMPHONE",
  },
  {
    key: "site-cases-promo",
    file: "hero-cases-promo.webp",
    altEn: "Premium cases — SAMPHONE",
    altPt: "Capas premium — SAMPHONE",
  },
  {
    key: "site-oled-new-arrivals",
    file: "hero-oled-new-arrivals.webp",
    altEn: "OLED LCD new arrivals — SAMPHONE",
    altPt: "OLED LCD novidades — SAMPHONE",
  },
] as const;

/** Bump when replacing banner files under the same name (mobile/CDN cache bust). */
export const SITE_HOME_BANNER_VERSION = "20261123a";

export function siteHomeBannerUrl(file: string): string {
  return `${SITE_PUBLIC_ORIGIN}/banners/${file}?v=${SITE_HOME_BANNER_VERSION}`;
}

/** Featured first slide on the storefront hero. */
export const SITE_HOME_FEATURED_BANNER = siteHomeBannerUrl(SITE_HOME_LOCAL_BANNERS[0].file);

/** Older Woo banners replaced by the curated local set. */
export const SITE_HOME_REPLACED_BANNER_URLS = [
  "https://www.samphone.pt/wp-content/uploads/2026/07/BAN-2.png",
  "https://www.samphone.pt/wp-content/uploads/2026/08/ban-3.png",
  "https://www.samphone.pt/wp-content/uploads/2026/08/banner-1.png",
  "https://www.samphone.pt/wp-content/uploads/2026/08/ban-2.png",
  "https://www.samphone.pt/wp-content/uploads/2026/06/BAN-B2.png",
] as const;

/** Absolute URLs — same payload the Android app receives from `/banners`. */
export const SITE_HOME_BANNERS = SITE_HOME_LOCAL_BANNERS.map((b) => siteHomeBannerUrl(b.file));

export function normalizeCatalogImageUrl(
  src: string | null | undefined,
  opts?: { size?: CatalogImageSize },
): string | null {
  const raw = typeof src === "string" ? src.trim() : "";
  if (!raw || isPlaceholderImage(raw)) return null;
  // Keep curated hero paths as-is (website + app share /banners/*).
  if (raw.startsWith("/banners/")) return `${SITE_PUBLIC_ORIGIN}${raw}`;
  const size = opts?.size ?? "original";
  try {
    const u = new URL(raw, SITE_PUBLIC_ORIGIN);
    if (u.hostname === "samphone.pt") u.hostname = "www.samphone.pt";
    if (u.hostname === "www.samphone.eu") u.hostname = "samphone.eu";
    return preferSizedUploadImpl(u.toString(), size);
  } catch {
    const cleaned = preferSizedUploadImpl(raw, size);
    return cleaned.startsWith("http") ? cleaned : null;
  }
}

/**
 * Third-party CDNs must not receive a samphone.pt Referer.
 * WordPress uploads on samphone.pt can use the default referrer.
 */
export function catalogImageReferrerPolicy(src: string): "no-referrer" | "strict-origin-when-cross-origin" {
  if (/tudo4mobile|woocommerce-placeholder/i.test(src)) return "no-referrer";
  if (/samphone\.(pt|eu)/i.test(src) || src.startsWith("/banners/")) return "strict-origin-when-cross-origin";
  return "no-referrer";
}
