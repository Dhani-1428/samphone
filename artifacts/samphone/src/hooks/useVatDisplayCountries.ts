import { useMemo } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { loadAccountData } from "@/lib/account-store";
import { shippingCountryName } from "@/components/RegisterAuthExtras";

/** Account country + saved delivery address country for VAT shelf rules. */
export function useVatDisplayCountries(deliveryOverride?: string | null) {
  const { user } = useAuth();

  return useMemo(() => {
    const accountCountry = user?.country ? shippingCountryName(user.country) : null;
    let deliveryCountry = deliveryOverride ? shippingCountryName(deliveryOverride) : null;
    if (!deliveryCountry && user?.email) {
      try {
        const saved = loadAccountData(user.email);
        deliveryCountry = saved.address?.country
          ? shippingCountryName(saved.address.country)
          : null;
      } catch {
        deliveryCountry = null;
      }
    }
    if (!deliveryCountry) deliveryCountry = accountCountry;
    return { accountCountry, deliveryCountry };
  }, [user?.country, user?.email, deliveryOverride]);
}
