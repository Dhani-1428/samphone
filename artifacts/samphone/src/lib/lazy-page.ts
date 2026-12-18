import { lazy, type ComponentType, type LazyExoticComponent } from "react";

/**
 * Route-level lazy import with a single tab-scoped reload on stale chunk failure
 * (matches production samphone-chunk-reload behaviour).
 */
export function lazyPage<T extends ComponentType<object>>(
  factory: () => Promise<{ default: T }>,
): LazyExoticComponent<T> {
  return lazy(async () => {
    try {
      return await factory();
    } catch (err) {
      try {
        if (sessionStorage.getItem("samphone-chunk-reload") !== "1") {
          sessionStorage.setItem("samphone-chunk-reload", "1");
          window.location.reload();
          await new Promise<never>(() => {});
        }
      } catch {
        /* private mode */
      }
      throw err;
    }
  });
}
