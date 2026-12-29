import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import { Crop, Download, Pencil, Trash2, Plus, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { mapPublicRetailPrice, PARTS_PUBLIC_PRICE_BANDS, PUBLIC_PRICE_BANDS } from "@/lib/public-price-bands";
import { adminBearerToken, isPlaceholderImage, normalizeCatalogImageUrl } from "@/config/samphone";
import AdminRecordDialog from "@/components/admin/AdminRecordDialog";
import AdminProductImageCrop from "@/components/admin/AdminProductImageCrop";
import CatalogLoading from "@/components/CatalogLoading";
import {
  createAdminProduct,
  deleteAdminProduct,
  editAdminProduct,
  fetchAdminProductList,
  fetchAdminProductRecord,
  fetchAdminStats,
  fetchAdminUsers,
  sortNewestFirst,
  uploadAdminProductImage,
  type AdminWholesaleUser,
} from "@/lib/samphone-cloud";
import { useAuth } from "@/contexts/AuthContext";
import AdminProductDiscount from "@/components/admin/AdminProductDiscount";
import AdminStockToggle from "@/components/AdminStockToggle";
import AdminNewArrivalToggle from "@/components/AdminNewArrivalToggle";
import { cn } from "@/lib/utils";
import { classifyCatalogProduct } from "@/lib/catalog-taxonomy";
import { adminStockFormValue, adminStockQtyLabel, adminTrackedStockQty } from "@/lib/admin-stock";
import { NAV_OTHER_BRANDS } from "@/data/nav-others";
import { detectStockBrand } from "@/lib/stock-brand";
import {
  isBrowseSubcategory,
  isTopCategory,
  SUBCATEGORY_LABELS,
  subsForTop,
  TOP_CATEGORIES,
  TOP_CATEGORY_LABELS,
  type TopCategory,
} from "@/lib/product-taxonomy";

type Channel = "b2b" | "b2c";

/** Navbar brand order for Stock hub brand filter. */
const STOCK_BRAND_OPTIONS: { key: string; label: string }[] = [
  { key: "all", label: "All" },
  { key: "apple", label: "Apple" },
  { key: "samsung", label: "Samsung" },
  { key: "xiaomi", label: "Xiaomi" },
  { key: "honor", label: "Honor" },
  { key: "oppo", label: "Oppo" },
  { key: "realme", label: "Realme" },
  { key: "huawei", label: "Huawei" },
  { key: "oneplus", label: "One Plus" },
  { key: "motorola", label: "Motorola" },
  ...NAV_OTHER_BRANDS.map((b) => ({
    key: b.slug.replace(/-/g, ""),
    label: b.name,
  })),
];

function matchesStockBrand(p: Record<string, unknown>, brandKey: string): boolean {
  if (!brandKey || brandKey === "all") return true;
  return detectStockBrand(p) === brandKey;
}

function money(v: unknown) {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return "—";
  return n.toLocaleString("pt-PT", {
    style: "currency",
    currency: "EUR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function priceInput(v: unknown): string {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return "";
  return n.toFixed(2);
}

function firstRealImageUrl(...candidates: unknown[]): string {
  for (const raw of candidates) {
    if (typeof raw === "string" && raw.trim()) {
      const n = normalizeCatalogImageUrl(raw);
      if (n) return n;
      continue;
    }
    if (raw && typeof raw === "object") {
      const src = String((raw as { src?: string; image?: string }).src || (raw as { image?: string }).image || "");
      const n = normalizeCatalogImageUrl(src);
      if (n) return n;
    }
  }
  return "";
}

function productImage(p: Record<string, unknown>): string {
  // Treat Woo placeholders as no image. Prefer main → gallery → color variant photos
  // so "Without image" does not list products that already have PT/variant shots.
  const fromMain = firstRealImageUrl(
    p.image,
    p.image_url,
    p.override_image_url,
    p.override_url,
  );
  if (fromMain) return fromMain;
  if (Array.isArray(p.images)) {
    for (const item of p.images) {
      const hit = firstRealImageUrl(item);
      if (hit) return hit;
    }
  }
  const variants = p.color_variants;
  if (Array.isArray(variants)) {
    for (const item of variants) {
      const hit = firstRealImageUrl(item);
      if (hit) return hit;
    }
  }
  return "";
}

function sameProductRow(row: Record<string, unknown>, productId: string): boolean {
  const id = String(productId || "").trim();
  if (!id) return false;
  return String(row.id ?? "") === id || String(row.wc_id ?? "") === id;
}

function withProductImage(
  row: Record<string, unknown>,
  url: string,
  extra?: Record<string, unknown>,
): Record<string, unknown> {
  const cleaned = normalizeCatalogImageUrl(url) || url;
  return {
    ...row,
    ...(extra || {}),
    image: cleaned,
    images: cleaned ? [cleaned] : [],
    image_url: cleaned,
    image_override: Boolean(cleaned),
  };
}

function firstMoney(...vals: unknown[]): number | undefined {
  for (const v of vals) {
    const n = Number(v);
    if (Number.isFinite(n) && n > 0) return n;
  }
  return undefined;
}

function b2bAmount(p: Record<string, unknown>): number | undefined {
  const listed = firstMoney(p.stored_business_price, p.wholesalePrice, p.b2b_price, p.apiPrice);
  if (listed != null) return listed;
  const price = firstMoney(p.price);
  const retail = firstMoney(p.retailPrice, p.b2c_price);
  if (price != null && (retail == null || price !== retail)) return price;
  return undefined;
}

function b2cAmount(p: Record<string, unknown>): number | undefined {
  // Manual override wins. Do NOT treat admin-stamped b2c_price/retailPrice as
  // stored public — stamp_admin_prices fills those from the B2B band and was
  // hiding true "without price" rows.
  if (p.b2c_override) {
    const forced = firstMoney(p.stored_b2c_override, p.b2c_price, p.retailPrice);
    if (forced != null) return forced;
  }
  const stored = firstMoney(p.stored_b2c_override, p.stored_public_price);
  if (stored != null) return stored;
  const mapped = mapPublicRetailPrice(b2bAmount(p), p);
  return mapped > 0 ? mapped : undefined;
}

function formatBand(lo: number, hi: number, pub: number): string {
  const a = lo.toFixed(2).replace(/\.00$/, "");
  const b = hi.toFixed(2).replace(/\.00$/, "");
  return `€${a}–€${b} → €${pub.toFixed(2)}`;
}

function b2bPrice(p: Record<string, unknown>): string {
  return priceInput(b2bAmount(p));
}

function b2cPrice(p: Record<string, unknown>): string {
  return priceInput(b2cAmount(p));
}

function fillForm(p: Record<string, unknown>) {
  return {
    name: String(p.title ?? p.name ?? "").trim(),
    sku: String(p.sku ?? "").trim(),
    imageUrl: productImage(p),
    stock: adminStockFormValue(p),
    b2b: b2bPrice(p),
    b2c: b2cPrice(p),
  };
}

function skuFromName(productName: string): string {
  const slug = productName
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 28);
  return `${slug || "SKU"}-${Date.now().toString(36).slice(-4).toUpperCase()}`;
}

function isOutOfStock(p: Record<string, unknown>): boolean {
  // Exact Woo `_stock_status` first, then in_stock flag, then managed qty.
  const status = String(p.stock_status || "").toLowerCase();
  if (status === "outofstock" || status === "onbackorder") return true;
  if (status === "instock") return false;
  if (p.in_stock === true) return false;
  if (p.in_stock === false) return true;
  const managed = p.manage_stock === true || p.stock_tracked === true;
  if (!managed) return false;
  if (p.stock_quantity == null || p.stock_quantity === "") return false;
  const qty = Number(p.stock_quantity);
  return Number.isFinite(qty) && qty <= 0;
}

function stockStatusLabel(p: Record<string, unknown>): "In stock" | "Out of stock" {
  return isOutOfStock(p) ? "Out of stock" : "In stock";
}

function isNewArrival(p: Record<string, unknown>): boolean {
  return Boolean(p.new_arrival);
}

function isWithoutImage(p: Record<string, unknown>): boolean {
  const img = productImage(p);
  return !img || isPlaceholderImage(img);
}

function isWithoutPrice(p: Record<string, unknown>, channel: Channel): boolean {
  // Match the Price column for this board (B2B = wholesale, B2C = public).
  return channel === "b2c" ? b2cAmount(p) == null : b2bAmount(p) == null;
}

function csvEscape(v: unknown): string {
  const s = String(v ?? "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
  return s;
}

function productExportName(p: Record<string, unknown>): string {
  const title = String(p.title ?? "").trim();
  const name = String(p.name ?? "").trim();
  const full = title.length >= name.length ? title || name : name || title;
  return full.replace(/\s+/g, " ").trim();
}

function isAppleTouchDevice(): boolean {
  if (typeof navigator === "undefined") return false;
  const ua = navigator.userAgent || "";
  if (/iPad|iPhone|iPod/i.test(ua)) return true;
  // iPadOS reports as MacIntel with touch.
  return navigator.platform === "MacIntel" && (navigator.maxTouchPoints || 0) > 1;
}

/** Safari/iOS often ignore <a download> for blob URLs and treat HTML-.xls as a webpage. */
async function triggerFileDownload(blob: Blob, filename: string) {
  const file = new File([blob], filename, { type: blob.type || "text/csv" });

  // iPhone / iPad: share sheet is the reliable way to save/open in Files / Numbers / Excel.
  if (isAppleTouchDevice() && typeof navigator.canShare === "function") {
    try {
      if (navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: filename });
        return;
      }
    } catch (e) {
      // User cancelled share — treat as done; other errors fall through.
      if (e instanceof DOMException && e.name === "AbortError") return;
    }
  }

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  // Safari needs the blob URL kept alive until the download starts.
  window.setTimeout(() => {
    a.remove();
    URL.revokeObjectURL(url);
  }, 4000);
}

function downloadExcelRows(
  rows: Record<string, unknown>[],
  channel: Channel,
  filterTag: string,
) {
  // CSV + UTF-8 BOM opens in Excel (Win/Mac), Numbers, and Google Sheets.
  // HTML-as-.xls was opening as a webpage on Safari / iOS instead of downloading.
  const headers = [
    "Name",
    "SKU",
    "Price",
    "Status",
    "Stock qty",
    "B2B price",
    "B2C price",
    "Category",
    "Has image",
    "New arrival",
  ];
  const lines = [
    headers.map(csvEscape).join(","),
    ...rows.map((p) => {
      const name = productExportName(p);
      const sku = String(p.sku || "");
      const price = channel === "b2c" ? b2cAmount(p) : b2bAmount(p);
      const status = stockStatusLabel(p);
      const qty = adminStockQtyLabel(p, !isOutOfStock(p));
      const top = String(p.taxonomy_top || "");
      const sub = String(p.taxonomy_sub || "");
      const category =
        isTopCategory(top) && isBrowseSubcategory(top, sub)
          ? `${TOP_CATEGORY_LABELS[top]} / ${SUBCATEGORY_LABELS[sub]}`
          : String(p.category || "");
      return [
        name,
        sku,
        price != null ? Number(price).toFixed(2) : "",
        status,
        qty,
        b2bAmount(p) != null ? Number(b2bAmount(p)).toFixed(2) : "",
        b2cAmount(p) != null ? Number(b2cAmount(p)).toFixed(2) : "",
        category,
        isWithoutImage(p) ? "No" : "Yes",
        isNewArrival(p) ? "Yes" : "No",
      ]
        .map(csvEscape)
        .join(",");
    }),
  ];
  const stamp = new Date().toISOString().slice(0, 10);
  const filename = `samphone-${channel}-stock-${filterTag}-${stamp}.csv`;
  const blob = new Blob([`\uFEFF${lines.join("\r\n")}`], { type: "text/csv;charset=utf-8" });
  void triggerFileDownload(blob, filename);
}

export type StockFilter = "all" | "new" | "in" | "out" | "no_image" | "no_price";

const STOCK_HUB_FILTERS: { key: StockFilter; label: string; fileTag: string }[] = [
  { key: "all", label: "All", fileTag: "all" },
  { key: "new", label: "New arrival", fileTag: "new-arrival" },
  { key: "in", label: "In stock", fileTag: "in-stock" },
  { key: "out", label: "Out of stock", fileTag: "out-of-stock" },
  { key: "no_image", label: "Without image", fileTag: "without-image" },
  { key: "no_price", label: "Without price", fileTag: "without-price" },
];

const STOCK_FILTER_META: { key: StockFilter; label: string; fileTag: string }[] = [
  { key: "all", label: "All", fileTag: "all" },
  ...STOCK_HUB_FILTERS,
];

export default function AdminProductBoard({
  channel,
  openAdd = false,
  stockHub = false,
  initialStockFilter = "all",
  onStockFilterChange,
}: {
  channel: Channel;
  openAdd?: boolean;
  stockHub?: boolean;
  initialStockFilter?: StockFilter;
  onStockFilterChange?: (next: StockFilter) => void;
}) {
  const [q, setQ] = useState("");
  const [stockFilter, setStockFilter] = useState<StockFilter>(initialStockFilter);
  const [brandFilter, setBrandFilter] = useState("all");
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [busy, setBusy] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(openAdd);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [sku, setSku] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [localPreview, setLocalPreview] = useState("");
  const [stock, setStock] = useState("");
  const [b2b, setB2b] = useState("");
  const [b2c, setB2c] = useState("");
  const [categoryHint, setCategoryHint] = useState("");
  const [taxonomyTop, setTaxonomyTop] = useState<TopCategory>("parts");
  const [taxonomySub, setTaxonomySub] = useState<string>("screens");
  const [customers, setCustomers] = useState<AdminWholesaleUser[]>([]);
  const [imageBusy, setImageBusy] = useState(false);
  const [imageMsg, setImageMsg] = useState<string | null>(null);
  const [imageDropActive, setImageDropActive] = useState(false);
  const [cropSource, setCropSource] = useState<string | null>(null);
  const [listTotal, setListTotal] = useState<number | null>(null);
  const [exactOutTotal, setExactOutTotal] = useState<number | null>(null);
  const [exactInTotal, setExactInTotal] = useState<number | null>(null);
  /** Catalog-wide quality tallies (not skewed by in/out/new server filters). */
  const [qualityTotals, setQualityTotals] = useState<{ no_image: number; no_price: number } | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cropObjectUrl = useRef<string | null>(null);
  const pendingImageFile = useRef<File | null>(null);
  const localPreviewRef = useRef("");
  const imageDragDepth = useRef(0);
  const loadGen = useRef(0);
  const editGen = useRef(0);
  const { user } = useAuth();
  const token = adminBearerToken(user?.token);

  const loadOptsForFilter = (filter: StockFilter) => {
    if (filter === "out") return { inStock: false as const };
    if (filter === "in") return { inStock: true as const };
    if (filter === "new") return { newArrival: true as const };
    return {};
  };

  const load = async (query: string, filter: StockFilter = stockFilter) => {
    const gen = ++loadGen.current;
    setBusy(true);
    setLoadingMore(false);
    setErr(null);
    setListTotal(null);
    try {
      const pageSize = 200;
      let offset = 0;
      let knownTotal: number | null = null;
      const all: Record<string, unknown>[] = [];
      // A SKU search must see every stock status. Filtering it to the open tab
      // returned an empty list when the product was in the other status.
      const opts = query.trim() ? {} : loadOptsForFilter(filter);
      for (let i = 0; i < 100; i += 1) {
        if (gen !== loadGen.current) return;
        try {
          const data = await fetchAdminProductList(query, pageSize, offset, opts);
          if (gen !== loadGen.current) return;
          if (i === 0 && data.total != null) {
            knownTotal = data.total;
            setListTotal(data.total);
            if (filter === "out" && !query.trim()) setExactOutTotal(data.total);
            if (filter === "in" && !query.trim()) setExactInTotal(data.total);
          }
          all.push(...data.items);
          if (all.length) {
            setItems(sortNewestFirst(all));
            setBusy(false);
            if (i === 0) setLoadingMore(true);
          }
          const totalKnown = data.total ?? knownTotal;
          // Advance by the page the server scanned, not by how many rows came back.
          // A short page used to stop the list early or skip the next products.
          const more = totalKnown != null ? offset + pageSize < totalKnown : Boolean(data.has_more);
          if (!more) break;
          offset += pageSize;
        } catch (e) {
          if (all.length) {
            setErr("Could not load every product. Showing what loaded.");
            break;
          }
          throw e;
        }
      }
      if (gen !== loadGen.current) return;
      setItems(sortNewestFirst(all));
      if (knownTotal == null) {
        setListTotal(all.length);
        if (filter === "out") setExactOutTotal(all.length);
        if (filter === "in") setExactInTotal(all.length);
      }
      // Full-catalog loads refresh Without image / Without price chip totals.
      if (!opts.inStock && opts.newArrival == null) {
        setQualityTotals({
          no_image: all.filter((p) => isWithoutImage(p)).length,
          no_price: all.filter((p) => isWithoutPrice(p, channel)).length,
        });
      }
    } catch (e) {
      if (gen !== loadGen.current) return;
      setErr(e instanceof Error ? e.message : "Could not load products.");
    } finally {
      if (gen === loadGen.current) {
        setBusy(false);
        setLoadingMore(false);
      }
    }
  };

  useEffect(() => {
    setStockFilter(initialStockFilter);
  }, [initialStockFilter]);

  useEffect(() => {
    void load(q, stockFilter);
    // Reload exact list whenever the stock tab changes (server-side filter).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stockFilter]);

  useEffect(() => {
    if (!token) return;
    void fetchAdminUsers(token)
      .then(setCustomers)
      .catch(() => setCustomers([]));
    void fetchAdminStats(token)
      .then((stats) => {
        const n = Number(stats.out_of_stock);
        if (Number.isFinite(n)) setExactOutTotal(n);
      })
      .catch(() => undefined);
  }, [token]);

  const filterItems = (key: StockFilter, brandKey: string = brandFilter) => {
    // Server already filtered these lists to exact Woo rows.
    let rows = items;
    if (key === "no_image") rows = rows.filter((p) => isWithoutImage(p));
    else if (key === "no_price") rows = rows.filter((p) => isWithoutPrice(p, channel));
    // out / in / new: already exact from server when that tab is active
    if (brandKey && brandKey !== "all") {
      rows = rows.filter((p) => matchesStockBrand(p, brandKey));
    }
    return rows;
  };

  const visibleItems = useMemo(
    () => filterItems(stockFilter, brandFilter),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- filterItems closes over items/channel
    [items, stockFilter, brandFilter, channel],
  );

  const stockCounts = useMemo(() => {
    const branded = brandFilter === "all" ? items : items.filter((p) => matchesStockBrand(p, brandFilter));
    return {
      all: stockFilter === "all" ? (brandFilter === "all" ? (listTotal ?? items.length) : branded.length) : branded.length,
      new:
        stockFilter === "new"
          ? branded.length
          : branded.filter((p) => isNewArrival(p)).length,
      in:
        stockFilter === "in"
          ? branded.length
          : brandFilter === "all" && exactInTotal != null
            ? exactInTotal
            : branded.filter((p) => !isOutOfStock(p)).length,
      out:
        stockFilter === "out"
          ? branded.length
          : brandFilter === "all" && exactOutTotal != null
            ? exactOutTotal
            : branded.filter((p) => isOutOfStock(p)).length,
      no_image:
        stockFilter === "no_image"
          ? branded.length
          : qualityTotals != null && brandFilter === "all"
            ? qualityTotals.no_image
            : branded.filter((p) => isWithoutImage(p)).length,
      no_price:
        stockFilter === "no_price"
          ? branded.length
          : qualityTotals != null && brandFilter === "all"
            ? qualityTotals.no_price
            : branded.filter((p) => isWithoutPrice(p, channel)).length,
    };
  }, [items, stockFilter, brandFilter, listTotal, exactOutTotal, exactInTotal, channel, qualityTotals]);

  const brandCounts = useMemo(() => {
    const base = filterItems(stockFilter, "all");
    const counts: Record<string, number> = { all: base.length };
    for (const b of STOCK_BRAND_OPTIONS) {
      if (b.key === "all") continue;
      counts[b.key] = base.filter((p) => matchesStockBrand(p, b.key)).length;
    }
    return counts;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, stockFilter]);

  useEffect(() => {
    if (openAdd) setFormOpen(true);
  }, [openAdd]);

  const clearCropSource = () => {
    if (cropObjectUrl.current) {
      URL.revokeObjectURL(cropObjectUrl.current);
      cropObjectUrl.current = null;
    }
    setCropSource(null);
  };

  const clearLocalPreview = () => {
    pendingImageFile.current = null;
    if (localPreviewRef.current) {
      URL.revokeObjectURL(localPreviewRef.current);
      localPreviewRef.current = "";
    }
    setLocalPreview("");
  };

  const rememberPendingImage = (file: File) => {
    if (localPreviewRef.current) URL.revokeObjectURL(localPreviewRef.current);
    const url = URL.createObjectURL(file);
    localPreviewRef.current = url;
    pendingImageFile.current = file;
    setLocalPreview(url);
  };

  const resetForm = () => {
    setFormOpen(false);
    setEditingId(null);
    setName("");
    setDescription("");
    setSku("");
    setImageUrl("");
    clearLocalPreview();
    setStock("");
    setB2b("");
    setB2c("");
    setCategoryHint("");
    setTaxonomyTop("parts");
    setTaxonomySub("screens");
    setImageBusy(false);
    setImageMsg(null);
    setImageDropActive(false);
    clearCropSource();
    imageDragDepth.current = 0;
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const pickImageFile = (fileList: FileList | File[] | null | undefined): File | null => {
    const files = fileList ? Array.from(fileList) : [];
    return files.find((f) => f.type.startsWith("image/") || /\.(jpe?g|png|webp|gif)$/i.test(f.name)) || null;
  };

  const imageReady = Boolean(token) && !imageBusy;
  const shownImage = localPreview || imageUrl;

  const openCropForFile = (file: File | null) => {
    if (!file || !token) {
      if (!token) setErr("Sign in again to add an image.");
      return;
    }
    if (cropObjectUrl.current) URL.revokeObjectURL(cropObjectUrl.current);
    const url = URL.createObjectURL(file);
    cropObjectUrl.current = url;
    setCropSource(url);
    setImageMsg(null);
    setErr(null);
    setImageDropActive(false);
    imageDragDepth.current = 0;
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const openCropForCurrent = () => {
    const source = localPreview || imageUrl.trim();
    if (!source || !token || imageBusy) return;
    clearCropSource();
    setCropSource(source);
    setImageMsg(null);
    setErr(null);
  };

  const onUploadImage = async (file: File | null) => {
    if (!file || !token) {
      if (!token) setErr("Sign in again to add an image.");
      return;
    }
    // New product: keep the cropped file and attach it when Save creates the product.
    if (!editingId) {
      rememberPendingImage(file);
      setImageMsg("Image ready. It is saved when you click Save.");
      setErr(null);
      clearCropSource();
      if (fileInputRef.current) fileInputRef.current.value = "";
      return;
    }
    setImageBusy(true);
    setImageMsg(null);
    setErr(null);
    setImageDropActive(false);
    imageDragDepth.current = 0;
    try {
      const res = await uploadAdminProductImage(editingId, file, token);
      const url = normalizeCatalogImageUrl(res.image_url) || res.image_url;
      // Ignore any in-flight edit fetch that still has the old empty image.
      editGen.current += 1;
      clearLocalPreview();
      setImageUrl(url);
      setItems((prev) =>
        prev.map((row) =>
          sameProductRow(row, editingId)
            ? withProductImage(row, url, (res.product as Record<string, unknown> | undefined) || undefined)
            : row,
        ),
      );
      setImageMsg("Image saved to product. It will leave the Without image list.");
      clearCropSource();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not upload image.");
    } finally {
      setImageBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const onRemoveImage = async () => {
    if (!token || imageBusy) return;
    if (!editingId) {
      clearLocalPreview();
      setImageUrl("");
      setImageMsg(null);
      setErr(null);
      clearCropSource();
      return;
    }
    if (!imageUrl.trim() && !localPreview) return;
    if (!window.confirm("Remove this product image?")) return;
    setImageBusy(true);
    setImageMsg(null);
    setErr(null);
    clearCropSource();
    try {
      const updated = await editAdminProduct(editingId, { clear_image: true });
      editGen.current += 1;
      clearLocalPreview();
      setImageUrl("");
      setItems((prev) =>
        prev.map((row) =>
          sameProductRow(row, editingId)
            ? withProductImage(row, "", (updated as Record<string, unknown> | undefined) || undefined)
            : row,
        ),
      );
      setImageMsg("Image removed.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not remove image.");
    } finally {
      setImageBusy(false);
    }
  };

  const onImageDragEnter = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!imageReady) return;
    imageDragDepth.current += 1;
    if (e.dataTransfer.types.includes("Files")) setImageDropActive(true);
  };

  const onImageDragLeave = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    imageDragDepth.current = Math.max(0, imageDragDepth.current - 1);
    if (imageDragDepth.current === 0) setImageDropActive(false);
  };

  const onImageDragOver = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (imageReady) e.dataTransfer.dropEffect = "copy";
  };

  const onImageDrop = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    imageDragDepth.current = 0;
    setImageDropActive(false);
    if (!imageReady || cropSource) return;
    const file = pickImageFile(e.dataTransfer.files);
    if (!file) {
      setErr("Drop an image file (JPG, PNG, WebP or GIF).");
      return;
    }
    openCropForFile(file);
  };

  const downloadList = (key: StockFilter = stockFilter) => {
    const meta =
      STOCK_FILTER_META.find((m) => m.key === key) ||
      STOCK_HUB_FILTERS.find((m) => m.key === key) ||
      STOCK_FILTER_META[0];
    const brandTag = brandFilter !== "all" ? `-${brandFilter}` : "";
    downloadExcelRows(filterItems(key, brandFilter), channel, `${meta.fileTag}${brandTag}`);
  };

  const filterTabs = stockHub ? STOCK_HUB_FILTERS : STOCK_FILTER_META;

  const startEdit = (p: Record<string, unknown>) => {
    clearLocalPreview();
    const id = String(p.id ?? p.wc_id ?? "");
    const filled = fillForm(p);
    const gen = ++editGen.current;
    setEditingId(id);
    setName(filled.name);
    setDescription(String(p.description || p.short_description || "").trim());
    setSku(filled.sku);
    setImageUrl(filled.imageUrl);
    setStock(filled.stock);
    setB2b(filled.b2b);
    setB2c(filled.b2c);
    setImageMsg(null);
    setCategoryHint(
      String(p.leaf_category || p.catalogGroup || p.category || p.part_type || "").trim(),
    );
    const topRaw = String(p.taxonomy_top || "");
    const subRaw = String(p.taxonomy_sub || "");
    if (isTopCategory(topRaw) && isBrowseSubcategory(topRaw, subRaw)) {
      setTaxonomyTop(topRaw);
      setTaxonomySub(subRaw);
    } else {
      const cls = classifyCatalogProduct({ name: filled.name || String(p.title || p.name || "") });
      setTaxonomyTop(cls.browseTop);
      setTaxonomySub(cls.browseSub);
    }
    setFormOpen(true);
    if (!id) return;
    void (async () => {
      try {
        const full = await fetchAdminProductRecord(id);
        if (!full || gen !== editGen.current) return;
        const next = fillForm({ ...p, ...full });
        setName(next.name || filled.name);
        setDescription(String(full.description || full.short_description || p.description || "").trim());
        setSku(next.sku || filled.sku);
        // Keep a newer local upload if the slow fetch still has an empty image.
        setImageUrl((current) => current.trim() || next.imageUrl || filled.imageUrl);
        setStock(next.stock || filled.stock);
        setB2b((current) => current || filled.b2b || next.b2b);
        setB2c((current) => current || filled.b2c || next.b2c);
        const cat = String(
          full.leaf_category || full.catalogGroup || full.category || p.leaf_category || p.category || "",
        ).trim();
        if (cat) setCategoryHint(cat);
        const freshImage = next.imageUrl || filled.imageUrl;
        if (freshImage) {
          setItems((prev) =>
            prev.map((row) => (sameProductRow(row, id) ? withProductImage(row, freshImage, full) : row)),
          );
        }
      } catch {
        /* list row already filled */
      }
    })();
  };

  const save = async () => {
    setErr(null);
    try {
      const trimmedImage = imageUrl.trim();
      const remoteImage =
        trimmedImage.startsWith("blob:") || trimmedImage.startsWith("data:") ? "" : trimmedImage;
      const body: Record<string, string | number | boolean | null> = {
        regular_price: b2b ? Number(b2b) : null,
        b2c_price: b2c ? Number(b2c) : null,
        stock_quantity: stock ? Number(stock) : null,
        name: name.trim() || null,
        description: description,
      };
      // Only send image_url when set. Empty must not wipe an already-uploaded file;
      // use Remove for that. Also avoids re-pushing the same image to samphone.pt on every Save.
      // A file chosen on the add form is uploaded after the product exists.
      if (remoteImage && !pendingImageFile.current) body.image_url = remoteImage;
      if (editingId) {
        const updated = await editAdminProduct(editingId, {
          ...body,
          taxonomy_top: taxonomyTop,
          taxonomy_sub: taxonomySub,
        });
        if (remoteImage && !pendingImageFile.current) {
          setItems((prev) =>
            prev.map((row) =>
              sameProductRow(row, editingId)
                ? withProductImage(row, remoteImage, (updated as Record<string, unknown> | undefined) || undefined)
                : row,
            ),
          );
        }
        if (pendingImageFile.current) {
          await uploadAdminProductImage(editingId, pendingImageFile.current, token);
          pendingImageFile.current = null;
        }
      } else {
        if (!name.trim()) {
          setErr("Product name is required.");
          return;
        }
        if (!isTopCategory(taxonomyTop) || !isBrowseSubcategory(taxonomyTop, taxonomySub)) {
          setErr("Choose Parts, Accessories, or Tools.");
          return;
        }
        const created = await createAdminProduct({
          name: name.trim(),
          sku: sku.trim() || skuFromName(name),
          description: description.trim() || undefined,
          b2b_price: b2b ? Number(b2b) : null,
          b2c_price: b2c ? Number(b2c) : null,
          image_url: pendingImageFile.current ? "" : remoteImage,
          stock_quantity: stock ? Number(stock) : null,
          taxonomy_top: taxonomyTop,
          taxonomy_sub: taxonomySub,
        });
        const createdId = String(created.id ?? created.wc_id ?? "").trim();
        if (!createdId) throw new Error("Product was created, but its id was missing.");
        // Keep the id so a failed image upload can be retried without creating a second product.
        setEditingId(createdId);
        if (pendingImageFile.current) {
          await uploadAdminProductImage(createdId, pendingImageFile.current, token);
          pendingImageFile.current = null;
        }
      }
      resetForm();
      await load(q, stockFilter);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save product.");
    }
  };

  const remove = async (p: Record<string, unknown>) => {
    const id = String(p.id ?? p.wc_id ?? "");
    const title = String(p.title ?? p.name ?? id);
    if (!id || !window.confirm(`Delete “${title}”? This removes it from the shop.`)) return;
    setErr(null);
    try {
      await deleteAdminProduct(id);
      setItems((prev) => prev.filter((row) => String(row.id ?? row.wc_id ?? "") !== id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not delete product.");
    }
  };

  return (
    <section className="rounded-2xl border border-black/[0.05] bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold text-navy">
            {stockHub ? "Stock" : channel === "b2b" ? "B2B products" : "B2C products"}
          </h2>
          <p className="text-sm text-neutral-500">
            {stockHub
              ? "Pick a list below. Each one has its own Excel download."
              : "Admin always sees both B2B (wholesale) and B2C (public) prices. Guests and personal accounts see public band prices only; approved B2B see wholesale only."}
          </p>
        </div>
        {stockHub ? null : (
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              className="h-10 bg-sam text-white hover:bg-sam-dark"
              onClick={() => {
                resetForm();
                setFormOpen(true);
              }}
            >
              <Plus className="mr-1.5 h-4 w-4" />
              Add product
            </Button>
          </div>
        )}
      </div>

      {stockHub ? null : (
        <details className="mt-4 rounded-xl border border-black/[0.06] bg-[#F7F8FC] p-3 text-sm text-navy">
          <summary className="cursor-pointer font-semibold">Public price ranges (guests &amp; personal accounts)</summary>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-neutral-500">Accessories / glass / tools</p>
              <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto text-xs tabular-nums text-neutral-700">
                {PUBLIC_PRICE_BANDS.map(([lo, hi, pub]) => (
                  <li key={`a-${lo}-${hi}`}>{formatBand(lo, hi, pub)}</li>
                ))}
              </ul>
            </div>
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-neutral-500">Phone parts (model pages)</p>
              <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto text-xs tabular-nums text-neutral-700">
                {PARTS_PUBLIC_PRICE_BANDS.map(([lo, hi, pub]) => (
                  <li key={`p-${lo}-${hi}`}>{formatBand(lo, hi, pub)}</li>
                ))}
              </ul>
            </div>
          </div>
          <p className="mt-3 text-xs text-neutral-600">Above €90 the public price is the cost plus 23%.</p>
        </details>
      )}

      <form
        className="mt-4 flex max-w-xl gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void load(q, stockFilter);
        }}
      >
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search products…" className="h-11 bg-[#F4F6FB]" />
        <Button type="submit" className="h-11 bg-brand text-white hover:bg-brand-dark" disabled={busy}>
          {busy ? "…" : "Search"}
        </Button>
      </form>

      <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {filterTabs.map(({ key, label }) => {
          const count = stockCounts[key];
          const active = stockFilter === key;
          return (
            <div
              key={key}
              className={cn(
                "flex items-stretch overflow-hidden rounded-xl ring-1 transition-colors",
                active
                  ? key === "out"
                    ? "bg-amber-50 ring-amber-300"
                    : key === "in"
                      ? "bg-emerald-50 ring-emerald-300"
                      : "bg-navy text-white ring-navy"
                  : "bg-[#F7F8FC] ring-black/[0.06] hover:bg-white",
              )}
            >
              <button
                type="button"
                onClick={() => {
                  setStockFilter(key);
                  onStockFilterChange?.(key);
                }}
                className={cn(
                  "min-w-0 flex-1 px-3 py-3 text-left",
                  active && key !== "out" && key !== "in" ? "text-white" : "text-navy",
                )}
              >
                <span className="block text-[10px] font-bold uppercase tracking-[0.14em] opacity-70">{label}</span>
                <span className="mt-0.5 block text-lg font-bold tabular-nums">{count}</span>
              </button>
              <button
                type="button"
                disabled={busy || count === 0}
                title={`Download Excel — ${label}`}
                onClick={() => downloadList(key)}
                className={cn(
                  "inline-flex items-center gap-1 border-l px-3 text-xs font-bold uppercase tracking-wide disabled:opacity-40",
                  active
                    ? key === "out"
                      ? "border-amber-200 text-amber-900 hover:bg-amber-100"
                      : key === "in"
                        ? "border-emerald-200 text-emerald-900 hover:bg-emerald-100"
                        : "border-white/20 text-white hover:bg-white/10"
                    : "border-black/[0.06] text-neutral-600 hover:bg-white hover:text-navy",
                )}
              >
                <Download className="h-3.5 w-3.5" />
                Excel
              </button>
            </div>
          );
        })}
      </div>

      {stockHub ? (
        <div className="mt-4">
          <p className="mb-2 text-[10px] font-bold uppercase tracking-[0.14em] text-neutral-500">Brand</p>
          <div className="flex flex-wrap gap-2">
            {STOCK_BRAND_OPTIONS.map(({ key, label }) => {
              const count = brandCounts[key] ?? 0;
              const active = brandFilter === key;
              // Hide empty brands except All (keeps the row useful once list is loaded).
              if (key !== "all" && !busy && items.length > 0 && count === 0) return null;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setBrandFilter(key)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold ring-1 transition-colors",
                    active
                      ? "bg-navy text-white ring-navy"
                      : "bg-[#F7F8FC] text-navy ring-black/[0.06] hover:bg-white",
                  )}
                  title={key === "all" ? "Show all brands" : `Show ${label} only`}
                >
                  <span>{label}</span>
                  <span className={cn("tabular-nums opacity-70", active ? "text-white/80" : "text-neutral-500")}>
                    {busy && key !== "all" && count === 0 ? "…" : count}
                  </span>
                </button>
              );
            })}
          </div>
          {brandFilter !== "all" ? (
            <p className="mt-2 text-sm text-neutral-600">
              Showing{" "}
              <span className="font-semibold text-navy">
                {STOCK_BRAND_OPTIONS.find((b) => b.key === brandFilter)?.label || brandFilter}
              </span>{" "}
              · {visibleItems.length.toLocaleString("pt-PT")} products
              <button
                type="button"
                className="ml-2 text-xs font-semibold text-brand hover:underline"
                onClick={() => setBrandFilter("all")}
              >
                Clear brand
              </button>
            </p>
          ) : null}
        </div>
      ) : null}

      {stockFilter === "out" ? (
        <p className="mt-3 text-sm text-neutral-600">
          Exact WooCommerce out of stock
          {exactOutTotal != null ? ` · ${exactOutTotal.toLocaleString("pt-PT")} products` : ""}.
          {loadingMore ? " Loading full list…" : ""}
        </p>
      ) : null}
      {stockFilter === "in" ? (
        <p className="mt-3 text-sm text-neutral-600">
          Exact WooCommerce in stock
          {exactInTotal != null ? ` · ${exactInTotal.toLocaleString("pt-PT")} products` : ""}.
          {loadingMore ? " Loading full list…" : ""}
        </p>
      ) : null}
      {err ? <p className="mt-3 text-sm text-red-600">{err}</p> : null}
      {loadingMore && stockFilter !== "out" && stockFilter !== "in" ? (
        <p className="mt-3 text-sm text-neutral-500">Loading the rest of the catalog…</p>
      ) : null}

      {formOpen ? (
        <AdminRecordDialog
          title={editingId ? "Edit product" : "Add product"}
          subtitle={
            editingId
              ? [sku, editingId].filter(Boolean).join(" · ")
              : "Name, category, prices, stock, and a photo. SKU is optional."
          }
          onClose={resetForm}
          footer={
            <>
              <Button type="button" className="bg-brand text-white hover:bg-brand-dark" onClick={() => void save()}>
                Save
              </Button>
              <Button type="button" variant="ghost" onClick={resetForm}>
                Cancel
              </Button>
            </>
          }
        >
          <div className="space-y-3">
            <div>
              <Label>Category</Label>
              <div className="mt-2 flex flex-wrap gap-2">
                {TOP_CATEGORIES.map((top) => (
                  <button
                    key={top}
                    type="button"
                    onClick={() => {
                      setTaxonomyTop(top);
                      setTaxonomySub(subsForTop(top)[0]);
                    }}
                    className={cn(
                      "rounded-full px-3 py-1.5 text-sm font-semibold",
                      taxonomyTop === top ? "bg-brand text-white" : "bg-[#EEF1F8] text-navy hover:bg-brand/10",
                    )}
                  >
                    {TOP_CATEGORY_LABELS[top]}
                  </button>
                ))}
              </div>
            </div>
            {taxonomyTop !== "tools" ? (
              <div>
                <Label>Subcategory</Label>
                <select
                  className="mt-1 h-10 w-full rounded-md border border-input bg-white px-3 text-sm"
                  value={taxonomySub}
                  onChange={(e) => setTaxonomySub(e.target.value)}
                >
                  {subsForTop(taxonomyTop).map((sub) => (
                    <option key={sub} value={sub}>
                      {SUBCATEGORY_LABELS[sub]}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <p className="text-xs text-neutral-500">Tools are listed under Repair Tools.</p>
            )}
            <div>
              <Label>Name</Label>
              <Input className="mt-1 bg-white" value={name} onChange={(e) => setName(e.target.value)} placeholder="Product name" />
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <Label>B2B price</Label>
                <Input className="mt-1 bg-white" value={b2b} onChange={(e) => setB2b(e.target.value)} placeholder="0.00" inputMode="decimal" />
              </div>
              <div>
                <Label>B2C price</Label>
                <Input className="mt-1 bg-white" value={b2c} onChange={(e) => setB2c(e.target.value)} placeholder="0.00" inputMode="decimal" />
              </div>
              <div>
                <Label>Stock qty</Label>
                <Input
                  className="mt-1 bg-white"
                  value={stock}
                  onChange={(e) => setStock(e.target.value)}
                  placeholder="Leave blank if not counted"
                  inputMode="numeric"
                />
              </div>
            </div>
          </div>
          <div className="space-y-2">
            <Label>Product image</Label>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif,.jpg,.jpeg,.png,.webp,.gif"
              className="hidden"
              onChange={(e) => openCropForFile(e.target.files?.[0] ?? null)}
            />
            {cropSource ? (
              <AdminProductImageCrop
                source={cropSource}
                busy={imageBusy}
                onCancel={clearCropSource}
                onApply={(file) => onUploadImage(file)}
              />
            ) : (
              <div
                role="button"
                tabIndex={0}
                onClick={() => {
                  if (!imageReady) return;
                  fileInputRef.current?.click();
                }}
                onKeyDown={(e) => {
                  if (e.key !== "Enter" && e.key !== " ") return;
                  e.preventDefault();
                  if (!imageReady) return;
                  fileInputRef.current?.click();
                }}
                onDragEnter={onImageDragEnter}
                onDragLeave={onImageDragLeave}
                onDragOver={onImageDragOver}
                onDrop={onImageDrop}
                className={cn(
                  "flex flex-wrap items-center gap-4 rounded-xl border border-dashed p-3 transition-colors",
                  imageDropActive
                    ? "border-brand bg-brand/5 ring-2 ring-brand/30"
                    : "border-black/[0.12] bg-[#F7F8FC] hover:border-brand/40",
                  !imageReady && "cursor-not-allowed opacity-70",
                  imageReady && "cursor-pointer",
                )}
              >
                <div className="h-28 w-28 shrink-0 overflow-hidden rounded-xl bg-white ring-1 ring-black/[0.06]">
                  {shownImage ? (
                    <img src={shownImage} alt="" className="h-full w-full object-cover" />
                  ) : (
                    <div className="flex h-full w-full flex-col items-center justify-center gap-1 px-2 text-center text-[10px] font-semibold uppercase tracking-wide text-neutral-400">
                      <Upload className="h-4 w-4" />
                      No image
                    </div>
                  )}
                </div>
                <div className="min-w-[12rem] flex-1 space-y-2">
                  <p className="text-sm font-semibold text-navy">
                    {imageBusy
                      ? "Uploading…"
                      : imageDropActive
                        ? "Drop image to crop & upload"
                        : "Drop an image here, or click to browse"}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      disabled={!imageReady}
                      onClick={(e) => {
                        e.stopPropagation();
                        fileInputRef.current?.click();
                      }}
                    >
                      <Upload className="mr-1.5 h-4 w-4" />
                      {imageBusy ? "Uploading…" : "Choose file"}
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      disabled={!imageReady || !shownImage}
                      onClick={(e) => {
                        e.stopPropagation();
                        openCropForCurrent();
                      }}
                    >
                      <Crop className="mr-1.5 h-4 w-4" />
                      Crop
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      className="text-red-700 hover:bg-red-50 hover:text-red-800"
                      disabled={!imageReady || !shownImage}
                      onClick={(e) => {
                        e.stopPropagation();
                        void onRemoveImage();
                      }}
                    >
                      <Trash2 className="mr-1.5 h-4 w-4" />
                      Remove
                    </Button>
                  </div>
                  <p className="text-xs text-neutral-500">
                    JPG, PNG, WebP or GIF · max 8MB · crop square · white background · 1080×1080
                    {!editingId ? " · saved with the product" : ""}
                  </p>
                  {imageMsg ? <p className="text-xs font-semibold text-emerald-700">{imageMsg}</p> : null}
                </div>
              </div>
            )}
          </div>
          <details className="rounded-xl border border-black/[0.06] bg-[#F7F8FC] p-3">
            <summary className="cursor-pointer text-sm font-semibold text-navy">More options (SKU, description, image URL)</summary>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div>
                <Label>SKU</Label>
                <Input
                  className="mt-1 bg-white"
                  value={sku}
                  onChange={(e) => setSku(e.target.value)}
                  disabled={Boolean(editingId)}
                  placeholder="Auto-created if left blank"
                />
              </div>
              <div className="sm:col-span-2">
                <Label>Description</Label>
                <textarea
                  className="mt-1 min-h-[80px] w-full rounded-md border border-input bg-white px-3 py-2 text-sm"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Optional"
                />
              </div>
              <div className="sm:col-span-2">
                <Label>Image URL (optional)</Label>
                <Input
                  className="mt-1 bg-white"
                  value={imageUrl}
                  onChange={(e) => {
                    clearLocalPreview();
                    setImageUrl(e.target.value);
                    setImageMsg(null);
                  }}
                  placeholder="https://… or upload a file above"
                />
              </div>
            </div>
          </details>
          {editingId && token ? (
            <AdminProductDiscount
              token={token}
              customers={customers}
              productId={editingId}
              categoryHint={categoryHint}
            />
          ) : null}
        </AdminRecordDialog>
      ) : null}

      {busy && items.length === 0 ? (
        <CatalogLoading compact className="mt-5 rounded-xl border border-black/[0.05]" label="Loading products…" />
      ) : (
      <div className="mt-5 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b text-left text-neutral-500">
              <th className="px-2 py-3">Name</th>
              <th className="px-2 py-3">SKU</th>
              <th className="px-2 py-3">Price</th>
              <th className="px-2 py-3">Status</th>
              <th className="px-2 py-3">Stock qty</th>
              <th className="px-2 py-3">New arrivals</th>
              <th className="px-2 py-3 text-right"> </th>
            </tr>
          </thead>
          <tbody>
            {visibleItems.map((p) => {
              const id = String(p.id ?? p.wc_id ?? "");
              const title = String(p.title ?? p.name ?? id);
              const img = productImage(p);
              const priceShown = channel === "b2c" ? money(b2cAmount(p)) : money(b2bAmount(p));
              const oos = isOutOfStock(p);
              const status = stockStatusLabel(p);
              const inStockNow = !oos;
              return (
                <tr
                  key={id}
                  className={cn(
                    "cursor-pointer border-b border-black/[0.04] hover:bg-[#F7F8FC]",
                    oos && "bg-amber-50/40",
                  )}
                  onClick={() => startEdit(p)}
                >
                  <td className="px-2 py-3">
                    <div className="flex items-center gap-3">
                      <span className="relative h-12 w-12 shrink-0 overflow-hidden rounded-lg bg-[#EEF1F8] ring-1 ring-black/[0.04]">
                        {img ? (
                          <img src={img} alt="" className={cn("h-full w-full object-cover", oos && "blur-[2px]")} />
                        ) : (
                          <span className="flex h-full w-full items-center justify-center px-1 text-center text-[9px] font-semibold uppercase leading-tight text-neutral-400">
                            No image
                          </span>
                        )}
                        {oos ? (
                          <span className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/25">
                            <span className="px-0.5 text-center text-[8px] font-extrabold uppercase leading-tight text-white">
                              Out of stock
                            </span>
                          </span>
                        ) : null}
                      </span>
                      <span className="font-medium text-navy">{title}</span>
                    </div>
                  </td>
                  <td className="px-2 py-3 font-mono text-xs text-neutral-600">{String(p.sku || "—")}</td>
                  <td className="px-2 py-3 font-semibold tabular-nums text-navy">
                    <span className="block">{priceShown}</span>
                    <span className="text-[10px] font-medium uppercase tracking-wide text-neutral-400">
                      {channel === "b2c" ? "Public" : "Wholesale"}
                    </span>
                  </td>
                  <td className="px-2 py-3" onClick={(e) => e.stopPropagation()}>
                    <div className="flex flex-col gap-1.5">
                      <span
                        className={cn(
                          "inline-flex w-fit rounded-md px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide",
                          oos ? "bg-amber-100 text-amber-900" : "bg-emerald-100 text-emerald-800",
                        )}
                      >
                        {status}
                      </span>
                      <AdminStockToggle
                        productId={id}
                        inStock={inStockNow}
                        stockQuantity={adminTrackedStockQty(p) ?? 0}
                        onChanged={({ inStock, stockQuantity }) => {
                          setItems((prev) =>
                            prev.map((row) =>
                              String(row.id ?? row.wc_id ?? "") === id
                                ? { ...row, in_stock: inStock, stock_quantity: stockQuantity }
                                : row,
                            ),
                          );
                        }}
                      />
                    </div>
                  </td>
                  <td className="px-2 py-3 tabular-nums text-neutral-700">
                    {adminStockQtyLabel(p, inStockNow)}
                  </td>
                  <td className="px-2 py-3" onClick={(e) => e.stopPropagation()}>
                    <AdminNewArrivalToggle
                      productId={id}
                      newArrival={Boolean(p.new_arrival)}
                      onChanged={(next) => {
                        setItems((prev) =>
                          prev.map((row) =>
                            String(row.id ?? row.wc_id ?? "") === id ? { ...row, new_arrival: next } : row,
                          ),
                        );
                      }}
                    />
                  </td>
                  <td className="px-2 py-3" onClick={(e) => e.stopPropagation()}>
                    <div className="flex justify-end gap-1">
                      <button
                        type="button"
                        className="rounded-lg p-2 text-brand hover:bg-brand/10"
                        aria-label="Edit product"
                        onClick={() => startEdit(p)}
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        className="rounded-lg p-2 text-red-600 hover:bg-red-50"
                        aria-label="Delete product"
                        onClick={() => void remove(p)}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {visibleItems.length === 0 ? (
          <p className="px-2 py-8 text-sm text-neutral-500">
            {brandFilter !== "all" && visibleItems.length === 0
              ? `No ${STOCK_BRAND_OPTIONS.find((b) => b.key === brandFilter)?.label || "brand"} products in this list.`
              : stockFilter === "out"
                ? "No out-of-stock products."
                : stockFilter === "in"
                  ? "No in-stock products."
                  : stockFilter === "new"
                    ? "No new arrivals."
                    : stockFilter === "no_image"
                      ? "No products without an image."
                      : stockFilter === "no_price"
                        ? "No products without a price."
                        : "No products found."}
          </p>
        ) : null}
      </div>
      )}
    </section>
  );
}
