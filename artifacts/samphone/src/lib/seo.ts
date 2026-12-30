import { getWooStoreDisplayUrl } from "@/config/woocommerce";

export function absoluteUrl(path: string): string {
  const base = (typeof window !== "undefined" ? window.location.origin : getWooStoreDisplayUrl() || "https://www.samphone.pt").replace(
    /\/$/,
    "",
  );
  const p = path.startsWith("/") ? path : `/${path}`;
  return `${base}${p}`;
}

export function productJsonLd(opts: {
  name: string;
  description: string;
  image?: string | null;
  url: string;
  price?: number | null;
  brand?: string | null;
  sku?: string | null;
  inStock?: boolean;
}): Record<string, unknown> {
  const offers: Record<string, unknown> = {
    "@type": "Offer",
    url: opts.url,
    availability: opts.inStock === false ? "https://schema.org/OutOfStock" : "https://schema.org/InStock",
  };
  if (opts.price != null && Number.isFinite(opts.price) && opts.price > 0) {
    offers.price = Number(opts.price.toFixed(2));
    offers.priceCurrency = "EUR";
  }
  return {
    "@context": "https://schema.org",
    "@type": "Product",
    name: opts.name,
    description: opts.description,
    image: opts.image || undefined,
    sku: opts.sku || undefined,
    brand: opts.brand ? { "@type": "Brand", name: opts.brand } : undefined,
    offers,
  };
}
