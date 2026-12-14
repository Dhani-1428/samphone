import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "wouter";
import {
  ChevronDown,
  ChevronRight,
  Globe,
  Heart,
  LayoutGrid,
  Moon,
  Phone,
  ShieldCheck,
  ShoppingBag,
  Sun,
  User,
  Wrench,
  X,
} from "lucide-react";
import AccessoryPageButtons from "@/components/AccessoryPageButtons";
import BrandLogo from "@/components/BrandLogo";
import SmartSearch from "@/components/SmartSearch";
import { useAuth } from "@/contexts/AuthContext";
import { isAdminRole, ADMIN_HOME } from "@/lib/admin-access";
import { hideStoreCart } from "@/lib/storefront-preview";
import { useCart } from "@/contexts/CartContext";
import { useLang, LANG_OPTIONS } from "@/contexts/LanguageContext";
import { NAV_OTHER_BRANDS } from "@/data/nav-others";
import type { NavBrandGroup } from "@/lib/woo-category-nav";
import { compareModelSerial } from "@/lib/model-sort";
import { cn } from "@/lib/utils";

const BRAND_ALIASES: Record<string, string[]> = {
  apple: ["apple", "iphone"],
  samsung: ["samsung"],
  xiaomi: ["xiaomi"],
  "oppo-reno": ["oppo reno", "oppo-reno"],
  realme: ["realme"],
  huawei: ["huawei"],
  oneplus: ["oneplus", "one plus"],
  motorola: ["motorola"],
};

function catalogBrandForModelRoutes(partsSlug: string): string {
  const s = partsSlug.toLowerCase();
  if (s === "iphone-parts") return "iphone";
  if (s === "samsung-parts") return "samsung";
  if (s === "honor-parts") return "honor";
  return s.replace(/-parts$/i, "") || s;
}

function slugifyModelLabel(label: string): string {
  return label
    .toLowerCase()
    .replace(/[()]/g, " ")
    .replace(/[/+,]/g, " ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .replace(/-{2,}/g, "-");
}

function findBrandGroup(groups: NavBrandGroup[], slug: string): NavBrandGroup | undefined {
  const keys = (BRAND_ALIASES[slug] ?? [slug]).map((k) => k.toLowerCase());
  return groups.find((g) => {
    const label = g.brand.label.toLowerCase();
    const s = g.brand.slug.toLowerCase();
    return keys.some((k) => label.includes(k) || s.includes(k));
  });
}

function brandHasModelList(
  slug: string,
  browse: "brands" | "others",
  brandGroups: NavBrandGroup[],
  extraModels: Record<string, string[]> = {},
) {
  if (browse === "others") {
    const listed = NAV_OTHER_BRANDS.find((b) => b.slug === slug)?.models.length ?? 0;
    return listed > 0 || (extraModels[slug]?.length ?? 0) > 0;
  }
  const group = findBrandGroup(brandGroups, slug);
  if (!group) return false;
  return group.items.some((item) => (item.children?.length ?? 0) > 0) || group.items.length > 0;
}

function DrawerBrandModels({
  browse,
  slug,
  brandGroups,
  extraModels,
  onClose,
}: {
  browse: "brands" | "others";
  slug: string;
  brandGroups: NavBrandGroup[];
  extraModels: Record<string, string[]>;
  onClose: () => void;
}) {
  if (browse === "others") {
    const brand = NAV_OTHER_BRANDS.find((b) => b.slug === slug);
    const extras = extraModels[slug] ?? [];
    if (!brand && extras.length === 0) return null;
    const seen = new Set((brand?.models ?? []).map((model) => model.label.trim().toLowerCase()));
    const models = [...(brand?.models ?? [])];
    for (const label of extras) {
      const key = label.trim().toLowerCase();
      if (!key || seen.has(key)) continue;
      seen.add(key);
      models.push({ label: label.trim() });
    }
    models.sort((a, b) => compareModelSerial(a.label, b.label));
    return (
      <div className="mb-3 max-h-[70vh] overflow-y-auto rounded-lg border border-black/[0.08] px-3 py-3 dark:border-white/15">
        <ul className="space-y-2">
          {models.map((model) => {
            const modelSlug = slugifyModelLabel(model.label);
            const brandSlug = brand?.slug ?? slug;
            return (
              <li key={`${brandSlug}-${modelSlug}`}>
                <Link
                  href={model.href ?? `/model/${brandSlug}/models/${modelSlug}`}
                  onClick={onClose}
                  className="text-[14px] font-bold text-black dark:text-white"
                >
                  {model.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  const group = findBrandGroup(brandGroups, slug);
  if (!group) return null;
  const families = group.items.filter((item) => (item.children?.length ?? 0) > 0);
  const brandRoute = catalogBrandForModelRoutes(group.brand.slug);

  if (families.length === 0) {
    return (
      <div className="mb-3 max-h-[70vh] overflow-y-auto rounded-lg border border-black/[0.08] px-3 py-3 dark:border-white/15">
        <ul className="space-y-2">
          {group.items.map((item) => (
            <li key={item.slug}>
              <Link
                href={item.href ?? `/category/${item.slug}`}
                onClick={onClose}
                  className="text-[14px] font-bold text-black dark:text-white"
              >
                {item.label}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  return (
    <div className="mb-3 max-h-[70vh] space-y-4 overflow-y-auto rounded-lg border border-black/[0.08] px-3 py-3 dark:border-white/15">
      {families.map((family) => {
        const models = family.children ?? [];
        return (
          <div key={family.slug}>
            <p className="mb-2 w-full text-[14px] font-bold uppercase leading-5 text-[#111111] dark:text-white">
              {family.label}
            </p>
            <ul className="space-y-2">
              {models.map((model, midx) => (
                <li key={`${family.slug}-${midx}-${model.slug}`}>
                  <Link
                    href={model.href ?? `/model/${brandRoute}/${family.slug}/${model.slug}`}
                    onClick={onClose}
                    className="text-[14px] font-bold text-black dark:text-white"
                  >
                    {model.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

const PRIMARY_BRANDS = [
  { label: "APPLE", slug: "apple" },
  { label: "SAMSUNG", slug: "samsung" },
  { label: "XIAOMI", slug: "xiaomi" },
  { label: "OPPO RENO", slug: "oppo-reno" },
  { label: "REALME", slug: "realme" },
  { label: "HUAWEI", slug: "huawei" },
  { label: "ONE PLUS", slug: "oneplus" },
  { label: "MOTOROLA", slug: "motorola" },
] as const;

function CountBadge({ count }: { count: number }) {
  return (
    <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-sam px-0.5 text-[10px] font-bold text-white">
      {count > 99 ? "99+" : count}
    </span>
  );
}

export default function MobileNavDrawer({
  open,
  onClose,
  cartCount,
  wishlistCount,
  theme,
  onToggleTheme,
  brandGroups,
  extraModels = {},
}: {
  open: boolean;
  onClose: () => void;
  cartCount: number;
  wishlistCount: number;
  theme: string;
  onToggleTheme: () => void;
  brandGroups: NavBrandGroup[];
  extraModels?: Record<string, string[]>;
}) {
  const { t, lang, setLang } = useLang();
  const { user, logout } = useAuth();
  const { clearCart } = useCart();
  const [browse, setBrowse] = useState<"brands" | "others">("brands");
  const [showMore, setShowMore] = useState(false);
  const [expandedSlug, setExpandedSlug] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      setBrowse("brands");
      setShowMore(false);
      setExpandedSlug(null);
      return;
    }
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onClose]);

  if (!open || typeof document === "undefined") return null;

  const otherBrands = NAV_OTHER_BRANDS.map((b) => ({ label: b.name, slug: b.slug }));
  if ((extraModels.lenovo?.length ?? 0) > 0 && !otherBrands.some((brand) => brand.slug === "lenovo")) {
    otherBrands.push({ label: "Lenovo", slug: "lenovo" });
  }
  const brandItems = browse === "brands" ? [...PRIMARY_BRANDS] : otherBrands;
  const visible = showMore ? brandItems : brandItems.slice(0, 8);

  return createPortal(
    <div className="site-navbar fixed inset-0 z-[80] flex flex-col bg-white text-black dark:bg-[#12192A] dark:text-white xl:hidden" role="dialog" aria-modal="true" aria-label={t("header_menu")}>
      <div className="flex items-center justify-between px-4 py-3">
        <button type="button" onClick={onClose} className="flex h-10 w-10 items-center justify-center text-black dark:text-white" aria-label="Close">
          <X className="h-6 w-6" strokeWidth={1.8} />
        </button>
        <BrandLogo className="h-8 w-auto" onClick={onClose} />
        {hideStoreCart() ? (
          <span className="w-10" aria-hidden />
        ) : (
        <Link
          href="/cart"
          className="relative flex items-center gap-1.5 text-black dark:text-white"
          onClick={onClose}
          aria-label={t("nav_cart")}
        >
          <span className="relative text-sam">
            <ShoppingBag className="h-6 w-6" strokeWidth={1.7} />
            <CountBadge count={cartCount} />
          </span>
          <span className="typo-header-action">{t("nav_cart")}</span>
        </Link>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-6">
        <Link
          href="/book-repair"
          onClick={onClose}
          className="mb-4 flex items-center justify-between gap-3 rounded-xl bg-brand px-4 py-3.5 text-white shadow-sm"
        >
          <span className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-sam">
              <Wrench className="h-5 w-5" strokeWidth={2.2} />
            </span>
            <span className="text-[15px] font-extrabold">{t("nav_book_repair")}</span>
          </span>
          <ChevronRight className="h-5 w-5 text-white/80" />
        </Link>
        <div className="mb-3">
          <SmartSearch
            variant="header"
            hideButton
            leadingIcon
            placeholder={t("search_products_brands")}
            className="h-11 rounded-lg border border-black/[0.12] bg-white dark:border-white/15 dark:bg-[#1B2436]"
          />
        </div>

        <div className="mb-5">
          <p className="mb-2 text-[11px] font-bold uppercase tracking-normal text-black dark:text-white/70">
            {t("nav_browse_by")}
          </p>
          <ul className="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/15">
            {(
              [
                { href: "/", label: t("nav_home") },
                { href: "/new", label: t("nav_new") },
                { href: "/brand/apple", label: "Apple" },
                { href: "/brand/samsung", label: "Samsung" },
                { href: "/brand/xiaomi", label: "Xiaomi" },
                { href: "/brand/oppo-reno", label: "Oppo Reno" },
                { href: "/brand/realme", label: "Realme" },
                { href: "/brand/huawei", label: "Huawei" },
                { href: "/brand/oneplus", label: "One Plus" },
                { href: "/brand/motorola", label: "Motorola" },
                { href: "/multi-brand", label: t("nav_bar_others") },
                { href: "/phones", label: t("nav_smartphones") },
                { href: "/cards", label: "Cards" },
                { href: "/tools", label: "Tools" },
              ] as const
            ).map((item) => (
              <li key={item.href} className="border-b border-black/[0.06] last:border-b-0 dark:border-white/10">
                <Link
                  href={item.href}
                  onClick={onClose}
                  className="flex h-11 items-center px-4 text-[13px] font-bold uppercase tracking-normal text-black dark:text-white"
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>

        <div className="mb-5">
          <p className="mb-2 inline-flex items-center gap-2 text-[15px] font-bold text-black dark:text-white">
            <LayoutGrid className="h-4 w-4" />
            {t("nav_all_accessories")}
          </p>
          <AccessoryPageButtons variant="menu" onNavigate={onClose} className="rounded-lg border border-black/[0.08] dark:border-white/15" />
        </div>

        <p className="mb-2 text-[11px] font-bold uppercase tracking-normal text-black">{t("nav_browse_by")}</p>
        <div className="relative mb-4 grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => {
              setBrowse("brands");
              setShowMore(false);
              setExpandedSlug(null);
            }}
            className={cn(
              "relative h-10 rounded-lg text-[14px] font-bold",
              browse === "brands" ? "bg-black text-white" : "border border-black text-black",
            )}
          >
            {t("nav_brands")}
            {browse === "brands" ? (
              <span className="absolute -bottom-1.5 left-1/2 h-0 w-0 -translate-x-1/2 border-x-[6px] border-t-[7px] border-x-transparent border-t-black" />
            ) : null}
          </button>
          <button
            type="button"
            onClick={() => {
              setBrowse("others");
              setShowMore(false);
              setExpandedSlug(null);
            }}
            className={cn(
              "relative h-10 rounded-lg text-[14px] font-bold",
              browse === "others" ? "bg-black text-white" : "border border-black text-black",
            )}
          >
            {t("nav_bar_others")}
            {browse === "others" ? (
              <span className="absolute -bottom-1.5 left-1/2 h-0 w-0 -translate-x-1/2 border-x-[6px] border-t-[7px] border-x-transparent border-t-black" />
            ) : null}
          </button>
        </div>

        <div className="mb-3 grid grid-cols-3 gap-2">
          {visible.map((item) => {
            const expandable = brandHasModelList(item.slug, browse, brandGroups, extraModels);
            const active = expandedSlug === item.slug;
            const tileClass = cn(
              "flex h-11 items-center justify-center rounded-lg border px-1 text-center text-[12px] font-semibold uppercase tracking-wide",
              active
                ? "border-black bg-black text-white"
                : "border-black/[0.1] text-black dark:border-white/15 dark:text-white",
            );
            if (!expandable) {
              return (
                <Link key={item.slug} href={`/brand/${item.slug}`} onClick={onClose} className={tileClass}>
                  {item.label}
                </Link>
              );
            }
            return (
              <button
                key={item.slug}
                type="button"
                aria-expanded={active}
                onClick={() => setExpandedSlug(active ? null : item.slug)}
                className={tileClass}
              >
                {item.label}
              </button>
            );
          })}
          {brandItems.length > 8 && !showMore ? (
            <button
              type="button"
              onClick={() => setShowMore(true)}
              className="flex h-11 items-center justify-center gap-1 rounded-lg border border-black/[0.1] text-[12px] font-semibold text-black dark:border-white/15 dark:text-white"
            >
              {t("nav_more_brands")}
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
          ) : null}
        </div>
        {expandedSlug ? (
          <DrawerBrandModels
            browse={browse}
            slug={expandedSlug}
            brandGroups={brandGroups}
            extraModels={extraModels}
            onClose={onClose}
          />
        ) : null}

        <Link
          href="/multi-brand"
          onClick={onClose}
          className="mb-2 flex h-12 items-center justify-between rounded-lg bg-[#F3F3F3] px-4 text-black dark:bg-[#1B2436] dark:text-white"
        >
          <span className="inline-flex items-center gap-2 text-[14px] font-bold">
            <LayoutGrid className="h-4 w-4" />
            {t("nav_view_all_brands")}
          </span>
          <ChevronRight className="h-5 w-5" />
        </Link>

        <Link href="/wishlist" onClick={onClose} className="flex h-12 items-center justify-between border-b border-black/[0.06] text-black dark:border-white/10 dark:text-white">
          <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
            <span className="relative">
              <Heart className="h-5 w-5" />
              {wishlistCount > 0 ? <CountBadge count={wishlistCount} /> : null}
            </span>
            {t("wishlist")}
          </span>
          <ChevronRight className="h-4 w-4 text-slate-400" />
        </Link>
        {hideStoreCart() ? null : (
        <Link href="/cart" onClick={onClose} className="flex h-12 items-center justify-between border-b border-black/[0.06] text-black dark:border-white/10 dark:text-white">
          <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
            <span className="relative">
              <ShoppingBag className="h-5 w-5" />
              {cartCount > 0 ? <CountBadge count={cartCount} /> : null}
            </span>
            {t("nav_cart")}
          </span>
          <ChevronRight className="h-4 w-4 text-slate-400" />
        </Link>
        )}
        <a href="tel:+351937119295" className="flex h-12 items-center justify-between border-b border-black/[0.06] text-black dark:border-white/10 dark:text-white">
          <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
            <Phone className="h-5 w-5" />
            {t("phone")}
          </span>
          <ChevronRight className="h-4 w-4 text-slate-400" />
        </a>

        <div className="flex h-12 items-center justify-between border-b border-black/[0.06] text-black dark:border-white/10 dark:text-white">
          <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
            {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
            {t("nav_dark_mode")}
          </span>
          <button
            type="button"
            role="switch"
            aria-checked={theme === "dark"}
            onClick={onToggleTheme}
            className={cn(
              "relative h-6 w-11 rounded-full transition-colors",
              theme === "dark" ? "bg-black" : "bg-slate-300",
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 h-5 w-5 rounded-full bg-white shadow-sm transition-all",
                theme === "dark" ? "left-5" : "left-0.5",
              )}
            />
          </button>
        </div>

        <label className="flex h-12 w-full items-center justify-between text-black dark:text-white">
          <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
            <Globe className="h-5 w-5" />
            {LANG_OPTIONS.find((o) => o.id === lang)?.label ?? lang}
          </span>
          <select
            className="bg-transparent text-sm outline-none"
            value={lang}
            onChange={(e) => setLang(e.target.value as (typeof LANG_OPTIONS)[number]["id"])}
          >
            {LANG_OPTIONS.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
        </label>

        {user ? (
          <>
            {isAdminRole(user.role) ? (
              <Link href={ADMIN_HOME} onClick={onClose} className="flex h-12 items-center justify-between border-t border-black/[0.06] text-black dark:border-white/10 dark:text-white">
                <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
                  <ShieldCheck className="h-5 w-5" />
                  Admin
                </span>
                <ChevronRight className="h-4 w-4 text-slate-400" />
              </Link>
            ) : null}
            <Link href="/account" onClick={onClose} className="flex h-12 items-center justify-between border-t border-black/[0.06] text-black dark:border-white/10 dark:text-white">
              <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
                <User className="h-5 w-5" />
                {t("auth_my_account")}
              </span>
              <ChevronRight className="h-4 w-4 text-slate-400" />
            </Link>
            <button
              type="button"
              onClick={() => {
                clearCart();
                logout();
                onClose();
              }}
              className="flex h-12 w-full items-center justify-between text-black dark:text-white"
            >
              <span className="text-[14px] font-semibold">{t("auth_logout")}</span>
              <ChevronRight className="h-4 w-4 text-slate-400" />
            </button>
          </>
        ) : (
          <>
            <Link href="/login" onClick={onClose} className="flex h-12 items-center justify-between border-t border-black/[0.06] text-black dark:border-white/10 dark:text-white">
              <span className="inline-flex items-center gap-3 text-[14px] font-semibold">
                <User className="h-5 w-5" />
                {t("login")}
              </span>
              <ChevronRight className="h-4 w-4 text-slate-400" />
            </Link>
            <Link href="/register" onClick={onClose} className="flex h-12 items-center justify-between text-black dark:text-white">
              <span className="text-[14px] font-semibold">{t("registration")}</span>
              <ChevronRight className="h-4 w-4 text-slate-400" />
            </Link>
          </>
        )}

        <div className="mt-4 flex items-center gap-3 rounded-xl bg-[#F3F3F3] px-4 py-3 dark:bg-[#1B2436]">
          <ShieldCheck className="h-8 w-8 shrink-0 text-black dark:text-white" />
          <div>
            <p className="text-[14px] font-bold text-black dark:text-white">{t("nav_secure_shopping")}</p>
            <p className="text-[12px] text-black/70 dark:text-white/70">{t("nav_secure_shopping_sub")}</p>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
