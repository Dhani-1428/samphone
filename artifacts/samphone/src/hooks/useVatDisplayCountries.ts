import { useMemo } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { shippingCountryName } from "@/components/RegisterAuthExtras";

/**
 * Read saved delivery country without importing `@/lib/account-store`.
 * That module is forced into the `account` Vite chunk; pulling it into
 * CustomerPricingContext (main graph) caused /account chunk cycles and the
 * "This page could not be shown" boundary.
 */
function readSavedDeliveryCountry(email: string): string | null {
  try {
    const key = `samphone-account:${email.toLowerCase()}`;
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { address?: { country?: string } };
    const country = parsed?.address?.country;
    return typeof country === "string" && country.trim() ? country : null;
  } catch {
    return null;
  }
}

/** Account country + saved delivery address country for VAT shelf rules. */
export function useVatDisplayCountries(deliveryOverride?: string | null) {
  const { user } = useAuth();

  return useMemo(() => {
    const accountCountry = user?.country ? shippingCountryName(user.country) : null;
    let deliveryCountry = deliveryOverride ? shippingCountryName(deliveryOverride) : null;
    if (!deliveryCountry && user?.email) {
      const saved = readSavedDeliveryCountry(user.email);
      deliveryCountry = saved ? shippingCountryName(saved) : null;
    }
    if (!deliveryCountry) deliveryCountry = accountCountry;
    return { accountCountry, deliveryCountry };
  }, [user?.country, user?.email, deliveryOverride]);
}
