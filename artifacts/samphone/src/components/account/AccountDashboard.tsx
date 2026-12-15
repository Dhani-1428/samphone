import { Link } from "wouter";
import { ChevronRight, Headphones } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLang } from "@/contexts/LanguageContext";
import { useAuth } from "@/contexts/AuthContext";
import { seesWholesalePrices } from "@/lib/customer-price";
import AppErrorBoundary from "@/components/AppErrorBoundary";
import AccountAddressForm from "@/components/account/AccountAddressForm";
import AccountTurnoverChart from "@/components/account/AccountTurnoverChart";
import type { AccountData } from "@/lib/account-store";
import { computeOrderStats, profileCompletionPercent } from "@/lib/account-store";
import type { StoredOrder } from "@/lib/orders";

type Props = {
  data: AccountData;
  orders: StoredOrder[];
  onAddressChange: (address: AccountData["address"]) => void;
  onIdentityChange: (next: { fullName: string; vatNumber: string }) => void;
  onSaveAddress: () => void;
};

export default function AccountDashboard({ data, orders, onAddressChange, onIdentityChange, onSaveAddress }: Props) {
  const { t } = useLang();
  const { user } = useAuth();
  const currency = import.meta.env.VITE_WOOCOMMERCE_CURRENCY_SYMBOL ?? "€";
  const completion = profileCompletionPercent(data);
  const stats = computeOrderStats(orders);

  const formatMoney = (n: number) =>
    `${(Number.isFinite(n) ? n : 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${currency}`;

  return (
    <div className="space-y-6">
      {user && (user.accountType || "").toLowerCase() === "b2b" ? (
        <section className="rounded-xl border border-black/[0.06] bg-white p-5 text-sm shadow-sm">
          <p className="font-semibold text-navy">
            {seesWholesalePrices(user)
              ? t("wholesale_approved_banner", {
                  discount:
                    user.accountDiscountPercent != null && user.accountDiscountPercent > 0
                      ? t("wholesale_discount_suffix", { percent: String(user.accountDiscountPercent) })
                      : "",
                })
              : (user.wholesaleStatus || "").toLowerCase() === "rejected"
                ? t("wholesale_rejected_banner")
                : (user.wholesaleStatus || "").toLowerCase() === "suspended"
                  ? t("wholesale_suspended_banner")
                  : t("wholesale_pending_banner")}
          </p>
        </section>
      ) : null}
      <section className="rounded-xl border border-black/[0.06] bg-white p-5 shadow-sm md:p-6">
        <p className="mb-1 font-display text-xl font-bold text-navy">
          {t("account_profile_complete", { percent: String(completion) })}
        </p>
        <p className="mb-4 text-sm text-[#5B6B86]">{t("account_profile_complete_sub")}</p>
        <div className="mb-6 h-2.5 overflow-hidden rounded-full bg-[#EEF1F8]">
          <div
            className="h-full rounded-full bg-sam transition-all duration-500"
            style={{ width: `${completion}%` }}
          />
        </div>

        <p className="mb-4 text-sm font-medium text-navy">{t("account_address_prompt")}</p>
        <AccountAddressForm
          address={data.address}
          onChange={onAddressChange}
          showIdentity={(user?.accountType || "").toLowerCase() !== "b2b"}
          fullName={data.fullName}
          nif={data.vatNumber}
          onIdentityChange={({ fullName, nif }) => onIdentityChange({ fullName, vatNumber: nif })}
        />
        <div className="mt-6 flex justify-end">
          <Button type="button" className="bg-brand text-white hover:bg-brand-dark" onClick={onSaveAddress}>
            {t("account_save_address")}
          </Button>
        </div>
      </section>

      <AppErrorBoundary
        fallback={
          <section className="rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground shadow-sm md:p-6">
            {t("account_turnover_title")}
          </section>
        }
      >
        <AccountTurnoverChart orders={orders} />
      </AppErrorBoundary>

      <section className="rounded-xl border border-black/[0.06] bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center justify-between gap-2">
          <h2 className="font-display text-lg font-bold text-navy">{t("account_statistics")}</h2>
          <span className="rounded border border-black/[0.08] px-2 py-0.5 text-[10px] uppercase tracking-wide text-[#5B6B86]">
            {t("account_statistics_period")}
          </span>
        </div>
        <div className="grid grid-cols-1 divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0 divide-black/[0.06]">
          <div className="py-4 text-center sm:px-4 sm:py-2 sm:text-left">
            <p className="text-2xl font-bold tabular-nums text-navy">{formatMoney(stats.turnover)}</p>
            <p className="mt-1 text-sm text-[#5B6B86]">{t("account_stat_turnover")}</p>
          </div>
          <div className="py-4 text-center sm:px-4 sm:py-2 sm:text-left">
            <p className="text-2xl font-bold tabular-nums text-navy">{stats.orderCount}</p>
            <p className="mt-1 text-sm text-[#5B6B86]">{t("account_stat_orders")}</p>
          </div>
          <div className="py-4 text-center sm:px-4 sm:py-2 sm:text-left">
            <p className="text-2xl font-bold tabular-nums text-navy">{stats.qtyPurchased}</p>
            <p className="mt-1 text-sm text-[#5B6B86]">{t("account_stat_qty")}</p>
          </div>
        </div>
      </section>

      <Link
        href="/contact"
        className="group flex items-center gap-4 rounded-xl border border-black/[0.06] bg-white p-4 transition-colors hover:border-brand/30 md:p-5"
      >
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#EEF1F8]">
          <Headphones className="h-6 w-6 text-brand" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-navy transition-colors group-hover:text-brand">
            {t("account_support_title")}
          </p>
          <p className="text-sm text-[#5B6B86]">{t("account_support_sub")}</p>
        </div>
        <ChevronRight className="h-5 w-5 shrink-0 text-[#5B6B86]" />
      </Link>
    </div>
  );
}

