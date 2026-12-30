import type { WooProduct } from "@/lib/woocommerce";

const COLOR_TAIL =
  /\b(soft\s+pink|deep\s+blue|space\s+black|cloud\s+white|light\s+gold|sky\s+blue|cosmic\s+orange|alpine\s+green|natural\s+titanium|desert\s+titanium|black\s+titanium|white\s+titanium|space\s+grey|space\s+gray|pink|black|white|gold|silver|blue|red|green|purple|yellow|orange|gray|grey|titanium)\s*$/i;

function hasUsableCatalogImage(product: WooProduct): boolean {
  for (const img of product.images ?? []) {
    const src = typeof img?.src === "string" ? img.src.trim() : "";
    if (src && !/woocommerce-placeholder|display-banner-samphone/i.test(src)) return true;
  }
  return false;
}

/** Normalize trailing colour words for sibling matching. */
export function productColorKey(name: string): string {
  const m = String(name || "").trim().match(COLOR_TAIL);
  return (m?.[1] || "").toLowerCase().replace(/\s+/g, " ");
}

/** Strip colour + common housing suffixes so siblings share a model stem. */
export function productModelStem(name: string): string {
  return String(name || "")
    .trim()
    .replace(COLOR_TAIL, "")
    .replace(
      /\b(back\s+cover\s*\+?\s*frame|back\s+cover\s+with(?:out)?\s+flex|back\s+cover|housing|frame)\b/gi,
      " ",
    )
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function borrowScore(donorName: string): number {
  const n = donorName.toUpperCase();
  // Prefer same housing family photos over unrelated parts.
  if (/BACK\s+COVER\s+WITHOUT\s+FLEX/.test(n)) return 30;
  if (/BACK\s+COVER\s+WITH\s+FLEX/.test(n)) return 20;
  if (/BACK\s+COVER/.test(n)) return 10;
  return 0;
}

/**
 * When Woo only has `woocommerce-placeholder`, reuse a same-model/same-colour
 * sibling photo already in the loaded catalogue (display-only; does not write DB).
 */
export function borrowPlaceholderImages(products: WooProduct[]): WooProduct[] {
  if (!Array.isArray(products) || products.length === 0) return products;

  const donors = products.filter((p) => hasUsableCatalogImage(p));
  if (donors.length === 0) return products;

  return products.map((product) => {
    if (hasUsableCatalogImage(product)) return product;

    const color = productColorKey(product.name || "");
    const stem = productModelStem(product.name || "");
    if (!color || !stem) return product;

    let best: WooProduct | null = null;
    let bestScore = -1;
    for (const donor of donors) {
      if (donor.id === product.id) continue;
      if (productColorKey(donor.name || "") !== color) continue;
      if (productModelStem(donor.name || "") !== stem) continue;
      const score = borrowScore(donor.name || "");
      if (score > bestScore) {
        best = donor;
        bestScore = score;
      }
    }
    if (!best?.images?.length) return product;

    return {
      ...product,
      images: best.images.map((img) => ({
        ...img,
        // Never propagate Woo's "Placeholder Image" alt onto the borrowed photo.
        alt: product.name || img.alt || "",
      })),
    };
  });
}
