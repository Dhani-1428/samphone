/** Pure WooCommerce / WordPress upload URL helpers (no Vite env). */

export type CatalogImageSize = "thumb" | "card" | "detail" | "original";

const SIZE_DIM: Record<Exclude<CatalogImageSize, "original">, string> = {
  thumb: "150x150",
  card: "300x300",
  detail: "768x768",
};

export function preferOriginalUpload(src: string): string {
  return src.replace(/-\d+x\d+(?=\.(?:png|jpe?g|webp|gif))/i, "");
}

/**
 * Prefer a WordPress-generated `-WxH` derivative when the path looks like a media upload.
 * Leaves banners, data URLs, and non-upload CDNs unchanged.
 */
export function preferSizedUpload(src: string, size: CatalogImageSize = "card"): string {
  const raw = (src || "").trim();
  if (!raw || raw.startsWith("data:") || raw.startsWith("/banners/")) return raw;
  if (size === "original") return preferOriginalUpload(raw);
  if (!/\/wp-content\/uploads\//i.test(raw) && !/\/media\//i.test(raw) && !/samphone\.pt/i.test(raw)) {
    return preferOriginalUpload(raw);
  }
  const original = preferOriginalUpload(raw);
  const dim = SIZE_DIM[size];
  return original.replace(/(\.(?:png|jpe?g|webp|gif))(\?.*)?$/i, `-${dim}$1$2`);
}
