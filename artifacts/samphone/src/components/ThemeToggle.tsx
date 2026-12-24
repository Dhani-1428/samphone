import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/contexts/ThemeContext";
import { useLang } from "@/contexts/LanguageContext";
import { cn } from "@/lib/utils";

/** Simple sun / moon theme toggle. */
export default function ThemeToggle({
  className,
  showLabel = false,
}: {
  className?: string;
  showLabel?: boolean;
}) {
  const { theme, toggleTheme } = useTheme();
  const { t } = useLang();
  const dark = theme === "dark";
  const aria = dark ? t("theme_switch_to_light") : t("theme_switch_to_dark");

  return (
    <button
      type="button"
      aria-pressed={dark}
      aria-label={aria}
      title={aria}
      data-testid="button-theme-toggle"
      onClick={toggleTheme}
      className={cn(
        "inline-flex h-7 shrink-0 items-center justify-center gap-1.5 rounded-md border border-black/[0.08] bg-white px-2 text-[#555555] outline-none transition-colors",
        "hover:bg-black/[0.03] focus-visible:ring-2 focus-visible:ring-sam/40",
        "dark:border-white/15 dark:bg-[#1B2436] dark:text-[#C5D0E8] dark:hover:bg-white/[0.06]",
        className,
      )}
    >
      {dark ? (
        <Sun className="h-3.5 w-3.5" strokeWidth={1.8} aria-hidden />
      ) : (
        <Moon className="h-3.5 w-3.5" strokeWidth={1.8} aria-hidden />
      )}
      {showLabel ? (
        <span className="typo-topbar hidden sm:inline">{dark ? t("theme_switch_to_light") : t("theme_switch_to_dark")}</span>
      ) : null}
    </button>
  );
}
