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
 * Route-level crash boundary. Auto-reload only for stale chunk / dynamic import failures
 * (once per tab). Ordinary application errors show the fallback — no reload loops.
 */
export default class AppErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, safeMessage: "" };

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      safeMessage: redactErrorText(`${error?.name || "Error"}: ${error?.message || "unknown"}`),
    };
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

    if (!isChunkLoadError(raw)) return;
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

  private reset = () => {
    try {
      sessionStorage.removeItem("samphone-reload-once");
      sessionStorage.removeItem("samphone-chunk-reload");
      sessionStorage.removeItem("samphone-reload-account");
      sessionStorage.removeItem("samphone-debug-error");
    } catch {
      /* ignore */
    }
    this.setState({ hasError: false, safeMessage: "" });
    const next = new URL(window.location.href);
    next.searchParams.set("_r", String(Date.now()));
    window.location.replace(next.toString());
  };

  render() {
    if (!this.state.hasError) return this.props.children;
    if (this.props.fallback) return this.props.fallback;
    const home = this.props.homeHref || "/";
    return (
      <div className="mx-auto max-w-lg px-6 py-24 text-center">
        <p className="text-lg font-medium text-neutral-900">This page could not be shown.</p>
        <p className="mt-2 text-sm text-neutral-500">Reload to fetch the latest version of this page.</p>
        <div className="mt-4 flex flex-wrap items-center justify-center gap-4">
          <button type="button" className="font-medium text-blue-700 underline" onClick={this.reset}>
            Try again
          </button>
          <a href={home} className="font-medium text-blue-700 underline">
            Back to the shop
          </a>
        </div>
      </div>
    );
  }
}
