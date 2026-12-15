import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useSearch } from "wouter";
import { shippingCountryName } from "@/lib/shipping-country";
import { useAuth } from "@/contexts/AuthContext";
import { useCart } from "@/contexts/CartContext";
import { useLang } from "@/contexts/LanguageContext";
import { Button } from "@/components/ui/button";
import AppErrorBoundary from "@/components/AppErrorBoundary";
import AccountSidebar from "@/components/account/AccountSidebar";
import AccountDashboard from "@/components/account/AccountDashboard";
import AccountSectionPanels from "@/components/account/AccountSectionPanels";
import { parseAccountSection, type AccountSectionId } from "@/components/account/account-sections";
import {
  loadAccountData,
  saveAccountData,
  type AccountData,
} from "@/lib/account-store";
import { listOrders, productIdToCartKey, type StoredOrder } from "@/lib/orders";
import {
  cancelCloudOrder,
  deleteCloudAccount,
  deleteStockAlert,
  exportCloudAccount,
  fetchCloudOrders,
  fetchNotificationPrefs,
  fetchStockAlerts,
  patchCloudProfile,
  patchNotificationPrefs,
  resolveReorderCartKey,
  type CloudOrder,
} from "@/lib/samphone-cloud";
import { useToast } from "@/hooks/use-toast";
import { hideStoreCart } from "@/lib/storefront-preview";
import { loginHref } from "@/lib/safeRedirect";

function cloudToStoredOrder(o: CloudOrder): StoredOrder {
  const id = String(o?.id || "order");
  const lines = Array.isArray(o?.lines) ? o.lines : [];
  return {
    id,
    orderNumber: o?.orderNumber,
    createdAt: typeof o?.createdAt === "string" && o.createdAt ? o.createdAt : new Date().toISOString(),
    status: (o?.status as StoredOrder["status"]) || "processing",
    lines: lines.map((l, i) => {
      const productId = l?.productId != null ? String(l.productId) : undefined;
      const fromProduct = productIdToCartKey(productId);
      const qtyRaw = typeof l?.qty === "number" ? l.qty : Number(l?.qty);
      return {
        cartKey: fromProduct || `api:${id}:${i}`,
        name: String(l?.name || "Item"),
        qty: Number.isFinite(qtyRaw) && qtyRaw > 0 ? qtyRaw : 1,
        productId,
        price: typeof l?.price === "number" && Number.isFinite(l.price) ? l.price : undefined,
        image: typeof l?.image === "string" ? l.image : null,
        lineTotal:
          typeof l?.lineTotal === "number" && Number.isFinite(l.lineTotal) ? l.lineTotal : undefined,
      };
    }),
    stepIndex: 0,
    totalEur: typeof o?.totalEur === "number" && Number.isFinite(o.totalEur) ? o.totalEur : undefined,
    trackingNumber: o?.trackingNumber,
    carrier: o?.carrier,
    trackingUrl: o?.trackingUrl,
    trackingTimeline: o?.trackingTimeline,
    trackingProgress: o?.trackingProgress,
    fullName: o?.fullName,
    phone: o?.phone,
    address: o?.address,
    city: o?.city,
    postalCode: o?.postalCode,
    paymentMethod: o?.paymentMethod,
  };
}

function AccountRouteFallback() {
  return (
    <div className="min-h-[75vh] bg-[#F4F6F8] py-8 md:py-10">
      <div className="container mx-auto max-w-6xl px-4 md:px-6">
        <div className="rounded-xl border border-black/[0.06] bg-white p-6 text-sm text-[#5B6B86] shadow-sm">
          <p className="font-medium text-navy">My account</p>
          <p className="mt-2">Something went wrong loading this page. Try again.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Button
              type="button"
              className="bg-brand text-white hover:bg-brand-dark"
              onClick={() => {
                try {
                  sessionStorage.removeItem("samphone-reload-once");
                  sessionStorage.removeItem("samphone-chunk-reload");
                  sessionStorage.removeItem("samphone-reload-account");
                  sessionStorage.removeItem("samphone-debug-error");
                } catch {
                  /* ignore */
                }
                window.location.replace(`/account?_r=${Date.now()}`);
              }}
            >
              Try again
            </Button>
            <Button type="button" variant="outline" asChild>
              <Link href="/">Back to the shop</Link>
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Account() {
  return (
    <AppErrorBoundary fallback={<AccountRouteFallback />}>
      <AccountInner />
    </AppErrorBoundary>
  );
}

function AccountInner() {
  const { t, lang } = useLang();
  const { user, logout, login, authReady } = useAuth();
  const { items, clearCart, increment } = useCart();
  const search = useSearch();
  const [, setLocation] = useLocation();
  const { toast } = useToast();

  const section = useMemo(
    () => parseAccountSection(new URLSearchParams(search).get("section")),
    [search],
  );

  const [accountData, setAccountData] = useState<AccountData | null>(null);
  const [orders, setOrders] = useState<StoredOrder[]>([]);

  useEffect(() => {
    if (!user?.email) return;
    let cancelled = false;
    let loaded;
    try {
      loaded = loadAccountData(user.email);
    } catch {
      loaded = {
        address: {
          street: "",
          street2: "",
          zip: "",
          city: "",
          country: "Portugal",
          phone: "",
          company: "",
          useForDelivery: true,
        },
        fullName: "",
        vatNumber: "",
        twoFactorEnabled: false,
        notifications: { orders: true, promotions: true, newArrivals: true, restock: true },
        paymentMethods: [],
        walletBalance: 0,
        restockAlerts: [],
        creditNotes: [],
        warrantyReturns: [],
      };
    }
    if (!loaded.address) {
      loaded.address = {
        street: "",
        street2: "",
        zip: "",
        city: "",
        country: "Portugal",
        phone: "",
        company: "",
        useForDelivery: true,
      };
    }
    if (user.country) loaded.address.country = shippingCountryName(user.country);
    loaded.fullName = String(user.name || loaded.fullName || "").trim();
    const vat = String(user.vatNumber || "").trim();
    if (vat) loaded.vatNumber = vat;
    setAccountData(loaded);
    try {
      setOrders(listOrders());
    } catch {
      setOrders([]);
    }
    void fetchCloudOrders()
      .then((rows) => {
        if (cancelled) return;
        const list = Array.isArray(rows) ? rows : [];
        setOrders(list.map(cloudToStoredOrder));
      })
      .catch(() => {
        /* keep local fallback */
      });
    void Promise.all([fetchNotificationPrefs(), fetchStockAlerts()])
      .then(([prefs, rows]) => {
        if (cancelled) return;
        setAccountData((prev) => {
          let base = prev;
          if (!base) {
            try {
              base = loadAccountData(user.email);
            } catch {
              return prev;
            }
          }
          if (!base) return prev;
          const notes = base.notifications ?? {
            orders: true,
            promotions: true,
            newArrivals: true,
            restock: true,
          };
          const alertRows = Array.isArray(rows) ? rows : [];
          const next = {
            ...base,
            notifications: prefs
              ? {
                  orders: Boolean(prefs.orders ?? prefs.orderUpdates ?? notes.orders),
                  promotions: Boolean(prefs.promotions ?? notes.promotions),
                  newArrivals: Boolean(prefs.newArrivals ?? notes.newArrivals),
                  restock: Boolean(prefs.restock ?? notes.restock),
                }
              : notes,
            restockAlerts: alertRows
              .filter((r): r is NonNullable<typeof r> => Boolean(r && typeof r === "object"))
              .map((r, i) => {
                const productId = String(
                  (r as { product_id?: unknown; productId?: unknown }).product_id ??
                    (r as { productId?: unknown }).productId ??
                    `alert-${i}`,
                );
                const title = String(
                  (r as { title?: unknown }).title || productId || "Product",
                );
                return { productId, title };
              }),
          };
          saveAccountData(user.email, next);
          return next;
        });
      })
      .catch(() => {
        /* keep local account data if prefs/alerts are down */
      });
    return () => {
      cancelled = true;
    };
  }, [user?.email]);

  const navigateSection = useCallback(
    (id: AccountSectionId) => {
      setLocation(id === "dashboard" ? "/account" : `/account?section=${id}`);
    },
    [setLocation],
  );

  const persist = useCallback(
    (next: AccountData) => {
      if (!user) return;
      setAccountData(next);
      saveAccountData(user.email, next);
    },
    [user],
  );

  const handleSave = () => {
    if (!accountData || !user) return;
    persist(accountData);
    const savedName = accountData.fullName.trim() || user.name;
    void patchCloudProfile({
      name: savedName,
      phone: accountData.address.phone,
      address: accountData.address.street,
      city: accountData.address.city,
      postal_code: accountData.address.zip,
      country: shippingCountryName(accountData.address.country),
      vat_number: accountData.vatNumber.trim(),
      business_name: accountData.address.company,
      language: lang,
    }).catch(() => {
      /* local save still applied */
    });
    login({
      ...user,
      name: savedName,
      vatNumber: accountData.vatNumber.trim(),
      country: shippingCountryName(accountData.address.country),
    });
    void patchNotificationPrefs({
      orderUpdates: accountData.notifications.orders,
      promotions: accountData.notifications.promotions,
      newArrivals: accountData.notifications.newArrivals,
      restock: accountData.notifications.restock,
    }).catch(() => {
      /* local save still applied */
    });
    toast({ title: t("account_save_changes") });
  };

  const handleRemoveRestockAlert = (productId: string) => {
    if (!accountData || !user) return;
    persist({
      ...accountData,
      restockAlerts: accountData.restockAlerts.filter((a) => a.productId !== productId),
    });
    void deleteStockAlert(productId).catch(() => {
      /* list will refresh on next visit */
    });
  };

  const handleLogout = () => {
    clearCart();
    void logout().then((result) => {
      if (!result.serverRevoked) {
        toast({
          title: t("auth_logout"),
          description:
            result.error ||
            "Signed out on this device. Server session revoke was unavailable — change your password if this device was shared.",
        });
      }
      setLocation("/");
    });
  };

  const refreshOrders = () => {
    void fetchCloudOrders()
      .then((rows) => {
        const list = Array.isArray(rows) ? rows : [];
        setOrders(list.map(cloudToStoredOrder));
      })
      .catch(() => setOrders(listOrders()));
  };

  const placeFromCart = () => {
    if (hideStoreCart()) return;
    setLocation("/cart");
  };

  const handleExport = async () => {
    try {
      const data = await exportCloudAccount();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "samphone-account-export.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      toast({ title: e instanceof Error ? e.message : t("gdpr_export") });
    }
  };

  const handleDeleteAccount = async () => {
    if (!window.confirm(t("gdpr_delete_confirm"))) return;
    try {
      await deleteCloudAccount();
      clearCart();
      // Account delete already revoked server sessions; still clear local + Clerk.
      void logout();
      setLocation("/");
    } catch (e) {
      toast({ title: e instanceof Error ? e.message : t("gdpr_delete") });
    }
  };

  const handleCancelOrder = async (id: string) => {
    try {
      await cancelCloudOrder(id);
      refreshOrders();
    } catch (e) {
      toast({ title: e instanceof Error ? e.message : t("order_cancel") });
    }
  };

  const handleReorder = async (id: string) => {
    const order = orders.find((o) => o.id === id);
    if (!order) return;
    const keys: { cartKey: string; qty: number }[] = [];
    for (const line of order.lines) {
      let cartKey: string | null = null;
      if (line.productId) {
        cartKey = await resolveReorderCartKey(line.productId);
      } else if (line.cartKey && !line.cartKey.startsWith("api:")) {
        cartKey = line.cartKey;
      }
      if (!cartKey) continue;
      keys.push({ cartKey, qty: Math.max(1, line.qty || 1) });
    }
    if (keys.length === 0) {
      toast({ title: t("account_reorder_unavailable") });
      return;
    }
    for (const line of keys) {
      for (let i = 0; i < line.qty; i += 1) increment(line.cartKey);
    }
    toast({ title: t("account_reorder_added") });
    if (!hideStoreCart()) setLocation("/cart");
  };

  const cartItemCount = Object.values(items).filter((q) => q > 0).length;

  if (!authReady) {
    return (
      <div className="min-h-[75vh] bg-[#F4F6F8] py-10">
        <div className="container mx-auto max-w-6xl animate-pulse h-64 rounded-xl bg-white/80 px-4 md:px-6" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-[75vh] bg-[#F4F6F8] py-16">
        <div className="container mx-auto max-w-lg px-4 text-center">
          <h1 className="font-display text-3xl font-bold text-navy mb-3">{t("account_title")}</h1>
          <p className="mb-8 text-[#5B6B86]">{t("loginForPricing")}</p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <Button asChild className="bg-brand text-white hover:bg-brand-dark">
              <Link href={loginHref("/account")}>{t("login")}</Link>
            </Button>
            <Button asChild variant="outline">
              <Link href="/register">{t("auth_submit_register")}</Link>
            </Button>
          </div>
        </div>
      </div>
    );
  }

  if (!accountData) {
    return (
      <div className="min-h-[75vh] bg-[#F4F6F8] py-10">
        <div className="container mx-auto max-w-6xl animate-pulse h-64 rounded-xl bg-white/80 px-4 md:px-6" />
      </div>
    );
  }

  const retryAccount = () => {
    try {
      sessionStorage.removeItem("samphone-reload-once");
      sessionStorage.removeItem("samphone-chunk-reload");
      sessionStorage.removeItem("samphone-reload-account");
      sessionStorage.removeItem("samphone-debug-error");
    } catch {
      /* ignore */
    }
    window.location.replace(`/account?_r=${Date.now()}`);
  };

  const accountFallback = (
    <div className="rounded-xl border border-black/[0.06] bg-white p-6 text-sm text-[#5B6B86] shadow-sm">
      <p className="font-medium text-navy">{t("account_title")}</p>
      <p className="mt-2">Something went wrong loading this section. Try again.</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <Button type="button" className="bg-brand text-white hover:bg-brand-dark" onClick={retryAccount}>
          Try again
        </Button>
        <Button type="button" variant="outline" onClick={() => setLocation("/")}>
          Back to the shop
        </Button>
      </div>
    </div>
  );

  return (
    <div className="min-h-[75vh] bg-[#F4F6F8] py-8 md:py-10">
      <div className="container mx-auto max-w-6xl px-4 md:px-6">
        <h1 className="font-display text-3xl md:text-4xl font-bold text-navy mb-8">
          {t("account_title")}
        </h1>

        <div className="grid lg:grid-cols-[minmax(240px,280px)_1fr] gap-6 lg:gap-8 items-start">
          <AccountSidebar
            user={user}
            section={section}
            onNavigate={navigateSection}
            onLogout={handleLogout}
          />

          <div className="min-w-0">
            <AppErrorBoundary fallback={accountFallback}>
              {section === "dashboard" ? (
                <AccountDashboard
                  data={accountData}
                  orders={orders}
                  onAddressChange={(address) => persist({ ...accountData, address })}
                  onIdentityChange={(next) => persist({ ...accountData, ...next })}
                  onSaveAddress={handleSave}
                />
              ) : (
                <AccountSectionPanels
                  section={section}
                  data={accountData}
                  orders={Array.isArray(orders) ? orders : []}
                  cartItemCount={cartItemCount}
                  onDataChange={persist}
                  onSave={handleSave}
                  onPlaceOrder={placeFromCart}
                  onExport={handleExport}
                  onDeleteAccount={handleDeleteAccount}
                  onCancelOrder={handleCancelOrder}
                  onReorder={handleReorder}
                  onRemoveRestockAlert={handleRemoveRestockAlert}
                />
              )}
            </AppErrorBoundary>
          </div>
        </div>
      </div>
    </div>
  );
}
