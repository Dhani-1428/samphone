import { LogOut, Shield } from "lucide-react";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useLang } from "@/contexts/LanguageContext";
import type { AuthUser } from "@/contexts/AuthContext";
import { ACCOUNT_NAV, type AccountSectionId } from "@/components/account/account-sections";
import { isAdminUser, ADMIN_HOME } from "@/lib/admin-access";

type Props = {
  user: AuthUser;
  section: AccountSectionId;
  onNavigate: (id: AccountSectionId) => void;
  onLogout: () => void;
};

export default function AccountSidebar({ user, section, onNavigate, onLogout }: Props) {
  const { t } = useLang();
  const initials = String(user?.name || user?.email || "?")
    .split(/\s+/)
    .map((p) => (p && p[0] ? p[0] : ""))
    .join("")
    .slice(0, 2)
    .toUpperCase() || "?";

  return (
    <aside className="h-fit overflow-hidden rounded-xl border border-black/[0.06] bg-white shadow-sm lg:sticky lg:top-24">
      <div className="flex items-center gap-3 border-b border-black/[0.06] p-5">
        <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-brand font-display text-lg font-bold text-white shadow-inner">
          {initials}
        </div>
        <div className="min-w-0">
          <p className="truncate font-semibold text-navy">{user?.name || user?.email || "—"}</p>
          <p className="truncate text-xs text-[#5B6B86]">{user?.email || ""}</p>
        </div>
      </div>

      <nav className="p-3 space-y-4 max-h-[calc(100vh-12rem)] overflow-y-auto hide-dropdown-scrollbar">
        {isAdminUser(user) ? (
          <Link
            href={ADMIN_HOME}
            className="flex items-center gap-2.5 rounded-lg bg-brand px-3 py-2 text-sm font-semibold text-white"
          >
            <Shield className="h-4 w-4 shrink-0" />
            Admin panel
          </Link>
        ) : null}
        {ACCOUNT_NAV.map((group) => (
          <div key={group.titleKey ?? "misc"}>
            {group.titleKey ? (
              <p className="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                {t(group.titleKey)}
              </p>
            ) : null}
            <ul className="space-y-0.5">
              {group.items.map((item) => {
                const active = section === item.id;
                const Icon = item.icon;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => onNavigate(item.id)}
                      className={cn(
                        "flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors",
                        active
                          ? "bg-brand text-white shadow-sm"
                          : "text-navy/80 hover:bg-[#EEF1F8]",
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0 opacity-90" />
                      <span className="truncate">{t(item.labelKey)}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-black/[0.06] p-3">
        <Button
          variant="ghost"
          className="w-full justify-start gap-2 text-brand hover:bg-[#EEF1F8] hover:text-brand-dark"
          onClick={onLogout}
        >
          <LogOut className="h-4 w-4" />
          {t("auth_logout")}
        </Button>
      </div>
    </aside>
  );
}
