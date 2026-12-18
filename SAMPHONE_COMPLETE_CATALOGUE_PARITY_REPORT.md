# Samphone Complete Catalogue Parity Report

**Date:** 2026-12-18  
**Scope:** Local/staging code + read-only production observation  
**Production deploy:** NOT performed (security-release gate)

## Verdict

EU **already stores** the missing model-category products (including iPhone 17E BACK COVER+FRAME and iPad parts). They disappear from **model list APIs / model pages** because of membership filters—not because sync failed to import them.

Local code now keeps full PT category membership on model pages. Production still serves the old filter behaviour until an approved webapi deploy.

## Pipeline map (loss points)

| Stage | Path | Loss mode | Status |
| --- | --- | --- | --- |
| PT WooCommerce | LIVE_MYSQL / Store API | Source of truth for publish + categories | Observed OK for sampled SKUs |
| Sync | `backend/jobs/sync_catalog.py` | Checkpointed full post/meta/term UPSERT; refuses empty meta overwrite | Intact locally; `_product_attributes` included |
| EU MySQL clone | Catalog DB | Product rows present for previously “missing” SKUs | Confirmed via `/products/{wc_id}` |
| Model collect | `CatalogService._collect_model_products` | Category slug scan + title aliases | OK |
| Model filter | `require_image` on model lists | Dropped Woo placeholder SKUs | **Fixed** (model path skips) |
| Model filter | `product_matches_model` brand-token gate before `model_wc_id` | Dropped iPad SKUs branded `Ipad` | **Fixed** (WC id authoritative first) |
| Classify | `woocommerce_classify` | `IPAD…TOUCH` → Multi-Brand / brand `Ipad` | **Fixed** (IPAD in part keywords + phone_brand fallback) |
| WC/memory fallbacks | `woocommerce_api` / `memory_store` | Same `require_image` trap on model queries | **Fixed** |
| Frontend fetch | `fetchCloudProductsForModel` | Fire-and-forget pagination when `has_more` | **Fixed** (awaits full pages) |
| Frontend image | `CatalogImage` / `normalizeCatalogImageUrl` | Placeholder URLs nulled; cards already had SVG fallback | **Hardened** (component-level fallback) |

## Source inventory method

- **Models:** `GET /cloud-api/brands` → `/brands/{brand}/models` (1410 models, 14 brands).
- **PT membership:** Store API `products?category={model_wc_id}` (paginated).
- **EU membership:** `products?model_wc_id={id}` (paginated, limit 200).
- **Tool:** `backend/scripts/reconcile_model_membership.py` → `SAMPHONE_MODEL_PRODUCT_RECONCILIATION.csv`.

## Production reconciliation (pre-deploy baseline)

| Metric | Value |
| --- | --- |
| Brands checked | 14 |
| Models checked | 1410 |
| Models OK (no PT-category ID missing on EU model API) | 1251 |
| Models with ≥1 missing PT category ID | 159 |
| Missing product ID occurrences | 673 |
| Extra EU IDs vs PT category (title-matched accessories; expected) | 2390 |
| PT Store catalogue header total | 16546 |
| EU `/products` browse total (image-filtered browse) | 17361 |

### Brand hotspot (missing IDs)

| Brand | Miss models | Miss IDs |
| --- | --- | --- |
| Apple | 49 | 329 |
| Huawei | 52 | 177 |
| Xiaomi | 9 | 97 |
| Samsung | 28 | 43 |
| Others | 21 | 27 |

Apple / iPad rows are dominated by **placeholder images** + legacy **`Ipad` brand tags**. Sampled missing IDs were present on EU PDP endpoints.

Noise categories (inflate totals; not real phone model pages): e.g. **`I PHONE`** (241 miss), **`HDMI Cable`**.

### Canonical example — iPhone 17E (`model_wc_id=1959`)

| Surface | Count / note |
| --- | --- |
| PT Store category | 26 |
| EU model API (prod) | 29 items, **missing** 50653/50654/50655 |
| EU PDP `/products/50653` | Present, placeholder image, in stock |
| After local fix | Model list keeps placeholder membership (unit-tested) |

## What “complete” means after deploy

1. Deploy catalogue membership commits to **webapi** (and frontend for pagination/image fallback).
2. Re-run `reconcile_model_membership.py` against production.
3. Expect near-elimination of placeholder / iPad-brand misses; remaining rows must be explained (private/draft, intentional Note guards, junk taxonomy like `I PHONE`).

## Staging limitation

No isolated non-production stack is available (`ENVIRONMENT=production` on VPS). Verification here is: unit/integration tests + read-only prod observation + local code proof. Do not treat production as staging.
