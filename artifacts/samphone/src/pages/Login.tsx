import { FormEvent, useEffect, useState } from "react";
import { Link, useLocation, useSearch } from "wouter";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { postLoginPath, isAdminUser } from "@/lib/admin-access";
import { nextPathFromSearch } from "@/lib/safeRedirect";
import { loginWithSharedIdentity, MfaRequiredError } from "@/lib/shared-identity-auth";
import type { CloudAuthSession } from "@/lib/samphone-cloud";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import MfaChallenge from "@/components/MfaChallenge";

export default function Login() {
  const { t } = useLang();
  const { login, user } = useAuth();
  const [, setLocation] = useLocation();
  const search = useSearch();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mfa, setMfa] = useState<{ token: string; email: string } | null>(null);
  const next = nextPathFromSearch(search);

  useEffect(() => {
    if (!user?.email || !isAdminUser(user)) return;
    const dest = postLoginPath(user.role, next, user.email);
    if (!window.location.pathname.startsWith("/admin")) {
      window.location.assign(dest.startsWith("/admin") ? dest : "/admin");
    }
  }, [next, user]);

  const applySession = (session: CloudAuthSession) => {
    login({
      ...session,
      token: session.token ?? undefined,
    });
    const dest = postLoginPath(session.role, next, session.email);
    if (isAdminUser(session) || dest.startsWith("/admin")) {
      window.location.assign(dest.startsWith("/admin") ? dest : "/admin");
      return;
    }
    setLocation(dest);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = email.trim();
    if (!trimmed || !password) {
      setError(t("loginForPricing"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await loginWithSharedIdentity({
        email: trimmed,
        password,
      });
      applySession(result);
    } catch (err) {
      if (err instanceof MfaRequiredError) {
        setMfa({ token: err.mfaToken, email: err.email || trimmed });
        return;
      }
      setError(err instanceof Error ? err.message : t("auth_submit_login"));
    } finally {
      setBusy(false);
    }
  };

  if (mfa) {
    return (
      <div className="flex min-h-[70vh] items-center justify-center px-4 py-16">
        <div className="w-full max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-black/[0.04]">
          <MfaChallenge
            mfaToken={mfa.token}
            email={mfa.email}
            onVerified={applySession}
            onCancel={() => setMfa(null)}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-[70vh] items-center justify-center px-4 py-16">
      <div className="w-full max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-black/[0.04]">
        <h1 className="font-display text-2xl font-bold text-navy">{t("auth_login_title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("auth_email_login")}</p>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="login-email">{t("auth_email")}</Label>
            <Input
              id="login-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="h-11 bg-[#F4F6F8]"
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="login-password">{t("auth_password")}</Label>
            <Input
              id="login-password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="h-11 bg-[#F4F6F8]"
            />
          </div>
          {error ? <p className="text-sm text-red-600">{error}</p> : null}
          <Button
            type="submit"
            disabled={busy}
            className="h-11 w-full bg-brand typo-btn-login text-white hover:bg-brand-dark"
          >
            {busy ? t("woo_loading") : t("auth_submit_login")}
          </Button>
          <div className="flex items-center justify-between typo-form-meta text-muted-foreground">
            <label className="inline-flex items-center gap-2">
              <input type="checkbox" className="h-3.5 w-3.5 accent-[#111111]" />
              {t("auth_remember")}
            </label>
            <Link href="/forgot-password" className="text-brand hover:underline">
              {t("auth_lost_password")}
            </Link>
          </div>
          <p className="text-center text-[13px] font-normal leading-5 text-muted-foreground">
            {t("auth_no_account")}{" "}
            <Link href={`/register${search || ""}`} className="font-semibold text-brand hover:underline">
              {t("auth_register_title")}
            </Link>
          </p>
          <p className="text-center text-[12px] leading-5 text-muted-foreground">{t("auth_app_social_hint")}</p>
        </form>
      </div>
    </div>
  );
}
