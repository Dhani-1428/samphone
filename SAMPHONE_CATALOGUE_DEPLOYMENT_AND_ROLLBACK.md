# SAMPHONE — Catalogue Deployment & Rollback

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`  
**Status:** **NOT DEPLOYED.** Local/staging only.

## Absolute restrictions (still in force)

- Do not deploy to production without explicit approval.
- Do not connect write credentials to production MySQL for testing.
- Do not delete or overwrite PT CDN originals.
- Do not restart production services / Nginx / DNS as part of this work.
- Do not change Clerk, Stripe, CTT, or DPD behaviour.
- Do not push directly to the production branch.
- Android cleartext lockdown remains a separate release track.

## What this branch contains

1. Restored `backend/product_image_process.py` (admin / image-finder uploads).  
2. `sync_names_and_titles`, `sync_term_names`, `sync_attachment_posts` in `jobs/sync_catalog.py`.  
3. Attachment sync hooked into `sync_catalog_tick` after successful product change sync.  
4. Soft Jelly orphan SQL documentation (behaviour unchanged).  
5. Catalogue audit deliverables + coverage CSVs.  
6. Regression tests for sync helpers and Soft Jelly title patterns.

Preserved earlier fixes (already on history): model `requireImage: false` (`e21e9f0`), membership/`require_image` API behaviour (`4149f25`), logout `clerk_token` (`bc67da6`).

## Staging prerequisites

| Requirement | Notes |
|-------------|-------|
| Isolated catalog clone DB | `CATALOG_MYSQL_*` pointing at non-prod |
| Read-only live source | `LIVE_MYSQL_*` read-only |
| App/API process with this branch | Do not use production process |
| Redis (optional) | Separate DB index from prod |

If no isolated staging exists, **do not** treat production as staging. Stand up a clone first.

## Suggested staging rollout

1. Deploy branch artifacts to staging webapi only.  
2. Run unit tests on staging image.  
3. `python -m jobs.sync_catalog --attachments` once; re-run; confirm attachment row counts do not grow unboundedly (idempotent).  
4. Spot-check Soft Jelly PDP images and model pages (membership with placeholders).  
5. Re-run `backend/scripts/reconcile_model_membership.py` against staging EU base URL.  
6. Only then request production approval with before/after CSV diffs.

## Production rollout (future — requires approval)

Preferred order:

1. Webapi membership + `require_image` fixes (already in history; may still be undeployed on live).  
2. Website model-page `requireImage: false` (commit `e21e9f0`).  
3. Catalog sync job with attachment sync enabled.  
4. Admin image processor file presence on VPS.

Do **not** ship security dirty-tree allowlist items as part of this catalogue branch.

## Rollback

| Layer | Rollback |
|-------|----------|
| Git | `git revert` of catalogue commits on the deploy branch; redeploy previous webapi artifact |
| Attachment sync | Disable by removing tick call or gating with env flag; clone attachment rows can remain (harmless UPSERTs) |
| `product_image_process.py` | Remove/restore previous VPS copy; admin uploads fall back to unprocessed bytes when import fails |
| Frontend requireImage | Revert `ModelCatalogPage` only if membership regressions appear (not expected) |

## Dirty tree note

Pre-branch WIP was stashed as `wip-before-catalogue-perfection`. Restore deliberately if needed; do not mix security WIP into catalogue deploy.
