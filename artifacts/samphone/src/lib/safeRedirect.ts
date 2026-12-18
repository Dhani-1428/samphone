/** Allow only same-origin relative paths after login */
export function safeRedirectPath(next: string | null | undefined, fallback = "/"): string {
  if (!next || typeof next !== "string") return fallback;
  const t = next.trim();
  if (!t.startsWith("/") || t.startsWith("//")) return fallback;
  return t;
}

export function nextPathFromSearch(search: string, fallback = "/"): string {
  const q = search.startsWith("?") ? search.slice(1) : search;
  return safeRedirectPath(new URLSearchParams(q).get("next"), fallback);
}

/** Post-OAuth landing that preserves B2B/B2C signup intent for clerk-sync. */
export function authContinueHref(next: string, accountType?: "b2c" | "b2b"): string {
  const dest = safeRedirectPath(next, "/");
  const params = new URLSearchParams();
  params.set("next", dest);
  if (accountType === "b2b" || accountType === "b2c") {
    params.set("account_type", accountType);
  }
  return `/auth/continue?${params.toString()}`;
}

export function loginHref(next: string = "/"): string {
  const dest = safeRedirectPath(next, "/");
  return dest === "/" ? "/login" : `/login?next=${encodeURIComponent(dest)}`;
}

export function registerHref(next: string = "/"): string {
  const dest = safeRedirectPath(next, "/");
  return dest === "/" ? "/register" : `/register?next=${encodeURIComponent(dest)}`;
}

