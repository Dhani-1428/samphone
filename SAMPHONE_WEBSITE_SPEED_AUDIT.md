# SAMPHONE — Website speed audit (frontend)

**Date:** 2026-12-18  
**Constraint:** Frontend-only. No media library recompression. No invented image CDNs.

## Baseline (pre-change)

From `SAMPHONE_FRONTEND_BASELINE.md` / image audit:

- Main `index-*.js` **~1260 KB** raw (static imports of all routes in local tree).
- `preferOriginalUpload()` stripped `-WxH` → grids fetched ~full originals (sample n=20: median original ~200 KB vs 300×300 ~35 KB).
- Product cards used eager loading in older trees; cards now lazy + card-sized URLs.

## Changes implemented

### A. Product images

| Context | Strategy |
|---------|----------|
| Product cards | `getPrimaryImageUrl(..., { size: "card" })` → WP `-300x300`; `loading="lazy"`; `decoding="async"`; `fetchPriority="low"`; width/height 300 |
| Search | thumb (`-150x150`) |
| Cart line previews | thumb |
| PDP main | detail (`-768x768`); eager + `fetchPriority="high"` |
| PDP thumbs / zoom strip | thumb; lazy |
| Color matching | gallery helpers still normalise to **original** keys so swatch matching does not break |
| Banners / `/banners/` | unchanged (not rewritten to `-WxH`) |
| 404 derivative | `CatalogImage` falls back once to original upload |

Pure helpers live in `src/lib/catalog-image-url.ts` (unit-tested without Vite env).

### B. Lazy routes / JS

- `src/lib/route-pages.ts` + `lazy-page.ts`: route-level `React.lazy` with single chunk-reload recovery.
- `App.tsx`: Home + NotFound eager; other store/admin pages behind `Suspense`.
- Account stays off `RegisterAuthExtras` (uses `shipping-country`).

### C. Build hygiene

- `prebuild` → `clean-public-build-artifacts.mjs` strips hashed JS/CSS from `public/` so Vite does not re-ingest stale chunks.
- `scripts/measure-bundle.mjs` measures **index.html initial refs only**.

### D. API / CSS / mobile

- No backend API changes.
- No redesign; preserved brand UI.
- Mobile: card lazy + sized thumbs reduce cellular bytes; hero LCP remains eager/`fetchPriority=high` in `Hero.tsx`.

## Measured bundle (local production build)

Method: `pnpm build` then `pnpm test:perf-bundle` (`measure-bundle.mjs`).

| Metric | Baseline (local, static routes) | After |
|--------|----------------------------------|-------|
| Main `index-*.js` | **~1260 KB** raw | **~900 KB** raw (−~28%) |
| Initial JS (html refs: index+react+react-dom+radix+motion) | not fully totaled in baseline | **~1307 KB** raw / **~417 KB** gzip |
| Initial CSS | ~236 KB raw (baseline note) | **~186 KB** raw / **~30 KB** gzip |
| Lazy `Account-*.js` | (in main) | **~34 KB** |
| Lazy `ProductPage-*.js` | (in main) | **~46 KB** |
| Lazy `ModelCatalogPage-*.js` | (in main) | **~7 KB** |

**Not measured here (tooling unavailable / not run):** field LCP, CLS, INP, real mobile RUM, Lighthouse CI, live product-card byte waterfalls on samphone.eu. Image byte savings are supported by prior HTTP sampling (300×300 vs original) plus code path changes; re-verify on deploy with DevTools Network.

## Remaining bottlenecks

- Main index still ~900 KB (Clerk/shell/catalog contexts).
- Framer Motion + Radix still in initial modulepreload set.
- Fonts still load from Google Fonts (render-blocking risk on slow mobile).
