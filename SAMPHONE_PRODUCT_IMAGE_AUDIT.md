# SAMPHONE — Product Image Audit

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`  
**Scope:** Read-only probes of public EU API + PT Store. No production image rewrites.

## Pipeline inventory

| Component | Status |
|-----------|--------|
| PT CDN (`samphone.pt/wp-content/uploads/…`) | Primary catalogue image source |
| EU `uploads/products/` | Admin / image-finder overrides only |
| `backend/product_image_process.py` | **Restored on this branch** (was missing from git; VPS still had import) |
| Attachment posts in clone | Historically **not** synced with `_thumbnail_id` — `sync_attachment_posts` added |
| Placeholder detection | `catalog_images.is_placeholder_image` / `product_has_real_image` |

## Measured sample (EU `/products`, n=300)

| Classification | Count |
|----------------|-------|
| Genuine URL present | **300** |
| Missing image field | **0** |
| Placeholder / banner / `GOOG.png` pattern | **0** in this first-300 browse page |
| HEAD/Range reachability (40 URLs) | **40 OK / 0 broken** |

Browse-first pages are heavily PT CDN populated. This does **not** prove every membership product has a genuine image — model pages intentionally keep placeholder products (`require_image=false` / `requireImage: false`).

## Soft Jelly image probe

| Metric | Measured |
|--------|----------|
| EU search `SOFT JELLY` total | **231** |
| PT Store search total | **312** |
| Sample of 100 EU Soft Jelly with `samphone.pt` host | **100** |
| Generic `GOOG.png` in that sample | **1** |

EU Soft Jelly count < PT search count is expected (search vs taxonomy membership, collapse, publication filters). The single `GOOG.png` hit is a **wrong/generic assignment**, not a missing URL — treat as genuine-URL-but-incorrect-asset.

## Processor contract (restored)

`process_product_upload_safe(data, preserve_crop=False)`:

- Letterbox / fit onto white **1080×1080** JPEG (quality 88).
- Falls back to `{processed: False}` if Pillow missing or decode fails (caller keeps original bytes).
- **Does not** touch existing PT CDN originals.

## Recommendations (non-prod)

1. Run `python -m jobs.sync_catalog --attachments` against **clone** with `LIVE_MYSQL_*` read-only.  
2. Do not bulk-recompress CDN originals.  
3. Flag shared generic filenames (`GOOG.png`, banners) as non-genuine in audits even when HTTP 200.  
4. Keep model-page membership when images are placeholders.
