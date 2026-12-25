import { Component, type ErrorInfo, type ReactNode } from "react";
import { isChunkLoadError, redactErrorText } from "@/lib/safe-error";

type Props = {
  children: ReactNode;
  fallback?: ReactNode;
  homeHref?: string;
};

type State = {
  hasError: boolean;
  safeMessage: string;
};

/**
 * Route-level crash boundary. Never show a dead-end interstitial and never
 * auto-reload (that caused continuous blinking for shoppers). Chunk misses
 * soft-reload once; everything else stays blank until the user navigates.
 */
export default class AppErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, safeMessage: "" };
  private recoveryStarted = false;

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      safeMessage: redactErrorText(`${error?.name || "Error"}: ${error?.message || "unknown"}`),
    };
  }

  private recoverChunkOnce(raw: string) {
    if (this.recoveryStarted || typeof window === "undefined") return;
    if (!isChunkLoadError(raw)) return;
    this.recoveryStarted = true;
    try {
      if (sessionStorage.getItem("samphone-reload-once") === "1") return;
      sessionStorage.setItem("samphone-reload-once", "1");
    } catch {
      return;
    }
    const next = new URL(window.location.href);
    next.searchParams.set("_r", String(Date.now()));
    window.location.replace(next.toString());
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    const raw = `${error?.name || ""} ${error?.message || ""} ${error?.stack || ""}`;
    const safe = redactErrorText(raw);
    try {
      sessionStorage.setItem(
        "samphone-debug-error",
        JSON.stringify({
          message: safe,
          path: typeof location !== "undefined" ? location.pathname : "",
          at: Date.now(),
          stack: String(info.componentStack || "").slice(0, 800),
        }),
      );
    } catch {
      /* ignore quota / private mode */
    }
    console.error("Samphone UI crashed", safe, info.componentStack);
    this.recoverChunkOnce(raw);
  }

  componentDidMount() {
    try {
      if (!this.state.hasError) {
        sessionStorage.removeItem("samphone-reload-once");
        sessionStorage.removeItem("samphone-reload-account");
        sessionStorage.removeItem("samphone-chunk-reload");
        sessionStorage.removeItem("samphone-silent-reload");
      }
    } catch {
      /* ignore */
    }
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    // Never paint the interstitial; never loop-reload the whole shop.
    return null;
  }
}
