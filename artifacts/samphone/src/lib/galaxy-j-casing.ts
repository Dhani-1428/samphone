/** Normalize Galaxy J-series casing in catalog titles (e.g. galaxy j5 → Galaxy J5). */

export function capitalizeGalaxyJ(input: string): string {
  const raw = (input || "").trim();
  if (!raw) return raw;
  return raw.replace(/\b(galaxy)\s+j(\d[\w-]*)\b/gi, (_m, g: string, rest: string) => {
    return `${g[0].toUpperCase()}${g.slice(1).toLowerCase()} J${rest.toUpperCase()}`;
  });
}
