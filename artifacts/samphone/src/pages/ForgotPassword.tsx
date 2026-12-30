import { FormEvent, useEffect, useState } from "react";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLang } from "@/contexts/LanguageContext";
import {
  confirmPasswordReset,
  requestPasswordReset,
  verifyPasswordResetOtp,
} from "@/lib/samphone-cloud";
import { validatePasswordStrength } from "@/lib/password-policy";

const OTP_SECONDS = 60;

type Step = "email" | "otp" | "password" | "done";

export default function ForgotPassword() {
  const { t } = useLang();
  const [step, setStep] = useState<Step>("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(OTP_SECONDS);

  useEffect(() => {
    if (step !== "otp" && step !== "password") return;
    const id = window.setInterval(() => {
      setSecondsLeft((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [step]);

  const sendCode = async (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = email.trim().toLowerCase();
    if (!trimmed || !trimmed.includes("@")) {
      setError(t("reset_request_failed"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await requestPasswordReset(trimmed);
      setEmail(trimmed);
      setCode("");
      setSecondsLeft(OTP_SECONDS);
      setStep("otp");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("reset_request_failed"));
    } finally {
      setBusy(false);
    }
  };

  const verifyCode = async (e: FormEvent) => {
    e.preventDefault();
    if (code.trim().length < 6) {
      setError(t("reg_otp_invalid"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await verifyPasswordResetOtp({ email, code });
      setStep("password");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("reset_confirm_failed"));
    } finally {
      setBusy(false);
    }
  };

  const savePassword = async (e: FormEvent) => {
    e.preventDefault();
    if (validatePasswordStrength(password.trim())) {
      setError(t("reg_password_min"));
      return;
    }
    if (password !== confirm) {
      setError(t("reset_confirm_failed"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await confirmPasswordReset({ email, code, password });
      setStep("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("reset_confirm_failed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-[70vh] items-center justify-center px-4 py-16">
      <div className="w-full max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-black/[0.04]">
        <h1 className="font-display text-2xl font-bold text-navy">{t("reset_title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("reset_subtitle")}</p>

        {step === "email" ? (
          <form onSubmit={(e) => void sendCode(e)} className="mt-6 space-y-4">
            <div className="space-y-2">
              <Label htmlFor="reset-email">{t("auth_email")}</Label>
              <Input
                id="reset-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="h-11 bg-[#F4F6F8]"
              />
            </div>
            {error ? <p className="text-sm text-red-600">{error}</p> : null}
            <Button
              type="submit"
              disabled={busy}
              className="h-11 w-full bg-brand typo-btn-login text-white hover:bg-brand-dark"
            >
              {busy ? t("woo_loading") : t("reset_send_code")}
            </Button>
          </form>
        ) : null}

        {step === "otp" ? (
          <form onSubmit={(e) => void verifyCode(e)} className="mt-6 space-y-4">
            <p className="text-sm text-muted-foreground">{t("reset_otp_sent", { email })}</p>
            <p className="text-sm text-navy">
              {t("reset_otp_expires", { seconds: String(secondsLeft) })}
            </p>
            <div className="space-y-2">
              <Label htmlFor="reset-otp">{t("reg_otp_placeholder")}</Label>
              <Input
                id="reset-otp"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="123456"
                className="h-11 bg-[#F4F6F8]"
              />
            </div>
            {error ? <p className="text-sm text-red-600">{error}</p> : null}
            <Button
              type="submit"
              disabled={busy}
              className="h-11 w-full bg-brand typo-btn-login text-white hover:bg-brand-dark"
            >
              {busy ? t("woo_loading") : t("reset_verify_code")}
            </Button>
            <button
              type="button"
              className="w-full text-sm font-semibold text-brand hover:underline"
              disabled={busy || secondsLeft > 0}
              onClick={() => void sendCode()}
            >
              {t("reset_resend_code")}
            </button>
            <button
              type="button"
              className="w-full text-sm text-muted-foreground hover:underline"
              onClick={() => {
                setStep("email");
                setError(null);
              }}
            >
              {t("reset_use_other_email")}
            </button>
          </form>
        ) : null}

        {step === "password" ? (
          <form onSubmit={(e) => void savePassword(e)} className="mt-6 space-y-4">
            <div className="space-y-2">
              <Label htmlFor="reset-password">{t("reset_new_password")}</Label>
              <Input
                id="reset-password"
                type="password"
                autoComplete="new-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-11 bg-[#F4F6F8]"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="reset-confirm">{t("auth_password")}</Label>
              <Input
                id="reset-confirm"
                type="password"
                autoComplete="new-password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                className="h-11 bg-[#F4F6F8]"
              />
            </div>
            {error ? <p className="text-sm text-red-600">{error}</p> : null}
            <Button
              type="submit"
              disabled={busy}
              className="h-11 w-full bg-brand typo-btn-login text-white hover:bg-brand-dark"
            >
              {busy ? t("woo_loading") : t("reset_save_password")}
            </Button>
          </form>
        ) : null}

        {step === "done" ? (
          <div className="mt-6 space-y-4">
            <p className="text-sm text-navy">{t("reset_success")}</p>
            <Button asChild className="h-11 w-full bg-brand text-white hover:bg-brand-dark">
              <Link href="/login">{t("auth_submit_login")}</Link>
            </Button>
          </div>
        ) : null}

        {step !== "done" ? (
          <p className="mt-4 text-center text-[13px] text-muted-foreground">
            <Link href="/login" className="font-semibold text-brand hover:underline">
              {t("auth_submit_login")}
            </Link>
          </p>
        ) : null}
      </div>
    </div>
  );
}
