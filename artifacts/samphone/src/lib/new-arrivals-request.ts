/** Shared in-flight + short TTL cache for /new-arrivals (dual SmartSearch mounts). */

export const NEW_ARRIVALS_CACHE_TTL_MS = 60_000;

type CacheEntry<T> = { savedAt: number; items: T[] };

export type NewArrivalsRequestState<T> = {
  cache: Map<string, CacheEntry<T>>;
  inflight: Map<string, Promise<T[]>>;
};

export function createNewArrivalsRequestState<T>(): NewArrivalsRequestState<T> {
  return { cache: new Map(), inflight: new Map() };
}

function cacheKey(limit: number, audience = "guest"): string {
  return `${audience}:${limit}`;
}

export function clearNewArrivalsRequestState<T>(state: NewArrivalsRequestState<T>): void {
  state.cache.clear();
  state.inflight.clear();
}

/**
 * Coalesce concurrent fetches for the same limit and serve a short TTL cache.
 * On fetch failure, clears the in-flight slot so a later caller can retry
 * (does not cache empty failure results).
 */
export async function fetchNewArrivalsShared<T>(
  state: NewArrivalsRequestState<T>,
  limit: number,
  load: (want: number) => Promise<T[]>,
  audience = "guest",
): Promise<T[]> {
  const want = Math.max(1, Math.min(Math.floor(limit) || 200, 200));
  const key = cacheKey(want, audience);
  const cached = state.cache.get(key);
  if (cached && Date.now() - cached.savedAt <= NEW_ARRIVALS_CACHE_TTL_MS) {
    return cached.items.slice(0, want);
  }
  const pending = state.inflight.get(key);
  if (pending) return pending.then((items) => items.slice(0, want));

  const req = (async (): Promise<T[]> => {
    try {
      const items = await load(want);
      state.cache.set(key, { savedAt: Date.now(), items });
      return items;
    } finally {
      state.inflight.delete(key);
    }
  })();

  state.inflight.set(key, req);
  return req.then((items) => items.slice(0, want));
}
