import { SHOP_ADDRESS_SHORT, SHOP_MAPS_EMBED, SHOP_NAME } from "@/lib/shop-location";

export default function ShopMap({ className = "" }: { className?: string }) {
  return (
    <iframe
      title={`${SHOP_NAME} — ${SHOP_ADDRESS_SHORT}`}
      src={SHOP_MAPS_EMBED}
      className={className || "h-full w-full border-0"}
      loading="lazy"
      referrerPolicy="no-referrer-when-downgrade"
      allowFullScreen
    />
  );
}
