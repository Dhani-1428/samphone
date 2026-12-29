import { Suspense, useEffect, type ReactNode } from "react";
import { Switch, Route, Router as WouterRouter, Redirect } from "wouter";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { LanguageProvider } from "@/contexts/LanguageContext";
import { AuthProvider } from "@/contexts/AuthContext";
import { RecentlyViewedProvider } from "@/contexts/RecentlyViewedContext";
import { BrowseBehaviorProvider } from "@/contexts/BrowseBehaviorContext";
import { CompareProvider } from "@/contexts/CompareContext";
import { WishlistProvider } from "@/contexts/WishlistContext";
import { CartProvider } from "@/contexts/CartContext";
import { ProductCatalogProvider } from "@/contexts/ProductCatalogContext";
import { CustomerPricingProvider } from "@/contexts/CustomerPricingContext";
import Home from "@/pages/Home";
import AdminGate from "@/components/AdminGate";
import ProfileLanguageSync from "@/components/ProfileLanguageSync";
import NotFound from "@/pages/not-found";
import Layout from "@/components/Layout";
import ScrollToTop from "@/components/ScrollToTop";
import SiteLockGate from "@/components/SiteLockGate";
import {
  SearchPage,
  Accessories,
  Smartphones,
  Cards,
  Tools,
  NewArrivals,
  MultiBrand,
  BrandPage,
  Contact,
  AppFeatures,
  CategoryPage,
  ProductPage,
  Login,
  ForgotPassword,
  AuthContinue,
  SsoCallback,
  Register,
  RegisterBusiness,
  Account,
  Compare,
  CartPage,
  CheckoutPage,
  WishlistPage,
  TrackOrder,
  BookRepair,
  TradeIn,
  DeviceDiagnostics,
  WooStore,
  ModelCatalogPage,
  ShopGroupPage,
  AdminLane,
  AdminOverview,
  AdminOrders,
  AdminImageFinder,
  AdminImageRights,
  LegalPage,
  WholesalePage,
  FaqPage,
  prefetchCommonShopRoutes,
  prefetchPath,
} from "@/lib/route-pages";
import { brandModelRedirectPath } from "@/lib/model-route-params";

const queryClient = new QueryClient();

function RouteFallback() {
  return <div className="min-h-[40vh] animate-pulse bg-[#F4F6F8]" aria-hidden />;
}

function LazyLayout({ children }: { children: ReactNode }) {
  return (
    <Layout>
      <Suspense fallback={<RouteFallback />}>{children}</Suspense>
    </Layout>
  );
}

function AdminLazyLayout({ children }: { children: ReactNode }) {
  return (
    <Layout variant="admin">
      <Suspense fallback={<RouteFallback />}>{children}</Suspense>
    </Layout>
  );
}

function Router() {
  return (
    <Switch>
      <Route path="/search">
        <LazyLayout><SearchPage /></LazyLayout>
      </Route>
      <Route path="/">
        <Layout><Home /></Layout>
      </Route>
      <Route path="/accessories">
        <LazyLayout><Accessories /></LazyLayout>
      </Route>
      <Route path="/smartphone">
        <LazyLayout><Smartphones /></LazyLayout>
      </Route>
      <Route path="/phones">
        <LazyLayout><Smartphones /></LazyLayout>
      </Route>
      <Route path="/tablets">
        <LazyLayout><Smartphones /></LazyLayout>
      </Route>
      <Route path="/smartphones">
        <LazyLayout><Smartphones /></LazyLayout>
      </Route>
      <Route path="/cards">
        <LazyLayout><Cards /></LazyLayout>
      </Route>
      <Route path="/tools">
        <LazyLayout><Tools /></LazyLayout>
      </Route>
      <Route path="/new">
        <LazyLayout><NewArrivals /></LazyLayout>
      </Route>
      <Route path="/new-arrivals">
        <Redirect to="/new" />
      </Route>
      <Route path="/multi-brand">
        <LazyLayout><MultiBrand /></LazyLayout>
      </Route>
      {/* Nested brand/model must be registered before /brand/:slug */}
      <Route path="/brand/:brand/:model">
        {(params) => (
          <Redirect to={brandModelRedirectPath(params.brand || "", params.model || "")} />
        )}
      </Route>
      <Route path="/brand/:slug">
        <LazyLayout><BrandPage /></LazyLayout>
      </Route>
      <Route path="/contact">
        <LazyLayout><Contact /></LazyLayout>
      </Route>
      <Route path="/faq">
        <LazyLayout><FaqPage /></LazyLayout>
      </Route>
      <Route path="/b2b">
        <LazyLayout><WholesalePage /></LazyLayout>
      </Route>
      <Route path="/wholesale">
        <LazyLayout><WholesalePage /></LazyLayout>
      </Route>
      <Route path="/terms-and-conditions">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/cookie-policy">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/cookies">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/warranty">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/legal-information">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/legal">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/complaints">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/adr">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/b2b-terms">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/returns">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/terms-conditions">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/terms">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/privacy-policy">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/privacy-policy-and-data-protection">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/privacy">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/refund-return-policy">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/refunds">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/shipping-policy">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/shipping">
        <LazyLayout><LegalPage /></LazyLayout>
      </Route>
      <Route path="/app">
        <LazyLayout><AppFeatures /></LazyLayout>
      </Route>
      <Route path="/login">
        <LazyLayout><Login /></LazyLayout>
      </Route>
      <Route path="/forgot-password">
        <LazyLayout><ForgotPassword /></LazyLayout>
      </Route>
      <Route path="/auth/continue">
        <LazyLayout><AuthContinue /></LazyLayout>
      </Route>
      <Route path="/sso-callback">
        <LazyLayout><SsoCallback /></LazyLayout>
      </Route>
      <Route path="/register/business">
        <LazyLayout><RegisterBusiness /></LazyLayout>
      </Route>
      <Route path="/register">
        <LazyLayout><Register /></LazyLayout>
      </Route>
      <Route path="/account">
        <LazyLayout><Account /></LazyLayout>
      </Route>
      <Route path="/compare">
        <LazyLayout><Compare /></LazyLayout>
      </Route>
      <Route path="/cart">
        <LazyLayout><CartPage /></LazyLayout>
      </Route>
      <Route path="/checkout">
        <LazyLayout><CheckoutPage /></LazyLayout>
      </Route>
      <Route path="/wishlist">
        <LazyLayout><WishlistPage /></LazyLayout>
      </Route>
      <Route path="/track">
        <LazyLayout><TrackOrder /></LazyLayout>
      </Route>
      <Route path="/book-repair">
        <LazyLayout><BookRepair /></LazyLayout>
      </Route>
      <Route path="/trade-in">
        <LazyLayout><TradeIn /></LazyLayout>
      </Route>
      <Route path="/diagnostics">
        <LazyLayout><DeviceDiagnostics /></LazyLayout>
      </Route>
      <Route path="/store">
        <LazyLayout><WooStore /></LazyLayout>
      </Route>
      <Route path="/group/:group">
        <LazyLayout><ShopGroupPage /></LazyLayout>
      </Route>
      <Route path="/model/:brand/:family/:model">
        <LazyLayout><ModelCatalogPage /></LazyLayout>
      </Route>
      <Route path="/model/:brand/:model">
        <LazyLayout><ModelCatalogPage /></LazyLayout>
      </Route>
      <Route path="/category/:slug">
        <LazyLayout><CategoryPage /></LazyLayout>
      </Route>
      <Route path="/product/cat/:slug/:id">
        <LazyLayout><ProductPage /></LazyLayout>
      </Route>
      <Route path="/product/:scope/:id">
        <LazyLayout><ProductPage /></LazyLayout>
      </Route>
      <Route path="/admin/pricing">
        <Redirect to="/admin/b2b?view=products" />
      </Route>
      <Route path="/admin/wholesale">
        <Redirect to="/admin/b2b?view=customers" />
      </Route>
      <Route path="/admin/customers">
        <Redirect to="/admin/b2b?view=customers" />
      </Route>
      <Route path="/admin/products">
        <Redirect to="/admin/b2b" />
      </Route>
      <Route path="/admin/b2b">
        <AdminLazyLayout>
          <AdminGate>
            <AdminLane channel="b2b" />
          </AdminGate>
        </AdminLazyLayout>
      </Route>
      <Route path="/admin/b2c">
        <AdminLazyLayout>
          <AdminGate>
            <AdminLane channel="b2c" />
          </AdminGate>
        </AdminLazyLayout>
      </Route>
      <Route path="/admin/catalog">
        <Redirect to="/admin/b2b" />
      </Route>
      <Route path="/admin/orders">
        <AdminLazyLayout>
          <AdminGate>
            <AdminOrders />
          </AdminGate>
        </AdminLazyLayout>
      </Route>
      <Route path="/admin/image-finder">
        <AdminLazyLayout>
          <AdminGate>
            <AdminImageFinder />
          </AdminGate>
        </AdminLazyLayout>
      </Route>
      <Route path="/admin/image-rights">
        <AdminLazyLayout>
          <AdminGate>
            <AdminImageRights />
          </AdminGate>
        </AdminLazyLayout>
      </Route>
      <Route path="/admin">
        <AdminLazyLayout>
          <AdminGate>
            <AdminOverview />
          </AdminGate>
        </AdminLazyLayout>
      </Route>
      <Route>
        <Layout><NotFound /></Layout>
      </Route>
    </Switch>
  );
}

function AppShell() {
  return (
    <ThemeProvider>
      <LanguageProvider>
        <AuthProvider>
          <ProfileLanguageSync />
          <RecentlyViewedProvider>
            <BrowseBehaviorProvider>
            <CompareProvider>
              <WishlistProvider>
              <CartProvider>
                <QueryClientProvider client={queryClient}>
                  <ProductCatalogProvider>
                    <CustomerPricingProvider>
                    <TooltipProvider>
                      <WouterRouter base={import.meta.env.BASE_URL.replace(/\/$/, "")}>
                        <ScrollToTop />
                        <Router />
                      </WouterRouter>
                      <Toaster />
                    </TooltipProvider>
                    </CustomerPricingProvider>
                  </ProductCatalogProvider>
                </QueryClientProvider>
              </CartProvider>
              </WishlistProvider>
            </CompareProvider>
            </BrowseBehaviorProvider>
          </RecentlyViewedProvider>
        </AuthProvider>
      </LanguageProvider>
    </ThemeProvider>
  );
}

function App() {
  useEffect(() => {
    const warm = () => prefetchCommonShopRoutes();
    const idle = window.requestIdleCallback?.(warm, { timeout: 1200 });
    const timer = window.setTimeout(warm, 800);
    const onPointer = (event: Event) => {
      const target = event.target as HTMLElement | null;
      const href = target?.closest?.("a")?.getAttribute("href");
      if (href && href.startsWith("/")) prefetchPath(href);
    };
    document.addEventListener("pointerover", onPointer, { passive: true });
    return () => {
      if (idle != null) window.cancelIdleCallback?.(idle);
      window.clearTimeout(timer);
      document.removeEventListener("pointerover", onPointer);
    };
  }, []);

  return (
    <SiteLockGate>
      <AppShell />
    </SiteLockGate>
  );
}

export default App;
