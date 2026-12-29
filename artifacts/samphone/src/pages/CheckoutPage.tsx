import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, Redirect } from "wouter";
import { ChevronLeft } from "lucide-react";
import { FaCcMastercard, FaCcPaypal, FaCcVisa } from "react-icons/fa";
import { useCart } from "@/contexts/CartContext";
import { useLang } from "@/contexts/LanguageContext";
import { useAuth } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import CatalogImage from "@/components/CatalogImage";
import CheckoutShippingMethod, {
  type CheckoutShipMethod,
} from "@/components/CheckoutShippingMethod";
import { useCartLinePreviews } from "@/hooks/useCartLinePreviews";
import {
  CHECKOUT_DRAFT_KEY,
  createCloudOrder,
  fetchDpdPontos,
  startStripeCheckout,
  type CheckoutDraft,
  type DpdPonto,
} from "@/lib/samphone-cloud";
import { hideStoreCart } from "@/lib/storefront-preview";
import { loginHref } from "@/lib/safeRedirect";
import { PHONE_COUNTRIES, shippingCountryName } from "@/lib/shipping-country";
import { deliveryVatRate, includedVatAmount, quoteShipping } from "@/lib/shipping-rates";
import { pricesExcludeVat } from "@/lib/vat-display";
import { useVatDisplayCountries } from "@/hooks/useVatDisplayCountries";
import { LEGAL_LINKS } from "@/config/samphone";

function euro(value: number): string {
  return new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR" }).format(value);
}


const PLACEHOLDER =
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 80 80"><rect fill="#f4f4f5" width="80" height="80"/></svg>`,
  );

export default function CheckoutPage() {
  const { items, clearCart, totalItems } = useCart();
  const { t } = useLang();
  const { user, authReady } = useAuth();
  const [, setLocation] = useLocation();
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);
  const [checkoutOk, setCheckoutOk] = useState(false);
  const [paidReturn, setPaidReturn] = useState(
    () => new URLSearchParams(window.location.search).get("checkout") === "success",
  );
  const [returnDraft, setReturnDraft] = useState<{ draft: CheckoutDraft; sessionId: string } | null>(null);
  const [fullName, setFullName] = useState(user?.name ?? "");
  const [phone, setPhone] = useState(user?.phone ?? "");
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("Lisboa");
  const [postal, setPostal] = useState("");
  const [country, setCountry] = useState(shippingCountryName(user?.country));
  const [companyName, setCompanyName] = useState(user?.businessName ?? "");
  const [vatNumber, setVatNumber] = useState(user?.vatNumber ?? "");
  const [notes, setNotes] = useState("");
  const [shipping, setShipping] = useState<CheckoutShipMethod>("dpd_ponto");
  const [pickupPay, setPickupPay] = useState<"cash" | "stripe">("cash");
  const [b2bPay, setB2bPay] = useState<"cash" | "stripe">("stripe");
  const [pontos, setPontos] = useState<DpdPonto[]>([]);
  const [pontosBusy, setPontosBusy] = useState(false);
  const [pontosError, setPontosError] = useState<string | null>(null);
  const [selectedPontoId, setSelectedPontoId] = useState<string>("");
  const [payAtStore, setPayAtStore] = useState(false);
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [confirmation, setConfirmation] = useState<{
    orderNumber?: string;
    totalLabel: string;
    shippingLabel: string;
    payAtStore: boolean;
    payCash?: boolean;
  } | null>(null);

  const resolvedLines = useCartLinePreviews(items, user, country);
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

  const shipQuote = useMemo(
    () =>
      quoteShipping({
        country,
        subtotal: subtotal.sum,
        user,
        shippingMethod: shipping,
      }),
    [country, subtotal.sum, user, shipping],
  );
  const shippingCost = shipQuote.cost;
  const { accountCountry, deliveryCountry } = useVatDisplayCountries(country);
  const excludeVat = pricesExcludeVat({ accountCountry, deliveryCountry });
  const vatRate = excludeVat ? 0 : deliveryVatRate(country);
  const vatIncluded = excludeVat ? 0 : includedVatAmount(subtotal.sum, country);
  const grandTotal = subtotal.sum + shippingCost;

  useEffect(() => {
    if (hideStoreCart()) return;
    if (!authReady) return;
    if (!user?.email) {
      setLocation(loginHref("/checkout"));
    }
  }, [authReady, user, setLocation]);

  useEffect(() => {
    if (hideStoreCart()) return;
    if (user?.email && lines.length === 0 && !checkoutOk && !paidReturn) {
      setLocation("/cart");
    }
  }, [user, lines.length, checkoutOk, paidReturn, setLocation]);

  useEffect(() => {
    if (!user) return;
    if (user.name) setFullName((prev) => prev || user.name);
    if (user.phone) setPhone((prev) => prev || user.phone || "");
    if (user.country) setCountry(shippingCountryName(user.country));
    if (user.businessName) setCompanyName((prev) => prev || user.businessName || "");
    if (user.vatNumber) setVatNumber((prev) => prev || user.vatNumber || "");
  }, [user]);

  const selectedPonto = useMemo(
    () => pontos.find((p) => p.id === selectedPontoId) || null,
    [pontos, selectedPontoId],
  );

  useEffect(() => {
    if (shipping !== "dpd_ponto") {
      setPontosError(null);
      return;
    }
    const queryAddress = address.trim();
    const queryPostal = postal.trim();
    const queryCity = city.trim();
    if (!queryPostal && !queryAddress && !queryCity) {
      setPontos([]);
      setSelectedPontoId("");
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      setPontosBusy(true);
      setPontosError(null);
      fetchDpdPontos({
        address: queryAddress,
        postalCode: queryPostal,
        city: queryCity,
        country,
        limit: 10,
      })
        .then((items) => {
          if (cancelled) return;
          setPontos(items);
          setSelectedPontoId((prev) => (items.some((p) => p.id === prev) ? prev : items[0]?.id || ""));
        })
        .catch((e) => {
          if (cancelled) return;
          setPontos([]);
          setSelectedPontoId("");
          setPontosError(e instanceof Error ? e.message : t("checkout_dpd_ponto_empty"));
        })
        .finally(() => {
          if (!cancelled) setPontosBusy(false);
        });
    }, 450);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [shipping, address, postal, city, country, t]);

  const shippingLabelFor = (method: string) => {
    if (method === "pickup") return t("checkout_shipping_pickup");
    if (method === "dpd_ponto") {
      if (selectedPonto) {
        return `${t("checkout_shipping_dpd_ponto")} · ${selectedPonto.name}`;
      }
      return t("checkout_shipping_dpd_ponto");
    }
    return t("checkout_shipping_standard");
  };

  const handleCheckout = async () => {
    if (hideStoreCart()) return;
    const payload = lines
      .filter((line) => line.productId && line.qty > 0)
      .map((line) => ({ productId: line.productId as string, quantity: line.qty }));
    if (payload.length === 0) {
      setCheckoutError(t("cart_checkout_note"));
      return;
    }
    if (!user?.email) {
      setLocation(loginHref("/checkout"));
      return;
    }
    if (!fullName.trim() || !phone.trim() || !address.trim() || !city.trim() || !postal.trim() || !country.trim()) {
      setCheckoutError(t("checkout_full_name"));
      return;
    }
    const isBiz = (user.accountType || "").toLowerCase() === "b2b";
    if (isBiz && (!companyName.trim() || !vatNumber.trim())) {
      setCheckoutError(t("checkout_company"));
      return;
    }
    const moqFail = lines.find((line) => line.minOrderQty && line.qty < line.minOrderQty);
    if (moqFail) {
      setCheckoutError(t("moq_error", { qty: String(moqFail.minOrderQty), name: moqFail.name }));
      return;
    }
    if (!acceptTerms) {
      setCheckoutError(t("checkout_terms_required"));
      return;
    }
    if (shipping === "dpd_ponto" && !selectedPonto) {
      setCheckoutError(t("checkout_dpd_ponto_required"));
      return;
    }
    const approvedB2b =
      Boolean(user.isWholesale) || (user.wholesaleStatus || "").trim().toLowerCase() === "approved";
    const paymentMethod =
      shipping === "pickup" && pickupPay === "cash"
        ? "pay_in_store"
        : approvedB2b && shipping !== "pickup" && b2bPay === "cash"
          ? "cash"
          : "card";
    const draft: CheckoutDraft = {
      items: payload,
      full_name: fullName.trim(),
      phone: phone.trim(),
      address: address.trim(),
      city: city.trim(),
      postal_code: postal.trim(),
      country: country.trim(),
      company_name: isBiz ? companyName.trim() : undefined,
      vat_number: isBiz ? vatNumber.trim() : undefined,
      shipping_method: shipping,
      payment_method: paymentMethod,
      notes: notes.trim(),
      dpd_ponto: shipping === "dpd_ponto" && selectedPonto ? selectedPonto : undefined,
    };
    setCheckoutBusy(true);
    setCheckoutError(null);
    try {
      if (paymentMethod === "card") {
        const started = await startStripeCheckout(payload, {
          successPath: "/checkout?checkout=success",
          shippingMethod: shipping,
          country: country.trim(),
          paymentMethod,
          fullName: draft.full_name,
          phone: draft.phone,
          address: draft.address,
          city: draft.city,
          postalCode: draft.postal_code,
        });
        sessionStorage.setItem(
          CHECKOUT_DRAFT_KEY,
          JSON.stringify({ ...draft, stripe_checkout_session_id: started.sessionId }),
        );
        window.location.assign(started.url);
        return;
      }
      const created = await createCloudOrder({
        items: payload.map((row) => ({ product_id: row.productId, quantity: row.quantity })),
        full_name: draft.full_name,
        phone: draft.phone,
        address: draft.address,
        city: draft.city,
        postal_code: draft.postal_code,
        country: draft.country,
        company_name: draft.company_name,
        vat_number: draft.vat_number,
        payment_method: paymentMethod,
        shipping_method: shipping,
        notes: draft.notes || undefined,
        dpd_ponto: draft.dpd_ponto,
      });
      clearCart();
      setPayAtStore(true);
      setConfirmation({
        orderNumber: created.orderNumber,
        totalLabel: euro(grandTotal),
        shippingLabel: shippingLabelFor(shipping),
        payAtStore: true,
        payCash: paymentMethod === "cash",
      });
      setCheckoutOk(true);
    } catch (e) {
      setCheckoutError(e instanceof Error ? e.message : t("checkout_place_order"));
    } finally {
      setCheckoutBusy(false);
    }
  };

  const finishPaidOrder = async (draft: CheckoutDraft, sessionId: string) => {
    setCheckoutBusy(true);
    setCheckoutError(null);
    try {
      const created = await createCloudOrder({
        items: draft.items.map((row) => ({ product_id: row.productId, quantity: row.quantity })),
        full_name: draft.full_name,
        phone: draft.phone,
        address: draft.address,
        city: draft.city,
        postal_code: draft.postal_code,
        country: draft.country,
        company_name: draft.company_name,
        vat_number: draft.vat_number,
        payment_method: draft.payment_method,
        shipping_method: draft.shipping_method,
        notes: draft.notes || undefined,
        dpd_ponto: draft.dpd_ponto,
        stripe_checkout_session_id: sessionId || undefined,
      });
      sessionStorage.removeItem(CHECKOUT_DRAFT_KEY);
      clearCart();
      const shipLabel =
        draft.shipping_method === "pickup"
          ? t("checkout_shipping_pickup")
          : draft.shipping_method === "dpd_ponto"
            ? draft.dpd_ponto
              ? `${t("checkout_shipping_dpd_ponto")} · ${draft.dpd_ponto.name}`
              : t("checkout_shipping_dpd_ponto")
            : t("checkout_shipping_standard");
      const totalFromOrder =
        created.totalEur != null && Number.isFinite(created.totalEur) ? euro(created.totalEur) : null;
      setConfirmation({
        orderNumber: created.orderNumber,
        totalLabel: totalFromOrder || "—",
        shippingLabel: shipLabel,
        payAtStore: false,
      });
      setCheckoutOk(true);
    } catch (e) {
      setCheckoutError(e instanceof Error ? e.message : t("checkout_place_order"));
    } finally {
      setCheckoutBusy(false);
    }
  };

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("checkout") !== "success") return;
    setPaidReturn(true);
    const raw = sessionStorage.getItem(CHECKOUT_DRAFT_KEY);
    if (!raw) {
      setCheckoutOk(true);
      return;
    }
    let draft: CheckoutDraft;
    try {
      draft = JSON.parse(raw) as CheckoutDraft;
    } catch {
      return;
    }
    const sessionId = params.get("session_id") || draft.stripe_checkout_session_id || "";
    setReturnDraft({ draft, sessionId });
    void finishPaidOrder(draft, sessionId);
    // Run once when Stripe sends the shopper back.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (hideStoreCart()) return <Redirect to="/" />;

  if (!authReady) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-muted-foreground">
        …
      </div>
    );
  }

  if (!user?.email) return null;

  return (
    <div className="min-h-screen bg-[#F4F6F8] pb-16">
      <div className="mx-auto w-full max-w-[1200px] px-4 py-6 sm:px-6 md:px-8">
        <nav className="mb-5 flex items-center gap-2 text-sm text-[#6b7280]">
          <Link href="/" className="hover:text-brand">
            {t("breadcrumb_home")}
          </Link>
          <span className="text-[#c4c9d4]">›</span>
          <Link href="/cart" className="hover:text-brand">
            {t("nav_cart")}
          </Link>
          <span className="text-[#c4c9d4]">›</span>
          <span className="font-medium text-[#111111]">{t("checkout_page_title")}</span>
        </nav>

        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-[#111111] md:text-[2rem]">{t("checkout_page_title")}</h1>
            <p className="mt-1 text-[15px] text-[#6b7280]">{t("checkout_page_sub")}</p>
          </div>
          <Link
            href="/cart"
            className="inline-flex h-10 shrink-0 items-center gap-1 rounded-full border border-black/[0.12] bg-white px-4 text-sm font-medium text-[#111111] shadow-sm hover:border-brand hover:text-brand"
          >
            <ChevronLeft className="h-4 w-4" />
            {t("checkout_back_cart")}
          </Link>
        </div>

        {checkoutOk ? (
          <div className="mx-auto max-w-xl rounded-2xl border border-black/[0.06] bg-white p-8 shadow-[0_8px_24px_rgba(17,24,39,0.04)]">
            <p className="text-center text-lg font-semibold text-emerald-700">{t("checkout_success")}</p>
            {(confirmation?.payAtStore || payAtStore) ? (
              <p className="mt-2 text-center text-base font-semibold text-[#111111]">
                {confirmation?.payCash ? t("checkout_pay_cash") : t("checkout_pay_at_store")}
              </p>
            ) : null}
            <p className="mt-2 text-center text-sm text-[#6b7280]">{t("checkout_success_email_note")}</p>
            {confirmation ? (
              <dl className="mt-6 space-y-3 rounded-xl border border-black/[0.06] bg-[#F7F8FA] px-4 py-4 text-sm">
                {confirmation.orderNumber ? (
                  <div className="flex items-center justify-between gap-3">
                    <dt className="text-[#6b7280]">{t("checkout_success_order_label")}</dt>
                    <dd className="font-semibold tabular-nums text-[#111111]">#{confirmation.orderNumber}</dd>
                  </div>
                ) : null}
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-[#6b7280]">{t("checkout_success_ship_label")}</dt>
                  <dd className="font-medium text-[#111111]">{confirmation.shippingLabel}</dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-[#6b7280]">{t("checkout_success_total_label")}</dt>
                  <dd className="font-bold tabular-nums text-[#111111]">{confirmation.totalLabel}</dd>
                </div>
              </dl>
            ) : null}
            <p className="mt-5 text-left text-[13px] leading-relaxed text-[#4b5563]">
              {t("checkout_withdrawal_notice")}
            </p>
            <p className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-[13px]">
              <Link href={LEGAL_LINKS.refunds} className="font-semibold text-[#243f9f] hover:underline">
                {t("checkout_link_refunds")}
              </Link>
              <Link href={LEGAL_LINKS.shipping} className="font-semibold text-[#243f9f] hover:underline">
                {t("checkout_link_shipping")}
              </Link>
              <Link href={LEGAL_LINKS.warranty} className="font-semibold text-[#243f9f] hover:underline">
                {t("checkout_link_warranty")}
              </Link>
            </p>
            <div className="mt-6 flex flex-wrap items-center justify-center gap-4">
              <Link href="/account?section=orders" className="text-sm font-semibold text-[#243f9f] hover:underline">
                {t("checkout_success_view_orders")}
              </Link>
              <Link href="/" className="text-sm font-medium text-brand hover:underline">
                {t("cart_sider_continue")}
              </Link>
            </div>
          </div>
        ) : paidReturn ? (
          <div className="rounded-2xl border border-black/[0.06] bg-white p-8 text-center shadow-[0_8px_24px_rgba(17,24,39,0.04)]">
            <p className="text-lg font-semibold text-[#111111]">{t("checkout_page_title")}</p>
            {checkoutError ? <p className="mt-3 text-sm text-red-600">{checkoutError}</p> : null}
            {returnDraft && !checkoutBusy ? (
              <Button
                className="mt-5 h-12 rounded-full bg-[#243f9f] px-8 text-sm font-semibold text-white hover:bg-[#1a327c]"
                disabled={checkoutBusy}
                onClick={() => void finishPaidOrder(returnDraft.draft, returnDraft.sessionId)}
              >
                {t("checkout_place_order")}
              </Button>
            ) : null}
          </div>
        ) : (
          <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
            <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-[0_8px_24px_rgba(17,24,39,0.04)] sm:p-6">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>{t("checkout_full_name")}</Label>
                  <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label>{t("checkout_phone")}</Label>
                  <Input value={phone} onChange={(e) => setPhone(e.target.value)} />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>{t("checkout_address")}</Label>
                  <Input value={address} onChange={(e) => setAddress(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label>{t("checkout_city")}</Label>
                  <Input value={city} onChange={(e) => setCity(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label>{t("checkout_postal")}</Label>
                  <Input value={postal} onChange={(e) => setPostal(e.target.value)} />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="checkout-country">{t("checkout_country")}</Label>
                  <select
                    id="checkout-country"
                    value={shippingCountryName(country)}
                    onChange={(e) => setCountry(e.target.value)}
                    className="h-10 w-full rounded-md border border-black/[0.12] bg-white px-3 text-sm"
                  >
                    {PHONE_COUNTRIES.map((c) => (
                      <option key={c.code} value={c.name}>
                        {c.flag} {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                {(user.accountType || "").toLowerCase() === "b2b" ? (
                  <>
                    <div className="space-y-1.5">
                      <Label>{t("checkout_company")}</Label>
                      <Input value={companyName} onChange={(e) => setCompanyName(e.target.value)} />
                    </div>
                    <div className="space-y-1.5">
                      <Label>{t("register_vat")}</Label>
                      <Input value={vatNumber} onChange={(e) => setVatNumber(e.target.value)} />
                    </div>
                  </>
                ) : null}
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>{t("checkout_notes")}</Label>
                  <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={3} />
                </div>
              </div>
              <CheckoutShippingMethod
                value={shipping}
                onChange={setShipping}
                options={(
                  [
                    {
                      id: "dpd_ponto" as const,
                      title: t("checkout_ship_dpd_ponto"),
                      subtitle: t("checkout_ship_dpd_ponto_sub"),
                    },
                    {
                      id: "standard" as const,
                      title: t("checkout_ship_dpd_home"),
                      subtitle: t("checkout_ship_dpd_home_sub"),
                    },
                    {
                      id: "pickup" as const,
                      title: t("checkout_ship_store"),
                      subtitle: t("checkout_ship_store_sub"),
                    },
                  ] as const
                ).map((opt) => {
                  const optionQuote = quoteShipping({
                    country,
                    subtotal: subtotal.sum,
                    user,
                    shippingMethod: opt.id,
                  });
                  const free = optionQuote.cost === 0;
                  return {
                    ...opt,
                    free,
                    priceLabel: free ? t("cart_shipping_free") : euro(optionQuote.cost),
                  };
                })}
                pontoPanel={
                  <div className="space-y-2">
                  {shipping === "pickup" ? (
                    <div className="space-y-2 rounded-2xl border border-[#D6E2F7] bg-[#F7F9FD] p-3">
                      <p className="text-xs font-semibold text-[#121826]">{t("checkout_pickup_pay_title")}</p>
                      <label className="flex cursor-pointer gap-2 rounded-xl border border-transparent bg-white px-2.5 py-2 text-sm hover:border-[#243f9f]/40 has-[:checked]:border-[#243f9f]">
                        <input
                          type="radio"
                          name="pickup_pay"
                          className="mt-1"
                          checked={pickupPay === "cash"}
                          onChange={() => setPickupPay("cash")}
                        />
                        <span>
                          <span className="block font-medium text-[#111111]">{t("checkout_pickup_pay_cash")}</span>
                          <span className="block text-xs text-[#6b7280]">{t("checkout_pickup_pay_cash_sub")}</span>
                        </span>
                      </label>
                      <label className="flex cursor-pointer gap-2 rounded-xl border border-transparent bg-white px-2.5 py-2 text-sm hover:border-[#243f9f]/40 has-[:checked]:border-[#243f9f]">
                        <input
                          type="radio"
                          name="pickup_pay"
                          className="mt-1"
                          checked={pickupPay === "stripe"}
                          onChange={() => setPickupPay("stripe")}
                        />
                        <span>
                          <span className="block font-medium text-[#111111]">{t("checkout_pickup_pay_stripe")}</span>
                          <span className="block text-xs text-[#6b7280]">{t("checkout_pickup_pay_stripe_sub")}</span>
                        </span>
                      </label>
                    </div>
                  ) : null}
                  {shipping !== "pickup" &&
                  user &&
                  (Boolean(user.isWholesale) ||
                    (user.wholesaleStatus || "").trim().toLowerCase() === "approved") ? (
                    <div className="space-y-2 rounded-2xl border border-[#D6E2F7] bg-[#F7F9FD] p-3">
                      <p className="text-xs font-semibold text-[#121826]">{t("checkout_b2b_pay_title")}</p>
                      <label className="flex cursor-pointer gap-2 rounded-xl border border-transparent bg-white px-2.5 py-2 text-sm hover:border-[#243f9f]/40 has-[:checked]:border-[#243f9f]">
                        <input
                          type="radio"
                          name="b2b_pay"
                          className="mt-1"
                          checked={b2bPay === "cash"}
                          onChange={() => setB2bPay("cash")}
                        />
                        <span>
                          <span className="block font-medium text-[#111111]">{t("checkout_b2b_pay_cash")}</span>
                          <span className="block text-xs text-[#6b7280]">{t("checkout_b2b_pay_cash_sub")}</span>
                        </span>
                      </label>
                      <label className="flex cursor-pointer gap-2 rounded-xl border border-transparent bg-white px-2.5 py-2 text-sm hover:border-[#243f9f]/40 has-[:checked]:border-[#243f9f]">
                        <input
                          type="radio"
                          name="b2b_pay"
                          className="mt-1"
                          checked={b2bPay === "stripe"}
                          onChange={() => setB2bPay("stripe")}
                        />
                        <span>
                          <span className="block font-medium text-[#111111]">{t("checkout_pickup_pay_stripe")}</span>
                          <span className="block text-xs text-[#6b7280]">{t("checkout_b2b_pay_stripe_sub")}</span>
                        </span>
                      </label>
                    </div>
                  ) : null}
                  {shipping === "dpd_ponto" ? (
                    <div className="space-y-2 rounded-2xl border border-[#D6E2F7] bg-[#F7F9FD] p-3">
                      <p className="text-xs text-[#3D4A63]">{t("checkout_dpd_ponto_hint")}</p>
                      {pontosBusy ? (
                        <p className="text-xs text-[#6b7280]">{t("checkout_dpd_ponto_loading")}</p>
                      ) : null}
                      {pontosError ? <p className="text-xs text-red-600">{pontosError}</p> : null}
                      {!pontosBusy && !pontosError && pontos.length === 0 ? (
                        <p className="text-xs text-[#6b7280]">{t("checkout_dpd_ponto_empty")}</p>
                      ) : null}
                      <ul className="max-h-56 space-y-1.5 overflow-y-auto">
                        {pontos.map((ponto) => {
                          const addr = [ponto.street, ponto.postcode, ponto.city]
                            .filter(Boolean)
                            .join(", ");
                          const dist =
                            ponto.distance_km != null && Number.isFinite(ponto.distance_km)
                              ? `${ponto.distance_km.toFixed(2)} km`
                              : null;
                          return (
                            <li key={ponto.id}>
                              <label className="flex cursor-pointer gap-2 rounded-xl border border-transparent bg-white px-2.5 py-2 text-sm hover:border-[#243f9f]/40 has-[:checked]:border-[#243f9f]">
                                <input
                                  type="radio"
                                  name="dpd_ponto"
                                  className="mt-1"
                                  checked={selectedPontoId === ponto.id}
                                  onChange={() => setSelectedPontoId(ponto.id)}
                                />
                                <span className="min-w-0 flex-1">
                                  <span className="block font-medium text-[#111111]">{ponto.name}</span>
                                  <span className="block text-xs text-[#6b7280]">{addr}</span>
                                  <span className="mt-0.5 block text-[11px] text-[#9aa3b2]">
                                    {ponto.id}
                                    {dist ? ` · ${dist}` : ""}
                                  </span>
                                </span>
                              </label>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ) : null}
                  </div>
                }
                freeShipHint={
                  shipQuote.remainToFree > 0 && shipping !== "pickup" ? (
                    <p className="text-xs font-medium text-[#243f9f]">
                      {t("cart_free_ship_add", { amount: euro(shipQuote.remainToFree) })}
                    </p>
                  ) : null
                }
              />
              <p className="mt-4 text-xs text-[#9aa3b2]">{t("cart_checkout_note")}</p>
              {checkoutError ? <p className="mt-2 text-sm text-red-600">{checkoutError}</p> : null}
            </div>

            <aside className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-[0_8px_24px_rgba(17,24,39,0.04)] lg:sticky lg:top-24">
              <h2 className="text-lg font-bold text-[#111111]">{t("cart_order_summary")}</h2>
              <ul className="mt-3 divide-y divide-black/[0.06]">
                {lines.map((line) => (
                  <li key={line.cartKey} className="flex items-center gap-2.5 py-2 first:pt-0 last:pb-0">
                    <div className="h-11 w-11 shrink-0 overflow-hidden rounded-md border border-black/[0.06] bg-[#F7F8FA]">
                      <CatalogImage src={line.img ?? PLACEHOLDER} alt="" className="h-full w-full object-contain p-0.5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="line-clamp-2 text-[13px] font-medium leading-snug text-[#111111]">{line.name}</p>
                      <p className="text-[11px] text-[#9aa3b2]">× {line.qty}</p>
                    </div>
                    <p className="text-sm font-semibold tabular-nums">
                      {line.unitPrice != null ? euro(line.unitPrice * line.qty) : "—"}
                    </p>
                  </li>
                ))}
              </ul>
              <dl className="mt-4 space-y-3 border-t border-black/[0.08] pt-4 text-sm">
                <div className="flex items-center justify-between text-[#4b5563]">
                  <dt>{t("cart_subtotal_items", { count: totalItems })}</dt>
                  <dd className="tabular-nums text-[#111111]">{subtotal.missing ? "—" : euro(subtotal.sum)}</dd>
                </div>
                <div className="flex items-center justify-between text-[#4b5563]">
                  <dt>{t("cart_shipping")}</dt>
                  <dd className="tabular-nums text-[#111111]">{shippingCost === 0 ? t("cart_shipping_free") : euro(shippingCost)}</dd>
                </div>
                <div className="flex items-center justify-between text-[#4b5563]">
                  <dt>{excludeVat ? t("cart_vat_excluded_label") : t("cart_vat_included_label")}</dt>
                  <dd className="tabular-nums text-[#111111]">
                    {excludeVat ? t("cart_vat_excluded_value") : euro(Math.max(0, vatIncluded))}
                  </dd>
                </div>
              </dl>
              <div className="mt-4 flex items-center justify-between border-t border-black/[0.08] pt-4">
                <span className="text-base font-bold text-[#111111]">{t("cart_total")}</span>
                <span className="text-xl font-bold tabular-nums text-[#111111]">{subtotal.missing ? "—" : euro(grandTotal)}</span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[#9aa3b2]">
                {excludeVat
                  ? t("cart_vat_note_excluded")
                  : vatRate > 0
                    ? t("cart_vat_note")
                    : t("cart_vat_note_zero")}
              </p>
              <div className="mt-4 rounded-xl border border-[#D7E2F0] bg-[#F7F9FD] px-3.5 py-3 text-[12px] leading-relaxed text-[#3D4A63]">
                <p className="font-semibold text-[#121826]">{t("checkout_consumer_rights_title")}</p>
                <p className="mt-1">{t("checkout_consumer_rights_body")}</p>
                <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
                  <Link href={LEGAL_LINKS.refunds} className="font-semibold text-[#243f9f] hover:underline">
                    {t("checkout_link_refunds")}
                  </Link>
                  <Link href={LEGAL_LINKS.shipping} className="font-semibold text-[#243f9f] hover:underline">
                    {t("checkout_link_shipping")}
                  </Link>
                  <Link href={LEGAL_LINKS.warranty} className="font-semibold text-[#243f9f] hover:underline">
                    {t("checkout_link_warranty")}
                  </Link>
                </p>
              </div>
              <label className="mt-4 flex items-start gap-2.5 text-xs leading-snug text-[#4b5563]">
                <input
                  type="checkbox"
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 h-4 w-4 shrink-0"
                />
                <span>
                  {t("checkout_terms_agree_prefix")}{" "}
                  <Link href={LEGAL_LINKS.terms} className="font-semibold text-[#243f9f] underline">
                    {t("checkout_terms_link")}
                  </Link>{" "}
                  {t("checkout_terms_and")}{" "}
                  <Link href={LEGAL_LINKS.privacy} className="font-semibold text-[#243f9f] underline">
                    {t("checkout_privacy_link")}
                  </Link>
                  .
                </span>
              </label>
              <Button
                className="mt-5 h-12 w-full rounded-full bg-[#243f9f] text-sm font-semibold text-white hover:bg-[#1a327c]"
                size="lg"
                disabled={checkoutBusy || lines.length === 0 || !acceptTerms}
                onClick={() => void handleCheckout()}
              >
                {t("checkout_place_order")}
              </Button>
              <div className="mt-5 flex items-center gap-2 border-t border-black/[0.06] pt-4">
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
        )}
      </div>
    </div>
  );
}
