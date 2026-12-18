/** Shared in-flight + short TTL cache for /new-arrivals (dual SmartSearch mounts). */

export const NEW_ARRIVALS_CACHE_TTL_MS = 60_000;

type CacheEntry<T> = { savedAt: number; items: T[] };

export type NewArrivalsRequestState<T> = {
  cache: Map<number, CacheEntry<T>>;
  inflight: Map<number, Promise<T[]>>;
};

export function createNewArrivalsRequestState<T>(): NewArrivalsRequestState<T> {
  return { cache: new Map(), inflight: new Map() };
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
): Promise<T[]> {
  const want = Math.max(1, Math.min(Math.floor(limit) || 100, 100));
  const cached = state.cache.get(want);
  if (cached && Date.now() - cached.savedAt <= NEW_ARRIVALS_CACHE_TTL_MS) {
    return cached.items.slice(0, want);
  }
  const pending = state.inflight.get(want);
  if (pending) return pending.then((items) => items.slice(0, want));

  const req = (async (): Promise<T[]> => {
    try {
      const items = await load(want);
      state.cache.set(want, { savedAt: Date.now(), items });
      return items;
    } finally {
      state.inflight.delete(want);
    }
  })();

  state.inflight.set(want, req);
  return req.then((items) => items.slice(0, want));
}
