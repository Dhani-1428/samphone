import { Link } from "wouter";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { loginHref, registerHref } from "@/lib/safeRedirect";

/** Compact login / account controls for the header (JWT session). */
export function SiteNavAuth({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const { t } = useLang();
  const go = () => onNavigate?.();

  if (user) {
    return (
      <div className="flex items-center gap-2 text-sm">
        <Link href="/account" onClick={go} className="font-medium hover:underline">
          {t("auth_my_account")}
        </Link>
        <button
          type="button"
          className="text-[#6b7280] hover:underline"
          onClick={() => {
            void logout?.();
            go();
          }}
        >
          {t("auth_logout")}
        </button>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-2 text-sm">
      <Link href={loginHref("/")} onClick={go} className="font-medium hover:underline">
        {t("login")}
      </Link>
      <span className="text-[#6b7280]" aria-hidden>
        |
      </span>
      <Link href={registerHref("/")} onClick={go} className="font-medium hover:underline">
        {t("registration")}
      </Link>
    </div>
  );
}

export default SiteNavAuth;
