import type { WooProduct } from "@/lib/woocommerce";

const ALLOWED = new Set([
  "P",
  "BR",
  "UL",
  "OL",
  "LI",
  "STRONG",
  "B",
  "EM",
  "I",
  "H2",
  "H3",
  "H4",
  "A",
  "TABLE",
  "THEAD",
  "TBODY",
  "TR",
  "TD",
  "TH",
  "IMG",
  "SPAN",
  "DIV",
]);

function normKey(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, "");
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function stripHtml(raw: string): string {
  return raw
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<\/(p|div|li|h[1-6])>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/\s+/g, " ")
    .trim();
}

export function sanitizeProductHtml(raw: string): string {
  const input = raw.trim();
  if (!input) return "";
  if (typeof DOMParser === "undefined") {
    return input.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/<style[\s\S]*?<\/style>/gi, "");
  }
  const doc = new DOMParser().parseFromString(input, "text/html");
  doc.querySelectorAll("script,style,iframe,object,form,link,meta").forEach((n) => n.remove());
  const walk = (node: Node) => {
    const children = [...node.childNodes];
    for (const child of children) {
      if (child.nodeType !== Node.ELEMENT_NODE) continue;
      const el = child as HTMLElement;
      walk(el);
      if (!ALLOWED.has(el.tagName)) {
        el.replaceWith(...el.childNodes);
        continue;
      }
      for (const attr of [...el.attributes]) {
        const name = attr.name.toLowerCase();
        if (name.startsWith("on") || name === "style" || name === "class" || name === "id") {
          el.removeAttribute(attr.name);
        }
      }
      if (el.tagName === "A") {
        const href = (el.getAttribute("href") ?? "").trim();
        // Allow http(s)/mailto, or same-origin absolute paths — never protocol-relative //evil.
        const ok =
          /^(https?:|mailto:)/i.test(href) ||
          (/^\//.test(href) && !href.startsWith("//"));
        if (!ok) el.removeAttribute("href");
        el.setAttribute("rel", "noopener noreferrer");
        el.setAttribute("target", "_blank");
      }
      if (el.tagName === "IMG") {
        const src = el.getAttribute("src") ?? "";
        if (!/^https?:\/\//i.test(src)) el.remove();
        else {
          el.setAttribute("alt", el.getAttribute("alt") || "");
          el.removeAttribute("srcset");
        }
      }
    }
  };
  walk(doc.body);
  return doc.body.innerHTML.replace(/\s+(style|class|id)="[^"]*"/gi, "").trim();
}

function looksLikeTitleOnly(desc: string, title: string): boolean {
  const a = normKey(stripHtml(desc));
  const b = normKey(title);
  if (!a) return true;
  if (a === b) return true;
  return a.length < 24;
}

export function localizeCatalogCondition(value: string, lang: "pt" | "en"): string {
  const raw = (value || "").trim();
  const key = raw.toLowerCase();
  if (lang !== "pt") return raw;
  if (["new", "novo", "nova"].includes(key)) return "Novo";
  if (["used", "usado", "usada"].includes(key)) return "Usado";
  if (["refurbished", "reconditioned", "recondicionado", "recondicionada"].includes(key)) {
    return "Recondicionado";
  }
  return raw;
}

/** Factual catalog rows only — never invent manufacturer marketing copy. */
function catalogFactRows(
  product: Pick<
    WooProduct,
    "name" | "brand" | "partType" | "modelLabel" | "sku" | "specs" | "attributes" | "categories"
  >,
  lang: "pt" | "en",
): [string, string][] {
  const rows: [string, string][] = [];
  const seen = new Set<string>();
  const push = (label: string, value: string) => {
    const v = value.trim();
    if (!v) return;
    const key = label.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    rows.push([label, v]);
  };

  const spec = product.specs ?? {};
  const condition = spec.Condition || spec.condition;
  if (condition) push(lang === "pt" ? "Condição" : "Condition", localizeCatalogCondition(condition, lang));

  const brand = product.brand || product.specs?.Brand || "";
  if (brand) push(lang === "pt" ? "Marca" : "Brand", brand);

  if (product.sku || spec.SKU) push("SKU", product.sku || spec.SKU || "");

  const type = product.partType || product.specs?.Type || product.categories?.[0]?.name || "";
  if (type) push(lang === "pt" ? "Tipo" : "Type", type);

  const model = product.modelLabel || product.specs?.Model || "";
  if (model) push(lang === "pt" ? "Modelo" : "Model", model);

  const cat = product.categories?.[0]?.name;
  if (cat && cat.toLowerCase() !== type.toLowerCase()) {
    push(lang === "pt" ? "Categoria" : "Category", cat);
  }

  // Extra specs from API (Woo attributes folded into specs).
  for (const [k, v] of Object.entries(spec)) {
    if (!k || v == null) continue;
    const kl = k.toLowerCase();
    if (["condition", "brand", "sku", "type", "model"].includes(kl)) continue;
    push(k, String(v));
  }

  // Raw Woo attributes when not already represented in specs.
  for (const attr of product.attributes || []) {
    const name = (attr.name || "").trim();
    if (!name) continue;
    const options = (attr.options || []).map((o) => String(o).trim()).filter(Boolean);
    if (!options.length) continue;
    push(name, options.join(", "));
  }

  return rows;
}

export function buildProductCopy(
  product: Pick<
    WooProduct,
    "name" | "brand" | "partType" | "modelLabel" | "sku" | "specs" | "description" | "short_description" | "categories" | "attributes"
  >,
  lang: "pt" | "en",
): { excerpt: string; html: string } {
  const title = product.name.trim();
  const raw = (product.description || product.short_description || "").trim();
  const usableHtml = raw && !looksLikeTitleOnly(raw, title) ? sanitizeProductHtml(raw) : "";

  if (usableHtml) {
    const plain = stripHtml(usableHtml);
    const excerpt =
      plain.slice(0, 220).replace(/\s+\S*$/, "") + (plain.length > 220 ? "…" : "");
    return { excerpt, html: usableHtml };
  }

  // No genuine catalog description: render factual fields only. Do not invent
  // manufacturer / marketing paragraphs and present them as product information.
  const rows = catalogFactRows(product, lang);
  const lis = rows
    .map(([k, v]) => `<li><strong>${escapeHtml(k)}:</strong> ${escapeHtml(v)}</li>`)
    .join("");

  const note =
    lang === "pt"
      ? "Descrição detalhada não disponível no catálogo de origem. Os dados abaixo são campos do produto."
      : "A detailed description is not available in the source catalogue. The details below are product fields only.";

  const excerptBits = rows
    .slice(0, 4)
    .map(([k, v]) => `${k}: ${v}`)
    .join(" · ");

  const html = [
    `<p><em>${escapeHtml(note)}</em></p>`,
    lis ? `<h3>${lang === "pt" ? "Detalhes do produto" : "Product details"}</h3><ul>${lis}</ul>` : "",
  ]
    .filter(Boolean)
    .join("");

  return {
    excerpt: excerptBits || (lang === "pt" ? "Sem descrição de catálogo." : "No catalogue description."),
    html,
  };
}


/** True when brand should be shown as “For …” (device family) rather than part brand. */
export function productBrandIsDeviceFamily(
  product: Pick<WooProduct, "brand" | "name" | "categories" | "partType" | "specs">,
): boolean {
  const brand = (product.brand || product.specs?.Brand || product.specs?.For || "").trim();
  if (!brand) return false;
  const title = `${product.name || ""} ${product.partType || ""} ${(product.categories || []).map((c) => c.name).join(" ")}`;
  const hay = `${brand} ${title}`.toLowerCase();
  if (/\b(iphone|ipad|galaxy|samsung|xiaomi|redmi|poco|pixel|huawei|honor|oppo|realme|vivo|motorola|oneplus)\b/.test(hay)) {
    // Accessory/part titles still use device brand as “For”.
    if (/\b(cover|case|jelly|glass|lcd|oled|battery|flex|frame|charger|cable|tool)\b/i.test(product.name || "")) {
      return true;
    }
  }
  return Boolean(product.specs?.For);
}
