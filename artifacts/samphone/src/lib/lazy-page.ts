import { lazy, type ComponentType, type LazyExoticComponent } from "react";

export type PrefetchablePage<T extends ComponentType<object> = ComponentType<object>> =
  LazyExoticComponent<T> & { preload: () => Promise<{ default: T }> };

/**
 * Route-level lazy import. Stale chunk failures bubble to AppErrorBoundary —
 * never auto-reload (that blinked the whole shop for customers).
 */
export function lazyPage<T extends ComponentType<object>>(
  factory: () => Promise<{ default: T }>,
): PrefetchablePage<T> {
  const Page = lazy(factory) as PrefetchablePage<T>;
  let started: Promise<{ default: T }> | null = null;
  Page.preload = () => {
    if (!started) started = factory();
    return started;
  };
  return Page;
}
