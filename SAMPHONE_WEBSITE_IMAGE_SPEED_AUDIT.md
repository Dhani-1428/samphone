# SAMPHONE — Website Image Loading Speed Audit

**Date:** 2026-12-18  
**Workstream:** Website speed (independent of catalogue backlog)  
**Method:** Frontend code inspection + HTTP-only size/timing probes  
**Constraints observed:** No production code changes, no deploy, no Hostinger MySQL, no Cloudflare/DNS/service changes.

---

## 1. Frontend loading map

| Surface | Component | URL path | `loading` | `srcset` / `sizes` |
|---------|-----------|----------|-----------|-------------------|
| Category / model grids | `WooProductCard` | `getPrimaryImageUrl` → `normalizeCatalogImageUrl` → `preferOriginalUpload` | **`eager`** (all cards) | None |
| Search hits | `SmartSearch` | same normalize | `lazy` | None |
| PDP hero | `ProductImageGallery` | normalize on all gallery URLs | **`eager`** (correct for LCP) | None |
| PDP thumbs | same | same full originals | default | None |
| Hero banners | `Hero` | curated + normalize | first eager, rest lazy | `sizes` present (banner only) |
| Cart / checkout / popup | `CatalogImage` | various | mostly default | None |

**Shared primitive:** `CatalogImage` — single `<img src>`, no width/height attributes, no `srcset`.

**Confirmed rewrite** (`artifacts/samphone/src/config/samphone.ts`):

```ts
export function preferOriginalUpload(src: string): string {
  return src.replace(/-\d+x\d+(?=\.(?:png|jpe?g|webp|gif))/i, "");
}
```

Called from every `normalizeCatalogImageUrl` success path.

---

## 2. Prior host probe (session baseline)

| Check | Result |
|-------|--------|
| Image host HTTP | 200 |
| Total time (prior probe) | 32.3 ms |
| Placeholder size | 30.3 KB |
| Cache-Control | 7 days |

---

## 3. HTTP evidence — 20 real product originals

**Sample:** first 20 unique non-placeholder product images from `GET https://www.samphone.eu/cloud-api/products?limit=40`.

| Metric | Measured |
|--------|----------|
| API URLs already carrying `-WxH` | **0 / 20** (API already serves unsized paths) |
| Originals reachable | **20 / 20** |
| Original size min / median / max | **8.5 / 199.5 / 807.0 KB** |
| Original transfer time min / median / max | **147.6 / 226.6 / 570.9 ms** (full GET when HEAD lacked length) |

### WordPress sized variants (constructed `-WxH` URLs)

| Variant | Available | Median size | Median size vs original |
|---------|-----------|-------------|-------------------------|
| 150×150 | 20/20 | 11.0 KB | **6%** |
| 300×300 | 20/20 | 35.3 KB | **18%** |
| 600×600 | 18/20 | 120.8 KB | 56% |
| 768×768 | 17/20 | 195.3 KB | 84% |
| 1024×1024 | 16/20 | 227.3 KB | 97% |

**Interpretation:** For grid cells (~150–300 CSS px), a **300×300** derivative is available for every sampled asset and is ~**5.6× smaller** than the median original the storefront currently downloads. Larger WP sizes exist for most assets but converge toward original weight.

**Example rows (original → 300×300):**

| wc_id | Original | 300×300 |
|-------|----------|---------|
| 49541 | 243.9 KB / 163 ms | 36.0 KB |
| 35554 | 640.2 KB / 237 ms | 102.3 KB |
| 40529 | 807.0 KB / 387 ms | 126.0 KB |
| 37890 | 8.5 KB / 287 ms | 6.1 KB |

Raw probe dump: `/tmp/samphone_image_speed_audit.json` (local session).

---

## 4. Impact model (grids)

Assumptions for a typical model/category viewport: **24 product cards**, all with `loading="eager"`, each using median original.

| Scenario | Bytes / card | Bytes / 24 cards | Notes |
|----------|--------------|------------------|-------|
| Current (full original) | ~200 KB | **~4.8 MB** | Plus parallel contention |
| Prefer 300×300 | ~35 KB | **~0.85 MB** | ~**82% less** image weight |
| Prefer 150×150 | ~11 KB | **~0.26 MB** | May look soft on 2× displays |

Compounding issues:

1. `preferOriginalUpload` forces largest file even if API later returns a sized URL.  
2. Grid cards use **`loading="eager"`**, so below-the-fold cards compete with LCP.  
3. No `srcset` / `sizes`, so DPR and layout width are ignored.  
4. No intrinsic `width`/`height` on `CatalogImage` → layout-shift risk when CSS aspect is incomplete.

PDP hero eager-loading a high-quality original is reasonable; PDP **thumb strip** reusing full originals is not.

---

## 5. Evidence-based optimisation plan (approval required before code)

**Do not implement until approved. Staging / PR only.**

### P0 — Stop over-fetching on grids (frontend-only)

1. **Split URL policy by surface**
   - Grids / search / cart thumbs: prefer a WP size (candidate **300×300**, fallback 150×150, then original if 404).
   - PDP main image: keep original (or 768/1024 when available).
2. Replace blanket `preferOriginalUpload` inside `normalizeCatalogImageUrl` with something like `preferSizedUpload(src, { width, height })` + optional `preferOriginalUpload` for PDP only.
3. Change `WooProductCard` image `loading` from **`eager` → `lazy`**, keep first row or LCP candidate eager if needed.
4. Add `width`/`height` (or CSS aspect-ratio already present) on `CatalogImage` for CLS.

### P1 — Responsive delivery

5. Emit `srcset` for 150 / 300 / 600 (only URLs that HEAD as 200 in a pre-check or known WP sizes).  
6. Set `sizes` for card layout (e.g. `(max-width:640px) 45vw, 200px`).

### P2 — API / cache (separate approval)

7. Optionally have cloud-api return sized URLs for list endpoints so clients need not rewrite.  
8. Re-measure Cache-Control on product uploads (prior placeholder probe: 7 days).

### Explicit non-goals for this plan

- No catalogue membership / Soft Jelly / attachment sync work.  
- No bulk recompress of PT CDN originals.  
- No Hostinger MySQL work.  
- No production deploy without approval.

---

## 6. Proposed verification after approval

1. Unit tests: sized URL rewrite + 404 fallback to original.  
2. HTTP re-probe: same 20 SKUs, assert median grid URL ≤ ~40 KB.  
3. Lighthouse / WebPageTest on one brand + one model page (lab only).  
4. Visual spot-check: Soft Jelly colour cards and PDP zoom remain sharp enough.

---

## 7. Status

| Item | Status |
|------|--------|
| Frontend audit | **Complete** |
| HTTP size/timing sample (n=20) | **Complete** |
| Optimisation plan drafted | **Complete** |
| Code change / deploy | **Blocked — awaiting approval** |
| Catalogue backlog | **Untouched** |
