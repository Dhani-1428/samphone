import { getStoredApiJwt } from "@/config/samphone";
import { fetchCloudBanners, fetchCloudFeatured, fetchCloudHomeRails, type CloudHomeRails } from "@/lib/samphone-cloud";
import type { WooProduct } from "@/lib/woocommerce";

export type StorefrontHome = {
  banners: { id: number; src: string; alt: string }[];
  fresh: WooProduct[];
  best: WooProduct[];
  featured: WooProduct[];
  sections: CloudHomeRails["sections"];
};

const CACHE_KEY = "samphone-storefront-home-v3";
/** Align with Redis home-rails TTL so guests reuse one payload instead of refetching. */
const CACHE_MAX_AGE_MS = 180_000;
const HOME_LIMIT = 18;
let memory: StorefrontHome | null | undefined;

export function readStorefrontHome(): StorefrontHome | null {
  if (getStoredApiJwt()) return null;
  if (memory !== undefined) return memory;
  try {
    const raw = sessionStorage.getItem(CACHE_KEY);
    if (!raw) {
      memory = null;
      return null;
    }
    const saved = JSON.parse(raw) as { at?: number; data?: StorefrontHome };
    const data = saved?.data;
    const at = typeof saved?.at === "number" ? saved.at : 0;
    if (!data || !at || Date.now() - at > CACHE_MAX_AGE_MS || !Array.isArray(data.sections) || !Array.isArray(data.best)) {
      memory = null;
      return null;
    }
    memory = data;
    return data;
  } catch {
    memory = null;
    return null;
  }
}

function remember(data: StorefrontHome, audience: string) {
  if (audience !== "guest" || getStoredApiJwt()) return;
  memory = data;
  try {
    sessionStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), data }));
  } catch {
    /* quota */
  }
}

let inflight: { key: string; promise: Promise<StorefrontHome> } | null = null;

/** One shared homepage payload: rails, banners, and featured. */
export function loadStorefrontHome(audience: string, force = false): Promise<StorefrontHome> {
  if (!force && inflight?.key === audience) return inflight.promise;
  const promise = Promise.all([
    fetchCloudHomeRails(HOME_LIMIT, "all").catch(
      () => ({ best: [], fresh: [], sections: [] }) as CloudHomeRails,
    ),
    fetchCloudBanners().catch(() => [] as StorefrontHome["banners"]),
    fetchCloudFeatured(HOME_LIMIT).catch(() => [] as WooProduct[]),
  ]).then(([rails, banners, featured]) => {
    const data: StorefrontHome = {
      banners,
      fresh: rails.fresh,
      best: rails.best,
      featured,
      sections: rails.sections,
    };
    remember(data, audience);
    return data;
  });
  inflight = { key: audience, promise };
  return promise;
}
