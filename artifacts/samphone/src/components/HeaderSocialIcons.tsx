import { cn } from "@/lib/utils";

/** Optional header social row — no-op friendly placeholder. */
export default function HeaderSocialIcons({ className }: { className?: string }) {
  return <div className={cn("hidden", className)} aria-hidden />;
}
