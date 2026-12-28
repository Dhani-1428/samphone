import { useEffect, useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { isAdminRole } from "@/lib/admin-access";
import { notifyNewArrivalChanged, setAdminNewArrival } from "@/lib/samphone-cloud";
import { cn } from "@/lib/utils";

export default function AdminNewArrivalToggle({
  productId,
  newArrival,
  className,
  onChanged,
}: {
  productId?: string;
  newArrival: boolean;
  className?: string;
  onChanged?: (next: boolean) => void;
}) {
  const { user } = useAuth();
  const admin = isAdminRole(user?.role);
  const [on, setOn] = useState(newArrival);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setOn(newArrival);
  }, [newArrival]);

  if (!admin || !productId) {
    return (
      <span
        className={cn(
          "text-[10px] font-semibold uppercase tracking-wide",
          on ? "text-sam" : "text-neutral-500",
          className,
        )}
      >
        {on ? "Yes" : "No"}
      </span>
    );
  }

  const choose = async (next: boolean) => {
    if (busy || next === on) return;
    setBusy(true);
    setOn(next);
    onChanged?.(next);
    try {
      await setAdminNewArrival(productId, next);
      notifyNewArrivalChanged(productId, next);
    } catch {
      setOn(!next);
      onChanged?.(!next);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={cn(
        "admin-seg inline-flex w-fit max-w-full shrink-0 self-start rounded-lg bg-[#EEF1F8] p-0.5",
        className,
      )}
      onClick={(e) => e.stopPropagation()}
      role="group"
      aria-label="New arrival"
    >
      <button
        type="button"
        disabled={busy}
        onClick={() => void choose(true)}
        className={cn(
          "shrink-0 whitespace-nowrap rounded-md px-2 py-1 text-[10px] font-bold uppercase tracking-wide transition-colors disabled:opacity-50",
          on ? "bg-white text-sam shadow-sm" : "text-neutral-500 hover:text-navy",
        )}
      >
        Yes
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => void choose(false)}
        className={cn(
          "shrink-0 whitespace-nowrap rounded-md px-2 py-1 text-[10px] font-bold uppercase tracking-wide transition-colors disabled:opacity-50",
          !on ? "bg-white text-neutral-700 shadow-sm" : "text-neutral-500 hover:text-navy",
        )}
      >
        No
      </button>
    </div>
  );
}
