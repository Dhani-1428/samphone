import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useLang } from "@/contexts/LanguageContext";
import { turnoverByMonth, type ChartRange } from "@/lib/account-store";
import type { StoredOrder } from "@/lib/orders";

const RANGES: ChartRange[] = ["12m", "90d", "30d", "7d"];

type Props = { orders: StoredOrder[] };

export default function AccountTurnoverChart({ orders }: Props) {
  const { t } = useLang();
  const [range, setRange] = useState<ChartRange>("12m");
  const currency = import.meta.env.VITE_WOOCOMMERCE_CURRENCY_SYMBOL ?? "€";

  const safeOrders = Array.isArray(orders) ? orders : [];
  const data = useMemo(() => {
    try {
      return turnoverByMonth(safeOrders, range);
    } catch {
      return [{ label: "—", value: 0 }];
    }
  }, [safeOrders, range]);

  const maxVal = Math.max(1, ...data.map((d) => (Number.isFinite(d.value) ? d.value : 0)));

  const rangeLabel = (r: ChartRange) => {
    if (r === "12m") return t("account_chart_12m");
    if (r === "90d") return t("account_chart_90d");
    if (r === "30d") return t("account_chart_30d");
    return t("account_chart_7d");
  };

  return (
    <section className="rounded-xl border border-border bg-card p-5 md:p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="font-display text-lg font-bold text-foreground">{t("account_turnover_title")}</h2>
        <Button type="button" size="sm" variant="default" className="rounded-full px-5">
          {t("account_analyse")}
        </Button>
      </div>

      <div className="flex flex-wrap gap-4 border-b border-border mb-4 text-sm">
        {RANGES.map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => setRange(r)}
            className={cn(
              "pb-2 -mb-px border-b-2 transition-colors",
              range === r
                ? "border-primary text-primary font-medium"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {rangeLabel(r)}
          </button>
        ))}
      </div>

      <div className="flex h-[220px] w-full items-end gap-1.5 sm:gap-2" role="img" aria-label={t("account_turnover_title")}>
        {data.map((d, i) => {
          const value = Number.isFinite(d.value) ? d.value : 0;
          const heightPct = Math.max(2, Math.round((value / maxVal) * 100));
          return (
            <div key={`${d.label}-${i}`} className="flex min-w-0 flex-1 flex-col items-center justify-end gap-1">
              <span className="max-w-full truncate text-[10px] tabular-nums text-muted-foreground">
                {value > 0 ? `${currency}${Math.round(value)}` : ""}
              </span>
              <div
                className="w-full max-w-[48px] rounded-t bg-primary/90"
                style={{ height: `${heightPct}%` }}
                title={`${d.label}: ${currency}${value.toFixed(2)}`}
              />
              <span className="max-w-full truncate text-[10px] text-muted-foreground">{d.label}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
