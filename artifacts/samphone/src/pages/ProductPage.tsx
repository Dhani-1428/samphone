import type { ReactNode } from "react";
import { Link, useLocation } from "wouter";
import { useEffect, useMemo, useRef, useState } from "react";
import CatalogLoading from "@/components/CatalogLoading";
import { resolveCatalogProduct } from "@/data/catalog";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { useRecentlyViewed } from "@/contexts/RecentlyViewedContext";
import { useProductCatalog } from "@/contexts/ProductCatalogContext";
import { useCustomerProductPrice } from "@/contexts/CustomerPricingContext";
import { useVatDisplayCountries } from "@/hooks/useVatDisplayCountries";
import { toDisplayedCatalogPrice, vatShelfNoteKey } from "@/lib/vat-display";
import { buildProductGallery } from "@/data/product-media";
import { fetchProductById, fetchRelatedProducts, swatchesWithOwnPhoto, wooCartKey, colorCartSlug, catalogInStock, catalogMaxQty, type WooProduct } from "@/lib/woocommerce";
import { peekRememberedWooPreview, rememberWooPreview } from "@/lib/product-preview-cache";
import { normalizeCatalogImageUrl } from "@/config/samphone";
import { borrowPlaceholderImages } from "@/lib/placeholder-image-borrow";
import {
  catalogCompareAtPrice,
  formatEuroTight,
  isStoreAdmin,
  pricingAudience,
  retailCatalogAmount,
  seesWholesalePrices,
  wholesaleCatalogAmount,
} from "@/lib/customer-price";
import { isAdminUser, isStoreAdminSession } from "@/lib/admin-access";
import { buildProductCopy, localizeCatalogCondition, productBrandIsDeviceFamily } from "@/lib/product-copy";
import { applySeo } from "@/components/SeoHead";
import { absoluteUrl, productJsonLd } from "@/lib/seo";
import AdminCardPrices from "@/components/AdminCardPrices";
import ColorSwatches from "@/components/wc/ColorSwatches";
import PeopleAlsoBought from "@/components/PeopleAlsoBought";
import ProductMoreSections from "@/components/product/ProductMoreSections";
import ProductDetailLayout from "@/components/product/ProductDetailLayout";
import type { ProductCrumb } from "@/components/product/ProductDetailLayout";
import TranslatedText from "@/components/TranslatedText";
import { isTopCategory, SUBCATEGORY_LABELS, TOP_CATEGORY_LABELS, type TopCategory } from "@/lib/product-taxonomy";
import { readStorefrontHome } from "@/lib/storefront-home";

function parseProductCartKey(pathname: string): string | null {
  const segs = pathname.split("/").filter(Boolean);
  if (segs[0] !== "product") return null;
  if (segs[1] === "cat" && segs.length >= 4) return `cat:${segs[2]}:${segs[3]}`;
  if (segs.length === 3) return `${segs[1]}:${segs[2]}`;
  return null;
}

function normalizePathname(location: string): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  if (!base) return location;
  return location.startsWith(base) ? location.slice(base.length) || "/" : location;
}

function cachedWooPreview(id: number): WooProduct | null {
  const remembered = peekRememberedWooPreview(id);
  if (remembered) return remembered;
  const home = readStorefrontHome();
  if (!home) return null;
  const lists = [home.best, home.fresh, home.featured, ...home.sections.map((section) => section.items)];
  for (const list of lists) {
    const hit = list.find((product) => product.id === id);
    if (hit) {
      rememberWooPreview(hit);
      return hit;
    }
  }
  return null;
}

function formatEuro(value: string | number | null | undefined): string | null {
  if (value == null || value === "") return null;
  const n = typeof value === "number" ? value : Number.parseFloat(value);
  if (!Number.isFinite(n) || n <= 0) return null;
  return formatEuroTight(n);
}

function groupHref(group?: string | null, taxonomyTop?: string | null): string | undefined {
  if (taxonomyTop === "parts") return undefined;
  if (taxonomyTop === "accessories") return "/accessories";
  if (taxonomyTop === "tools") return "/tools";
  const g = (group ?? "").toLowerCase();
  if (!g) return undefined;
  if (g.includes("accessor")) return "/accessories";
  if (g.includes("repair") || g.includes("tool") || g.includes("ferrament")) return "/tools";
  if (g.includes("phone part")) return undefined;
  if (g.includes("smartphone")) return "/smartphone";
  if (g.includes("card")) return "/cards";
  if (g.includes("hoco")) return "/group/Hoco";
  return undefined;
}

export default function ProductPage() {
  const [location] = useLocation();
  const { user } = useAuth();
  const audience = pricingAudience(user);
  const { t, lang } = useLang();
  const { recordView } = useRecentlyViewed();
  const { products: wooCatalogProducts } = useProductCatalog();
  const { accountCountry, deliveryCountry } = useVatDisplayCountries();
  const shelfOpts = { accountCountry, deliveryCountry };

  const cartKey = parseProductCartKey(normalizePathname(location));
  const product = cartKey ? resolveCatalogProduct(cartKey) : null;
  const isWooProduct = cartKey?.startsWith("woo:") ?? false;
  const wooId = useMemo(() => {
    if (!isWooProduct || !cartKey) return null;
    const id = Number(cartKey.split(":")[1]);
    return Number.isFinite(id) && id > 0 ? id : null;
  }, [cartKey, isWooProduct]);
  const [wooProduct, setWooProduct] = useState<WooProduct | null>(() => (wooId ? cachedWooPreview(wooId) : null));
  const [wooLoading, setWooLoading] = useState(() => Boolean(isWooProduct && !(wooId && cachedWooPreview(wooId))));
  const [related, setRelated] = useState<WooProduct[]>([]);
  const [colorIdx, setColorIdx] = useState(0);
  const catalogRef = useRef(wooCatalogProducts);
  catalogRef.current = wooCatalogProducts;
  const fetchedFor = useRef<number | null>(null);

  useEffect(() => {
    if (cartKey) recordView(cartKey);
  }, [cartKey, recordView]);

  useEffect(() => {
    if (!wooId || fetchedFor.current === wooId) return;
    const cached = catalogRef.current.find((p) => p.id === wooId);
    if (!cached) return;
    setWooProduct((prev) => (prev?.id === wooId ? prev : cached));
    setWooLoading(false);
  }, [wooId, wooCatalogProducts]);

  useEffect(() => {
    if (!wooId) {
      fetchedFor.current = null;
      setWooProduct(null);
      setWooLoading(false);
      return;
    }
    let alive = true;
    const cached = catalogRef.current.find((p) => p.id === wooId) ?? cachedWooPreview(wooId);
    if (!cached) setWooLoading(true);
    else setWooLoading(false);
    void fetchProductById(wooId)
      .then((p) => {
        if (!alive) return;
        fetchedFor.current = wooId;
        if (p) {
          rememberWooPreview(p);
          const latest = catalogRef.current.find((row) => row.id === wooId) ?? cached;
          const distinct = (swatches?: { image?: string | null }[]) =>
            new Set((swatches ?? []).map((s) => (s.image || "").trim()).filter(Boolean)).size;
          const cachedPhotos = distinct(latest?.colorSwatches);
          const fetchedPhotos = distinct(p.colorSwatches);
          // Keep whichever side has more distinct color photos so dots actually switch images.
          setWooProduct(
            latest && cachedPhotos > fetchedPhotos
              ? { ...p, colorSwatches: latest.colorSwatches, images: p.images?.length ? p.images : latest.images }
              : p,
          );
          setColorIdx(0);
        } else if (!cached) {
          setWooProduct(null);
        }
        const id = p?.cloudId || cached?.cloudId;
        if (id) {
          void fetchRelatedProducts(id).then((rows) => {
            if (alive) setRelated(rows.filter((row) => row.stock_status !== "outofstock"));
          });
        }
      })
      .catch(() => {
        if (!alive) return;
        if (!cached) setWooProduct(null);
      })
      .finally(() => {
        if (alive) setWooLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [wooId, audience]);

  if (isWooProduct) {
    if (wooLoading) {
      return <CatalogLoading />;
    }
    if (!wooProduct || !cartKey) {
      return (
        <div className="container mx-auto px-4 py-20 text-center">
          <p className="mb-4 text-muted-foreground">{t("productNotFound")}</p>
          <Link href="/" className="font-medium text-primary hover:underline">
            {t("backToHome")}
          </Link>
        </div>
      );
    }
    return (
      <WooProductView
        cartKey={cartKey}
        wooProduct={wooProduct}
        related={related}
        catalog={wooCatalogProducts}
        colorIdx={colorIdx}
        setColorIdx={setColorIdx}
      />
    );
  }

  if (!product || !cartKey) {
    return (
      <div className="container mx-auto px-4 py-20 text-center">
        <p className="mb-4 text-muted-foreground">{t("productNotFound")}</p>
        <Link href="/" className="font-medium text-primary hover:underline">
          {t("backToHome")}
        </Link>
      </div>
    );
  }

  const catalogShape = {
    name: product.name,
    catalogGroup: product.subtitle || "",
    partType: product.subtitle || "",
    categories: product.subtitle ? [{ id: 0, name: product.subtitle, slug: "" }] : [],
    subcategory: "",
  };
  const shownPrice = toDisplayedCatalogPrice(product.price, catalogShape, shelfOpts);
  const shownOld =
    product.oldPrice != null ? toDisplayedCatalogPrice(product.oldPrice, catalogShape, shelfOpts) : null;
  const copy = buildProductCopy(
    {
      name: product.name,
      brand: product.brand || product.subtitle,
      partType: product.subtitle,
      specs: { Condition: t("pdp_new"), Brand: product.brand || product.subtitle || "" },
      categories: product.subtitle ? [{ id: 0, name: product.subtitle, slug: "" }] : [],
    },
    lang === "pt" ? "pt" : "en",
  );
  const gallery = buildProductGallery(product.img);

  return (
    <ProductDetailLayout
      crumbs={[
        { label: t("breadcrumb_home"), href: "/" },
        { label: product.subtitle || t("home_accessories_title"), href: "/accessories" },
        { label: product.name },
      ]}
      badge={product.subtitle || product.badge}
      title={product.name}
      excerpt={copy.excerpt}
      specRows={[
        { label: t("pdp_condition"), value: t("pdp_new") },
        ...(product.brand || product.subtitle
          ? [{ label: t("pdp_brand"), value: product.brand || product.subtitle || "" }]
          : []),
      ]}
      gallery={gallery}
      cartKey={cartKey}
      inStock
      priceLabel={formatEuro(shownPrice)}
      oldPriceLabel={!seesWholesalePrices(user) && shownOld != null ? formatEuro(shownOld) : null}
      vatNote={vatShelfNoteKey(shelfOpts)}
      descriptionHtml={copy.html}
      below={<PeopleAlsoBought cartKey={cartKey} />}
    />
  );
}

function specLabel(
  key: string,
  t: (k: "pdp_condition" | "pdp_brand" | "pdp_for_brand" | "woo_sku" | "pdp_type" | "pdp_model" | "woo_categories_label") => string,
  opts?: { brandIsDeviceFamily?: boolean },
): string {
  const k = key.toLowerCase();
  if (k === "condition") return t("pdp_condition");
  if (k === "brand") return opts?.brandIsDeviceFamily ? t("pdp_for_brand") : t("pdp_brand");
  if (k === "sku") return t("woo_sku");
  if (k === "type" || k === "product type") return t("pdp_type");
  if (k === "model") return t("pdp_model");
  if (k === "category" || k === "categories") return t("woo_categories_label");
  return key;
}

function WooProductView({
  cartKey,
  wooProduct: wooProductRaw,
  related,
  catalog,
  colorIdx,
  setColorIdx,
}: {
  cartKey: string;
  wooProduct: WooProduct;
  related: WooProduct[];
  catalog: WooProduct[];
  colorIdx: number;
  setColorIdx: (n: number) => void;
}) {
  const wooProduct = useMemo(() => {
    const pool = [wooProductRaw, ...related, ...catalog];
    return borrowPlaceholderImages(pool)[0] ?? wooProductRaw;
  }, [wooProductRaw, related, catalog]);

  const { t, lang } = useLang();
  const { user } = useAuth();
  const { displayFormatted, displayCents } = useCustomerProductPrice(wooProduct);
  const { accountCountry, deliveryCountry } = useVatDisplayCountries();
  const shelfOpts = { accountCountry, deliveryCountry };
  const adminUser = isAdminUser(user) || isStoreAdmin(user) || isStoreAdminSession();
  const adminDual = adminUser ? (
    <AdminCardPrices
      productId={String(wooProduct.cloudId || wooProduct.id)}
      b2b={wholesaleCatalogAmount(wooProduct)}
      b2c={retailCatalogAmount(wooProduct)}
      unavailableLabel={t("woo_price_na")}
    />
  ) : null;
  const swatches = swatchesWithOwnPhoto(wooProduct.colorSwatches);
  const safeColorIdx = swatches.length ? Math.min(colorIdx, swatches.length - 1) : 0;
  const preferredSrc = swatches[safeColorIdx]?.image || null;
  const colorPhotos = swatches.map((swatch) => swatch.image).filter((src): src is string => Boolean(src));
  // When color dots exist, gallery is ONLY those color photos — never mix in
  // leftover pack shots from a different cover style (MagSafe vs Soft Jelly, etc.).
  const gallery = (
    colorPhotos.length > 0
      ? [preferredSrc, ...colorPhotos.filter((src) => src !== preferredSrc)]
      : (wooProduct.images ?? []).map(
          (img) => normalizeCatalogImageUrl(img.src, { size: "detail" }) || img.src,
        )
  ).filter((src, i, all): src is string => typeof src === "string" && Boolean(src) && !/woocommerce-placeholder/i.test(src) && all.indexOf(src) === i);
  const catalogPrice = displayCents > 0 ? formatEuroTight(displayCents / 100) : displayFormatted;
  const compareAtRaw = catalogCompareAtPrice(wooProduct, user);
  const compareAt = toDisplayedCatalogPrice(compareAtRaw, wooProduct, shelfOpts);
  const inStock = catalogInStock(wooProduct);

  useEffect(() => {
    const path = typeof window !== "undefined" ? window.location.pathname : `/product/woo/${wooProduct.id}`;
    const image = gallery[0] || null;
    const description =
      (wooProduct.short_description || wooProduct.description || "")
        .replace(/<[^>]+>/g, " ")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 280) || `${wooProduct.name} at SAMPHONE Lisbon.`;
    applySeo({
      path,
      title: wooProduct.name,
      description,
      image: image || undefined,
      type: "product",
      jsonLd: productJsonLd({
        name: wooProduct.name,
        description,
        image,
        url: absoluteUrl(path),
        price: displayCents > 0 ? displayCents / 100 : null,
        brand: wooProduct.brand || wooProduct.partType || null,
        sku: wooProduct.sku || String(wooProduct.id),
        inStock,
      }),
    });
  }, [wooProduct, displayCents, inStock, gallery]);
  const primaryCat = wooProduct.categories?.[0];
  const copy = useMemo(() => buildProductCopy(wooProduct, lang === "pt" ? "pt" : "en"), [wooProduct, lang]);

  const specRows: { label: string; value: ReactNode }[] = [];
  const seen = new Set<string>();
  const push = (label: string, value: ReactNode) => {
    const key = label.toLowerCase();
    if (seen.has(key) || value == null || value === "") return;
    seen.add(key);
    specRows.push({ label, value });
  };

  const specs = wooProduct.specs ?? {};
  const brandForDevice = productBrandIsDeviceFamily(wooProduct) || Boolean(specs.For);
  const brandValue = wooProduct.brand || specs.For || specs.Brand;
  push(
    t("pdp_condition"),
    localizeCatalogCondition(specs.Condition || specs.condition || t("pdp_new"), lang === "pt" ? "pt" : "en"),
  );
  push(brandForDevice ? t("pdp_for_brand") : t("pdp_brand"), brandValue);
  push(t("woo_sku"), wooProduct.sku || specs.SKU);
  push(t("pdp_type"), wooProduct.partType || specs.Type || primaryCat?.name);
  push(t("pdp_model"), wooProduct.modelLabel || specs.Model);
  if (primaryCat) {
    push(
      t("woo_categories_label"),
      primaryCat.slug ? (
        <Link href={`/category/${primaryCat.slug}`} className="text-[#111111] hover:underline">
          <TranslatedText text={primaryCat.name} />
        </Link>
      ) : (
        primaryCat.name
      ),
    );
  }
  for (const [k, v] of Object.entries(specs)) {
    if (!v) continue;
    // Already shown as For/Brand above — avoid duplicate rows.
    if (k.toLowerCase() === "brand" || k.toLowerCase() === "for") continue;
    push(specLabel(k, t, { brandIsDeviceFamily: brandForDevice }), v);
  }
  for (const a of wooProduct.attributes ?? []) {
    if (a.visible === false || !a.name || !a.options?.length) continue;
    push(a.name, a.options.join(", "));
  }

  const group = wooProduct.catalogGroup;
  const top = isTopCategory(wooProduct.taxonomyTop) ? wooProduct.taxonomyTop : undefined;
  const crumbs: ProductCrumb[] = [{ label: t("breadcrumb_home"), href: "/" }];
  if (top) {
    crumbs.push({
      label: TOP_CATEGORY_LABELS[top as TopCategory],
      href: groupHref(group, top),
    });
    const sub = wooProduct.taxonomySub;
    if (sub && sub in SUBCATEGORY_LABELS) {
      crumbs.push({ label: SUBCATEGORY_LABELS[sub as keyof typeof SUBCATEGORY_LABELS] });
    }
  } else if (group) {
    crumbs.push({ label: group, href: groupHref(group) });
  }
  if (wooProduct.subcategory && wooProduct.subcategory !== group && !top) {
    crumbs.push({ label: wooProduct.subcategory });
  }
  if (wooProduct.partType && wooProduct.partType !== wooProduct.subcategory && wooProduct.partType !== group) {
    crumbs.push({
      label: wooProduct.partType,
      href: primaryCat?.slug ? `/category/${primaryCat.slug}` : undefined,
    });
  }
  crumbs.push({ label: wooProduct.name });

  const compatibility: { label: string; href?: string }[] = [];
  if (wooProduct.modelLabel) compatibility.push({ label: wooProduct.modelLabel });
  if (wooProduct.partType && wooProduct.partType !== wooProduct.modelLabel) {
    compatibility.push({
      label: wooProduct.partType,
      href: primaryCat?.slug ? `/category/${primaryCat.slug}` : groupHref(group),
    });
  } else if (primaryCat && primaryCat.name !== wooProduct.modelLabel) {
    compatibility.push({
      label: primaryCat.name,
      href: primaryCat.slug ? `/category/${primaryCat.slug}` : groupHref(group),
    });
  }

  return (
    <ProductDetailLayout
      crumbs={crumbs}
      badge={wooProduct.partType || primaryCat?.name}
      title={wooProduct.name}
      excerpt={copy.excerpt}
      specRows={specRows}
      compatibility={compatibility}
      gallery={gallery}
      preferredSrc={preferredSrc}
      productId={wooProduct.cloudId || String(wooProduct.id)}
      spinVariant={swatches[safeColorIdx]?.label ? colorCartSlug(swatches[safeColorIdx].label) : null}
      cartKey={wooCartKey(wooProduct.id, swatches[safeColorIdx]?.label)}
      inStock={inStock}
      newArrival={Boolean(wooProduct.newArrival)}
      maxQty={catalogMaxQty(wooProduct)}
      restockProductId={wooProduct.cloudId || String(wooProduct.id)}
      priceLabel={adminDual || catalogPrice || null}
      oldPriceLabel={!adminDual && user && compareAt != null ? formatEuro(compareAt) : null}
      vatNote={vatShelfNoteKey(shelfOpts)}
      swatches={
        swatches.length > 0 ? (
          <div className="mt-4 space-y-2">
            <p className="text-sm font-medium text-navy">
              {swatches[safeColorIdx]?.label ? <TranslatedText text={swatches[safeColorIdx].label} /> : null}
            </p>
            <ColorSwatches swatches={swatches} selected={safeColorIdx} onSelect={setColorIdx} max={16} size="md" />
          </div>
        ) : null
      }
      descriptionHtml={copy.html}
      below={
        <ProductMoreSections current={wooProduct} related={related} catalog={catalog} />
      }
    />
  );
}
