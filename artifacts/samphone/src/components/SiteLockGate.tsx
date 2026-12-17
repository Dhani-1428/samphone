import { FormEvent, ReactNode, useMemo, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { useLocation } from "wouter";
import { PRIVATE_PREVIEW, SITE_LOCK_PASSWORD } from "@/lib/storefront-preview";

const STORAGE_KEY = "samphone_preview_unlock";

function isUnlocked(): boolean {
  try {
    return sessionStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

/** Shop-counter QR payments must work without the private preview password. */
function isPublicPayPath(path: string): boolean {
  const p = (path || "/").split("?")[0];
  return p === "/pay" || p === "/pay/";
}

export default function SiteLockGate({ children }: { children: ReactNode }) {
  const [location] = useLocation();
  const payPublic = useMemo(() => isPublicPayPath(location), [location]);
  const [unlocked, setUnlocked] = useState(isUnlocked);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState(false);

  // No password configured → gate disabled (public storefront).
  const gateEnabled = PRIVATE_PREVIEW && Boolean(SITE_LOCK_PASSWORD);
  const allow = !gateEnabled || unlocked || payPublic;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (gateEnabled && password === SITE_LOCK_PASSWORD) {
      try {
        sessionStorage.setItem(STORAGE_KEY, "1");
      } catch {
        /* ignore */
      }
      setError(false);
      setUnlocked(true);
      return;
    }
    setError(true);
  };

  return (
    <>
      <div className={allow ? undefined : "hidden"} aria-hidden={!allow}>
        {children}
      </div>
      {allow ? null : (
        <div className="fixed inset-0 z-[99999] flex items-center justify-center bg-white">
          <form
            onSubmit={submit}
            className="flex w-full max-w-sm flex-col gap-3 px-6"
            autoComplete="off"
          >
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                name="site-password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setError(false);
                }}
                placeholder="Password"
                className="h-11 w-full rounded-md border border-neutral-300 bg-white px-3 pr-11 text-sm text-neutral-900 outline-none focus:border-neutral-500"
                autoFocus
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-700"
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {error ? <p className="text-sm text-red-600">Incorrect password</p> : null}
            <button
              type="submit"
              className="h-11 w-full rounded-md bg-neutral-900 text-sm font-medium text-white"
            >
              Enter
            </button>
          </form>
        </div>
      )}
    </>
  );
}
