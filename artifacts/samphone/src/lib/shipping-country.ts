/** EU shipping / dial-code countries — kept separate from RegisterAuthExtras so /account stays light. */

export const PHONE_COUNTRIES = [
  { code: "PT", name: "Portugal", dial: "+351", flag: "🇵🇹" },
  { code: "ES", name: "Spain", dial: "+34", flag: "🇪🇸" },
  { code: "FR", name: "France", dial: "+33", flag: "🇫🇷" },
  { code: "DE", name: "Germany", dial: "+49", flag: "🇩🇪" },
  { code: "IT", name: "Italy", dial: "+39", flag: "🇮🇹" },
  { code: "NL", name: "Netherlands", dial: "+31", flag: "🇳🇱" },
  { code: "BE", name: "Belgium", dial: "+32", flag: "🇧🇪" },
  { code: "AT", name: "Austria", dial: "+43", flag: "🇦🇹" },
  { code: "IE", name: "Ireland", dial: "+353", flag: "🇮🇪" },
  { code: "LU", name: "Luxembourg", dial: "+352", flag: "🇱🇺" },
  { code: "FI", name: "Finland", dial: "+358", flag: "🇫🇮" },
  { code: "SE", name: "Sweden", dial: "+46", flag: "🇸🇪" },
  { code: "DK", name: "Denmark", dial: "+45", flag: "🇩🇰" },
  { code: "PL", name: "Poland", dial: "+48", flag: "🇵🇱" },
  { code: "CZ", name: "Czechia", dial: "+420", flag: "🇨🇿" },
  { code: "SK", name: "Slovakia", dial: "+421", flag: "🇸🇰" },
  { code: "HU", name: "Hungary", dial: "+36", flag: "🇭🇺" },
  { code: "RO", name: "Romania", dial: "+40", flag: "🇷🇴" },
  { code: "BG", name: "Bulgaria", dial: "+359", flag: "🇧🇬" },
  { code: "HR", name: "Croatia", dial: "+385", flag: "🇭🇷" },
  { code: "SI", name: "Slovenia", dial: "+386", flag: "🇸🇮" },
  { code: "GR", name: "Greece", dial: "+30", flag: "🇬🇷" },
  { code: "CY", name: "Cyprus", dial: "+357", flag: "🇨🇾" },
  { code: "MT", name: "Malta", dial: "+356", flag: "🇲🇹" },
  { code: "EE", name: "Estonia", dial: "+372", flag: "🇪🇪" },
  { code: "LV", name: "Latvia", dial: "+371", flag: "🇱🇻" },
  { code: "LT", name: "Lithuania", dial: "+370", flag: "🇱🇹" },
] as const;

/** Account country label used for DPD rates. Accepts an ISO code or an English name. */
export function shippingCountryName(value: unknown): string {
  const raw = (typeof value === "string" ? value : value == null ? "" : String(value)).trim();
  if (!raw) return "Portugal";
  const key = raw.toLowerCase();
  const hit = PHONE_COUNTRIES.find((c) => c.code.toLowerCase() === key || c.name.toLowerCase() === key);
  return hit?.name || raw;
}

export function toE164(dial: string, national: string): string | null {
  const digits = national.replace(/\D/g, "").replace(/^0+/, "");
  if (digits.length < 6) return null;
  const d = dial.startsWith("+") ? dial : `+${dial}`;
  return `${d}${digits}`;
}

export function isValidE164(value: string): boolean {
  return /^\+[1-9]\d{7,14}$/.test(value.trim());
}
