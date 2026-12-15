import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { emailFromApiJwt, getStoredApiJwt, isClerkSessionJwt, setStoredApiJwt } from "@/config/samphone";
import {
  clearCloudMeCache,
  clearModelCatalogCaches,
  fetchCloudMe,
  revokeApiSession,
  type CloudProfile,
  type ServerLogoutResult,
} from "@/lib/samphone-cloud";
import type { PersonalPricingRule } from "@/lib/customer-price";
import { setLiveAuthUser, STORE_ADMIN_EMAIL } from "@/lib/admin-access";
import { signOutClerkSession } from "@/lib/session-signout";
import { WooCommerceFetchError } from "@/lib/woocommerce";

const STORAGE_KEY = "samphone-auth-user";

export interface AuthUser {
  email: string;
  name: string;
  token?: string;
  role?: string;
  isWholesale?: boolean;
  wholesaleStatus?: string;
  accountType?: string;
  accountDiscountPercent?: number;
  phone?: string;
  businessName?: string;
  vatNumber?: string;
  companyAddress?: string;
  businessType?: string;
  address?: string;
  city?: string;
  postalCode?: string;
  country?: string;
  language?: string;
  rejectionReason?: string;
  personalPricing?: PersonalPricingRule[];
}

function provisionalUserFromJwt(token: string | null): AuthUser | null {
  const email = emailFromApiJwt(token);
  if (!email || !token) return null;
  return {
    email,
    name: email.split("@")[0] || email,
    token,
  };
}

interface AuthContextValue {
  user: AuthUser | null;
  login: (user: AuthUser) => void;
  /**
   * Revoke server JWT (best-effort), clear local session, then Clerk sign-out.
   * `serverRevoked` is true only when the API confirmed logout or no JWT existed.
   */
  logout: () => Promise<ServerLogoutResult>;
  /** Drop app JWT/local user without signing out Clerk (session handoff). */
  clearAppSession: () => void;
  /**
   * Revoke server JWT then clear local app session (no Clerk sign-out).
   * Used when Clerk already signed out.
   */
  revokeAndClearAppSession: () => Promise<ServerLogoutResult>;
  isAuthenticated: boolean;
  /** True after the first /auth/me refresh attempt (or immediately when logged out). */
  authReady: boolean;
  refreshProfile: () => Promise<void>;
}

function profileFields(src: Partial<AuthUser> | CloudProfile | null | undefined): Omit<AuthUser, "email" | "name" | "token"> {
  if (!src) return {};
  return {
    role: src.role,
    isWholesale: src.isWholesale,
    wholesaleStatus: src.wholesaleStatus,
    accountType: src.accountType,
    accountDiscountPercent: src.accountDiscountPercent,
    phone: src.phone,
    businessName: src.businessName,
    vatNumber: src.vatNumber,
    companyAddress: src.companyAddress,
    businessType: src.businessType,
    address: src.address,
    city: src.city,
    postalCode: src.postalCode,
    country: src.country,
    language: src.language,
    rejectionReason: src.rejectionReason,
    personalPricing: src.personalPricing,
  };
}

function readStoredUser(): AuthUser | null {
  const token = getStoredApiJwt();
  if (!token) {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
    return null;
  }
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as AuthUser;
      if (parsed?.email && typeof parsed.email === "string") {
        const email = parsed.email;
        const role =
          email.trim().toLowerCase() === STORE_ADMIN_EMAIL && (parsed.role || "").trim().toLowerCase() === "admin"
            ? "admin"
            : (parsed.role || "").trim().toLowerCase() === "admin"
              ? undefined
              : parsed.role;
        return {
          email,
          name: typeof parsed.name === "string" ? parsed.name : email.split("@")[0],
          token,
          ...profileFields({ ...parsed, role }),
        };
      }
    }
  } catch {
    /* ignore */
  }
  // JWT present but profile blob missing — still treat as signed in for cart/checkout.
  return provisionalUserFromJwt(token);
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(() => readStoredUser());
  const [authReady, setAuthReady] = useState(() => !getStoredApiJwt());
  setLiveAuthUser(user);

  const login = useCallback((next: AuthUser) => {
    const safeToken = next.token && !isClerkSessionJwt(next.token) ? next.token : undefined;
    const email = String(next?.email || "").trim();
    if (!email) return;
    const role =
      email.trim().toLowerCase() === STORE_ADMIN_EMAIL && (next.role || "").trim().toLowerCase() === "admin"
        ? "admin"
        : (next.role || "").trim().toLowerCase() === "admin"
          ? undefined
          : next.role;
    setAuthReady(true);
    const displayName = String(next?.name ?? "").trim() || email.split("@")[0] || email;
    const normalized: AuthUser = {
      email,
      name: displayName,
      token: safeToken,
      ...profileFields({ ...next, role }),
    };
    setUser((prev) => {
      const merged: AuthUser = { ...normalized };
      // Partial session updates (e.g. Clerk sync) must not wipe VAT country / language.
      if (!(merged.country || "").trim() && (prev?.country || "").trim()) {
        merged.country = prev!.country;
      }
      if (!(merged.language || "").trim() && (prev?.language || "").trim()) {
        merged.language = prev!.language;
      }
      const prevStatus = (prev?.wholesaleStatus || "").trim().toLowerCase();
      const nextStatus = (merged.wholesaleStatus || "").trim().toLowerCase();
      if (nextStatus === "approved" && prevStatus !== "approved") {
        clearModelCatalogCaches();
        try {
          window.dispatchEvent(new Event("samphone-pricing-audience-changed"));
        } catch {
          /* ignore */
        }
      }
      const { token: _tok, ...storedMerged } = merged;
      localStorage.setItem(STORAGE_KEY, JSON.stringify(storedMerged));
      return merged;
    });
    setStoredApiJwt(normalized.token ?? null);
  }, []);

  const clearAppSession = useCallback(() => {
    setUser(null);
    localStorage.removeItem(STORAGE_KEY);
    setStoredApiJwt(null);
    clearCloudMeCache();
    clearModelCatalogCaches();
  }, []);

  const revokeAndClearAppSession = useCallback(async (): Promise<ServerLogoutResult> => {
    // Call API while JWT is still in sessionStorage, then clear locally either way.
    const result = await revokeApiSession();
    clearAppSession();
    return result;
  }, [clearAppSession]);

  const logout = useCallback(async (): Promise<ServerLogoutResult> => {
    const result = await revokeAndClearAppSession();
    void signOutClerkSession();
    return result;
  }, [revokeAndClearAppSession]);

  const refreshProfile = useCallback(async () => {
    const token = getStoredApiJwt();
    if (!token) {
      setAuthReady(true);
      return;
    }
    clearCloudMeCache();
    try {
      const me = await fetchCloudMe({ force: true });
      if (!me?.email) {
        // Keep JWT session usable for cart even if /auth/me is briefly empty.
        setUser((prev) => prev ?? provisionalUserFromJwt(token));
        return;
      }
      setUser((prev) => {
        const email = me.email.trim();
        const role =
          email.toLowerCase() === STORE_ADMIN_EMAIL && (me.role || "").trim().toLowerCase() === "admin"
            ? "admin"
            : (me.role || "").trim().toLowerCase() === "admin"
              ? undefined
              : me.role;
        const next: AuthUser = {
          email,
          name: me.name || prev?.name || email.split("@")[0],
          token: prev?.token ?? token,
          ...profileFields({ ...me, role }),
        };
        const prevStatus = (prev?.wholesaleStatus || "").trim().toLowerCase();
        const nextStatus = (next.wholesaleStatus || "").trim().toLowerCase();
        // Pending→approved (or any non-approved→approved): drop retail-stripped catalogs
        // so the next product fetch returns wholesale fields.
        if (nextStatus === "approved" && prevStatus !== "approved") {
          clearModelCatalogCaches();
          try {
            window.dispatchEvent(new Event("samphone-pricing-audience-changed"));
          } catch {
            /* ignore */
          }
        }
        const { token: _t, ...stored } = next;
        localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
        return next;
      });
    } catch (e) {
      // Expired / revoked JWT — drop session so model catalogs stay public.
      if (e instanceof WooCommerceFetchError && (e.status === 401 || e.status === 403)) {
        clearAppSession();
      } else {
        // Transient API/DB errors must not kick shoppers out of cart/checkout.
        setUser((prev) => prev ?? provisionalUserFromJwt(token));
      }
    } finally {
      setAuthReady(true);
    }
  }, [clearAppSession]);

  const didRefresh = useRef(false);
  useEffect(() => {
    if (didRefresh.current) return;
    if (!getStoredApiJwt()) {
      setAuthReady(true);
      return;
    }
    didRefresh.current = true;
    void refreshProfile();
  }, [refreshProfile]);

  // After admin approves B2B, refresh wholesale flags when the shop tab is focused again.
  useEffect(() => {
    const onFocus = () => {
      if (!getStoredApiJwt()) return;
      void refreshProfile();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") onFocus();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refreshProfile]);

  const value = useMemo(
    () => ({
      user,
      login,
      logout,
      clearAppSession,
      revokeAndClearAppSession,
      isAuthenticated: user !== null,
      authReady,
      refreshProfile,
    }),
    [user, login, logout, clearAppSession, revokeAndClearAppSession, authReady, refreshProfile],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
