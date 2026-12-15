import { useEffect, useRef, useState } from "react";
import RegisterBoy, { boyReaction, type BoyMood } from "@/components/RegisterBoy";
import { Link } from "wouter";
import { LEGAL_LINKS } from "@/config/samphone";
import { useLang } from "@/contexts/LanguageContext";
import { isClerkEnabled } from "@/lib/clerk-runtime";
import { authContinueHref, nextPathFromSearch } from "@/lib/safeRedirect";
import { cn } from "@/lib/utils";
import { Smartphone } from "lucide-react";
import { AuthSocialCircles } from "@/components/AuthSocialCircles";
import { ClerkSocialHost } from "@/components/ClerkSocialHost";

/** EU member states only — phone dial codes + NIF/VAT country prefixes. */
export const PHONE_COUNTRIES = [
  { code: "PT", name: "Portugal", dial: "+351", flag: "🇵🇹" },
  { code: "ES", name: "Spain", dial: "+34", flag: "🇪🇸" },
  { code: "FR", name: "France", dial: "+33", flag: "🇫🇷" },
  { code: "DE", name: "Germany", dial: "+49", flag: "🇩🇪" },
  { code: "IT", name: "Italy", dial: "+39", flag: "🇮🇹" },
  { code: "NL", name: "Netherlands", dial: "+31", flag: "🇳🇱" },
  { code: "BE", name: "Belgium", dial: "+32", flag: "🇧🇪" },
  { code: "AT", name: "Austria", dial: "+43", flag: "🇦🇹" },
  { code: "IE", name: "Ireland", dial: "+353", flag: "🇮🇪" },
  { code: "LU", name: "Luxembourg", dial: "+352", flag: "🇱🇺" },
  { code: "FI", name: "Finland", dial: "+358", flag: "🇫🇮" },
  { code: "SE", name: "Sweden", dial: "+46", flag: "🇸🇪" },
  { code: "DK", name: "Denmark", dial: "+45", flag: "🇩🇰" },
  { code: "PL", name: "Poland", dial: "+48", flag: "🇵🇱" },
  { code: "CZ", name: "Czechia", dial: "+420", flag: "🇨🇿" },
  { code: "SK", name: "Slovakia", dial: "+421", flag: "🇸🇰" },
  { code: "HU", name: "Hungary", dial: "+36", flag: "🇭🇺" },
  { code: "RO", name: "Romania", dial: "+40", flag: "🇷🇴" },
  { code: "BG", name: "Bulgaria", dial: "+359", flag: "🇧🇬" },
  { code: "HR", name: "Croatia", dial: "+385", flag: "🇭🇷" },
  { code: "SI", name: "Slovenia", dial: "+386", flag: "🇸🇮" },
  { code: "GR", name: "Greece", dial: "+30", flag: "🇬🇷" },
  { code: "CY", name: "Cyprus", dial: "+357", flag: "🇨🇾" },
  { code: "MT", name: "Malta", dial: "+356", flag: "🇲🇹" },
  { code: "EE", name: "Estonia", dial: "+372", flag: "🇪🇪" },
  { code: "LV", name: "Latvia", dial: "+371", flag: "🇱🇻" },
  { code: "LT", name: "Lithuania", dial: "+370", flag: "🇱🇹" },
] as const;

/** Account country label used for DPD rates. Accepts an ISO code or an English name. */
export function shippingCountryName(value: unknown): string {
  const raw = (typeof value === "string" ? value : value == null ? "" : String(value)).trim();
  if (!raw) return "Portugal";
  const key = raw.toLowerCase();
  const hit = PHONE_COUNTRIES.find((c) => c.code.toLowerCase() === key || c.name.toLowerCase() === key);
  return hit?.name || raw;
}

export function toE164(dial: string, national: string): string | null {
  const digits = national.replace(/\D/g, "").replace(/^0+/, "");
  if (digits.length < 6) return null;
  const d = dial.startsWith("+") ? dial : `+${dial}`;
  return `${d}${digits}`;
}

export function isValidE164(value: string): boolean {
  return /^\+[1-9]\d{7,14}$/.test(value.trim());
}

type SocialProps = {
  accountType: "b2c" | "b2b";
  redirectPath: string;
  onMobileOtp: () => void;
};

function socialCompleteUrl(redirectPath: string, accountType: "b2c" | "b2b"): string {
  if (redirectPath.startsWith("/auth/continue")) return redirectPath;
  const qIdx = redirectPath.indexOf("?");
  const search = qIdx >= 0 ? redirectPath.slice(qIdx) : "";
  const next = nextPathFromSearch(search, "/");
  return authContinueHref(next, accountType);
}

function ClerkSocialButtons({ redirectPath, accountType, onMobileOtp }: SocialProps) {
  const complete = socialCompleteUrl(redirectPath, accountType);
  return (
    <div className="flex items-center justify-center gap-4">
      <ClerkSocialHost mode="sign-up" completeUrl={complete} accountType={accountType} />
      <button
        type="button"
        className="flex h-12 w-12 items-center justify-center rounded-full border-2 border-[#E8A838] bg-white shadow-[0_2px_10px_rgba(15,23,42,0.08)] hover:bg-neutral-50"
        onClick={onMobileOtp}
        aria-label="Phone"
      >
        <Smartphone className="h-5 w-5 text-[#111]" strokeWidth={1.75} />
      </button>
    </div>
  );
}

function FallbackSocialButtons({ onMobileOtp }: Pick<SocialProps, "onMobileOtp">) {
  return (
    <AuthSocialCircles
      onGoogle={() => {
        window.location.href = "/login";
      }}
      onApple={() => {
        window.location.href = "/login";
      }}
      onPhone={onMobileOtp}
    />
  );
}

export function RegisterSocialButtons(props: SocialProps) {
  if (isClerkEnabled()) return <ClerkSocialButtons {...props} />;
  return <FallbackSocialButtons onMobileOtp={props.onMobileOtp} />;
}

type TermsProps = {
  checked: boolean;
  onChange: (v: boolean) => void;
};

export function RegisterTermsCheckbox({ checked, onChange }: TermsProps) {
  const { t } = useLang();
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-sm text-[#333333]">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-1 accent-brand"
        required
      />
      <span>
        {t("reg_agree_prefix")}{" "}
        <Link href={LEGAL_LINKS.terms} className="font-semibold text-brand hover:underline">
          {t("footer_terms")}
        </Link>{" "}
        {t("reg_agree_and")}{" "}
        <Link href={LEGAL_LINKS.privacy} className="font-semibold text-brand hover:underline">
          {t("footer_privacy")}
        </Link>
      </span>
    </label>
  );
}

type OtpProps = {
  channel: "email" | "phone";
  destination: string;
  code: string;
  onCode: (v: string) => void;
  onVerify: () => void;
  busy?: boolean;
  error?: string | null;
};

export function RegisterOtpStep({ channel, destination, code, onCode, onVerify, busy, error }: OtpProps) {
  const { t } = useLang();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="font-display text-xl font-bold text-navy">{t("reg_otp_title")}</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          {t("reg_otp_sent", {
            channel: channel === "email" ? t("auth_email") : t("reg_mobile"),
            to: destination,
          })}
        </p>
      </div>
      <input
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        value={code}
        onChange={(e) => onCode(e.target.value.replace(/\D/g, "").slice(0, 8))}
        placeholder={t("reg_otp_placeholder")}
        className="h-11 w-full rounded-md border border-black/[0.14] px-3 text-center text-lg tracking-[0.35em]"
      />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <button
        type="button"
        disabled={busy || code.length < 4}
        onClick={onVerify}
        className={cn(
          "h-12 w-full rounded-md bg-brand text-sm font-extrabold uppercase tracking-wide text-white hover:bg-brand-dark disabled:opacity-60",
        )}
      >
        {busy ? t("woo_loading") : t("reg_otp_verify")}
      </button>
    </div>
  );
}

export function RegisterAccountToggle({ mode }: { mode: "personal" | "business" }) {
  const { t } = useLang();
  return (
    <div className="grid grid-cols-2 rounded-lg border border-black/[0.12] bg-[#F4F6F8] p-1">
      <Link
        href="/register"
        className={cn(
          "flex h-10 items-center justify-center rounded-md text-sm font-bold",
          mode === "personal" ? "bg-white text-brand shadow-sm" : "text-[#5B6B86] hover:text-navy",
        )}
      >
        {t("reg_toggle_personal")}
      </Link>
      <Link
        href="/register/business"
        className={cn(
          "flex h-10 items-center justify-center rounded-md text-sm font-bold",
          mode === "business" ? "bg-white text-brand shadow-sm" : "text-[#5B6B86] hover:text-navy",
        )}
      >
        {t("reg_toggle_business")}
      </Link>
    </div>
  );
}

export function RegisterShell({
  title,
  children,
  accountType,
}: {
  title: string;
  children: React.ReactNode;
  accountType: "personal" | "business";
}) {
  const { t } = useLang();
  const formCol = useRef<HTMLDivElement>(null);
  const [mood, setMood] = useState<BoyMood>("idle");
  const [line, setLine] = useState("Hi! I'll help you sign up.");
  const [look, setLook] = useState({ x: 0, y: 0 });

  const syncBoy = () => {
    const root = formCol.current;
    if (!root) return;
    const next = boyReaction(root);
    setMood(next.mood);
    setLine(next.line);
  };

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const faces = document.querySelectorAll<HTMLElement>("[data-boy-face]");
      let rect: DOMRect | null = null;
      faces.forEach((el) => {
        const next = el.getBoundingClientRect();
        if (next.width > 8 && next.height > 8) rect = next;
      });
      if (!rect) return;
      const box = rect as DOMRect;
      const cx = box.left + box.width * 0.5;
      const cy = box.top + box.height * 0.42;
      const dx = e.clientX - cx;
      const dy = e.clientY - cy;
      const angle = Math.atan2(dy, dx);
      const reach = Math.min(1, Math.hypot(dx, dy) / 320);
      setLook({ x: Math.cos(angle) * reach * 5.2, y: Math.sin(angle) * reach * 3.4 });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  const boy = <RegisterBoy mood={mood} look={look} line={line} />;

  return (
    <div className="bg-white">
      <div className="mx-auto grid min-h-[calc(100dvh-var(--site-header-h,9rem))] w-full max-w-[1400px] items-stretch lg:grid-cols-2">
        <div
          data-boy-face
          className="relative hidden flex-col self-stretch overflow-hidden bg-[#F7F8FA] lg:flex"
        >
          <div className="relative flex min-h-0 flex-1 items-end justify-center overflow-hidden px-2 pt-4">
            {boy}
          </div>
          <p className="shrink-0 px-8 pb-6 pt-2 text-center text-sm font-medium text-neutral-500">
            {t("reg_hero_line")}
          </p>
        </div>

        <div data-boy-face className="relative w-full bg-[#F7F8FA] lg:hidden">
          <div className="relative h-[min(78vh,720px)] w-full overflow-hidden">
            <RegisterBoy mood={mood} look={look} line={line} />
          </div>
        </div>

        <div
          ref={formCol}
          className="flex items-start justify-center px-4 py-8 sm:px-10 sm:py-10 lg:px-14 lg:py-12"
          onFocusCapture={syncBoy}
          onInput={syncBoy}
          onChange={syncBoy}
        >
          <div className="w-full max-w-md">
            <h1 className="font-display text-2xl font-bold text-navy sm:text-3xl">{title}</h1>
            <div className="mt-5">
              <RegisterAccountToggle mode={accountType} />
            </div>
            <div className="mt-8 space-y-5">{children}</div>
            <p className="mt-8 text-center text-sm text-muted-foreground">
              {t("auth_has_account")}{" "}
              <Link href="/login" className="font-semibold text-brand hover:underline">
                {t("login")}
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

export function PhoneField({
  dialCode,
  onDialChange,
  national,
  onNationalChange,
  id = "reg-mobile",
}: {
  dialCode: string;
  onDialChange: (dial: string, countryCode: string) => void;
  national: string;
  onNationalChange: (v: string) => void;
  id?: string;
}) {
  const { t } = useLang();
  const selected = PHONE_COUNTRIES.find((c) => c.dial === dialCode) ?? PHONE_COUNTRIES[0];
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="typo-form-label text-[#111111]">
        {t("reg_mobile")} <span className="text-red-500">*</span>
      </label>
      <div className="flex gap-2">
        <select
          aria-label={t("reg_country")}
          value={selected.code}
          onChange={(e) => {
            const c = PHONE_COUNTRIES.find((x) => x.code === e.target.value) ?? PHONE_COUNTRIES[0];
            onDialChange(c.dial, c.code);
          }}
          className="h-11 w-[7.5rem] shrink-0 rounded-md border border-black/[0.14] bg-white px-2 text-sm"
        >
          {PHONE_COUNTRIES.map((c) => (
            <option key={c.code} value={c.code}>
              {c.flag} {c.dial}
            </option>
          ))}
        </select>
        <input
          id={id}
          type="tel"
          required
          value={national}
          onChange={(e) => onNationalChange(e.target.value)}
          placeholder={t("reg_mobile_placeholder")}
          className="h-11 w-full rounded-md border border-black/[0.14] bg-white px-3 text-sm"
        />
      </div>
    </div>
  );
}
