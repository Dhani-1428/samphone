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
 * auto-reload (that caused continuous blinking for shoppers).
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
          stack: String(info.componentStack || "").slice(0, 800),
          chunk: isChunkLoadError(raw),
        }),
      );
    } catch {
      /* ignore quota / private mode */
    }
    console.error("Samphone UI crashed", safe, info.componentStack);
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    if (this.props.fallback) return this.props.fallback;
    // Controlled recovery UI — never auto-reload (that blinked the shop).
    return (
      <div
        role="alert"
        style={{
          margin: "2rem auto",
          maxWidth: 420,
          padding: "1.25rem 1.5rem",
          fontFamily: "system-ui, sans-serif",
          color: "#111",
          background: "#fff",
          border: "1px solid #e5e5e5",
          borderRadius: 8,
        }}
      >
        <p style={{ margin: "0 0 0.75rem", fontWeight: 600 }}>Something went wrong on this page.</p>
        <p style={{ margin: "0 0 1rem", fontSize: 14, color: "#555" }}>
          You can try again or continue shopping. The rest of the site is still available.
        </p>
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, safeMessage: "" })}
            style={{
              padding: "0.5rem 1rem",
              borderRadius: 6,
              border: "none",
              background: "#1B6BFF",
              color: "#fff",
              cursor: "pointer",
            }}
          >
            Try again
          </button>
          <a
            href={this.props.homeHref || "/"}
            style={{
              padding: "0.5rem 1rem",
              borderRadius: 6,
              border: "1px solid #ddd",
              color: "#111",
              textDecoration: "none",
            }}
          >
            Back to shop
          </a>
        </div>
      </div>
    );
  }
}
