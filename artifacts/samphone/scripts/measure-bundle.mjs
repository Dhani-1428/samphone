#!/usr/bin/env node
/**
 * Repeatable production-build transfer estimate from dist/public/index.html refs.
 * Run after `pnpm build`. Does not invent Lighthouse scores.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dist = path.join(root, "dist/public");
const htmlPath = path.join(dist, "index.html");

function fmt(n) {
  return `${(n / 1024).toFixed(1)} KB`;
}

if (!fs.existsSync(htmlPath)) {
  console.error("Missing dist/public/index.html — run pnpm build first.");
  process.exit(1);
}

const html = fs.readFileSync(htmlPath, "utf8");
const refs = [...html.matchAll(/(?:src|href)="(\/)?(assets\/[^"]+)"/g)].map((m) => m[2]);

let jsRaw = 0;
let jsGz = 0;
let cssRaw = 0;
let cssGz = 0;
const initial = [];

for (const rel of refs) {
  const file = path.join(dist, rel);
  if (!fs.existsSync(file)) continue;
  const buf = fs.readFileSync(file);
  const gz = gzipSync(buf).length;
  initial.push({ rel, bytes: buf.length, gz });
  if (rel.endsWith(".js")) {
    jsRaw += buf.length;
    jsGz += gz;
  } else if (rel.endsWith(".css")) {
    cssRaw += buf.length;
    cssGz += gz;
  }
}

const assetsDir = path.join(dist, "assets");
const wanted = ["Account", "ProductPage", "ModelCatalogPage", "CheckoutPage"];
const routeChunks = [];
if (fs.existsSync(assetsDir)) {
  for (const prefix of wanted) {
    const matches = fs
      .readdirSync(assetsDir)
      .filter((n) => n.startsWith(`${prefix}-`) && n.endsWith(".js"))
      .map((n) => {
        const p = path.join(assetsDir, n);
        const st = fs.statSync(p);
        return { n, p, mtime: st.mtimeMs, bytes: st.size };
      })
      .sort((a, b) => b.mtime - a.mtime);
    if (matches[0]) {
      const buf = fs.readFileSync(matches[0].p);
      routeChunks.push({
        rel: `assets/${matches[0].n}`,
        bytes: buf.length,
        gz: gzipSync(buf).length,
      });
    }
  }
}

const report = {
  measuredAt: new Date().toISOString(),
  dist,
  method: "index.html modulepreload/script/link refs only",
  initialJsBytes: jsRaw,
  initialJsGzipBytes: jsGz,
  initialCssBytes: cssRaw,
  initialCssGzipBytes: cssGz,
  initialTotalBytes: jsRaw + cssRaw,
  initialTotalGzipBytes: jsGz + cssGz,
  initialAssets: initial,
  sampleRouteChunks: routeChunks,
};

const outPath = path.join(root, "bundle-measure.json");
fs.writeFileSync(outPath, JSON.stringify(report, null, 2));

console.log("SAMPHONE bundle measure (index.html initial transfer)");
console.log(`  JS:    ${fmt(jsRaw)} raw / ${fmt(jsGz)} gzip`);
console.log(`  CSS:   ${fmt(cssRaw)} raw / ${fmt(cssGz)} gzip`);
console.log(`  Total: ${fmt(jsRaw + cssRaw)} raw / ${fmt(jsGz + cssGz)} gzip`);
console.log("Initial assets:");
for (const c of initial) {
  console.log(`  ${fmt(c.bytes).padStart(10)}  ${c.rel}`);
}
console.log("Sample lazy routes:");
for (const c of routeChunks) {
  console.log(`  ${fmt(c.bytes).padStart(10)}  ${c.rel}`);
}
console.log(`wrote ${outPath}`);
