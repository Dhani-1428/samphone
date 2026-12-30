/** Load reCAPTCHA v3 when the API publishes a site key. Empty when disabled. */

import { SAMPHONE_API_BASE } from "@/config/samphone";

type RecaptchaConfig = {
  recaptcha_enabled?: boolean;
  recaptcha_site_key?: string;
};

declare global {
  interface Window {
    grecaptcha?: {
      ready: (cb: () => void) => void;
      execute: (siteKey: string, opts: { action: string }) => Promise<string>;
    };
    __SAMPHONE_PREFETCH__?: {
      rails?: Promise<unknown>;
      banners?: Promise<unknown>;
      featured?: Promise<unknown>;
    };
  }
}

let configPromise: Promise<RecaptchaConfig> | null = null;
let scriptPromise: Promise<void> | null = null;

async function loadConfig(): Promise<RecaptchaConfig> {
  if (!configPromise) {
    configPromise = fetch(`${SAMPHONE_API_BASE}/security/public-config`, { credentials: "include" })
      .then(async (res) => (res.ok ? ((await res.json()) as RecaptchaConfig) : {}))
      .catch(() => ({}));
  }
  return configPromise;
}

function loadScript(siteKey: string): Promise<void> {
  if (window.grecaptcha) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const existing = document.querySelector<HTMLScriptElement>("script[data-samphone-recaptcha]");
      if (existing) {
        existing.addEventListener("load", () => resolve(), { once: true });
        existing.addEventListener("error", () => reject(new Error("Captcha script failed")), { once: true });
        return;
      }
      const script = document.createElement("script");
      script.src = `https://www.google.com/recaptcha/api.js?render=${encodeURIComponent(siteKey)}`;
      script.async = true;
      script.dataset.samphoneRecaptcha = "1";
      script.onload = () => resolve();
      script.onerror = () => reject(new Error("Captcha script failed"));
      document.head.appendChild(script);
    });
  }
  return scriptPromise;
}

export async function getRecaptchaToken(action = "submit"): Promise<string> {
  if (typeof window === "undefined") return "";
  const cfg = await loadConfig();
  const siteKey = (cfg.recaptcha_site_key || "").trim();
  if (!cfg.recaptcha_enabled || !siteKey) return "";
  await loadScript(siteKey);
  const grecaptcha = window.grecaptcha;
  if (!grecaptcha) return "";
  await new Promise<void>((resolve) => grecaptcha.ready(() => resolve()));
  return (await grecaptcha.execute(siteKey, { action })) || "";
}
