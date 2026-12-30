import { useEffect, useMemo, useRef, useState } from "react";
import { motion, useInView } from "framer-motion";
import WooProductCard from "@/components/wc/WooProductCard";
import PageVideoHero from "@/components/PageVideoHero";
import CatalogLoading from "@/components/CatalogLoading";
import { hasWooCommerceConfig } from "@/config/woocommerce";
import { useProductCatalog } from "@/contexts/ProductCatalogContext";
import { useLang } from "@/contexts/LanguageContext";
import { filterMultiBrandCatalog } from "@/lib/woo-product-filters";
import { fetchCloudProductList } from "@/lib/samphone-cloud";
import type { WooProduct } from "@/lib/woocommerce";

const brandCards = ["Hoco", "Baseus", "Anker", "Ugreen", "Joyroom", "WK Design"];

const containerVariants = { hidden: { opacity: 0 }, visible: { opacity: 1, transition: { staggerChildren: 0.09 } } };
const itemVariants = { hidden: { opacity: 0, y: 25 }, visible: { opacity: 1, y: 0, transition: { duration: 0.45 } } };

function MultiBrandHeader() {
  return (
    <PageVideoHero
      eyebrow="Premium Brands Collection"
      title="Multi Brand Store"
      description="Top international brands, all in one place."
    />
  );
}

export default function MultiBrand() {
  const ref = useRef(null);
  const isInView = useInView(ref, { once: true });
  const { t } = useLang();
  const woo = hasWooCommerceConfig();
  const { products, error } = useProductCatalog();
  const [selectedBrand, setSelectedBrand] = useState<string | null>(null);
  const [remote, setRemote] = useState<WooProduct[]>([]);
  const [remoteLoading, setRemoteLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    setRemoteLoading(true);
    const query = selectedBrand ? { q: selectedBrand } : { q: "hoco" };
    void fetchCloudProductList(query, 48)
      .then((page) => {
        if (alive) setRemote(page.items);
      })
      .catch(() => {
        if (alive) setRemote([]);
      })
      .finally(() => {
        if (alive) setRemoteLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [selectedBrand]);

  const visibleWoo = useMemo(() => {
    const fromCatalog = filterMultiBrandCatalog(products, selectedBrand, 48);
    if (fromCatalog.length > 0) return fromCatalog;
    return filterMultiBrandCatalog(remote, selectedBrand, 48);
  }, [products, remote, selectedBrand]);

  return (
    <div className="min-h-screen bg-[#F4F6F8]">
      <MultiBrandHeader />

      <div className="mx-auto w-full max-w-[1600px] px-5 py-8 sm:px-8 md:px-10 lg:px-14">
        <div className="mb-8 flex flex-wrap gap-x-5 gap-y-2 border-b border-black/[0.06]">
          <button
            type="button"
            onClick={() => setSelectedBrand(null)}
            className={`border-b-2 pb-2 text-sm transition-colors ${selectedBrand === null ? "border-[#111111] font-semibold text-navy" : "border-transparent text-muted-foreground hover:text-navy"}`}
          >
            All
          </button>
          {brandCards.map((b) => (
            <button
              key={b}
              type="button"
              onClick={() => setSelectedBrand(selectedBrand === b ? null : b)}
              className={`border-b-2 pb-2 text-sm transition-colors ${selectedBrand === b ? "border-[#111111] font-semibold text-navy" : "border-transparent text-muted-foreground hover:text-navy"}`}
            >
              {b}
            </button>
          ))}
        </div>

        <h2 className="mb-5 font-display text-xl font-bold text-navy">
          {selectedBrand ? `${selectedBrand} Products` : "Featured Products"}
        </h2>

          {woo && remoteLoading && visibleWoo.length === 0 ? <CatalogLoading /> : null}

          {woo && !remoteLoading && error && visibleWoo.length === 0 && <p className="text-sm text-destructive py-8">{error}</p>}

          {woo && !remoteLoading && !error && visibleWoo.length === 0 && (
            <div className="text-center py-16 text-muted-foreground">
              <p className="text-lg">{selectedBrand ? `No products matched ${selectedBrand} yet.` : t("woo_empty")}</p>
            </div>
          )}

          {woo && visibleWoo.length > 0 && (
            <motion.ul
              ref={ref}
              variants={containerVariants}
              initial="hidden"
              animate={isInView ? "visible" : "hidden"}
              className="catalog-product-grid"
            >
              {visibleWoo.map((p) => (
                <motion.li key={p.id} variants={itemVariants}>
                  <WooProductCard product={p} priceUnavailableLabel={t("woo_price_na")} compact />
                </motion.li>
              ))}
            </motion.ul>
          )}
      </div>
    </div>
  );
}
