import { FormEvent, useEffect, useState } from "react";
import { setSignupAccountIntent } from "@/lib/signup-intent";
import { useLocation, useSearch } from "wouter";
import { Eye, EyeOff } from "lucide-react";
import {
  isValidE164,
  PHONE_COUNTRIES,
  PhoneField,
  RegisterShell,
  RegisterSocialButtons,
  RegisterTermsCheckbox,
  toE164,
} from "@/components/RegisterAuthExtras";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { authContinueHref, nextPathFromSearch } from "@/lib/safeRedirect";
import { isClerkEnabled } from "@/lib/clerk-runtime";
import { registerWithSharedIdentity } from "@/lib/shared-identity-auth";
import { patchCloudProfile } from "@/lib/samphone-cloud";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function PasswordField({
  id,
  label,
  placeholder,
  value,
  onChange,
  autoComplete,
}: {
  id: string;
  label: string;
  placeholder: string;
  value: string;
  onChange: (v: string) => void;
  autoComplete: string;
}) {
  const [show, setShow] = useState(false);
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="typo-form-label text-[#111111]">
        {label} <span className="text-red-500">*</span>
      </Label>
      <div className="relative">
        <Input
          id={id}
          type={show ? "text" : "password"}
          autoComplete={autoComplete}
          required
          minLength={8}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="h-11 rounded-md border-black/[0.14] bg-white pr-11 shadow-none"
        />
        <button
          type="button"
          onClick={() => setShow((v) => !v)}
          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-700"
          aria-label={show ? "Hide password" : "Show password"}
        >
          {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      </div>
    </div>
  );
}

export default function Register() {
  const { t } = useLang();
  const { login } = useAuth();
  const [, setLocation] = useLocation();
  const search = useSearch();
  const next = nextPathFromSearch(search);

  useEffect(() => {
    setSignupAccountIntent("b2c");
  }, []);

  const [fullName, setFullName] = useState("");
  const [nif, setNif] = useState("");
  const [email, setEmail] = useState("");
  const [countryCode, setCountryCode] = useState("PT");
  const [dial, setDial] = useState("+351");
  const [national, setNational] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const em = email.trim();
    const name = fullName.trim();
    const taxId = nif.trim();
    const phone = toE164(dial, national);
    const country = PHONE_COUNTRIES.find((c) => c.code === countryCode) ?? PHONE_COUNTRIES[0];
    if (!em || !name || !taxId || !password) {
      setError(t("reg_required_fields"));
      return;
    }
    if (!phone || !isValidE164(phone)) {
      setError(t("reg_invalid_phone"));
      return;
    }
    if (password.length < 8) {
      setError(t("reg_password_min"));
      return;
    }
    if (password !== confirm) {
      setError(t("reg_password_mismatch"));
      return;
    }
    if (!agreed) {
      setError(t("reg_agree_required"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await registerWithSharedIdentity({
        email: em,
        password,
        name,
        fields: {
          account_type: "b2c",
          phone,
          country: country.name,
          vat_number: taxId,
        },
      });
      await patchCloudProfile({
        name,
        phone,
        country: country.name,
        account_type: "b2c",
        vat_number: taxId,
      }).catch(() => null);
      login({
        ...result,
        token: result.token ?? undefined,
        name,
        accountType: "b2c",
        isWholesale: false,
        vatNumber: taxId,
        country: country.name,
      });
      setLocation(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("auth_submit_register"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <RegisterShell title={t("reg_b2c_title")} accountType="personal">
      {isClerkEnabled() ? (
        <div className="mb-6 space-y-3">
          <p className="text-center text-sm text-muted-foreground">{t("auth_or_social") || "Continue with"}</p>
          <RegisterSocialButtons
            accountType="b2c"
            redirectPath={authContinueHref(next, "b2c")}
            onMobileOtp={() => undefined}
          />
          <div className="relative py-2 text-center text-xs uppercase tracking-wide text-muted-foreground">
            <span className="bg-white px-2 relative z-10">or</span>
            <span className="absolute inset-x-0 top-1/2 border-t border-black/10" aria-hidden />
          </div>
        </div>
      ) : null}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="reg-name" className="typo-form-label text-[#111111]">
            {t("checkout_full_name")} <span className="text-red-500">*</span>
          </Label>
          <Input
            id="reg-name"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder={t("reg_fullname_placeholder")}
            autoComplete="name"
            className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="reg-nif" className="typo-form-label text-[#111111]">
            {t("reg_nif")} <span className="text-red-500">*</span>
          </Label>
          <Input
            id="reg-nif"
            required
            value={nif}
            onChange={(e) => setNif(e.target.value)}
            placeholder={t("reg_nif_placeholder")}
            autoComplete="off"
            className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="reg-email" className="typo-form-label text-[#111111]">
            {t("reg_user_email")} <span className="text-red-500">*</span>
          </Label>
          <Input
            id="reg-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder={t("reg_email_placeholder")}
            autoComplete="email"
            className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="reg-country" className="typo-form-label text-[#111111]">
            {t("reg_country")} <span className="text-red-500">*</span>
          </Label>
          <select
            id="reg-country"
            required
            value={countryCode}
            onChange={(e) => {
              const c = PHONE_COUNTRIES.find((x) => x.code === e.target.value) ?? PHONE_COUNTRIES[0];
              setCountryCode(c.code);
              setDial(c.dial);
            }}
            className="h-11 w-full rounded-md border border-black/[0.14] bg-white px-3 text-sm"
          >
            {PHONE_COUNTRIES.map((c) => (
              <option key={c.code} value={c.code}>
                {c.flag} {c.name}
              </option>
            ))}
          </select>
        </div>

        <PhoneField
          dialCode={dial}
          onDialChange={(d) => setDial(d)}
          national={national}
          onNationalChange={setNational}
        />

        <PasswordField
          id="reg-password"
          label={t("reg_user_password")}
          placeholder={t("reg_password_placeholder")}
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
        />
        <PasswordField
          id="reg-confirm"
          label={t("reg_confirm_password")}
          placeholder={t("reg_confirm_placeholder")}
          value={confirm}
          onChange={setConfirm}
          autoComplete="new-password"
        />

        <RegisterTermsCheckbox checked={agreed} onChange={setAgreed} />

        {error ? <p className="text-sm text-red-600">{error}</p> : null}

        <button
          type="submit"
          disabled={busy}
          className="h-12 w-full rounded-md bg-brand text-sm font-extrabold uppercase tracking-wide text-white hover:bg-brand-dark disabled:opacity-60"
        >
          {busy ? t("woo_loading") : t("reg_b2c_submit")}
        </button>
      </form>
    </RegisterShell>
  );
}
