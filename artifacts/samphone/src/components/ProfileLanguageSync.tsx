import { useEffect, useRef } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { LANG_OPTIONS, useLang, wasLangSetByUser, type Lang } from "@/contexts/LanguageContext";
import { patchCloudProfile } from "@/lib/samphone-cloud";

/** Keep website language in sync with the profile (same as the app). */
export default function ProfileLanguageSync() {
  const { user, login } = useAuth();
  const { lang, setLang } = useLang();
  const applied = useRef<string | null>(null);
  const pushed = useRef<string | null>(null);
  const userRef = useRef(user);
  userRef.current = user;

  // Profile → site, but never override an explicit header/menu pick.
  useEffect(() => {
    const next = (user?.language || "").toLowerCase();
    if (!next || applied.current === next) return;
    if (!LANG_OPTIONS.some((o) => o.id === next)) return;
    if (wasLangSetByUser()) return;
    applied.current = next;
    setLang(next as Lang);
  }, [user?.language, setLang]);

  // Site pick → profile, so reloads / other devices keep the same language.
  useEffect(() => {
    const snapshot = userRef.current;
    if (!snapshot?.email) return;
    if (!wasLangSetByUser()) return;
    if (!LANG_OPTIONS.some((o) => o.id === lang)) return;
    if ((snapshot.language || "").toLowerCase() === lang) {
      pushed.current = lang;
      return;
    }
    if (pushed.current === lang) return;
    pushed.current = lang;
    void patchCloudProfile({ language: lang })
      .then(() => {
        login({ ...snapshot, language: lang });
      })
      .catch(() => {
        /* Keep pushed set so 429 / transient API errors do not retry-storm auth. */
      });
  }, [lang, user?.email, user?.language, login]);

  return null;
}
