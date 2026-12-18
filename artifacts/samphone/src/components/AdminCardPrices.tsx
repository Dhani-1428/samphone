type Props = {
  productId: string;
  b2b?: number | null;
  b2c?: number | null;
  unavailableLabel?: string;
};

/** Admin-only dual price readout on the product page. */
export default function AdminCardPrices({ b2b, b2c, unavailableLabel = "n/a" }: Props) {
  const fmt = (n: number | null | undefined) =>
    n != null && Number.isFinite(n) && n > 0 ? `€${n.toFixed(2)}` : unavailableLabel;
  return (
    <div className="rounded-lg border border-dashed border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950">
      <div>
        <span className="font-semibold">B2B:</span> {fmt(b2b)}
      </div>
      <div>
        <span className="font-semibold">B2C:</span> {fmt(b2c)}
      </div>
    </div>
  );
}
