# SAMPHONE — Catalogue Performance Report

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`  
**Note:** No production deploy. Before = prior parallel reconcile / live probes; After = local code changes only.

## Before (measured baselines)

| Workload | Result |
|----------|--------|
| Parallel model membership reconcile | **1410 models** → CSV in prior run (~9 minutes class; serial crawl intentionally stopped) |
| EU `/products?limit=100` | ~1–2s class response (this session) |
| EU brands inventory (16 brands → models) | **~48s** wall time for full model list |
| Model API page size | Cap **200**; frontend awaits further pages |
| `_search_all_rows` | Hard cap **8000** rows |
| Model cache TTL | **120s** |

## After (this branch — local only)

| Change | Expected impact |
|--------|-----------------|
| `sync_attachment_posts` on tick | Extra live SELECTs + clone UPSERTs per tick — bounded by `product_limit` / `attachment_limit` |
| Restored `product_image_process` | Admin upload path only; no browse-path cost |
| Title/term sync available | Off by default (`SYNC_TITLES`); no steady-state cost |

No browse-query SQL shape changes in this branch beyond Soft Jelly documentation comments.

## Image loading (frontend — preserved)

- Model pages: `requireImage: false` so membership is not image-gated.
- CatalogImage fallback for placeholders / missing.
- Lazy-load below-the-fold remains a frontend concern; do not lazy-load primary PDP hero.

## Risks to avoid

- Stale Redis catalogue cache after sync without invalidation (tick already calls `_invalidate_website_caches_after_sync`).
- Running full PT Store serial crawl (previously stopped for time).
- Bulk recompress of CDN images.

## Next measured benchmarks (staging)

1. p50/p95 model page API with/without attachment sync warm.  
2. Soft Jelly search latency before/after attachment catch-up.  
3. Re-run parallel reconcile wall time after webapi membership deploy.
