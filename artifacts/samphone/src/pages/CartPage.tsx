import { useEffect, useMemo } from "react";
import { Link, useLocation, Redirect } from "wouter";
import {
  ChevronLeft,
  Headphones,
  Minus,
  Plus,
  RotateCcw,
  ShieldCheck,
  Trash2,
  Truck,
} from "lucide-react";
import { FaCcMastercard, FaCcPaypal, FaCcVisa } from "react-icons/fa";
import { useCart } from "@/contexts/CartContext";
import { useLang } from "@/contexts/LanguageContext";
import { useTranslatedText } from "@/hooks/useTranslatedText";
import { useAuth } from "@/contexts/AuthContext";
import CatalogImage from "@/components/CatalogImage";
import { QtyInput } from "@/components/ProductCartControls";
import { useCartLinePreviews } from "@/hooks/useCartLinePreviews";
import { getStockLevel } from "@/data/inventory";
import { cn } from "@/lib/utils";
import { hideStoreCart } from "@/lib/storefront-preview";
import EmptyCartHero from "@/components/EmptyCartHero";
import { loginHref } from "@/lib/safeRedirect";
import { shippingCountryName } from "@/components/RegisterAuthExtras";
import { deliveryVatRate, includedVatAmount } from "@/lib/shipping-rates";
import { pricesExcludeVat } from "@/lib/vat-display";
import { useVatDisplayCountries } from "@/hooks/useVatDisplayCountries";

function CartLineName({ name }: { name: string }) {
  const label = useTranslatedText(name);
  return <>{label}</>;
}

function euro(value: number): string {
  return new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR" }).format(value);
}

const PLACEHOLDER =
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120" viewBox="0 0 120 120"><rect fill="#f4f4f5" width="120" height="120"/><path fill="#d4d4d8" d="M40 48h40v24H40z"/></svg>`,
  );


function CartQty({ cartKey }: { cartKey: string }) {
  const { getQty, increment, decrement, setQty } = useCart();
  const qty = getQty(cartKey);
  const maxStock = getStockLevel(cartKey).count;
  const atMax = qty >= maxStock;

  return (
    <div className="inline-flex items-center rounded-lg border border-black/[0.12] bg-white">
      <button
        type="button"
        className="flex h-9 w-9 items-center justify-center text-[#111111] disabled:opacity-40"
        onClick={() => decrement(cartKey)}
        aria-label="Decrease quantity"
      >
        <Minus className="h-4 w-4" strokeWidth={2.2} />
      </button>
      <QtyInput
        value={qty}
        max={maxStock}
        className="h-9 w-10 text-[#111111]"
        onCommit={(next) => setQty(cartKey, next, maxStock)}
      />
      <button
        type="button"
        className="flex h-9 w-9 items-center justify-center text-[#111111] disabled:opacity-40"
        onClick={() => increment(cartKey, maxStock)}
        disabled={atMax}
        aria-label="Increase quantity"
      >
        <Plus className="h-4 w-4" strokeWidth={2.2} />
      </button>
    </div>
  );
}

export default function CartPage() {
  const { items, removeLine, totalItems } = useCart();
  const { t } = useLang();
  const { user, authReady } = useAuth();
  const [, setLocation] = useLocation();
  const resolvedLines = useCartLinePreviews(items, user);

  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("checkout") === "success") {
      setLocation("/checkout?checkout=success");
    }
  }, [setLocation]);

  const lines = useMemo(
    () => [...resolvedLines].sort((a, b) => a.name.localeCompare(b.name)),
    [resolvedLines],
  );

  const subtotal = useMemo(() => {
    let sum = 0;
    let missing = false;
    for (const line of lines) {
      if (line.unitPrice == null || Number.isNaN(line.unitPrice)) {
        missing = true;
        continue;
      }
      sum += line.unitPrice * line.qty;
    }
    return { sum, missing };
  }, [lines]);

  const shipCountry = shippingCountryName(user?.country);
  const { accountCountry, deliveryCountry } = useVatDisplayCountries(shipCountry);
  const excludeVat = pricesExcludeVat({ accountCountry, deliveryCountry });
  const vatRate = excludeVat ? 0 : deliveryVatRate(shipCountry);
  const vatIncluded = excludeVat ? 0 : includedVatAmount(subtotal.sum, shipCountry);

  if (hideStoreCart()) return <Redirect to="/" />;

  if (lines.length === 0) {
    return <EmptyCartHero />;
  }

  const trust = [
    { Icon: ShieldCheck, title: t("cart_trust_secure"), sub: t("cart_trust_secure_sub") },
    { Icon: Truck, title: t("cart_trust_delivery"), sub: t("cart_trust_delivery_sub") },
    { Icon: RotateCcw, title: t("cart_trust_returns"), sub: t("cart_trust_returns_sub") },
    { Icon: Headphones, title: t("cart_trust_help"), sub: `${t("phone")}\n${t("cart_support_email")}` },
  ];

  const checkoutHref = user?.email || !authReady ? "/checkout" : loginHref("/checkout");

  return (
    <div className="min-h-screen bg-[#F4F6F8] pb-28 lg:pb-16">
      <div className="mx-auto w-full max-w-[1600px] px-3 py-4 sm:px-6 sm:py-6 md:px-8 lg:px-14 xl:px-16">
        <nav className="mb-3 flex items-center gap-2 text-sm text-[#6b7280] sm:mb-5">
          <Link href="/" className="hover:text-brand">
            {t("breadcrumb_home")}
          </Link>
          <span className="text-[#c4c9d4]">›</span>
          <span className="font-medium text-[#111111]">{t("nav_cart")}</span>
        </nav>

        <div className="mb-4 flex items-start justify-between gap-3 sm:mb-6 sm:gap-4">
          <div className="min-w-0">
            <h1 className="text-2xl font-bold tracking-tight text-[#111111] sm:text-3xl md:text-[2rem]">
              {t("cart_page_title")}
            </h1>
            <p className="mt-1 text-sm text-[#6b7280] sm:text-[15px]">{t("cart_page_sub")}</p>
          </div>
          <Link
            href="/"
            className="inline-flex h-9 shrink-0 items-center gap-1 rounded-full border border-black/[0.12] bg-white px-3 text-xs font-medium text-[#111111] shadow-sm hover:border-brand hover:text-brand sm:h-10 sm:px-4 sm:text-sm"
          >
            <ChevronLeft className="h-4 w-4" />
            <span className="max-w-[9rem] truncate sm:max-w-none">{t("cart_sider_continue")}</span>
          </Link>
        </div>

        <div className="grid items-start gap-4 sm:gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(280px,340px)]">
          <div className="overflow-hidden rounded-2xl border border-black/[0.06] bg-white shadow-[0_8px_24px_rgba(17,24,39,0.04)]">
            <div className="hidden grid-cols-[minmax(0,1fr)_5.5rem_7.5rem_3.5rem_5.5rem] gap-4 border-b border-black/[0.06] px-5 py-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#9aa3b2] lg:grid xl:grid-cols-[minmax(0,1fr)_6rem_8.5rem_4.5rem_6rem] xl:gap-6 xl:px-6">
              <span>{t("cart_col_product")}</span>
              <span>{t("cart_col_price")}</span>
              <span>{t("cart_col_qty")}</span>
              <span className="text-center">{t("cart_col_trash")}</span>
              <span className="text-right">{t("cart_col_total")}</span>
            </div>
            <ul>
              {lines.map((line, idx) => {
                const unit = line.unitPrice != null ? euro(line.unitPrice) : "—";
                const lineTotal = line.unitPrice != null ? euro(line.unitPrice * line.qty) : "—";
                return (
                  <li
                    key={line.cartKey}
                    className={cn(
                      "px-3 py-4 sm:px-4 sm:py-5 lg:grid lg:grid-cols-[minmax(0,1fr)_5.5rem_7.5rem_3.5rem_5.5rem] lg:items-center lg:gap-4 lg:px-5 xl:grid-cols-[minmax(0,1fr)_6rem_8.5rem_4.5rem_6rem] xl:gap-6 xl:px-6",
                      idx > 0 && "border-t border-black/[0.06]",
                    )}
                  >
                    <div className="flex gap-3">
                      <Link
                        href={line.href}
                        className="h-16 w-16 shrink-0 overflow-hidden rounded-xl border border-black/[0.06] bg-[#F7F8FA] sm:h-[72px] sm:w-[72px]"
                      >
                        <CatalogImage
                          src={line.img ?? PLACEHOLDER}
                          alt=""
                          className="h-full w-full object-contain p-1.5"
                        />
                      </Link>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-start gap-2">
                          <Link
                            href={line.href}
                            className="min-w-0 flex-1 text-[13px] font-semibold leading-snug text-[#111111] hover:text-brand sm:text-sm"
                          >
                            <CartLineName name={line.name} />
                          </Link>
                          <button
                            type="button"
                            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#6b7280] hover:bg-red-50 hover:text-red-600 lg:hidden"
                            onClick={() => removeLine(line.cartKey)}
                            aria-label={t("cart_remove_line")}
                            title={t("cart_col_trash")}
                          >
                            <Trash2 className="h-4 w-4" strokeWidth={2} />
                          </button>
                        </div>
                        {line.variantLabel ? (
                          <p className="mt-0.5 text-xs text-[#6b7280] sm:text-sm">{line.variantLabel}</p>
                        ) : null}
                        {line.sku ? (
                          <p className="mt-0.5 text-[11px] text-[#9aa3b2] sm:text-xs">
                            {t("woo_sku")}: {line.sku}
                          </p>
                        ) : null}
                        <p
                          className={cn(
                            "mt-1 text-xs font-medium sm:text-sm",
                            line.inStock === false ? "text-amber-600" : "text-emerald-600",
                          )}
                        >
                          {line.inStock === false ? t("pdp_out_of_stock") : t("product_in_stock")}
                        </p>
                      </div>
                    </div>

                    {/* Mobile / tablet controls row */}
                    <div className="mt-3 flex items-end justify-between gap-3 lg:contents">
                      <div className="hidden tabular-nums text-[15px] font-medium text-[#111111] lg:block">
                        {unit}
                      </div>
                      <div className="lg:justify-self-start">
                        <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[#9aa3b2] lg:hidden">
                          {t("cart_col_qty")}
                        </p>
                        <CartQty cartKey={line.cartKey} />
                      </div>
                      <div className="hidden lg:flex lg:justify-center">
                        <button
                          type="button"
                          className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-[#6b7280] hover:bg-red-50 hover:text-red-600"
                          onClick={() => removeLine(line.cartKey)}
                          aria-label={t("cart_remove_line")}
                          title={t("cart_col_trash")}
                        >
                          <Trash2 className="h-4 w-4" strokeWidth={2} />
                        </button>
                      </div>
                      <div className="text-right lg:justify-self-end">
                        <p className="text-[10px] font-semibold uppercase tracking-wide text-[#9aa3b2] lg:hidden">
                          {t("cart_col_total")}
                        </p>
                        <p className="text-sm font-semibold tabular-nums text-[#111111] sm:text-[15px]">{lineTotal}</p>
                        <p className="mt-0.5 text-[11px] tabular-nums text-[#9aa3b2] lg:hidden">
                          {unit} {t("cart_col_price").toLowerCase()}
                        </p>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>

          <aside className="rounded-2xl border border-black/[0.06] bg-white p-4 shadow-[0_8px_24px_rgba(17,24,39,0.04)] sm:p-5 lg:sticky lg:top-24">
            <h2 className="text-base font-bold text-[#111111] sm:text-lg">{t("cart_order_summary")}</h2>
            <dl className="mt-3 space-y-2.5 text-sm sm:mt-4 sm:space-y-3">
              <div className="flex items-center justify-between gap-3 text-[#4b5563]">
                <dt className="min-w-0">{t("cart_subtotal_items", { count: totalItems })}</dt>
                <dd className="shrink-0 tabular-nums text-[#111111]">
                  {subtotal.missing ? "—" : euro(subtotal.sum)}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-3 text-[#4b5563]">
                <dt className="min-w-0">{excludeVat ? t("cart_vat_excluded_label") : t("cart_vat_included_label")}</dt>
                <dd className="shrink-0 tabular-nums text-[#111111]">
                  {excludeVat ? t("cart_vat_excluded_value") : euro(Math.max(0, vatIncluded))}
                </dd>
              </div>
            </dl>
            {subtotal.missing ? <p className="mt-2 text-xs text-[#9aa3b2]">{t("cart_subtotal_partial")}</p> : null}
            <div className="mt-4 flex items-center justify-between gap-3 border-t border-black/[0.08] pt-4">
              <span className="text-base font-bold text-[#111111]">{t("cart_total")}</span>
              <span className="text-xl font-bold tabular-nums text-[#111111]">
                {subtotal.missing ? "—" : euro(subtotal.sum)}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-[#9aa3b2]">
              {excludeVat
                ? t("cart_vat_note_excluded")
                : vatRate > 0
                  ? t("cart_vat_note")
                  : t("cart_vat_note_zero")}
            </p>

            <Link
              href={checkoutHref}
              className="mt-5 hidden h-12 w-full items-center justify-center rounded-full bg-[#243f9f] text-sm font-semibold text-white hover:bg-[#1a327c] lg:flex"
            >
              {t("cart_checkout_cta")}
            </Link>

            <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-black/[0.06] pt-4">
              <span className="text-xs text-[#9aa3b2]">{t("cart_we_accept")}</span>
              <FaCcVisa className="h-6 w-9 text-[#1a1f71]" title="Visa" />
              <FaCcMastercard className="h-6 w-9 text-[#eb001b]" title="Mastercard" />
              <span className="rounded bg-[#d71f27] px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-white">
                MB WAY
              </span>
              <FaCcPaypal className="h-6 w-9 text-[#003087]" title="PayPal" />
            </div>
          </aside>
        </div>

        <div className="mt-6 grid gap-3 rounded-2xl border border-black/[0.06] bg-white px-3 py-4 sm:mt-8 sm:grid-cols-2 sm:gap-4 sm:px-4 sm:py-5 lg:grid-cols-4 lg:px-6">
          {trust.map((item) => (
            <div key={item.title} className="flex items-start gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#eef2ff] text-brand sm:h-10 sm:w-10">
                <item.Icon className="h-4 w-4 sm:h-5 sm:w-5" strokeWidth={1.8} />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-[#111111]">{item.title}</span>
                <span className="mt-0.5 block whitespace-pre-line text-xs leading-relaxed text-[#6b7280]">{item.sub}</span>
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Sticky checkout bar — phones & tablets only */}
      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-black/[0.08] bg-white/95 px-3 py-3 backdrop-blur supports-[backdrop-filter]:bg-white/90 lg:hidden">
        <div className="mx-auto flex w-full max-w-[1600px] items-center gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#9aa3b2]">{t("cart_total")}</p>
            <p className="truncate text-lg font-bold tabular-nums text-[#111111]">
              {subtotal.missing ? "—" : euro(subtotal.sum)}
            </p>
          </div>
          <Link
            href={checkoutHref}
            className="inline-flex h-11 shrink-0 items-center justify-center rounded-full bg-[#243f9f] px-5 text-sm font-semibold text-white hover:bg-[#1a327c]"
          >
            {t("cart_checkout_cta")}
          </Link>
        </div>
      </div>
    </div>
  );
}
