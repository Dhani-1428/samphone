/** Share one in-flight request and a short TTL result for identical catalogue reads. */

type CacheEntry<T> = { at: number; value: T };

export type RequestCoalescer<T> = {
  run: (key: string, load: () => Promise<T>, opts?: { fresh?: boolean }) => Promise<T>;
  clear: () => void;
};

export function createRequestCoalescer<T>(ttlMs: number): RequestCoalescer<T> {
  const inflight = new Map<string, Promise<T>>();
  const cache = new Map<string, CacheEntry<T>>();

  return {
    run(key, load, opts) {
      const fresh = opts?.fresh === true;
      if (!fresh) {
        const hit = cache.get(key);
        if (hit && Date.now() - hit.at <= ttlMs) return Promise.resolve(hit.value);
        const pending = inflight.get(key);
        if (pending) return pending;
      } else {
        const pending = inflight.get(key);
        if (pending) return pending;
      }

      const req = load()
        .then((value) => {
          cache.set(key, { at: Date.now(), value });
          return value;
        })
        .finally(() => {
          if (inflight.get(key) === req) inflight.delete(key);
        });
      inflight.set(key, req);
      return req;
    },
    clear() {
      inflight.clear();
      cache.clear();
    },
  };
}
