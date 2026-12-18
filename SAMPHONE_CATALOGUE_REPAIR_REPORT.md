# Samphone Catalogue Repair Report

**Date:** 2026-12-18  
**Environment:** Local implementation only — **no production deploy / restart / sync / DB writes**

## Root causes repaired

### A. Model lists hid WooCommerce placeholder images

**Symptom:** Products exist on PT and in EU DB/PDP but vanish from `/products?model=` (e.g. iPhone 17E BACK COVER+FRAME 50653–50655).

**Cause:** `require_image` / `product_has_real_image` applied on model membership paths (Catalog MySQL already fixed earlier; WC cached/direct/scan + memory_store still stripped).

**Fix:**
- `backend/services/catalog_service.py` — model branch does not apply `require_image` (kept from prior commit).
- `backend/woocommerce_api.py` — `_apply_post_filters(..., require_image=False)` when `model` / `model_wc_id` set (direct, scan, cached).
- `backend/memory_store.py` — skip image filter for model queries.

### B. Authoritative category membership lost to brand heuristics

**Symptom:** iPad parts with real images (e.g. 44143) present on EU PDP with `model_wc_id=548` but absent from model API.

**Cause:** `product_matches_model` required Apple family tokens (`iphone`/`apple`) **before** honouring exact `model_wc_id`. Titles like `IPAD AIR/5TH GEN TOUCH BLACK` failed. Classifier also emitted brand `Ipad` via `firstword()`.

**Fix:**
- `backend/model_match.py` — exact `model_wc_id` match runs after Note/conflict guards, **before** brand-token gate; Apple family includes `ipad`/`ipod`/`iwatch`.
- `backend/woocommerce_classify.py` — `IPAD`/`IWATCH`/part keywords; Multi-Brand/accessory fallbacks use `phone_brand` before `firstword`.
- `backend/services/catalog_service.py` — normalize line brands (`Ipad`/`Iphone`/…) to taxonomy model brand.
- Frontend `model-aliases.ts` — Apple family parity with backend.

### C. Frontend model pages could truncate large models

**Cause:** `fetchCloudProductsForModel` kicked off remaining pages with `void …` and returned immediately.

**Fix:** Await `fetchCloudAllProducts` when `hasMore`.

### D. Placeholder presentation

**Fix:** `CatalogImage` maps empty/placeholder URLs to neutral SVG fallback (cards already had a similar fallback).

### E. Frontend undid backend membership (follow-up)

**Symptom:** Even after API returned placeholders, model pages still hid them.

**Cause:** `filterCatalogForCustomer` always required `catalogHasRealImage`.

**Fix:** Optional `{ requireImage: false }` — used by `ModelCatalogPage` and BrandPage model view; browse/search keep the default image gate.

## Sync layer

Reviewed `jobs/sync_catalog.py`:
- Full product walk with checkpoint resume (`post_sync_after_id`).
- Bounded batches; reconnect per batch.
- Term relationships UPSERT; empty meta overwrite refused.
- `CHANGED_META_KEYS` includes `_product_attributes`, gallery, thumbnail, prices/stock.

No destructive delete-on-missing. No production sync run.

## Files touched (this parity pass)

| Area | Files |
| --- | --- |
| Backend membership | `model_match.py`, `woocommerce_classify.py`, `catalog_service.py`, `woocommerce_api.py`, `memory_store.py` |
| Frontend | `samphone-cloud.ts`, `CatalogImage.tsx`, `model-aliases.ts` |
| Tooling / tests | `scripts/reconcile_model_membership.py`, `tests/test_model_membership_fallbacks.py`, `tests/test_sync_catalog_pagination.py` |
| Reports | `SAMPHONE_*` deliverables + CSV |

## Repair counts (code-level)

| Item | Count |
| --- | --- |
| Membership filter defects fixed | 2 classes (placeholder + WC-id/brand) |
| Classify / brand mapping repairs | IPAD/Watch line + fallback brand |
| Frontend completeness repairs | Pagination await + image fallback |
| Products repaired in production DB | **0** (no prod writes; data already present) |
| Model assignments repaired in production | **0** (await webapi deploy) |
| Local unit proofs | Placeholder + iPad WC-id membership tests passing |

## Intentionally unchanged

- Browse/search still use `require_image` (membership ≠ browse visibility).
- Clerk / JWT / MFA / Redis / payments / auth surfaces untouched.
- No production sync or schema migrations.
