type SeoInput = {
  path?: string;
  title?: string;
  description?: string;
  image?: string;
  type?: string;
  jsonLd?: Record<string, unknown> | null;
};

function upsertMeta(attr: "name" | "property", key: string, content: string) {
  if (typeof document === "undefined") return;
  let el = document.head.querySelector(`meta[${attr}="${key}"]`) as HTMLMetaElement | null;
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.content = content;
}

/** Lightweight client-side SEO updates for SPA product pages. */
export function applySeo(input: SeoInput): void {
  if (typeof document === "undefined") return;
  if (input.title) document.title = input.title;
  if (input.description) upsertMeta("name", "description", input.description);
  if (input.title) upsertMeta("property", "og:title", input.title);
  if (input.description) upsertMeta("property", "og:description", input.description);
  if (input.image) upsertMeta("property", "og:image", input.image);
  if (input.type) upsertMeta("property", "og:type", input.type);

  const id = "samphone-product-jsonld";
  let script = document.getElementById(id) as HTMLScriptElement | null;
  if (!input.jsonLd) {
    script?.remove();
    return;
  }
  if (!script) {
    script = document.createElement("script");
    script.type = "application/ld+json";
    script.id = id;
    document.head.appendChild(script);
  }
  script.textContent = JSON.stringify(input.jsonLd);
}

export default function SeoHead(_props: SeoInput) {
  return null;
}
