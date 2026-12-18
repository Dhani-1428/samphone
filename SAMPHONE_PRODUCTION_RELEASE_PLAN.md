# Samphone Catalogue Parity — Production Release Plan

**Status:** READY FOR REVIEW — **DO NOT DEPLOY** without separate written approval  
**Date:** 2026-12-18

## Why this is separate from the security release

Catalogue membership fixes are orthogonal to Clerk TLS, JWT, MFA, Redis, and payment integrity. Do **not** fold dirty-tree / non-allowlist security work into this deploy.

## Deployment scope (catalogue only)

### Include

| Component | Change summary |
| --- | --- |
| **webapi** | Model membership: skip `require_image` on model paths (Catalog + WC + memory); `model_wc_id` before brand heuristics; classify IPAD→Apple; line-brand normalize |
| **frontend (Vercel / artifacts/samphone)** | Await model pagination; CatalogImage placeholder fallback; Apple family aliases |

### Exclude

- Clerk / JWT / MFA / Redis security settings  
- Payment integrations  
- Unrelated auth routes  
- Production MySQL sync jobs / LIVE_MYSQL writes  
- Schema migrations (none required for this membership fix)

## Commits / code to ship

Ship the catalogue membership commits from this branch (after review), including at minimum:

- Prior: model-page `require_image` removal in `catalog_service` (e.g. `24726c5` lineage if not on prod webapi yet)
- This pass: `model_match.py`, `woocommerce_classify.py`, `woocommerce_api.py`, `memory_store.py`, `catalog_service.py` brand normalize, frontend fetch/image/alias, reconcile script + tests

Exact SHAs: record from `git log` at approval time (do not deploy unreviewed dirty tree).

## Database implications

- **None required** for membership filter fixes.
- Products already exist in EU clone; API filter change surfaces them.
- Optional later: run `jobs.sync_catalog` full catch-up under separate approval if any `absent_from_eu` IDs appear post-deploy (sample showed 0).

## Pre-deploy checklist

1. [ ] Security release gate remains independent; no Clerk/TLS changes in this package  
2. [ ] Diff review: catalogue files only  
3. [ ] `pytest` catalogue tests green on CI/image used for webapi  
4. [ ] Fresh app DB backup available (existing Day-3 process)  
5. [ ] Confirm staging absence → treat first prod webapi rollout as canary with fast rollback  
6. [ ] Written approval to deploy webapi + frontend

## Deploy steps (when approved)

1. Deploy **webapi** build with catalogue commits only.  
2. Smoke:  
   - `GET /products?model_wc_id=1959&limit=200` includes `50653,50654,50655`  
   - `GET /products?model_wc_id=548&limit=200` includes `44143`  
   - Browse `/products?limit=20` still image-filters (placeholders not required on home rails)  
3. Deploy **frontend** (Vercel) for pagination + image fallback.  
4. Re-run `python3 backend/scripts/reconcile_model_membership.py --workers 16` and archive new CSV.  
5. Spot-check desktop + mobile model pages: iPhone 17E, iPad Air 5, one Samsung, one Xiaomi Note.

## Rollback

1. Redeploy previous webapi artefact / container tag.  
2. Redeploy previous frontend deployment.  
3. No DB rollback needed (read-path filter only).  
4. If a sync was accidentally run, stop sync loop; do not mass-delete clone rows.

## Success criteria

- Reconcile: unexplained PT-category misses near zero after excluding junk taxonomy (`I PHONE`, `HDMI Cable`) and intentional unpublished.  
- iPhone 17E model page shows BACK COVER+FRAME colours.  
- iPad model pages show TOUCH/LCD parts previously missing.  
- No auth/payment regressions.
