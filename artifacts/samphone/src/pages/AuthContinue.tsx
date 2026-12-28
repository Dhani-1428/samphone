import { useEffect } from "react";
import { useLocation, useSearch } from "wouter";
import { useAuth } from "@/contexts/AuthContext";
import { isAdminUser, postLoginPath } from "@/lib/admin-access";
import { nextPathFromSearch } from "@/lib/safeRedirect";

/** Post-login landing so admins are sent to the panel after JWT session is ready. */
export default function AuthContinue() {
  const { user, isAuthenticated } = useAuth();
  const search = useSearch();
  const [, setLocation] = useLocation();
  const next = nextPathFromSearch(search);

  useEffect(() => {
    if (!isAuthenticated || !user) return;
    const dest = postLoginPath(user.role, next, user.email);
    if (isAdminUser(user) || dest.startsWith("/admin")) {
      window.location.assign(dest.startsWith("/admin") ? dest : "/admin");
      return;
    }
    setLocation(dest);
  }, [isAuthenticated, next, setLocation, user]);

  return (
    <div className="flex min-h-[50vh] items-center justify-center px-4 py-16">
      <p className="text-sm text-muted-foreground">Signing you in…</p>
    </div>
  );
}
