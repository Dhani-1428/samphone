import { useCallback, useRef, useState } from "react";
import { useTheme } from "@/contexts/ThemeContext";
import { useLang } from "@/contexts/LanguageContext";
import { cn } from "@/lib/utils";

type Props = {
  className?: string;
  /** Show “Pull down…” hint — website only. */
  showHint?: boolean;
};

const PULL_TRIGGER_PX = 40;
const PULL_MAX_PX = 80;
const CORD_BASE_PX = 110;
const BULB_W = 36;
const BULB_H = 44;

export default function ThemeBulbToggle({ className, showHint = true }: Props) {
  const { theme, toggleTheme } = useTheme();
  const { t } = useLang();
  const dark = theme === "dark";
  const [pull, setPull] = useState(0);
  const [busy, setBusy] = useState(false);
  const startY = useRef<number | null>(null);
  const maxPull = useRef(0);
  const handledByPull = useRef(false);

  const hint = dark ? t("theme_pull_for_light") : t("theme_pull_for_dark");
  const aria = dark ? t("theme_switch_to_light") : t("theme_switch_to_dark");

  const finishToggle = useCallback(() => {
    if (busy) return;
    setBusy(true);
    toggleTheme();
    setPull(0);
    maxPull.current = 0;
    window.setTimeout(() => setBusy(false), 380);
  }, [busy, toggleTheme]);

  const onPointerDown = (e: React.PointerEvent) => {
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    startY.current = e.clientY;
    maxPull.current = 0;
    handledByPull.current = false;
  };

  const onPointerMove = (e: React.PointerEvent) => {
    if (startY.current == null) return;
    const dy = Math.max(0, Math.min(PULL_MAX_PX, e.clientY - startY.current));
    maxPull.current = Math.max(maxPull.current, dy);
    setPull(dy);
  };

  const onPointerUp = () => {
    const shouldToggle = maxPull.current >= PULL_TRIGGER_PX;
    startY.current = null;
    if (shouldToggle) {
      handledByPull.current = true;
      finishToggle();
    } else {
      setPull(0);
    }
  };

  const onPointerCancel = () => {
    startY.current = null;
    maxPull.current = 0;
    setPull(0);
  };

  const onClick = () => {
    // Click / keyboard — skip if this gesture already toggled via pull.
    if (handledByPull.current) {
      handledByPull.current = false;
      return;
    }
    finishToggle();
  };

  const cordH = CORD_BASE_PX + pull * 0.65;

  return (
    <div
      className={cn(
        "relative inline-flex items-center gap-2.5",
        className,
      )}
      data-testid="theme-bulb-toggle"
    >
      {showHint ? (
        <p
          className={cn(
            "max-w-[7.5rem] text-right text-[9px] font-medium leading-snug tracking-[0.01em] sm:max-w-[9.5rem] sm:text-[10px]",
            "text-[#6B7280] dark:text-[#D5DCE8]",
          )}
          aria-hidden="true"
        >
          {hint}
        </p>
      ) : null}

      <button
        type="button"
        aria-pressed={dark}
        aria-label={aria}
        title={hint}
        data-testid="button-theme-toggle"
        className={cn(
          "relative flex h-[160px] w-12 shrink-0 touch-none select-none flex-col items-center justify-start",
          "rounded-md outline-none focus-visible:ring-2 focus-visible:ring-sam/40",
          busy && "pointer-events-none",
        )}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerCancel}
        onClick={onClick}
      >
        {/* Ceiling mount */}
        <span
          className="absolute top-0 h-[3px] w-3.5 rounded-full bg-[#9CA3AF] dark:bg-[#8B93A7]"
          aria-hidden
        />
        {/* Cord */}
        <span
          className="absolute left-1/2 top-[3px] w-[1.5px] -translate-x-1/2 rounded-full bg-[#6B7280] dark:bg-[#C5D0E8]"
          style={{ height: cordH }}
          aria-hidden
        />
        {/* Bulb + glow */}
        <span
          className="absolute left-1/2 -translate-x-1/2 transition-transform duration-150 ease-out"
          style={{ top: 3 + cordH, transform: `translateX(-50%) translateY(0)` }}
          aria-hidden
        >
          {!dark ? (
            <span
              className="pointer-events-none absolute left-1/2 top-1/2 h-9 w-9 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#F5C542]/45 blur-[7px]"
            />
          ) : null}
          <svg
            width={BULB_W}
            height={BULB_H}
            viewBox="0 0 18 22"
            fill="none"
            className={cn(
              "relative drop-shadow-sm transition-colors duration-300",
              dark ? "text-[#C5D0E8]" : "text-[#F5C542]",
            )}
          >
            <path
              d="M9 1.2c-3.2 0-5.8 2.5-5.8 5.6 0 2.1 1.1 3.9 2.7 5 .6.4.9 1 .9 1.7v1.1h4.4v-1.1c0-.7.3-1.3.9-1.7 1.6-1.1 2.7-2.9 2.7-5C14.8 3.7 12.2 1.2 9 1.2Z"
              fill="currentColor"
              stroke={dark ? "#5B6478" : "#E0A820"}
              strokeWidth="0.8"
            />
            {!dark ? (
              <path
                d="M7.2 7.1c.5-1.1 1.4-1.7 1.8-1.7.4 0 1.3.6 1.8 1.7"
                stroke="#FFF6D6"
                strokeWidth="0.9"
                strokeLinecap="round"
                opacity="0.9"
              />
            ) : (
              <path
                d="M7.2 7.1c.5-1.1 1.4-1.7 1.8-1.7.4 0 1.3.6 1.8 1.7"
                stroke="#C5D0E8"
                strokeWidth="0.8"
                strokeLinecap="round"
                opacity="0.35"
              />
            )}
            <rect x="6.2" y="14.4" width="5.6" height="1.5" rx="0.4" fill={dark ? "#6B7280" : "#C4A035"} />
            <rect x="6.6" y="16.1" width="4.8" height="1.3" rx="0.4" fill={dark ? "#5B6478" : "#A88628"} />
            <rect x="7.1" y="17.6" width="3.8" height="1.6" rx="0.5" fill={dark ? "#4B5563" : "#8F7220"} />
          </svg>
        </span>
      </button>

      {showHint ? (
        <span className="sr-only">{hint}</span>
      ) : null}
    </div>
  );
}
