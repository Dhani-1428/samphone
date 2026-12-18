import { useEffect, useRef } from "react";
import { useAuth as useClerkAuth, useClerk, useUser } from "@clerk/clerk-react";
import { useAuth } from "@/contexts/AuthContext";
import { STORE_EMAIL } from "@/config/samphone";
import { clerkSync } from "@/lib/samphone-cloud";
import { registerClerkSessionToken, registerClerkSignOut } from "@/lib/session-signout";
import {
  accountTypeFromSearch,
  peekSignupAccountIntent,
  takeSignupAccountIntent,
  type SignupAccountType,
} from "@/lib/signup-intent";

function resolveAccountType(meta: Record<string, unknown>): SignupAccountType | undefined {
  const fromMeta =
    (typeof meta.accountType === "string" && meta.accountType) ||
    (typeof meta.account_type === "string" && meta.account_type) ||
    "";
  const metaNorm = fromMeta.trim().toLowerCase();
  const fromUrl =
    typeof window !== "undefined" ? accountTypeFromSearch(window.location.search) : null;
  const fromStore = peekSignupAccountIntent();

  // Prefer explicit B2B from any source so business sign-up is never lost /
  // demoted to personal B2C before Samphone approval.
  if (metaNorm === "b2b" || fromUrl === "b2b" || fromStore === "b2b") return "b2b";
  // Only force B2C when signup intent is explicitly personal — never invent it.
  if (fromUrl === "b2c" || fromStore === "b2c") return "b2c";
  if (metaNorm === "b2c") return "b2c";
  return undefined;
}

/** Keeps Clerk session and the Samphone FastAPI JWT in sync (B2B/B2C + pricing). */
export default function ClerkCloudBridge() {
  const { isSignedIn, isLoaded, getToken } = useClerkAuth();
  const { user } = useUser();
  const { signOut } = useClerk();
  const { login, revokeAndClearAppSession, user: appUser } = useAuth();
  const lastToken = useRef<string | null>(null);
  const lastAccountKey = useRef<string | null>(null);
  const wasClerkSignedIn = useRef(false);
  const appUserRef = useRef(appUser);
  appUserRef.current = appUser;

  useEffect(() => {
    registerClerkSignOut(async () => {
      lastToken.current = null;
      lastAccountKey.current = null;
      wasClerkSignedIn.current = false;
      await signOut({ redirectUrl: "/" });
    });
    registerClerkSessionToken(async () => {
      try {
        return (await getToken()) || null;
      } catch {
        return null;
      }
    });
    return () => {
      registerClerkSignOut(null);
      registerClerkSessionToken(null);
    };
  }, [signOut, getToken]);

  // Only clear the app JWT when Clerk actually signs out — never wipe password
  // logins just because there is no active Clerk session.
  useEffect(() => {
    if (!isLoaded) return;
    if (isSignedIn) {
      wasClerkSignedIn.current = true;
      return;
    }
    if (!wasClerkSignedIn.current) return;
    wasClerkSignedIn.current = false;
    const email = (appUser?.email || "").trim().toLowerCase();
    const role = (appUser?.role || "").trim().toLowerCase();
    const passwordAdmin = email === STORE_EMAIL.toLowerCase() && role === "admin";
    // Clerk already signed out — revoke FastAPI JWT then clear local (no Clerk signOut loop).
    if (appUser && !passwordAdmin) void revokeAndClearAppSession();
  }, [isLoaded, isSignedIn, appUser, revokeAndClearAppSession]);

  useEffect(() => {
    if (!isSignedIn) {
      lastToken.current = null;
      lastAccountKey.current = null;
      return;
    }
    let cancelled = false;
    void (async () => {
      const token = await getToken();
      if (cancelled || !token || token.length < 20) return;

      const meta = (user?.unsafeMetadata ?? {}) as Record<string, unknown>;
      const accountType = resolveAccountType(meta);
      const syncKey = `${token.slice(0, 24)}:${accountType || ""}`;
      if (syncKey === lastAccountKey.current && token === lastToken.current) return;
      lastToken.current = token;
      lastAccountKey.current = syncKey;

      try {
        const current = appUserRef.current;
        const clerkEmail =
          user?.primaryEmailAddress?.emailAddress?.trim().toLowerCase() ||
          user?.emailAddresses?.find((row) => row.emailAddress)?.emailAddress?.trim().toLowerCase() ||
          "";
        const clerkPhone =
          user?.primaryPhoneNumber?.phoneNumber ||
          user?.phoneNumbers?.find((row) => row.phoneNumber)?.phoneNumber ||
          "";
        const currentEmail = (current?.email || "").trim().toLowerCase();
        const clerkIsStoreAdmin = clerkEmail === STORE_EMAIL.toLowerCase();
        const currentIsPasswordAdmin =
          currentEmail === STORE_EMAIL.toLowerCase() &&
          (current?.role || "").trim().toLowerCase() === "admin" &&
          Boolean(current?.token);

        // Keep the password-admin JWT; drop a leftover shopper Clerk session.
        if (currentIsPasswordAdmin) {
          if (!clerkIsStoreAdmin) {
            lastToken.current = null;
            lastAccountKey.current = null;
            void signOut({ redirectUrl: "/admin" }).catch(() => null);
          }
          return;
        }

        // Different Clerk shopper must never keep a leftover JWT — revoke then clear.
        if (clerkEmail && currentEmail && clerkEmail !== currentEmail) {
          await revokeAndClearAppSession();
        }

        const result = await clerkSync(token, {
          name: user?.fullName || user?.firstName || undefined,
          email: clerkEmail || undefined,
          account_type: accountType,
          phone: clerkPhone || user?.primaryPhoneNumber?.phoneNumber,
          business_name: typeof meta.businessName === "string" ? meta.businessName : undefined,
          vat_number: typeof meta.vatNumber === "string" ? meta.vatNumber : undefined,
          business_type: typeof meta.businessType === "string" ? meta.businessType : undefined,
        });
        takeSignupAccountIntent();
        if (cancelled) return;

        const after = appUserRef.current;
        const sameSession =
          after?.email === result.email &&
          after?.role === result.role &&
          (after?.token ?? "") === (result.token ?? "") &&
          (after?.accountType || "") === (result.accountType || "") &&
          (after?.wholesaleStatus || "") === (result.wholesaleStatus || "") &&
          Boolean(after?.isWholesale) === Boolean(result.isWholesale);
        if (sameSession) return;

        try {
          sessionStorage.removeItem("samphone-clerk-sync-error");
        } catch {
          /* ignore */
        }
        login({
          email: result.email,
          name: result.name,
          token: result.token ?? undefined,
          isWholesale: result.isWholesale,
          wholesaleStatus: result.wholesaleStatus,
          accountType: result.accountType || accountType,
          accountDiscountPercent: result.accountDiscountPercent,
          phone: result.phone,
          role: result.role,
          businessName: result.businessName,
          vatNumber: result.vatNumber,
          companyAddress: result.companyAddress,
          businessType: result.businessType,
          address: result.address,
          city: result.city,
          postalCode: result.postalCode,
          // Required for Spain/EU VAT shelf (−23%); omitting wiped account country after Clerk sync.
          country: result.country || current?.country,
          language: result.language,
          rejectionReason: result.rejectionReason,
          personalPricing: result.personalPricing,
        });
      } catch (err) {
        lastToken.current = null;
        lastAccountKey.current = null;
        try {
          const message =
            err instanceof Error && err.message.trim()
              ? err.message.trim()
              : "Could not finish sign-in. Please try again.";
          sessionStorage.setItem("samphone-clerk-sync-error", message);
        } catch {
          /* ignore */
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isSignedIn, getToken, login, revokeAndClearAppSession, signOut, user]);

  return null;
}
