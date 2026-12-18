# SAMPHONE — Complete Catalogue Audit (Phase A Findings)

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`  
**Constraint:** No production deploy/DB writes. Dirty WIP stashed as `wip-before-catalogue-perfection`.

## Preserved completed work

| Item | Status |
|------|--------|
| Model-page `requireImage: false` (`e21e9f0`) | Present on branch |
| Catalogue membership / iPad / placeholder API fixes (`4149f25`) | Ancestor |
| Clerk logout `clerk_token` (`bc67da6`) | Not in scope; preserved on `main` history |
| Android cleartext | Out of scope for this branch |

## Existing reconciliation baseline

**Source file:** `SAMPHONE_MODEL_PRODUCT_RECONCILIATION.csv` (parallel PT Store category vs EU model API)

| Metric | Measured |
|--------|----------|
| Brands | 14 |
| Models | 1410 |
| Models OK | 1251 |
| Models with PT→EU membership gaps | 159 |
| Missing product ID occurrences | 673 |
| Extra EU IDs (title-matched accessories) | 2390 |

Primary membership root causes already remediated in code (awaiting webapi deploy): placeholder `require_image`, `model_wc_id` before brand heuristics, frontend image filter opt-out.

Noise taxonomy inflating misses: `I PHONE`, `HDMI Cable`.

## Soft Jelly / MagSafe SQL

**Location:** `product_repository.py:_sql_exclude_orphan_variations`

Excludes:

1. `product_type=variation` posts  
2. Titles matching `SOFT JELLY - Color` or `MAGSAFE COVER - Color` (dash required)

**Phase A measurement:** PT Store Soft Jelly titles are currently like  
`… SILICONE SOFT JELLY PINK` (**no dash**). First 312 JELLY search hits: **0** matched the dash regex.

**Conclusion:** Dash-orphan SQL is largely a **legacy pattern**. Soft Jelly visibility issues are more likely:

- Color collapse (`product_variants.collapse_color_variant_products`) on browse  
- Image/attachment resolution  
- Note-line / brand guards on model collect  
- Production still running pre-membership-fix API

**Still applied on every `search_page`**, including model `_search_all_rows` — variation exclusion remains correct; dash Soft Jelly clause is low impact on current titles.

## Attachment / image sync

| Finding | Detail |
|---------|--------|
| Meta synced | `_thumbnail_id`, `_product_image_gallery` in `CHANGED_META_KEYS` |
| Attachment posts | **Not** copied from live → clone |
| `_wp_attached_file` | Read at hydrate time from clone (`product_repository` attachment lookup) |
| `product_image_process.py` | **Missing from repo** (imported by `server.py` upload + `image_finder_api`) — VPS-only or never committed |
| Upload contract | Server comments: normalize to white 1080×1080 JPEG |
| Catalogue images | Mostly remote PT CDN URLs, not `uploads/products` |

## Dead title sync imports

`server.py` title loop (default **OFF** via `platform_sync.sync_titles_loop_enabled`) imports:

- `sync_names_and_titles`  
- `sync_term_names`  

**These functions do not exist** in `jobs/sync_catalog.py`. Enabling `SYNC_TITLES` would crash the loop each cycle.

## Brands API probe (this session)

`GET https://samphone.eu/cloud-api/brands` returned **HTTP 500** intermittently during audit. Model membership CSV was built earlier when brands worked. Treat live brands endpoint flakiness as a reliability finding.

## Image pipeline risks

1. Placeholder URLs still stored; membership correctly keeps them on model pages (code).  
2. Missing attachment rows → empty/broken image after hydrate.  
3. No repo processor → admin image uploads may fail locally.  
4. Must not bulk-recompress PT CDN originals.

## Performance baseline (Phase A)

| Surface | Observation |
|---------|-------------|
| Model API | Cap 200/page; frontend awaits pagination |
| `_search_all_rows` | `max_rows=8000` hard cap |
| Model cache | 120s TTL |
| Soft Jelly collapse | Extra CPU on browse lists |

No load-test numbers this phase beyond prior reconcile (~9 min parallel for 1410 models).

## Phase B–C completed on this branch (local only)

1. **`sync_names_and_titles` / `sync_term_names`** implemented (idempotent; skip without LIVE_MYSQL).  
2. **`product_image_process.py` restored** for upload/admin paths only.  
3. Soft Jelly dash orphan SQL **documented**; behaviour unchanged (current titles are no-dash).  
4. Deliverables emitted from measured APIs + prior parallel CSV.  
5. **`sync_attachment_posts`** added + wired into `sync_catalog_tick` (no prod run).  
6. Regression tests for sync helpers + Soft Jelly patterns + existing membership/image suites.

## Measured inventory (Phase B)

| Metric | Value |
|--------|-------|
| Brands (www.samphone.eu `/brands`) | **16** |
| Models inventoried | **1492** |
| Prior parallel reconcile models | **1410** (1251 OK / 159 MISSING_ON_EU) |
| Models in new inventory not in prior CSV | **186** |
| PT↔EU expanded rows | **2032** (`SAMPHONE_PT_EU_RECONCILIATION.csv`) |
| Soft Jelly PT Store / EU search | **312 / 231** |
| Image sample n=300 genuine URL | **300**; HEAD 40/40 OK |
| `samphone.eu/cloud-api/brands` | Intermittent **HTTP 500**; use `www` or `/api` |

## Deliverables checklist

| File | Status |
|------|--------|
| `SAMPHONE_COMPLETE_CATALOGUE_AUDIT.md` | This file |
| `SAMPHONE_PT_EU_RECONCILIATION.csv` | Written |
| `SAMPHONE_ALL_BRANDS_MODELS_COVERAGE.csv` | Written (1492) |
| `SAMPHONE_PRODUCT_IMAGE_AUDIT.md` | Written |
| `SAMPHONE_ATTACHMENT_SYNC_AUDIT.md` | Written |
| `SAMPHONE_CATALOGUE_PERFORMANCE_REPORT.md` | Written |
| `SAMPHONE_CATALOGUE_TEST_RESULTS.md` | Written |
| `SAMPHONE_CATALOGUE_DEPLOYMENT_AND_ROLLBACK.md` | Written |

## Follow-up from Phase A discovery (closed on branch)

| Finding | Resolution |
|---------|------------|
| Attachment posts never synced | `sync_attachment_posts` + tick hook |
| Dead `sync_names_and_titles` / `sync_term_names` | Implemented in `jobs/sync_catalog.py` |
| Missing `product_image_process.py` | Restored |
| Missing `platform_sync.py` | Restored (defaults OFF) |
| Missing `fast_product_search.py` | Restored from myapi Phase 1 (orphan SQL via `_sql_exclude_orphan_variations`) |
| Soft Jelly dash SQL on model lists | Documented; no-dash live titles unaffected; `requireImage:false` preserved |

## Remaining before “complete” acceptance

- Staging clone run of `--attachments` with measured before/after attachment counts.  
- Re-reconcile all **1492** models after membership webapi deploy (186 new models lack prior PT category crawl).  
- Explain Soft Jelly 312→231 search gap product-by-product on staging.  
- Production deploy **not** done and **not** claimed.
