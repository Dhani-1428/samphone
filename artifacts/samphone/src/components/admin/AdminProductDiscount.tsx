import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { createAdminUserDiscount, type AdminWholesaleUser } from "@/lib/samphone-cloud";

const ALL_CUSTOMERS = "__all__";

export default function AdminProductDiscount({
  token,
  customers,
  productId,
  categoryHint,
}: {
  token: string;
  customers: AdminWholesaleUser[];
  productId: string;
  categoryHint: string;
}) {
  const [customerId, setCustomerId] = useState("");
  const [scope, setScope] = useState<"product" | "category" | "all">("product");
  const [percent, setPercent] = useState("");
  const [fixedEur, setFixedEur] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [customerQ, setCustomerQ] = useState("");

  useEffect(() => {
    setMsg(null);
    setErr(null);
  }, [productId]);

  const filtered = useMemo(() => {
    const q = customerQ.trim().toLowerCase();
    if (!q) return customers;
    return customers.filter((c) => `${c.name} ${c.email}`.toLowerCase().includes(q));
  }, [customers, customerQ]);

  const selected = customers.find((c) => c.id === customerId);

  const apply = async () => {
    setMsg(null);
    setErr(null);
    if (!customerId) {
      setErr("Select a customer, or All customers.");
      return;
    }
    const target =
      scope === "product" ? productId : scope === "category" ? categoryHint.trim() : "";
    if (scope !== "all" && !target) {
      setErr(scope === "product" ? "This product has no ID yet. Save it first." : "This product has no category.");
      return;
    }
    const pct = Number(String(percent).replace(",", "."));
    const eur = Number(String(fixedEur).replace(",", "."));
    const usePct = Number.isFinite(pct) && pct > 0;
    const useEur = Number.isFinite(eur) && eur > 0;
    if (!usePct && !useEur) {
      setErr("Enter a percent or a euro amount.");
      return;
    }
    if (usePct && useEur) {
      setErr("Enter a percent or a euro amount, not both.");
      return;
    }
    setBusy(true);
    try {
      await createAdminUserDiscount(token, customerId, {
        discount_type: usePct ? "percentage" : "fixed",
        discount_value: usePct ? pct : eur,
        applies_to: scope,
        target_ids: scope === "all" ? undefined : [target],
        is_active: true,
        email: selected?.email || undefined,
        reason:
          customerId === ALL_CUSTOMERS
            ? "Site-wide discount (all customers)"
            : "Admin product discount",
      });
      setPercent("");
      setFixedEur("");
      setMsg(
        customerId === ALL_CUSTOMERS
          ? "Discount saved for all signed-in customers."
          : `Discount saved for ${selected?.email || "that customer"}.`,
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save discount.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-black/[0.06] bg-[#F7F8FC] p-3 sm:col-span-2">
      <p className="text-xs font-bold uppercase tracking-wide text-navy">Customer discount</p>
      <p className="mt-1 text-xs text-neutral-500">
        One shopper, or every signed-in customer — this product, its category, or their whole catalogue.
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Label>Search customers</Label>
          <Input
            className="mt-1 bg-white"
            value={customerQ}
            onChange={(e) => setCustomerQ(e.target.value)}
            placeholder="Name or email…"
          />
        </div>
        <div className="sm:col-span-2">
          <Label>Who gets the discount</Label>
          <select
            className="mt-1 h-10 w-full rounded-md border border-input bg-white px-3 text-sm"
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
          >
            <option value="">Select…</option>
            <option value={ALL_CUSTOMERS}>All customers (everyone signed in)</option>
            {filtered.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name || c.email} ({c.email})
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label>Apply to</Label>
          <select
            className="mt-1 h-10 w-full rounded-md border border-input bg-white px-3 text-sm"
            value={scope}
            onChange={(e) => {
              const v = e.target.value;
              setScope(v === "category" ? "category" : v === "all" ? "all" : "product");
            }}
          >
            <option value="product">This product</option>
            <option value="category" disabled={!categoryHint}>
              {categoryHint ? `Category: ${categoryHint}` : "Category (none on this product)"}
            </option>
            <option value="all">All products for this shopper</option>
          </select>
        </div>
        <div>
          <Label>Discount %</Label>
          <Input className="mt-1 bg-white" value={percent} onChange={(e) => setPercent(e.target.value)} placeholder="10" inputMode="decimal" />
        </div>
        <div>
          <Label>Or amount € off</Label>
          <Input className="mt-1 bg-white" value={fixedEur} onChange={(e) => setFixedEur(e.target.value)} placeholder="4.90" inputMode="decimal" />
        </div>
        <div className="flex items-end">
          <Button type="button" className="w-full bg-sam text-white hover:bg-sam-dark" disabled={busy} onClick={() => void apply()}>
            {busy ? "…" : "Give discount"}
          </Button>
        </div>
      </div>
      {err ? <p className="mt-2 text-sm text-red-600">{err}</p> : null}
      {msg ? <p className="mt-2 text-sm text-emerald-700">{msg}</p> : null}
    </div>
  );
}
