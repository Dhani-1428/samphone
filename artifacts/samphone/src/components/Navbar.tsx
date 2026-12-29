import { useState, useEffect, useMemo, type CSSProperties, type ReactNode } from "react";
import { Link, useLocation } from "wouter";
import { Menu, X, Heart, Phone, ChevronDown, Gift, Globe, ShoppingBag, Sparkles, User, Shield, Wrench, Package } from "lucide-react";
import MobileNavDrawer from "@/components/MobileNavDrawer";
import { motion, AnimatePresence } from "framer-motion";
import AccessoryPageButtons from "@/components/AccessoryPageButtons";
import { NAV_OTHER_BRANDS } from "@/data/nav-others";
import { useProductCatalog } from "@/contexts/ProductCatalogContext";
import { buildWooBrandGroups, type NavBrandGroup } from "@/lib/woo-category-nav";
import { mergeLiveModelsIntoGroups, otherBrandsWithLiveModels } from "@/lib/live-model-nav";
import type { WooCategory } from "@/lib/woocommerce";
import { useLang, LANG_OPTIONS } from "@/contexts/LanguageContext";
import { useCart } from "@/contexts/CartContext";
import { useAuth } from "@/contexts/AuthContext";
import { isAdminUser, ADMIN_HOME } from "@/lib/admin-access";
import { hideStoreCart } from "@/lib/storefront-preview";
import { loginHref, registerHref } from "@/lib/safeRedirect";
import { SiteNavAuth } from "@/components/SiteNavAuth";
import { useWishlist } from "@/contexts/WishlistContext";
import SmartSearch from "@/components/SmartSearch";
import BrandLogo from "@/components/BrandLogo";
import ThemeToggle from "@/components/ThemeToggle";
import HeaderSocialIcons from "@/components/HeaderSocialIcons";
import { prefetchPath } from "@/lib/route-pages";

type DropdownKey = "accessories" | "cards" | "brands" | "others" | "categories" | null;

function displayBrandLabel(label: string): string {
  const key = label.toLowerCase();
  if (key === "iphone") return "Apple";
  return label;
}

function HeaderAction({
  href,
  onClick,
  icon,
  label,
  badge,
  testId,
}: {
  href?: string;
  onClick?: () => void;
  icon: ReactNode;
  label: string;
  badge?: ReactNode;
  testId?: string;
}) {
  const inner = (
    <>
      <span className="relative inline-flex h-6 w-6 items-center justify-center">
        {icon}
        {badge}
      </span>
      <span className="max-w-[4.85rem] text-center text-[11px] font-medium leading-tight">{label}</span>
    </>
  );
  const className =
    "flex min-w-[3.6rem] flex-col items-center gap-1 text-white/70 transition-opacity hover:text-white";
  if (href) {
    return (
      <Link
        href={href}
        className={className}
        data-testid={testId}
        onClick={onClick}
        onMouseEnter={() => prefetchPath(href)}
        onFocus={() => prefetchPath(href)}
      >
        {inner}
      </Link>
    );
  }
  return (
    <button type="button" className={className} data-testid={testId} onClick={onClick}>
      {inner}
    </button>
  );
}

function CountBadge({
  count,
  tone = "primary",
  showZero = false,
}: {
  count: number;
  tone?: "primary" | "danger";
  showZero?: boolean;
}) {
  if (!showZero && count <= 0) return null;
  return (
    <span
      className={`absolute -right-2 -top-1.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-0.5 typo-cart-count ${
        tone === "danger" ? "bg-sam text-white" : "bg-brand text-white"
      }`}
    >
      {count > 99 ? "99+" : count}
    </span>
  );
}

/** Shared horizontal inset so top bar, logo row, and blue nav align and do not hug the viewport edges */
const navShell =
  "w-full max-w-[1600px] mx-auto px-3 sm:px-8 md:px-10 lg:px-14 xl:px-16";

// BrandIcon removed: brand tabs are text-only in the white bar

/** Map Woo / nav category slug (e.g. iphone-parts) to :brand segment used by ModelCatalogPage. */
function catalogBrandForModelRoutes(partsSlug: string): string {
  const s = partsSlug.toLowerCase();
  if (s === "iphone-parts") return "iphone";
  if (s === "samsung-parts") return "samsung";
  if (s === "honor-parts") return "honor";
  return s.replace(/-parts$/i, "") || s;
}


type NavFamily = NavBrandGroup["items"][number];

function isAppleBrand(brand: NavBrandGroup) {
  const slug = brand.brand.slug.toLowerCase();
  const label = brand.brand.label.toLowerCase();
  return slug === "iphone-parts" || label === "iphone" || label === "apple";
}

function isSamsungBrand(brand: NavBrandGroup) {
  const slug = brand.brand.slug.toLowerCase();
  const label = brand.brand.label.toLowerCase();
  return slug === "samsung-parts" || label === "samsung";
}

function isXiaomiBrand(brand: NavBrandGroup) {
  const slug = brand.brand.slug.toLowerCase();
  const label = brand.brand.label.toLowerCase();
  return slug === "xiaomi-parts" || label === "xiaomi";
}

function isHuaweiBrand(brand: NavBrandGroup) {
  const slug = brand.brand.slug.toLowerCase();
  const label = brand.brand.label.toLowerCase();
  return slug === "huawei-parts" || label === "huawei";
}

function isMotorolaBrand(brand: NavBrandGroup) {
  const slug = brand.brand.slug.toLowerCase();
  const label = brand.brand.label.toLowerCase();
  return slug === "motorola-parts" || slug.includes("motorola") || label === "motorola";
}

function packMegaRows(brand: NavBrandGroup, families: NavFamily[]): NavFamily[][][] {
  const bySlug = new Map(families.map((family) => [family.slug, family]));
  const pick = (...slugs: string[]) =>
    slugs.map((slug) => bySlug.get(slug)).filter((family): family is NavFamily => Boolean(family));

  if (isAppleBrand(brand)) {
    const row = [
      pick("iphones"),
      pick("ipad"),
      pick("iwatch"),
    ].filter((col) => col.length > 0);
    return row.length ? [row] : [families.map((family) => [family])];
  }

  if (isSamsungBrand(brand)) {
    const row = [
      pick("a-series"),
      pick("s-series", "j-series"),
      pick("z-series", "m-series", "note-series"),
      pick("samsung-tablets"),
    ].filter((col) => col.length > 0);
    return row.length ? [row] : [families.map((family) => [family])];
  }

  if (isXiaomiBrand(brand)) {
    const row = [
      pick("redmi-series"),
      pick("poco-series"),
      pick("redmi-note-series"),
      pick("mi-series", "xiaomi-redmi-tablets"),
    ].filter((col) => col.length > 0);
    return row.length ? [row] : [families.map((family) => [family])];
  }

  if (isHuaweiBrand(brand)) {
    const row = [
      pick("p-series"),
      pick("y-series", "mate-series"),
      pick("honor-series"),
      pick("nova-series"),
      pick("huawei-tablets"),
    ].filter((col) => col.length > 0);
    return row.length ? [row] : [families.map((family) => [family])];
  }

  if (isMotorolaBrand(brand)) {
    const row = [
      pick("g-series"),
      pick("edge-series"),
      pick("e-series"),
      pick("one-series"),
    ].filter((col) => col.length > 0);
    return row.length ? [row] : [families.map((family) => [family])];
  }

  return [families.map((family) => [family])];
}

function megaRowStyle(columnCount: number): CSSProperties {
  const columns = Math.max(columnCount, 1);
  return {
    gridTemplateColumns: `repeat(${columns}, minmax(11rem, 18rem))`,
    justifyContent: "start",
  };
}

function BrandMegaPanel({
  brand,
  onClose,
}: {
  brand: NavBrandGroup | null;
  onClose: () => void;
}) {
  if (!brand) return null;
  const families = brand.items.filter((item) => (item.children?.length ?? 0) > 0);
  const looseItems = brand.items.filter((item) => !(item.children?.length ?? 0));
  const brandRoute = catalogBrandForModelRoutes(brand.brand.slug);
  const rows = packMegaRows(brand, families);

  return (
    <div className="dropdown-type w-max max-w-full px-3 py-4">
      {families.length > 0 ? (
        <div className="flex flex-col gap-4">
          {rows.map((row, rowIdx) => (
            <div
              key={`${brand.brand.slug}-row-${rowIdx}`}
              className="mega-menu-grid"
              style={megaRowStyle(row.length)}
            >
              {row.map((column, colIdx) => (
                <div
                  key={`${brand.brand.slug}-r${rowIdx}-c${colIdx}-${column.map((f) => f.slug).join("-")}`}
                  className="mega-model-column"
                >
                  {column.map((family) => {
                    // Preserve curated samphone.pt serial (already ordered in fallback).
                    const models = family.children ?? [];
                    return (
                      <div key={`${brand.brand.slug}-${family.slug}`}>
                        <p className="mega-column-title">{family.label}</p>
                        <div className="mega-model-frame">
                          <ul className="dropdown-compact-list">
                            {models.map((model, midx) => (
                              <li key={`${family.slug}-${midx}-${model.slug}`}>
                                <Link
                                  href={
                                    model.href ??
                                    `/model/${brandRoute}/${family.slug}/${model.slug}`
                                  }
                                  onClick={onClose}
                                >
                                  {model.label}
                                </Link>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          ))}
        </div>
      ) : (
        <div className="mega-model-column">
          <div className="mega-model-frame">
            <ul className="dropdown-compact-list grid grid-cols-2 gap-x-2 sm:grid-cols-3 lg:grid-cols-5">
              {looseItems.map((item) => (
                <li key={item.slug}>
                  <Link href={item.href ?? `/category/${item.slug}`} onClick={onClose}>
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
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

function packOtherBrandColumns<T extends { models: unknown[] }>(brands: T[], columnCount: number): T[][] {
  const columns = Array.from({ length: columnCount }, () => ({ brands: [] as T[], weight: 0 }));
  brands.forEach((brand, index) => {
    const weight = brand.models.length + 2;
    const target =
      index < columnCount
        ? index
        : columns.reduce((shortest, column, columnIndex) =>
            column.weight < columns[shortest].weight ? columnIndex : shortest,
          0);
    columns[target].brands.push(brand);
    columns[target].weight += weight;
  });
  return columns.map((column) => column.brands).filter((column) => column.length > 0);
}

function OthersMegaPanel({ onClose, categories }: { onClose: () => void; categories: WooCategory[] }) {
  const columns = packOtherBrandColumns(otherBrandsWithLiveModels(NAV_OTHER_BRANDS, categories), 5);
  return (
    <div className="dropdown-type w-max max-w-full px-3 py-4">
      <div className="mega-menu-grid" style={megaRowStyle(columns.length)}>
        {columns.map((brands) => (
          <div key={brands.map((brand) => brand.slug).join("-")} className="flex flex-col gap-4">
            {brands.map((brand) => (
              <div key={brand.slug} className="mega-model-column h-auto w-full">
                <p className="mega-column-title">{brand.name.toUpperCase()}</p>
                <div className="mega-model-frame">
                  <ul className="dropdown-compact-list">
                    {brand.models.map((model) => {
                      const slug = slugifyModelLabel(model.label);
                      return (
                        <li key={`${brand.slug}-${slug}`}>
                          <Link
                            href={model.href ?? `/model/${brand.slug}/models/${slug}`}
                            onClick={onClose}
                          >
                            {model.label}
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

function AllAccessoriesMegaPanel({ onClose }: { onClose: () => void }) {
  return <AccessoryPageButtons variant="mega" onNavigate={onClose} />;
}

export default function Navbar() {
  const [location, navigate] = useLocation();
  const [openDropdown, setOpenDropdown] = useState<DropdownKey>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const { totalItems: cartCount } = useCart();
  const { user } = useAuth();
  const { keys: wishlistKeys } = useWishlist();
  const { categories: wooCategories } = useProductCatalog();
  const [activeBrandIdx, setActiveBrandIdx] = useState(0);
  const { lang, setLang, t } = useLang();

  const closeMenu = () => {
    setOpenDropdown(null);
    setMenuOpen(false);
    setDrawerOpen(false);
  };

  useEffect(() => {
    setMenuOpen(false);
    setDrawerOpen(false);
    setOpenDropdown(null);
  }, [location]);

  useEffect(() => {
    const onResize = () => {
      if (window.innerWidth >= 1280) setDrawerOpen(false);
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const [fallbackBrandGroups, setFallbackBrandGroups] = useState<NavBrandGroup[]>([]);

  useEffect(() => {
    let alive = true;
    let started = false;
    const load = () => {
      if (started) return;
      started = true;
      void import("@/lib/nav-brand-fallback").then((mod) => {
        if (alive) setFallbackBrandGroups(mod.buildFallbackBrandGroups());
      });
    };
    const idle = window.requestIdleCallback?.(load, { timeout: 1200 });
    window.addEventListener("pointerover", load, { once: true });
    const timer = idle == null ? window.setTimeout(load, 400) : null;
    return () => {
      alive = false;
      window.removeEventListener("pointerover", load);
      if (idle != null) window.cancelIdleCallback(idle);
      if (timer != null) window.clearTimeout(timer);
    };
  }, []);


  const brandGroups = useMemo(() => {
    const apiGroups = buildWooBrandGroups(wooCategories);
    const apiBySlug = new Map(apiGroups.map((g) => [g.brand.slug, g]));
    const apiByName = new Map(apiGroups.map((g) => [g.brand.label.toLowerCase(), g]));

    // Keep the fixed brand list. Nested menus used to ignore the live catalog,
    // so new samphone.pt models never appeared. Merge those in, and still fill
    // brands that have no fixed model list from the API.
    const withLive = fallbackBrandGroups.map((fb) => {
      const fallbackNested = fb.items.some((item) => (item.children?.length ?? 0) > 0);
      if (fallbackNested) return fb;

      const bySlug = apiBySlug.get(fb.brand.slug);
      if (bySlug && bySlug.items.length > 0) {
        return { ...fb, items: bySlug.items };
      }
      const byName = apiByName.get(fb.brand.label.toLowerCase());
      if (byName && byName.items.length > 0) {
        return { ...fb, items: byName.items };
      }
      return fb;
    });
    return mergeLiveModelsIntoGroups(withLive, wooCategories);
  }, [wooCategories, fallbackBrandGroups]);

  const activeBrand = brandGroups[activeBrandIdx] ?? brandGroups[0] ?? null;

  const findBrandIdx = (names: string[]) => {
    const keys = names.map((n) => n.toLowerCase());
    return brandGroups.findIndex((g) => {
      const label = displayBrandLabel(g.brand.label).toLowerCase();
      const slug = g.brand.slug.toLowerCase();
      return keys.some((k) => label.includes(k) || slug.includes(k));
    });
  };

  const openBrandMenu = (idx: number, opts?: { force?: boolean }) => {
    if (idx < 0) return;
    if (!opts?.force && menuOpen && activeBrandIdx === idx && openDropdown === "brands") {
      closeMenu();
      return;
    }
    setActiveBrandIdx(idx);
    setOpenDropdown("brands");
    setMenuOpen(true);
  };

  const openOthersMenu = (opts?: { force?: boolean }) => {
    if (!opts?.force && menuOpen && openDropdown === "others") {
      closeMenu();
      return;
    }
    setOpenDropdown("others");
    setMenuOpen(true);
  };

  const openCategoriesMenu = () => {
    if (menuOpen && openDropdown === "categories") {
      closeMenu();
      return;
    }
    setOpenDropdown("categories");
    setMenuOpen(true);
  };

  const primaryBrandIdx = {
    apple: findBrandIdx(["apple", "iphone"]),
    samsung: findBrandIdx(["samsung"]),
    xiaomi: findBrandIdx(["xiaomi"]),
    oppoReno: findBrandIdx(["oppo reno", "oppo-reno"]),
    realme: findBrandIdx(["realme"]),
    huawei: findBrandIdx(["huawei"]),
    oneplus: findBrandIdx(["oneplus", "one plus"]),
    motorola: findBrandIdx(["motorola"]),
  };

  const othersActive = menuOpen && openDropdown === "others";
  const categoriesActive = menuOpen && openDropdown === "categories";

  const brandRouteActive = (slug: string) => {
    const path = location.toLowerCase();
    const s = slug.toLowerCase();
    if (path.startsWith(`/brand/${s}`)) return true;
    if (s === "apple") {
      return path.startsWith("/model/iphone") || path.startsWith("/model/apple") || path.startsWith("/brand/iphone");
    }
    if (s === "oppo-reno") {
      return path.startsWith("/brand/oppo") || path.startsWith("/model/oppo");
    }
    if (s === "oneplus") {
      return path.startsWith("/brand/oneplus") || path.startsWith("/model/oneplus") || path.startsWith("/brand/one-plus");
    }
    return path.startsWith(`/model/${s}`);
  };

  const navItemClass = (active: boolean) =>
    `nav-bar-item inline-flex h-9 shrink-0 items-center whitespace-nowrap border-b-[3px] px-2.5 uppercase text-white no-underline transition-colors ${
      active ? "border-sam bg-transparent" : "border-transparent bg-transparent hover:border-white/55"
    }`;

  return (
    <header className="sticky top-0 z-50 w-full">
      {/* ── Light utility bar (phones, tablets, and desktops) ── */}
      <div className="border-b border-black/[0.05] bg-[#F5F5F5] typo-topbar text-[#4A4A4A] dark:border-white/10 dark:bg-[#12192A] dark:text-[#C5D0E8]">
        <div className={`${navShell} flex flex-col gap-y-1.5 py-1.5 sm:py-2 lg:min-h-[3.75rem] lg:flex-row lg:items-center lg:justify-between lg:gap-x-4 lg:py-1.5`}>
          <span className="inline-flex items-center gap-1.5">
            <Gift className="h-3.5 w-3.5 shrink-0" strokeWidth={1.8} />
            <span>{t("welcome")}</span>
          </span>
          <div className="flex w-full items-center gap-1.5 sm:gap-2.5 lg:w-auto lg:gap-3">
            <a href="tel:+351937119295" className="typo-phone inline-flex items-center gap-1.5 text-[#333333] hover:text-brand dark:hover:text-white" aria-label={t("phone")}>
              <Phone className="h-3.5 w-3.5 shrink-0" strokeWidth={1.8} />
              <span className="hidden sm:inline">{t("phone")}</span>
            </a>
            <ThemeToggle className="shrink-0" />
            <div className="relative">
              <label className="inline-flex h-7 items-center gap-1.5 rounded-md border border-black/[0.08] bg-white px-2 typo-topbar text-[#555555] dark:border-white/15 dark:bg-[#1B2436] dark:text-[#C5D0E8]">
                <Globe className="h-3.5 w-3.5" strokeWidth={1.8} />
                <select
                  className="max-w-[7.5rem] bg-transparent typo-topbar outline-none"
                  value={lang}
                  aria-label="Language"
                  onChange={(e) => setLang(e.target.value as (typeof LANG_OPTIONS)[number]["id"], { fromUser: true })}
                >
                  {LANG_OPTIONS.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <HeaderSocialIcons className="ml-auto lg:ml-0" />
          </div>
        </div>
      </div>

      {/* ── White logo / search / actions ── */}
      <div className="border-b border-black/[0.06] bg-white dark:border-white/10 dark:bg-[#12192A]">
        <div className={`${navShell} flex items-center gap-2 py-2 sm:gap-4 sm:py-2.5 lg:py-3`}>
          <button
            type="button"
            className="flex h-11 w-11 shrink-0 items-center justify-center text-brand-dark dark:text-white xl:hidden"
            aria-expanded={drawerOpen}
            aria-label={t("header_menu")}
            data-testid="button-nav-menu"
            onClick={() => setDrawerOpen((open) => !open)}
          >
            {drawerOpen ? <X className="h-6 w-6" strokeWidth={1.75} /> : <Menu className="h-6 w-6" strokeWidth={1.75} />}
          </button>

          <BrandLogo
            linkClassName="flex min-w-0 shrink items-center"
            className="h-auto w-[14rem] max-w-full object-contain sm:h-9 sm:w-auto"
            onClick={closeMenu}
          />

          <div className="hidden min-w-0 flex-1 lg:block">
            <div className="flex items-center overflow-visible rounded-md border border-black/[0.08] bg-[#F3F4F6] dark:border-white/15 dark:bg-[#1B2436]">
              <SmartSearch variant="header" className="flex-1 rounded-none bg-transparent shadow-none" />
            </div>
          </div>

          <div className="ml-auto flex shrink-0 items-center lg:ml-0">
            <Link
              href="/book-repair"
              className="hidden items-center gap-2 px-2.5 lg:flex lg:px-3"
              onClick={closeMenu}
              aria-label={t("nav_book_repair")}
              data-testid="nav-book-repair"
            >
              <Wrench className="h-[22px] w-[22px] text-navy dark:text-white" strokeWidth={1.7} />
              <span className="typo-header-action text-[#1a2b5a] dark:text-white">{t("nav_book_repair")}</span>
            </Link>
            <span className="hidden h-7 w-px bg-black/[0.08] dark:bg-white/15 lg:block" aria-hidden />
            <Link
              href="/track"
              className="hidden items-center gap-2 px-2.5 lg:flex lg:px-3"
              onClick={closeMenu}
              aria-label={t("nav_track")}
              data-testid="nav-track-order"
            >
              <Package className="h-[22px] w-[22px] text-navy dark:text-white" strokeWidth={1.7} />
              <span className="typo-header-action text-[#1a2b5a] dark:text-white">{t("nav_track")}</span>
            </Link>
            <span className="hidden h-7 w-px bg-black/[0.08] dark:bg-white/15 lg:block" aria-hidden />
            <Link
              href="/wishlist"
              className="hidden items-center gap-2.5 px-3.5 lg:flex"
              onClick={closeMenu}
              aria-label={t("wishlist")}
            >
              <span className="relative text-[#333333] dark:text-white">
                <Heart className="h-[22px] w-[22px]" strokeWidth={1.7} />
                <CountBadge count={wishlistKeys.length} tone="danger" />
              </span>
              <span className="typo-header-action dark:text-white">{t("wishlist")}</span>
            </Link>
            <span className="hidden h-7 w-px bg-black/[0.08] dark:bg-white/15 lg:block" aria-hidden />
            {hideStoreCart() ? null : (
            <Link
              href="/cart"
              className="flex items-center gap-1 px-1.5 sm:gap-2.5 sm:px-3.5"
              onClick={closeMenu}
              aria-label={t("nav_cart")}
            >
              <span className="relative text-sam">
                <ShoppingBag className="h-[22px] w-[22px]" strokeWidth={1.7} />
                <CountBadge count={cartCount} tone="danger" showZero />
              </span>
              <span className="typo-header-action hidden dark:text-white sm:inline">{t("nav_cart")}</span>
            </Link>
            )}
            {hideStoreCart() ? null : (
            <span className="hidden h-7 w-px bg-black/[0.08] dark:bg-white/15 lg:block" aria-hidden />
            )}
            {user && isAdminUser(user) ? (
              <Link
                href={ADMIN_HOME}
                className="flex items-center gap-1 px-1.5 sm:gap-2.5 sm:px-3.5"
                onClick={closeMenu}
                aria-label="Admin"
                data-testid="nav-admin"
              >
                <Shield className="h-[22px] w-[22px] text-brand dark:text-white" strokeWidth={1.7} />
                <span className="typo-header-action hidden dark:text-white sm:inline">Admin</span>
              </Link>
            ) : null}
            <SiteNavAuth onNavigate={closeMenu} />
          </div>
        </div>

        <div className={`${navShell} pb-3 lg:hidden`}>
          <div className="overflow-visible rounded-md border border-black/[0.12] dark:border-white/15">
            <SmartSearch variant="header" />
          </div>
        </div>
      </div>

      {/* Brand row only on wide desktops — mobile uses the hamburger */}
      <nav className="site-navbar relative z-[55] hidden w-full overflow-visible bg-brand xl:block">
        <div className="mx-auto flex h-[42px] w-full max-w-[1600px] items-center justify-start px-3 sm:px-4 md:px-6 lg:px-8 xl:px-10">
          <div className="relative shrink-0 self-stretch">
            <button
              type="button"
              className={`nav-all-categories inline-flex h-full shrink-0 items-center gap-2 px-3 text-white transition-[background-color] ${
                categoriesActive
                  ? "bg-sam-dark"
                  : "bg-sam hover:bg-sam-dark"
              }`}
              aria-expanded={categoriesActive}
              onClick={openCategoriesMenu}
            >
              <Menu className="h-4 w-4" strokeWidth={2.4} aria-hidden />
              <span>{t("nav_all_accessories")}</span>
              <ChevronDown className={`h-3.5 w-3.5 shrink-0 transition-transform ${categoriesActive ? "rotate-180" : ""}`} aria-hidden />
            </button>
            <AnimatePresence>
              {categoriesActive ? (
                <motion.div
                  initial={{ opacity: 0, y: -6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.14 }}
                  className="absolute left-0 top-full z-[60] overflow-hidden rounded-b-2xl rounded-tr-2xl border border-[#d7dbe3] bg-white shadow-[0_22px_55px_rgba(15,23,42,0.16)]"
                >
                  <AllAccessoriesMegaPanel onClose={closeMenu} />
                </motion.div>
              ) : null}
            </AnimatePresence>
          </div>
          <div className="ml-4 flex min-w-0 flex-1 items-center overflow-x-auto hide-dropdown-scrollbar sm:ml-5 md:ml-6">
            <div className="flex min-w-0 items-center gap-x-1">
              <Link href="/" className={navItemClass(location === "/" || location === "")} onClick={closeMenu}>
                {t("nav_home")}
              </Link>
              <Link
                href="/new"
                className={`${navItemClass(location.startsWith("/new"))} samphone-new-btn nav-new-highlight gap-1.5 ${
                  location.startsWith("/new") ? "nav-new-highlight--active" : ""
                }`}
                onClick={closeMenu}
              >
                <span className="nav-new-highlight__icon" aria-hidden>
                  <Sparkles className="h-3.5 w-3.5" strokeWidth={2.2} />
                </span>
                {t("nav_new")}
              </Link>
              {(
                [
                  { label: "Apple", slug: "apple", idx: primaryBrandIdx.apple },
                  { label: "Samsung", slug: "samsung", idx: primaryBrandIdx.samsung },
                  { label: "Xiaomi", slug: "xiaomi", idx: primaryBrandIdx.xiaomi },
                  { label: "Oppo Reno", slug: "oppo-reno", idx: primaryBrandIdx.oppoReno },
                  { label: "Realme", slug: "realme", idx: primaryBrandIdx.realme },
                  { label: "Huawei", slug: "huawei", idx: primaryBrandIdx.huawei },
                  { label: "One Plus", slug: "oneplus", idx: primaryBrandIdx.oneplus },
                  { label: "Motorola", slug: "motorola", idx: primaryBrandIdx.motorola },
                ] as const
              ).map((item) => {
                const active =
                  (menuOpen && openDropdown === "brands" && activeBrandIdx === item.idx) ||
                  brandRouteActive(item.slug);
                return (
                  <button
                    key={item.label}
                    type="button"
                    title="Click to open menu · Double-click to view all products"
                    className={navItemClass(active)}
                    aria-expanded={menuOpen && openDropdown === "brands" && activeBrandIdx === item.idx}
                    aria-current={brandRouteActive(item.slug) ? "page" : undefined}
                    onClick={() => openBrandMenu(item.idx)}
                    onDoubleClick={(e) => {
                      e.preventDefault();
                      closeMenu();
                      navigate(`/brand/${item.slug}`);
                    }}
                  >
                    {item.label}
                  </button>
                );
              })}
              <button
                type="button"
                className={navItemClass(othersActive)}
                aria-expanded={othersActive}
                onClick={() => openOthersMenu()}
              >
                {t("nav_bar_others")}
              </button>
              <Link
                href="/phones"
                className={navItemClass(location.startsWith("/phones") || location.startsWith("/smartphones"))}
                onClick={closeMenu}
              >
                {t("nav_smartphones")}
              </Link>
              <Link
                href="/cards"
                className={navItemClass(location.startsWith("/cards") || location.startsWith("/group/Cards"))}
                onClick={closeMenu}
              >
                {t("nav_cards")}
              </Link>
              <Link
                href="/tools"
                className={navItemClass(
                  location.startsWith("/tools") || location.startsWith("/group/Repairing"),
                )}
                onClick={closeMenu}
              >
                {t("nav_tools")}
              </Link>
            </div>
          </div>
        </div>
      </nav>

      {menuOpen ? (
        <button
          type="button"
          aria-label="Close menu"
              className="absolute left-0 right-0 top-full z-40 hidden h-screen bg-transparent xl:block"
          onClick={closeMenu}
        />
      ) : null}

      <AnimatePresence>
        {menuOpen && openDropdown !== "categories" ? (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.16 }}
            className="pointer-events-none absolute left-0 right-0 top-full z-50 hidden xl:block"
          >
            <div
              className="pointer-events-auto mx-auto w-max max-h-[min(78vh,calc(100dvh-var(--site-header-h,8rem)))] max-w-[calc(100vw-1.5rem)] overflow-y-auto overscroll-contain rounded-b-2xl border border-[#d7dbe3] bg-white shadow-[0_16px_40px_rgba(15,23,42,0.12)] dark:border-white/15 dark:bg-[#12192A]"
              onWheel={(e) => e.stopPropagation()}
            >
              {openDropdown === "others" ? (
                <OthersMegaPanel onClose={closeMenu} categories={wooCategories} />
              ) : (
                <BrandMegaPanel brand={activeBrand} onClose={closeMenu} />
              )}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>

      <MobileNavDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        cartCount={cartCount}
        wishlistCount={wishlistKeys.length}
        brandGroups={brandGroups}
      />
    </header>
  );
}
