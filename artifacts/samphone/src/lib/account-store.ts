import type { StoredOrder } from "@/lib/orders";

const PREFIX = "samphone-account";

export interface AccountAddress {
  street: string;
  street2: string;
  zip: string;
  city: string;
  country: string;
  phone: string;
  company: string;
  useForDelivery: boolean;
}

export interface PaymentMethod {
  id: string;
  label: string;
  last4?: string;
}

export interface CreditNote {
  id: string;
  amount: number;
  createdAt: string;
}

export interface WarrantyReturn {
  id: string;
  status: "pending" | "approved" | "rejected";
  createdAt: string;
  productName: string;
}

export interface RestockAlert {
  productId: string;
  title: string;
}

export interface AccountData {
  address: AccountAddress;
  fullName: string;
  vatNumber: string;
  twoFactorEnabled: boolean;
  notifications: {
    orders: boolean;
    promotions: boolean;
    newArrivals: boolean;
    restock: boolean;
  };
  paymentMethods: PaymentMethod[];
  walletBalance: number;
  restockAlerts: RestockAlert[];
  creditNotes: CreditNote[];
  warrantyReturns: WarrantyReturn[];
}

const EMPTY_ADDRESS: AccountAddress = {
  street: "",
  street2: "",
  zip: "",
  city: "",
  country: "Portugal",
  phone: "",
  company: "",
  useForDelivery: true,
};

export function defaultAccountData(): AccountData {
  return {
    address: { ...EMPTY_ADDRESS },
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

function storageKey(email: string) {
  return `${PREFIX}:${email.toLowerCase()}`;
}

function asText(value: unknown, fallback = ""): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return fallback;
}

function asMoney(value: unknown): number {
  const n = typeof value === "number" ? value : Number.parseFloat(String(value ?? ""));
  return Number.isFinite(n) ? n : 0;
}

export function loadAccountData(email: string): AccountData {
  try {
    const raw = localStorage.getItem(storageKey(email));
    if (!raw) return defaultAccountData();
    const parsed = JSON.parse(raw) as Partial<AccountData>;
    const address = parsed.address && typeof parsed.address === "object" ? parsed.address : EMPTY_ADDRESS;
    const notes = (
      parsed.notifications && typeof parsed.notifications === "object" ? parsed.notifications : {}
    ) as Partial<AccountData["notifications"]>;
    return {
      ...defaultAccountData(),
      fullName: asText(parsed.fullName),
      vatNumber: asText(parsed.vatNumber),
      twoFactorEnabled: parsed.twoFactorEnabled === true,
      walletBalance: asMoney(parsed.walletBalance),
      address: {
        street: asText(address.street),
        street2: asText(address.street2),
        zip: asText(address.zip),
        city: asText(address.city),
        country: asText(address.country, "Portugal"),
        phone: asText(address.phone),
        company: asText(address.company),
        useForDelivery: address.useForDelivery !== false,
      },
      notifications: {
        orders: notes.orders !== false,
        promotions: notes.promotions !== false,
        newArrivals: notes.newArrivals !== false,
        restock: notes.restock !== false,
      },
      paymentMethods: Array.isArray(parsed.paymentMethods) ? parsed.paymentMethods : [],
      restockAlerts: Array.isArray(parsed.restockAlerts)
        ? parsed.restockAlerts.map((item, i) =>
            typeof item === "string"
              ? { productId: `local-${i}`, title: item }
              : {
                  productId: String((item as RestockAlert).productId || `local-${i}`),
                  title: String((item as RestockAlert).title || "Product"),
                },
          )
        : [],
      creditNotes: Array.isArray(parsed.creditNotes)
        ? parsed.creditNotes.map((n) => ({
            id: asText(n?.id, "note"),
            amount: asMoney(n?.amount),
            createdAt: asText(n?.createdAt, new Date().toISOString()),
          }))
        : [],
      warrantyReturns: Array.isArray(parsed.warrantyReturns) ? parsed.warrantyReturns : [],
    };
  } catch {
    return defaultAccountData();
  }
}

export function saveAccountData(email: string, data: AccountData) {
  localStorage.setItem(storageKey(email), JSON.stringify(data));
}

export function profileCompletionPercent(data: AccountData): number {
  const address = data?.address;
  const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");
  const checks = [
    Boolean(text(address?.street)),
    Boolean(text(address?.zip)),
    Boolean(text(address?.city)),
    Boolean(text(address?.country)),
    Boolean(text(address?.phone)),
    Boolean(text(address?.company)),
    Boolean(text(data?.vatNumber)),
    data?.twoFactorEnabled === true,
    Array.isArray(data?.paymentMethods) && data.paymentMethods.length > 0,
  ];
  const done = checks.filter(Boolean).length;
  return Math.min(100, Math.max(25, Math.round((done / checks.length) * 100)));
}

export interface OrderStats {
  turnover: number;
  orderCount: number;
  qtyPurchased: number;
}

export function computeOrderStats(orders: StoredOrder[]): OrderStats {
  let turnover = 0;
  let qtyPurchased = 0;
  for (const o of orders) {
    const total = typeof o?.totalEur === "number" ? o.totalEur : Number(o?.totalEur);
    if (Number.isFinite(total)) turnover += total;
    const lines = Array.isArray(o?.lines) ? o.lines : [];
    for (const line of lines) {
      const qty = typeof line?.qty === "number" ? line.qty : Number(line?.qty);
      if (Number.isFinite(qty)) qtyPurchased += qty;
    }
  }
  return {
    turnover,
    orderCount: orders.length,
    qtyPurchased,
  };
}

export type ChartRange = "12m" | "90d" | "30d" | "7d";

export function turnoverByMonth(
  orders: StoredOrder[],
  range: ChartRange,
): { label: string; value: number }[] {
  const now = Date.now();
  const rangeMs =
    range === "7d"
      ? 7 * 86_400_000
      : range === "30d"
        ? 30 * 86_400_000
        : range === "90d"
          ? 90 * 86_400_000
          : 365 * 86_400_000;

  const cutoff = now - rangeMs;
  const buckets = new Map<string, number>();

  for (const o of orders) {
    const t = new Date(o?.createdAt || 0).getTime();
    if (!Number.isFinite(t) || t < cutoff) continue;
    const d = new Date(o.createdAt);
    const key =
      range === "7d" || range === "30d"
        ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })
        : d.toLocaleDateString("en-GB", { month: "short" });
    buckets.set(key, (buckets.get(key) ?? 0) + (o.totalEur ?? 0));
  }

  if (buckets.size === 0) {
    const labels =
      range === "7d"
        ? ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        : range === "30d"
          ? ["W1", "W2", "W3", "W4"]
          : ["May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr"];
    return labels.map((label) => ({ label, value: 0 }));
  }

  return [...buckets.entries()].map(([label, value]) => ({ label, value }));
}
