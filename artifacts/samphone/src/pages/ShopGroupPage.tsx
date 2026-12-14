import { useEffect, useMemo, useState } from "react";
import { useLocation, useParams, useSearch } from "wouter";
import { LayoutGrid } from "lucide-react";
import WooProductCard from "@/components/wc/WooProductCard";
import ModelHeroBanner from "@/components/ModelHeroBanner";
import CatalogLoading from "@/components/CatalogLoading";
import { CatalogBackLink, CatalogSectionHeading, CatalogTypeChip } from "@/components/CatalogPageChrome";
import { groupIcon, subtypeIcon } from "@/components/AccessoryFilterChip";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { filterCatalogForCustomer, pricingAudience } from "@/lib/customer-price";
import {
  accessoryPageCopy,
  accessoryPageHref,
  findAccessoryPage,
  productMatchesSubtype,
  shopGroupFetchQueries,
} from "@/data/accessory-pages";
import { isCustomerAccessoryProduct } from "@/lib/catalog-taxonomy";
import { fetchCloudMergedProducts } from "@/lib/samphone-cloud";
import { sortStorefrontCatalog } from "@/lib/woo-product-filters";
import type { WooProduct } from "@/lib/woocommerce";

function shopHref(forcedGroup: string | undefined, group: string, subtype?: string): string {
  if (forcedGroup === "Cards") {
    return subtype ? `/cards?type=${encodeURIComponent(subtype)}` : "/cards";
  }
  if (forcedGroup === "Repairing Tools") {
    return subtype ? `/tools?type=${encodeURIComponent(subtype)}` : "/tools";
  }
  return accessoryPageHref(group, subtype);
}

export default function ShopGroupPage({ forcedGroup }: { forcedGroup?: string } = {}) {
  const params = useParams<{ group: string }>();
  const [, navigate] = useLocation();
  const search = useSearch();
  const group = (forcedGroup ?? decodeURIComponent(params.group ?? "")).trim();
  const page = findAccessoryPage(group);
  const typeParam = new URLSearchParams(search).get("type") ?? "";
  const { t } = useLang();
  const { user } = useAuth();
  const audience = pricingAudience(user);
  const [items, setItems] = useState<WooProduct[] | null>(null);
  const [catalogTotal, setCatalogTotal] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const fetchGroup = page?.group ?? group;

  useEffect(() => {
    let alive = true;
    setItems(null);
    setCatalogTotal(0);
    setLoadingMore(true);
    if (!fetchGroup) {
      setItems([]);
      setLoadingMore(false);
      return;
    }
    void fetchCloudMergedProducts(shopGroupFetchQueries(fetchGroup), (list, total) => {
      if (!alive) return;
      setCatalogTotal(total);
      setItems([...list]);
    })
      .then((list) => {
        if (!alive) return;
        setItems(list);
        setCatalogTotal(list.length);
        setLoadingMore(false);
      })
      .catch(() => {
        if (!alive) return;
        setItems((prev) => prev ?? []);
        setLoadingMore(false);
      });
    return () => {
      alive = false;
    };
  }, [fetchGroup, audience]);

  const subtype =
    page?.subtypes.find((s) => s.label === typeParam) ??
    // Old Smartwatch chip URL used "Smartwatch Accessories".
    (page?.group === "Smartwatch" && typeParam === "Smartwatch Accessories"
      ? page.subtypes.find((s) => s.label === "Accessories")
      : null) ??
    null;
  const copy = page ? accessoryPageCopy(page) : { blurb: t("home_accessories_sub"), typesLabel: t("home_accessories_title") };

  const visible = useMemo(() => {
    const list = filterCatalogForCustomer(items ?? [], user);
    const shopGroup = page?.group ?? group;
    const scoped =
      shopGroup === "Repairing Tools"
        ? list
        : list.filter((p) => isCustomerAccessoryProduct(p));
    const filtered = subtype ? scoped.filter((p) => productMatchesSubtype(p, subtype)) : scoped;
    return sortStorefrontCatalog(filtered, user);
  }, [items, subtype, user, page?.group, group]);

  const title = page?.label ?? group ?? t("home_accessories_title");
  const countLabel =
    !subtype && loadingMore && catalogTotal > (items?.length ?? 0)
      ? t("accessory_product_count_of", { count: items?.length ?? 0, total: catalogTotal })
      : t("accessory_product_count", { count: visible.length });

  const goAll = () => {
    navigate(shopHref(forcedGroup, page?.group ?? group));
  };

  const goType = (label: string) => {
    navigate(shopHref(forcedGroup, page?.group ?? group, label));
  };

  const headingHint = items == null ? t("woo_loading") : countLabel;

  return (
    <div className="min-h-screen bg-[#F4F6F8] pb-28">
      <div className="mx-auto w-full max-w-[1600px] px-5 py-8 sm:px-8 md:px-10 lg:px-14 xl:px-16">
        <ModelHeroBanner
          crumbs={[t("accessory_breadcrumb_home"), t("home_accessories_title"), title]}
          title={title}
          description={copy.blurb}
        />

        <CatalogBackLink />

        <CatalogSectionHeading
          icon={groupIcon(page?.group ?? title)}
          title={page && page.subtypes.length > 0 ? copy.typesLabel : title}
          hint={headingHint}
        />

        {page && page.subtypes.length > 0 ? (
          <div className="mb-6 flex flex-wrap gap-2">
            <CatalogTypeChip active={!subtype} onClick={goAll} icon={LayoutGrid}>
              {t("model_filter_all")}
            </CatalogTypeChip>
            {page.subtypes.map((s) => (
              <CatalogTypeChip
                key={s.label}
                active={subtype?.label === s.label}
                onClick={() => goType(s.label)}
                icon={subtypeIcon(s.label)}
              >
                {s.label}
              </CatalogTypeChip>
            ))}
          </div>
        ) : null}

        <div>
          {items == null ? (
            <CatalogLoading />
          ) : visible.length === 0 ? (
            <p className="py-16 text-center text-sm text-muted-foreground">{t("productNotFound")}</p>
          ) : (
            <>
              {loadingMore ? <CatalogLoading compact className="mb-4 rounded-xl bg-white" /> : null}
              <div className="catalog-product-grid">
                {visible.map((p) => (
                  <WooProductCard
                    key={p.cloudId || `${p.id}-${p.slug}`}
                    product={p}
                    priceUnavailableLabel={t("woo_price_na")}
                    compact
                  />
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
