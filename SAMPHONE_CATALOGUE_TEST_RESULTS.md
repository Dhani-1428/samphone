# SAMPHONE — Catalogue Test Results

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`

## Automated unit / regression (local)

Command:

```bash
cd backend && python3 -m pytest \
  tests/test_sync_attachment_and_titles.py \
  tests/test_product_image_process.py \
  tests/test_catalog_images.py \
  tests/test_model_page_placeholder_products.py \
  tests/test_model_membership_fallbacks.py \
  tests/test_eu_catalog_regression.py -q
```

| Suite | Result |
|-------|--------|
| `test_sync_attachment_and_titles` | **7 passed** |
| `test_product_image_process` | **passed** (Pillow path skipped if unavailable) |
| `test_catalog_images` | **passed** |
| `test_model_page_placeholder_products` | **passed** |
| `test_model_membership_fallbacks` | **passed** |
| `test_eu_catalog_regression` | **passed** |
| **Combined (final)** | **19 passed / 0 failed** |

## Coverage inventory (API-measured, not unit)

| Surface | Count |
|---------|-------|
| Brands inventoried | **16** |
| Models inventoried | **1492** |
| Prior model reconcile rows | **1410** |
| Models OK in prior CSV | **1251** |
| Models MISSING_ON_EU in prior CSV | **159** |
| Models in new inventory not in prior CSV | **186** |
| Missing product ID samples expanded | **673** ID occurrences (prior) |
| Image sample HEAD checks | **40/40 OK** |
| Soft Jelly PT / EU search | **312 / 231** |

## Frontend regression (preserved)

| Check | Location | Status |
|-------|----------|--------|
| Model page `requireImage: false` | `ModelCatalogPage.tsx` + commit `e21e9f0` | Present |
| Brand page image gate only when no model | `BrandPage.tsx` | Present |
| Unit: `filterCatalogForCustomer(…, { requireImage: false })` | `customer-price.test.ts` | Present |

## Not claimed

- Full E2E against production MySQL.
- Attachment sync dry-run against a real clone (credentials absent locally).
- Re-crawl of all 1492 PT categories in this session (uses prior parallel CSV + new brand inventory).
