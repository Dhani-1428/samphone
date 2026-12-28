import { lazy, type ComponentType, type LazyExoticComponent } from "react";

/**
 * Route-level lazy import. Stale chunk failures bubble to AppErrorBoundary —
 * never auto-reload (that blinked the whole shop for customers).
 */
export function lazyPage<T extends ComponentType<object>>(
  factory: () => Promise<{ default: T }>,
): LazyExoticComponent<T> {
  return lazy(factory);
}
