import { STORE_EMAIL } from "@/config/samphone";
import { safeRedirectPath } from "@/lib/safeRedirect";

export const ADMIN_HOME = "/admin";
export const STORE_ADMIN_EMAIL = STORE_EMAIL.trim().toLowerCase();

type LiveAuth = { email?: string | null; role?: string | null };

/** Set from AuthProvider. Logged-out visitors stay null, so admin UI cannot leak. */
let liveUser: LiveAuth | null = null;

export function setLiveAuthUser(user: LiveAuth | null) {
  liveUser = user;
}

/** Store admin inbox. Role admin preferred; empty role still counts right after login sync. */
export function isAdminUser(user?: { email?: string | null; role?: string | null } | null): boolean {
  const email = (user?.email || "").trim().toLowerCase();
  const role = (user?.role || "").trim().toLowerCase();
  return email === STORE_ADMIN_EMAIL && (role === "admin" || role === "");
}

export function isStoreAdminSession(): boolean {
  return isAdminUser(liveUser);
}

/**
 * Prefer isAdminUser(user). Role-only checks still require the live admin email
 * so a forged `role: admin` JWT claim cannot unlock admin stock tools alone.
 */
export function isAdminRole(role?: string | null): boolean {
  return isAdminUser({ email: liveUser?.email, role: role ?? liveUser?.role });
}

const TEMPORARY_CLERK_B2C_EMAILS = new Set([
  "jagtar5510singh@gmail.com",
  "sts499340@gmail.com",
]);
const TEMPORARY_CLERK_B2C_PHONES = ["351920197514", "351920306889", "351920627617"];

function isTemporaryClerkB2c(user?: { email?: string; phone?: string } | null): boolean {
  const email = (user?.email || "").trim().toLowerCase();
  if (TEMPORARY_CLERK_B2C_EMAILS.has(email)) return true;
  const digits = (user?.phone || "").replace(/\D/g, "");
  if (!digits) return false;
  return TEMPORARY_CLERK_B2C_PHONES.some(
    (p) => digits === p || digits.endsWith(p.slice(-9)) || p.endsWith(digits.slice(-9)),
  );
}

/**
 * B2C / B2B classification for UI only.
 * Trust authenticated API fields (`accountType`, wholesale flags).
 */
export function isB2bAccount(user?: {
  accountType?: string;
  businessName?: string;
  vatNumber?: string;
  wholesaleStatus?: string;
  isWholesaleRole?: boolean;
  isWholesale?: boolean;
  source?: string;
  email?: string;
  phone?: string;
} | null): boolean {
  if (!user) return false;
  if (isTemporaryClerkB2c(user)) return false;
  const account = (user.accountType || "").trim().toLowerCase();
  const business = Boolean((user.businessName || "").trim() || (user.vatNumber || "").trim());
  const status = (user.wholesaleStatus || "").trim().toLowerCase();
  if (user.isWholesaleRole || user.isWholesale) return true;
  if (account === "b2b") return true;
  if (business) return true;
  if (status === "approved" || status === "rejected" || status === "suspended") return true;
  if (status === "pending" && (account === "b2b" || business)) return true;
  return false;
}

/** Clerk personal signup only. Unapproved / suspended B2B never counts as B2C. */
export function isB2cAccount(user?: Parameters<typeof isB2bAccount>[0]): boolean {
  if (!user) return false;
  if (isTemporaryClerkB2c(user)) return true;
  if (isB2bAccount(user)) return false;
  const account = (user.accountType || "b2c").trim().toLowerCase();
  return account !== "b2b";
}

/** True when a B2B row still needs the admin Approve action. */
export function needsWholesaleApproval(user?: {
  accountType?: string;
  businessName?: string;
  vatNumber?: string;
  wholesaleStatus?: string;
  isWholesale?: boolean;
  isWholesaleRole?: boolean;
  email?: string;
  phone?: string;
} | null): boolean {
  if (!user || !isB2bAccount(user)) return false;
  if (user.isWholesale) return false;
  const status = (user.wholesaleStatus || "").trim().toLowerCase();
  if (status === "approved" || status === "suspended" || status === "rejected") return false;
  // Explicit pending, or B2B with missing status (formatStatus shows "pending" but button was hidden).
  return status === "pending" || !status;
}

/** After a normal store login, admins land on the admin panel. */
export function postLoginPath(role: string | undefined, next: string, email?: string | null): string {
  const dest = safeRedirectPath(next, "/");
  if (!isAdminUser({ email: email ?? liveUser?.email, role })) return dest;
  if (dest === "/admin" || dest.startsWith("/admin/")) return dest;
  return ADMIN_HOME;
}
