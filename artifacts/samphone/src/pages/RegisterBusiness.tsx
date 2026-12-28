import { FormEvent, useMemo, useState } from "react";
import { useLocation, useSearch } from "wouter";
import { Eye, EyeOff } from "lucide-react";
import {
  isValidE164,
  PHONE_COUNTRIES,
  PhoneField,
  RegisterOtpStep,
  RegisterShell,
  RegisterTermsCheckbox,
  toE164,
} from "@/components/RegisterAuthExtras";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { nextPathFromSearch } from "@/lib/safeRedirect";
import { registerWithSharedIdentity } from "@/lib/shared-identity-auth";
import { patchCloudProfile, type CloudAuthSession } from "@/lib/samphone-cloud";
import { validatePasswordStrength } from "@/lib/password-policy";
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

/** Light country-aware postal checks; empty handled by required validation. */
function isPlausiblePostal(code: string, countryIso: string): boolean {
  const c = code.trim();
  if (!c) return false;
  switch (countryIso) {
    case "PT":
      return /^\d{4}(-\d{3})?$/.test(c);
    case "ES":
    case "FR":
    case "DE":
    case "IT":
      return /^\d{5}$/.test(c);
    case "NL":
      return /^\d{4}\s?[A-Za-z]{2}$/.test(c);
    case "IE":
      return /^[A-Za-z0-9]{3,8}$/.test(c.replace(/\s/g, ""));
    default:
      return c.length >= 3 && c.length <= 12;
  }
}

type PendingAuth = {
  result: CloudAuthSession;
  email: string;
};

function RegisterBusinessPage() {
  const { t } = useLang();
  const { login } = useAuth();
  const [, setLocation] = useLocation();
  const search = useSearch();
  const next = nextPathFromSearch(search);

  const [fullName, setFullName] = useState("");
  const [shopName, setShopName] = useState("");
  const [street, setStreet] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [city, setCity] = useState("");
  const [countryCode, setCountryCode] = useState("PT");
  const [vatDigits, setVatDigits] = useState("");
  const [email, setEmail] = useState("");
  const [dial, setDial] = useState("+351");
  const [national, setNational] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [otpStep, setOtpStep] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [pending, setPending] = useState<PendingAuth | null>(null);

  const country = useMemo(
    () => PHONE_COUNTRIES.find((c) => c.code === countryCode) ?? PHONE_COUNTRIES[0],
    [countryCode],
  );

  const finish = (auth: PendingAuth) => {
    login({
      ...auth.result,
      token: auth.result.token ?? undefined,
      accountType: "b2b",
      wholesaleStatus: auth.result.wholesaleStatus || "pending",
      isWholesale: Boolean(auth.result.isWholesale),
    });
    setLocation(next === "/" ? "/account" : next);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const name = fullName.trim();
    const shop = shopName.trim();
    const streetAddr = street.trim();
    const postal = postalCode.trim();
    const cityName = city.trim();
    const em = email.trim();
    const phone = toE164(dial, national);
    const vat = `${country.code}${vatDigits.replace(/\D/g, "")}`;
    // Backward-compatible single-line address for legacy companyAddress readers.
    const combinedAddress = [streetAddr, `${postal} ${cityName}`.trim(), country.name]
      .filter(Boolean)
      .join(", ");

    setFieldError(null);
    if (!name || !shop || !streetAddr || !postal || !cityName || !vatDigits.trim() || !em) {
      setError(t("reg_required_fields"));
      return;
    }
    if (!isPlausiblePostal(postal, country.code)) {
      setError(t("reg_invalid_postal"));
      setFieldError("postal");
      return;
    }
    if (!phone || !isValidE164(phone)) {
      setError(t("reg_invalid_phone"));
      return;
    }
    if (validatePasswordStrength(password)) {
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
          account_type: "b2b",
          phone,
          country: country.code,
          address: streetAddr,
          city: cityName,
          postal_code: postal,
          business_name: shop,
          shop_name: shop,
          vat_number: vat,
          nif: vat,
          vat,
          business_type: "repair_shop",
          company_address: combinedAddress,
        },
      });
      await patchCloudProfile({
        name,
        phone,
        address: streetAddr,
        city: cityName,
        postal_code: postal,
        country: country.code,
        account_type: "b2b",
        business_name: shop,
        vat_number: vat,
        business_type: "repair_shop",
        company_address: combinedAddress,
      }).catch(() => null);
      setPending({ result, email: em });
      setOtpStep(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("auth_submit_register"));
    } finally {
      setBusy(false);
    }
  };

  const verifyOtp = () => {
    if (!pending || otpCode.length < 4) {
      setError(t("reg_otp_invalid"));
      return;
    }
    finish(pending);
  };

  if (otpStep && pending) {
    return (
      <RegisterShell title={t("reg_otp_title")} accountType="business">
        <RegisterOtpStep
          channel="email"
          destination={pending.email}
          code={otpCode}
          onCode={setOtpCode}
          onVerify={verifyOtp}
          busy={busy}
          error={error}
        />
        <p className="text-center text-xs text-muted-foreground">{t("register_pending_wholesale")}</p>
      </RegisterShell>
    );
  }

  return (
    <RegisterShell title={t("reg_b2b_title")} accountType="business">
      <form onSubmit={handleSubmit} className="space-y-4">
        {/* 1. Name */}
        <div className="space-y-1.5">
          <Label htmlFor="reg-name" className="typo-form-label text-[#111111]">
            {t("reg_contact_name")} <span className="text-red-500">*</span>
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

        {/* 2. Shop name */}
        <div className="space-y-1.5">
          <Label htmlFor="reg-shop" className="typo-form-label text-[#111111]">
            {t("reg_shop_name")} <span className="text-red-500">*</span>
          </Label>
          <Input
            id="reg-shop"
            required
            value={shopName}
            onChange={(e) => setShopName(e.target.value)}
            placeholder={t("reg_shop_name_placeholder")}
            className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
          />
        </div>

        {/* 3. Address — street, postal + city, country (separate inputs) */}
        <fieldset className="space-y-3 rounded-md border border-black/[0.08] bg-white/60 p-3 sm:p-4">
          <legend className="typo-form-label px-1 text-[#111111]">
            {t("reg_shop_address")} <span className="text-red-500">*</span>
          </legend>

          <div className="space-y-1.5">
            <Label htmlFor="reg-street" className="typo-form-label text-[#111111]">
              {t("reg_street")} <span className="text-red-500">*</span>
            </Label>
            <Input
              id="reg-street"
              required
              value={street}
              onChange={(e) => setStreet(e.target.value)}
              placeholder={t("reg_street_placeholder")}
              autoComplete="street-address"
              className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="reg-postal" className="typo-form-label text-[#111111]">
                {t("reg_postal")} <span className="text-red-500">*</span>
              </Label>
              <Input
                id="reg-postal"
                required
                value={postalCode}
                onChange={(e) => {
                  setPostalCode(e.target.value);
                  if (fieldError === "postal") setFieldError(null);
                }}
                placeholder={t("reg_postal_placeholder")}
                autoComplete="postal-code"
                aria-invalid={fieldError === "postal"}
                className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
              />
              {fieldError === "postal" ? (
                <p className="text-xs text-red-600">{t("reg_invalid_postal")}</p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="reg-city" className="typo-form-label text-[#111111]">
                {t("reg_city")} <span className="text-red-500">*</span>
              </Label>
              <Input
                id="reg-city"
                required
                value={city}
                onChange={(e) => setCity(e.target.value)}
                placeholder={t("reg_city_placeholder")}
                autoComplete="address-level2"
                className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
              />
            </div>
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
        </fieldset>

        {/* 4. VAT number */}
        <div className="space-y-1.5">
          <Label htmlFor="reg-vat" className="typo-form-label text-[#111111]">
            {t("register_vat")} <span className="text-red-500">*</span>
          </Label>
          <div className="flex gap-2">
            <span
              className="flex h-11 w-[4.5rem] shrink-0 items-center justify-center rounded-md border border-black/[0.14] bg-neutral-50 text-sm font-semibold text-[#111111]"
              aria-hidden
            >
              {country.code}
            </span>
            <Input
              id="reg-vat"
              required
              value={vatDigits}
              onChange={(e) => setVatDigits(e.target.value)}
              placeholder={t("reg_nif_placeholder")}
              className="h-11 rounded-md border-black/[0.14] bg-white shadow-none"
            />
          </div>
          <p className="text-[11px] text-muted-foreground">{t("reg_vat_country_hint")}</p>
        </div>

        {/* 5. Email */}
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

        {/* 6. Contact */}
        <PhoneField
          dialCode={dial}
          onDialChange={(d, code) => {
            setDial(d);
            setCountryCode(code);
          }}
          national={national}
          onNationalChange={setNational}
          label={t("reg_contact")}
        />

        {/* 7. Password */}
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
        <p className="text-sm text-muted-foreground">{t("register_pending_wholesale")}</p>

        {error ? <p className="text-sm text-red-600">{error}</p> : null}

        <button
          type="submit"
          disabled={busy}
          className="h-12 w-full rounded-md bg-brand text-sm font-extrabold uppercase tracking-wide text-white hover:bg-brand-dark disabled:opacity-60"
        >
          {busy ? t("woo_loading") : t("reg_b2b_submit")}
        </button>
      </form>

      <p className="text-center text-[12px] leading-5 text-muted-foreground">{t("auth_app_social_hint")}</p>
    </RegisterShell>
  );
}

export default function RegisterBusiness() {
  return <RegisterBusinessPage />;
}
