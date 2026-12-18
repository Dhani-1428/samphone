/** Fallback DPD international road bands when country is outside ES/PT. */

export type DpdIntlBands = { kg1: number; kg10: number };

const DEFAULT: DpdIntlBands = { kg1: 14.99, kg10: 24.99 };

/** Per-country overrides can be expanded later from the DPD rate card. */
const BY_COUNTRY: Record<string, DpdIntlBands> = {
  fr: { kg1: 12.99, kg10: 22.99 },
  de: { kg1: 12.99, kg10: 22.99 },
  it: { kg1: 13.99, kg10: 23.99 },
  nl: { kg1: 12.99, kg10: 22.99 },
  be: { kg1: 12.99, kg10: 22.99 },
  ie: { kg1: 15.99, kg10: 26.99 },
  gb: { kg1: 16.99, kg10: 28.99 },
  uk: { kg1: 16.99, kg10: 28.99 },
};

function countryKey(country: string | null | undefined): string {
  return (country || "").trim().toLowerCase().slice(0, 2);
}

export function dpdIntlRate(country: string | null | undefined): DpdIntlBands {
  const key = countryKey(country);
  return BY_COUNTRY[key] || DEFAULT;
}
