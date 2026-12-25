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
 * Route-level crash boundary. Never show a dead-end interstitial on the
 * storefront — soft-reload once, then send shoppers home silently.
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

  private recoverSilently(raw: string) {
    if (this.recoveryStarted || typeof window === "undefined") return;
    this.recoveryStarted = true;
    const home = this.props.homeHref || "/";
    try {
      const already = sessionStorage.getItem("samphone-reload-once") === "1";
      if (!already) {
        sessionStorage.setItem("samphone-reload-once", "1");
        const next = new URL(window.location.href);
        next.searchParams.set("_r", String(Date.now()));
        window.location.replace(next.toString());
        return;
      }
      sessionStorage.removeItem("samphone-reload-once");
      sessionStorage.removeItem("samphone-chunk-reload");
      sessionStorage.removeItem("samphone-reload-account");
    } catch {
      /* ignore quota / private mode */
    }
    // Second failure (or storage blocked): leave the broken route.
    if (isChunkLoadError(raw) || window.location.pathname !== home) {
      window.location.replace(home);
    }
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
          // Component stack is structural only (no PII).
          stack: String(info.componentStack || "").slice(0, 800),
        }),
      );
    } catch {
      /* ignore quota / private mode */
    }
    console.error("Samphone UI crashed", safe, info.componentStack);
    // Always recover silently — never paint "could not be shown" for shoppers.
    this.recoverSilently(raw);
  }

  componentDidMount() {
    try {
      if (!this.state.hasError) {
        sessionStorage.removeItem("samphone-reload-once");
        sessionStorage.removeItem("samphone-reload-account");
        sessionStorage.removeItem("samphone-chunk-reload");
      }
    } catch {
      /* ignore */
    }
  }

  componentDidUpdate(_prev: Props, prevState: State) {
    if (this.state.hasError && !prevState.hasError) {
      this.recoverSilently(this.state.safeMessage);
    }
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    // Blank while soft-reload / home redirect runs — never show a dead-end page,
    // even if a route passed a custom fallback.
    return null;
  }
}
