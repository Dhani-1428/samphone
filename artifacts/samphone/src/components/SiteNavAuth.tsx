import { Link } from "wouter";
import { useAuth } from "@/contexts/AuthContext";
import { loginHref, registerHref } from "@/lib/safeRedirect";

/** Compact login / account controls for the header (JWT session). */
export function SiteNavAuth({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const go = () => onNavigate?.();

  if (user) {
    return (
      <div className="flex items-center gap-2 text-sm">
        <Link href="/account" onClick={go} className="font-medium hover:underline">
          Account
        </Link>
        <button
          type="button"
          className="text-[#6b7280] hover:underline"
          onClick={() => {
            void logout?.();
            go();
          }}
        >
          Log out
        </button>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-2 text-sm">
      <Link href={loginHref("/")} onClick={go} className="font-medium hover:underline">
        Log in
      </Link>
      <Link href={registerHref("/")} onClick={go} className="font-medium hover:underline">
        Register
      </Link>
    </div>
  );
}

export default SiteNavAuth;
