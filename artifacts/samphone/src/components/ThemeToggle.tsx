import ThemeBulbToggle from "@/components/ThemeBulbToggle";
import { cn } from "@/lib/utils";

/** Website theme control — hanging pull-cord bulb with hint copy. */
export default function ThemeToggle({
  className,
  showLabel = false,
}: {
  className?: string;
  /** Kept for call-site compatibility; hint text is always shown on web. */
  showLabel?: boolean;
}) {
  return (
    <ThemeBulbToggle
      className={cn(showLabel ? "min-w-[7rem]" : undefined, className)}
      showHint
    />
  );
}
