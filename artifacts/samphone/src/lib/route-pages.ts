/** Lazy route pages — keeps the main shell small. Home stays eagerly imported in App.tsx. */
import { lazyPage, type PrefetchablePage } from "@/lib/lazy-page";

export const SearchPage = lazyPage(() => import("@/pages/SearchPage"));
export const Accessories = lazyPage(() => import("@/pages/Accessories"));
export const Smartphones = lazyPage(() => import("@/pages/Smartphones"));
export const Cards = lazyPage(() => import("@/pages/Cards"));
export const Tools = lazyPage(() => import("@/pages/Tools"));
export const NewArrivals = lazyPage(() => import("@/pages/NewArrivals"));
export const MultiBrand = lazyPage(() => import("@/pages/MultiBrand"));
export const BrandPage = lazyPage(() => import("@/pages/BrandPage"));
export const Contact = lazyPage(() => import("@/pages/Contact"));
export const AppFeatures = lazyPage(() => import("@/pages/AppFeatures"));
export const CategoryPage = lazyPage(() => import("@/pages/CategoryPage"));
export const ProductPage = lazyPage(() => import("@/pages/ProductPage"));
export const Login = lazyPage(() => import("@/pages/Login"));
export const ForgotPassword = lazyPage(() => import("@/pages/ForgotPassword"));
export const AuthContinue = lazyPage(() => import("@/pages/AuthContinue"));
export const SsoCallback = lazyPage(() => import("@/pages/SsoCallback"));
export const Register = lazyPage(() => import("@/pages/Register"));
export const RegisterBusiness = lazyPage(() => import("@/pages/RegisterBusiness"));
export const Account = lazyPage(() => import("@/pages/Account"));
export const Compare = lazyPage(() => import("@/pages/Compare"));
export const CartPage = lazyPage(() => import("@/pages/CartPage"));
export const CheckoutPage = lazyPage(() => import("@/pages/CheckoutPage"));
export const WishlistPage = lazyPage(() => import("@/pages/WishlistPage"));
export const TrackOrder = lazyPage(() => import("@/pages/TrackOrder"));
export const BookRepair = lazyPage(() => import("@/pages/BookRepair"));
export const TradeIn = lazyPage(() => import("@/pages/TradeIn"));
export const DeviceDiagnostics = lazyPage(() => import("@/pages/DeviceDiagnostics"));
export const WooStore = lazyPage(() => import("@/pages/WooStore"));
export const ModelCatalogPage = lazyPage(() => import("@/pages/ModelCatalogPage"));
export const ShopGroupPage = lazyPage(() => import("@/pages/ShopGroupPage"));
export const AdminLane = lazyPage(() => import("@/pages/admin/AdminLane"));
export const AdminOverview = lazyPage(() => import("@/pages/admin/AdminOverview"));
export const AdminOrders = lazyPage(() => import("@/pages/admin/AdminOrders"));
export const AdminImageFinder = lazyPage(() => import("@/pages/admin/AdminImageFinder"));
export const AdminImageRights = lazyPage(() => import("@/pages/admin/AdminImageRights"));
export const LegalPage = lazyPage(() => import("@/pages/LegalPage"));
export const WholesalePage = lazyPage(() => import("@/pages/WholesalePage"));
export const FaqPage = lazyPage(() => import("@/pages/FaqPage"));

const PATH_PAGES: Array<[RegExp, PrefetchablePage]> = [
  [/^\/search\b/, SearchPage],
  [/^\/accessories\b/, Accessories],
  [/^\/(smartphone|phones|tablets|smartphones)\b/, Smartphones],
  [/^\/cards\b/, Cards],
  [/^\/tools\b/, Tools],
  [/^\/new\b/, NewArrivals],
  [/^\/brand\/[^/]+\/[^/]+/, ModelCatalogPage],
  [/^\/brand\//, BrandPage],
  [/^\/category\//, CategoryPage],
  [/^\/product\//, ProductPage],
  [/^\/login\b/, Login],
  [/^\/register\/business\b/, RegisterBusiness],
  [/^\/register\b/, Register],
  [/^\/account\b/, Account],
  [/^\/compare\b/, Compare],
  [/^\/cart\b/, CartPage],
  [/^\/checkout\b/, CheckoutPage],
  [/^\/wishlist\b/, WishlistPage],
  [/^\/(store|shop)\b/, WooStore],
  [/^\/model\//, ModelCatalogPage],
  [/^\/(multi-brand|multibrand)\b/, MultiBrand],
  [/^\/wholesale\b/, WholesalePage],
  [/^\/faq\b/, FaqPage],
];

export function prefetchPath(href: string): void {
  const path = (href || "").split("?")[0] || "/";
  for (const [pattern, page] of PATH_PAGES) {
    if (pattern.test(path)) {
      void page.preload();
      return;
    }
  }
}

export function prefetchCommonShopRoutes(): void {
  void ProductPage.preload();
  void CartPage.preload();
  void CheckoutPage.preload();
  void NewArrivals.preload();
  void BrandPage.preload();
  void SearchPage.preload();
  void ModelCatalogPage.preload();
}
