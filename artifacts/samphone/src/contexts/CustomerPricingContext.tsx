import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import {
  resolveCustomerPrice,
  type ResolvedPriceApiResponse,
} from "@/lib/pricing-api";
import type { WooProduct } from "@/lib/woocommerce";
import { eurosToCents } from "@/lib/pricing-api";
import {
  catalogBaseUnitPrice,
  catalogUnitPrice,
  formatEuroTight,
  personalDiscountPercent,
} from "@/lib/customer-price";
import { toDisplayedCatalogPrice } from "@/lib/vat-display";
import { useVatDisplayCountries } from "@/hooks/useVatDisplayCountries";

interface CustomerPricingContextValue {
  enabled: boolean;
  customerId: string | null;
  resolveForProduct: (
    product: WooProduct,
    quantity?: number,
  ) => Promise<ResolvedPriceApiResponse | null>;
  invalidate: () => void;
}

const CustomerPricingContext = createContext<CustomerPricingContextValue | null>(null);

export function CustomerPricingProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const qc = useQueryClient();

  const enabled = Boolean(user?.email);

  const resolveForProduct = useCallback(
    async (product: WooProduct, quantity = 1) => {
      if (!user?.email) return null;
      const display = catalogUnitPrice(product, user);
      const basePriceCents = eurosToCents(display);
      const categoryIds = product.categories?.map((c) => c.slug) ?? [];

      return resolveCustomerPrice({
        customerEmail: user.email,
        wooProductId: product.id,
        basePriceCents,
        categoryIds,
        quantity,
      });
    },
    [user],
  );

  const invalidate = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ["customer-pricing"] });
  }, [qc]);

  const value = useMemo(
    () => ({
      enabled,
      customerId: null,
      resolveForProduct,
      invalidate,
    }),
    [enabled, resolveForProduct, invalidate],
  );

  return (
    <CustomerPricingContext.Provider value={value}>{children}</CustomerPricingContext.Provider>
  );
}

export function useCustomerPricing() {
  const ctx = useContext(CustomerPricingContext);
  if (!ctx) {
    throw new Error("useCustomerPricing must be used within CustomerPricingProvider");
  }
  return ctx;
}

/** Cached personalized price for a Woo product (storefront cards, PDP, cart). */
export function useCustomerProductPrice(product: WooProduct | null, quantity = 1, active = true) {
  const { user } = useAuth();
  const { resolveForProduct, enabled } = useCustomerPricing();
  const { accountCountry, deliveryCountry } = useVatDisplayCountries();

  const catalogCents = useMemo(() => {
    if (!product) return 0;
    const gross = catalogUnitPrice(product, user);
    const shown = toDisplayedCatalogPrice(gross, product, { accountCountry, deliveryCountry });
    return eurosToCents(shown);
  }, [product, user, accountCountry, deliveryCountry]);

  const baseCatalogCents = useMemo(() => {
    if (!product) return 0;
    const gross = catalogBaseUnitPrice(product, user);
    const shown = toDisplayedCatalogPrice(gross, product, { accountCountry, deliveryCountry });
    return eurosToCents(shown);
  }, [product, user, accountCountry, deliveryCountry]);

  const discountPercent = useMemo(
    () => (product ? personalDiscountPercent(product, user) : null),
    [product, user],
  );

  const query = useQuery({
    queryKey: [
      "customer-pricing",
      user?.email,
      user?.isWholesale,
      user?.wholesaleStatus,
      user?.accountDiscountPercent,
      user?.personalPricing?.length,
      product?.id,
      catalogCents,
      quantity,
      accountCountry,
      deliveryCountry,
    ],
    enabled: active && enabled && product != null && catalogCents > 0,
    staleTime: 60_000,
    queryFn: async () => {
      if (!product) return null;
      return resolveForProduct(product, quantity);
    },
  });

  const personalized = query.data;
  const rawPersonalizedCents = personalized?.displayPriceCents;
  const displayCents = useMemo(() => {
    if (rawPersonalizedCents != null && product) {
      const shown = toDisplayedCatalogPrice(rawPersonalizedCents / 100, product, {
        accountCountry,
        deliveryCountry,
      });
      return eurosToCents(shown);
    }
    return catalogCents;
  }, [rawPersonalizedCents, product, accountCountry, deliveryCountry, catalogCents]);
  const hasCustomPrice =
    (personalized != null && personalized.resolved.source !== "catalog") ||
    (discountPercent != null && discountPercent > 0) ||
    (baseCatalogCents > 0 && displayCents > 0 && displayCents < baseCatalogCents);

  return {
    loading: query.isLoading,
    displayCents,
    displayFormatted:
      catalogCents <= 0 && !personalized ? "" : formatEuroTight(displayCents / 100),
    hasCustomPrice,
    discountPercent:
      discountPercent ??
      (hasCustomPrice && baseCatalogCents > displayCents
        ? Math.round(((baseCatalogCents - displayCents) / baseCatalogCents) * 100)
        : null),
    baseFormatted:
      hasCustomPrice && baseCatalogCents > displayCents
        ? formatEuroTight(baseCatalogCents / 100)
        : null,
    source: personalized?.resolved.source ?? (hasCustomPrice ? "personal_discount" : "catalog"),
    catalogCents,
  };
}
