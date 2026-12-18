import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type CheckoutShipMethod = "dpd_ponto" | "standard" | "pickup";

export type CheckoutShipOption = {
  id: CheckoutShipMethod;
  title: string;
  subtitle?: string;
  free?: boolean;
  priceLabel?: string;
};

type Props = {
  value: CheckoutShipMethod;
  onChange: (next: CheckoutShipMethod) => void;
  options: CheckoutShipOption[];
  pontoPanel?: ReactNode;
};

export default function CheckoutShippingMethod({ value, onChange, options, pontoPanel }: Props) {
  return (
    <div className="space-y-3">
      <ul className="space-y-2">
        {options.map((opt) => {
          const selected = value === opt.id;
          return (
            <li key={opt.id}>
              <button
                type="button"
                onClick={() => onChange(opt.id)}
                className={cn(
                  "flex w-full items-start justify-between gap-3 rounded-2xl border px-4 py-3 text-left transition",
                  selected ? "border-[#243f9f] bg-[#F3F6FF]" : "border-[#E5E7EB] bg-white hover:border-[#C7D2FE]",
                )}
              >
                <span>
                  <span className="block text-sm font-semibold text-[#111]">{opt.title}</span>
                  {opt.subtitle ? <span className="mt-0.5 block text-xs text-[#6b7280]">{opt.subtitle}</span> : null}
                </span>
                <span className="shrink-0 text-sm font-medium tabular-nums text-[#111]">
                  {opt.priceLabel || (opt.free ? "Free" : "")}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {pontoPanel}
    </div>
  );
}
