/** Persist B2B/B2C intent across Clerk OAuth redirects until clerk-sync runs. */

export type SignupAccountType = "b2c" | "b2b";

const STORAGE_KEY = "samphone-signup-account-type";

function normalize(raw: string | null | undefined): SignupAccountType | null {
  const v = (raw || "").trim().toLowerCase();
  if (v === "b2b" || v === "business") return "b2b";
  if (v === "b2c" || v === "personal") return "b2c";
  return null;
}

export function setSignupAccountIntent(accountType: SignupAccountType): void {
  if (typeof sessionStorage === "undefined") return;
  try {
    sessionStorage.setItem(STORAGE_KEY, accountType);
  } catch {
    /* ignore */
  }
}

export function peekSignupAccountIntent(): SignupAccountType | null {
  if (typeof sessionStorage === "undefined") return null;
  try {
    return normalize(sessionStorage.getItem(STORAGE_KEY));
  } catch {
    return null;
  }
}

/** Read and clear — call after a successful clerk-sync so the next signup starts clean. */
export function takeSignupAccountIntent(): SignupAccountType | null {
  const value = peekSignupAccountIntent();
  if (typeof sessionStorage === "undefined") return value;
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    /* ignore */
  }
  return value;
}

/** Parse `account_type` / `accountType` from a location search string. */
export function accountTypeFromSearch(search: string): SignupAccountType | null {
  const q = search.startsWith("?") ? search.slice(1) : search;
  const params = new URLSearchParams(q);
  return normalize(params.get("account_type") || params.get("accountType"));
}
