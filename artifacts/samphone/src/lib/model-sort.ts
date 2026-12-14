/** Series order for model menus: newer generation first, then Pro Max → Pro → base. */

function iphoneVariant(name: string): number {
  const n = name.toLowerCase();
  if (n.includes("pro max")) return 95;
  if (/\bpro\b/.test(n)) return 85;
  if (n.includes("plus")) return 75;
  if (/\bair\b/.test(n)) return 65;
  if (/\bmini\b/.test(n)) return 55;
  if (/\b(fe|lite)\b/.test(n)) return 40;
  if (/\b[0-9]\s*[eg]\b/.test(n) || /\b(17e|16e|16g|17g)\b/.test(n)) return 30;
  return 50;
}

function galaxyVariant(name: string): number {
  const n = name.toLowerCase();
  if (n.includes("ultra")) return 90;
  if (n.includes("plus") || n.includes("+")) return 80;
  if (/\bfe\b/.test(n)) return 60;
  if (n.includes("edge")) return 70;
  return 50;
}

function seriesRank(name: string): number {
  const n = name.toLowerCase();

  let m = n.match(/galaxy\s*s\s*(\d{1,2})\b/);
  if (m) return 600_000 + Number(m[1]) * 1000 + galaxyVariant(n);

  m = n.match(/galaxy\s*z\s*(?:fold|flip)\s*(\d{1,2})?/) ?? n.match(/galaxy\s*z\s*(\d{1,2})\b/);
  if (m) return 550_000 + Number(m[1] || 0) * 1000 + galaxyVariant(n);

  m = n.match(/galaxy\s*a\s*(\d{1,2})\b/);
  if (m) return 500_000 + Number(m[1]) * 1000 + galaxyVariant(n);

  m = n.match(/galaxy\s*m\s*(\d{1,2})\b/);
  if (m) return 480_000 + Number(m[1]) * 1000 + galaxyVariant(n);

  m = n.match(/galaxy\s*note\s*(\d{1,2})\b/);
  if (m) return 520_000 + Number(m[1]) * 1000 + galaxyVariant(n);

  m = n.match(/ipad(?:\s+pro|\s+air|\s+mini)?[^0-9]*(\d{1,2})/);
  if (m) {
    let bonus = 50;
    if (n.includes("pro")) bonus = 90;
    else if (n.includes("air")) bonus = 80;
    else if (n.includes("mini")) bonus = 60;
    return 700_000 + Number(m[1]) * 1000 + bonus;
  }

  m = n.match(/(?:redmi|poco)\s*note?\s*(\d{1,2})/) ?? n.match(/(?:redmi|poco)\s*(\d{1,2})/);
  if (m) return 400_000 + Number(m[1]) * 1000;

  m = n.match(/pixel\s*(\d{1,2})\b/);
  if (m) return 450_000 + Number(m[1]) * 1000 + (n.includes("pro") ? 80 : 50);

  m = n.match(/(?:reno|find|magic)\s*(\d{1,2})\b/);
  if (m) return 380_000 + Number(m[1]) * 1000 + (n.includes("pro") ? 80 : 50);

  m = n.match(/(?:oneplus|nord|honor|nova|mate)\s*(\d{1,2})\b/);
  if (m) return 370_000 + Number(m[1]) * 1000;

  m = n.match(/\b[a-z]\s*(\d{1,3})\b/);
  if (m) return 200_000 + Number(m[1]) * 1000;

  return 0;
}

export function modelSerialRank(name: string): number {
  const raw = name || "";
  const n = raw.toLowerCase();

  if (/iphone\s+se\b/.test(n)) {
    const years = [...raw.matchAll(/\b(20[1-3]\d)\b/g)].map((y) => Number(y[1]));
    const year = years.length ? Math.max(...years) : 2016;
    return 900_000 + Math.max(1, year - 2009) * 1000 + 15;
  }

  const iphone = n.match(/iphone\s+(\d{1,2})/);
  if (iphone) return 900_000 + Number(iphone[1]) * 1000 + iphoneVariant(n);

  if (/iphone\s+xs\s*max/.test(n)) return 900_000 + 10_000 + 98;
  if (/iphone\s+xs/.test(n)) return 900_000 + 10_000 + 90;
  if (/iphone\s+xr/.test(n)) return 900_000 + 10_000 + 85;
  if (/iphone\s+x\b/.test(n)) return 900_000 + 10_000 + 80;

  const years = [...raw.matchAll(/\b(20[1-3]\d)\b/g)].map((y) => Number(y[1]));
  if (years.length) return Math.max(...years) * 10_000 + seriesRank(n);

  const series = seriesRank(n);
  if (series > 0) return series;

  const gens = [...raw.matchAll(/\b(\d{1,2})\b/g)]
    .map((x) => Number(x[1]))
    .filter((x) => x >= 3 && x <= 99);
  return gens.length ? Math.max(...gens) * 1000 : 0;
}

/** Newer models first. Same generation stays together (17 Pro Max, 17 Pro, 17). */
export function compareModelSerial(a: string, b: string): number {
  const diff = modelSerialRank(b) - modelSerialRank(a);
  if (diff !== 0) return diff;
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
}

export function sortModelLabels(labels: string[]): string[] {
  return [...labels].sort(compareModelSerial);
}
