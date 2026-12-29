import { useEffect, useState, type MouseEvent } from "react";
import {
  AlertCircle,
  Heart,
} from "lucide-react";
import { Link } from "wouter";
import type { WooProduct } from "@/lib/woocommerce";
import { catalogInStock, catalogMaxQty, getPrimaryImageUrl, wooCartKey, wooProductHref } from "@/lib/woocommerce";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/AuthContext";
import { useCustomerProductPrice } from "@/contexts/CustomerPricingContext";
import { seesWholesalePrices } from "@/lib/customer-price";
import { useWishlist } from "@/contexts/WishlistContext";
import { useLang } from "@/contexts/LanguageContext";
import CatalogImage from "@/components/CatalogImage";
import ProductCardWriting from "@/components/ProductCardWriting";
import { CardQtyStepper } from "@/components/ProductCartControls";
import NotifyMeButton from "@/components/NotifyMeButton";
import AdminStockToggle from "@/components/AdminStockToggle";
import { hideStoreCart } from "@/lib/storefront-preview";
import { prefetchWooProduct } from "@/lib/product-preview-cache";
import { prefetchPath } from "@/lib/route-pages";

const PLACEHOLDER =
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400"><rect fill="#F7F8FA" width="400" height="400"/><circle fill="#D1D5DB" opacity="0.55" cx="200" cy="200" r="48"/></svg>`,
  );

interface WooProductCardProps {
  product: WooProduct;
  priceUnavailableLabel: string;
  compact?: boolean;
}

export default function WooProductCard({ product, priceUnavailableLabel, compact = false }: WooProductCardProps) {
  const [imgOk, setImgOk] = useState(true);
  const { user } = useAuth();
  const { t } = useLang();
  const { has: wishHas, toggle: wishToggle } = useWishlist();
  const { displayFormatted, hasCustomPrice, catalogCents, discountPercent, baseFormatted } =
    useCustomerProductPrice(product);
  const showPrice = catalogCents > 0 || hasCustomPrice;
  const canBuyDealer = !product.dealerOnly || seesWholesalePrices(user);
  const imageUrl = getPrimaryImageUrl(product, { size: "card" });
  const productHref = wooProductHref(product.id);
  const cartKey = wooCartKey(product.id);
  const wishKey = `woo:${product.id}`;
  const wishlisted = wishHas(wishKey);
  const title = product.name?.trim() || "Product";
  const listedInStock = catalogInStock(product);
  const [inStock, setInStock] = useState(listedInStock);
  useEffect(() => {
    setInStock(listedInStock);
  }, [listedInStock, product.id]);
  const hideCart = hideStoreCart();
  // Guests can add to cart at retail; B2B/dealer-only SKUs still need approved wholesale.
  const canAdd = Boolean(showPrice && canBuyDealer);
  const priceLabel = showPrice ? displayFormatted : null;

  const toggleWish = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    wishToggle(wishKey);
  };

  return (
    <article
      className={cn(
        "product-card group relative flex h-auto w-full flex-col bg-white",
        "shadow-[0_10px_28px_rgba(36,63,159,0.12)] transition-all duration-300",
        "hover:-translate-y-1 hover:shadow-[0_16px_36px_rgba(36,63,159,0.18)]",
        compact && "product-card-square text-[12px]",
      )}
    >
      <div className="product-card-media relative min-h-0 w-full flex-1 bg-white">
        <button
          type="button"
          onClick={toggleWish}
          className="absolute right-2 top-2 z-20 flex h-8 w-8 items-center justify-center bg-white text-brand shadow-sm"
          aria-pressed={wishlisted}
          aria-label="Wishlist"
        >
          <Heart className={cn("h-4 w-4", wishlisted ? "fill-brand text-brand" : "")} strokeWidth={2.2} />
        </button>

        <Link
          href={productHref}
          className="absolute inset-0 z-10 flex items-center justify-center overflow-hidden bg-white"
          onMouseEnter={() => {
            prefetchPath(productHref);
            prefetchWooProduct(product.id);
          }}
          onFocus={() => {
            prefetchPath(productHref);
            prefetchWooProduct(product.id);
          }}
        >
          <CatalogImage
            key={imageUrl || "placeholder"}
            src={imgOk && imageUrl ? imageUrl : PLACEHOLDER}
            alt={
              imageUrl
                ? (() => {
                    const alt = product.images?.[0]?.alt?.trim() || "";
                    return alt && !/placeholder|awaiting product image/i.test(alt) ? alt : title;
                  })()
                : title
            }
            className="h-full w-full object-contain object-center"
            loading="lazy"
            decoding="async"
            fetchPriority="low"
            width={300}
            height={300}
            sizes="(max-width: 640px) 45vw, 200px"
            onError={() => setImgOk(false)}
          />
        </Link>

        {product.newArrival ? (
          <span className="pointer-events-none absolute left-1.5 top-1.5 z-20 max-w-[calc(100%-2.75rem)] bg-brand px-1.5 py-0.5 text-[10px] font-bold uppercase leading-tight tracking-wide text-white">
            {t("badge_new")}
          </span>
        ) : null}

        {!inStock ? (
          <div className="pointer-events-none absolute inset-0 z-[15] flex items-center justify-center bg-black/20">
            <span className="px-2 text-center text-[12px] font-extrabold uppercase leading-tight tracking-wide text-white drop-shadow-[0_1px_4px_rgba(0,0,0,0.85)]">
              {t("pdp_out_of_stock")}
            </span>
          </div>
        ) : null}
      </div>

      <div
        className={cn(
          "relative z-20 flex shrink-0 flex-col gap-1 bg-white",
          compact ? "px-1.5 pb-1.5 pt-1" : "px-2 pb-1.5 pt-1 sm:px-2.5",
        )}
      >
        <div className="product-card-buy flex flex-row items-center justify-between gap-1.5">
        <div className="flex min-h-7 min-w-0 flex-1 items-center">
          {showPrice && priceLabel ? (
            <span className="product-card-price min-w-0 tabular-nums leading-none">
              <span className="flex min-w-0 flex-col gap-0.5">
                <span className="flex min-w-0 items-baseline gap-1.5">
                  <span className="truncate">{priceLabel}</span>
                  {hasCustomPrice && discountPercent != null && discountPercent > 0 ? (
                    <span className="shrink-0 text-[11px] font-semibold text-emerald-700">
                      −{discountPercent}%
                    </span>
                  ) : null}
                </span>
                {hasCustomPrice && baseFormatted ? (
                  <span className="truncate text-[11px] font-medium text-neutral-400 line-through">
                    {baseFormatted}
                  </span>
                ) : null}
              </span>
            </span>
          ) : (
            <span className="inline-flex min-w-0 shrink items-center gap-1 truncate text-[13px] font-medium text-neutral-800">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" strokeWidth={2.4} />
              <span className="truncate">{priceUnavailableLabel}</span>
            </span>
          )}
        </div>

        {hideCart || inStock ? (
          canAdd || hideCart ? (
            <CardQtyStepper
              cartKey={cartKey}
              minQty={product.minOrderQty ?? 1}
              inStock={inStock}
              maxQty={catalogMaxQty(product)}
              productId={String(product.cloudId || product.id)}
              compact
            />
          ) : null
        ) : hideCart ? (
          <span className="shrink-0 text-[10px] font-bold uppercase tracking-wide text-amber-700">
            {t("pdp_out_of_stock")}
          </span>
        ) : (
          <NotifyMeButton productId={String(product.cloudId || product.id)} />
        )}
        </div>

        <AdminStockToggle
          productId={String(product.cloudId || product.id)}
          inStock={inStock}
          stockQuantity={catalogMaxQty(product)}
          onChanged={({ inStock: next }) => setInStock(next)}
        />

        <ProductCardWriting href={productHref} title={title} />
      </div>
    </article>
  );
}
