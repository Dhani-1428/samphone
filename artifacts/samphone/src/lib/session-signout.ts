let clerkSignOut: (() => Promise<void>) | null = null;
let clerkSessionToken: (() => Promise<string | null>) | null = null;

export function registerClerkSignOut(fn: (() => Promise<void>) | null): void {
  clerkSignOut = fn;
}

/** Optional: so API logout can revoke Clerk sid even if Redis sid map is cold. */
export function registerClerkSessionToken(fn: (() => Promise<string | null>) | null): void {
  clerkSessionToken = fn;
}

export async function getRegisteredClerkSessionToken(): Promise<string | null> {
  try {
    const t = await clerkSessionToken?.();
    return typeof t === "string" && t.trim() ? t.trim() : null;
  } catch {
    return null;
  }
}

export async function signOutClerkSession(): Promise<void> {
  try {
    await clerkSignOut?.();
  } catch {
    /* Clerk may be unavailable on this origin */
  }
}
