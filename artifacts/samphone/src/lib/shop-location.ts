/** Canonical SAMPHONE shop pin — Rua da Palma 221-223, Lisboa. */
export const SHOP_NAME = "SAMPHONE";
export const SHOP_ADDRESS = "Rua da Palma N.221–223, 1100-391 Lisboa, Portugal";
export const SHOP_ADDRESS_SHORT = "Rua da Palma N.221–223, Lisboa";
export const SHOP_LAT = 38.718704;
export const SHOP_LNG = -9.135879;

const MAP_QUERY = "SAMPHONE Rua da Palma 221-223 1100-391 Lisboa Portugal";

export const SHOP_MAPS_LINK = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(MAP_QUERY)}`;

/** www.google.com is allowed by the live CSP frame-src. Query resolves the SAMPHONE listing. */
export const SHOP_MAPS_EMBED =
  "https://www.google.com/maps/embed?origin=mfe&pb=!1m3!2m1!1sSAMPHONE+Rua+da+Palma+221-223,+1100-391+Lisboa!6i17!3m1!1spt!5m1!1spt";
