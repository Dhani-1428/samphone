# Samphone Catalogue Test Results

**Date:** 2026-12-18

## Automated tests (local)

```text
pytest tests/test_model_page_placeholder_products.py \
       tests/test_model_membership_fallbacks.py \
       tests/test_sync_catalog_pagination.py \
       tests/test_model_match.py \
       tests/test_catalog_images.py \
       tests/test_product_taxonomy.py
→ 20 passed
```

Broader suite (excluding legacy `backend_test.py`): **345 passed**, 4 failed pre-existing (auth checksum / website route KeyErrors) — unrelated to catalogue membership.

### Coverage added / exercised

| Case | Result |
| --- | --- |
| Placeholder image excluded from `product_has_real_image` | Pass |
| Model filter keeps placeholder SKUs | Pass |
| WC `_apply_post_filters` model vs browse require_image | Pass |
| Memory store model vs browse image filter | Pass |
| iPad line brand + exact `model_wc_id` membership | Pass |
| Sync checkpoint resume round-trip | Pass |
| `CHANGED_META_KEYS` includes attributes/gallery | Pass |
| Refuse empty meta overwrite | Pass |

## Live reconciliation (read-only production)

```text
python3 backend/scripts/reconcile_model_membership.py --workers 16
→ brands=14 models=1410 models_ok=1251 models_with_missing=159
   missing_product_ids_total=673 extra_on_eu_total=2390
→ CSV: SAMPHONE_MODEL_PRODUCT_RECONCILIATION.csv
```

### Fixability sample (80 unique missing IDs)

| Bucket | Count |
| --- | --- |
| Placeholder; would show after require_image fix | 52 |
| Real image; local `product_matches_model` already OK (prod still filters) | 27 |
| Needs category stamp on collect | 1 |
| Still mismatched after local fixes | **0** |
| Absent from EU PDP API | 0 |

Noise taxonomy inflating miss totals: `I PHONE` (241), `HDMI Cable` (29).

## Frontend

- Model fetch now **awaits** full pagination (`has_more`).
- `CatalogImage` SVG fallback for placeholder/empty src.
- Desktop/mobile layout: card grid unchanged; visual verification of production UI **not** claimed post-deploy (code-level only). Re-check after webapi+frontend release.

## API pagination

- Model API cap 200/page with `has_more` + offset — frontend walks pages.
- Sync full-post walk: bounded batches + checkpoint (unit-covered).
- PT Store category fetch: multi-page until `x-wp-total` satisfied (reconcile tool).
