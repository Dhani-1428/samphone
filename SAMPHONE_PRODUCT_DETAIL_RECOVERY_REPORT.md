# Product Detail Data Recovery & Rendering

**Date:** 2026-12-18  
**Scope:** Local/staging code fixes only — **no production deploy, no database modifications.**  
**Focus:** Restore complete product detail information (descriptions, attributes, specs). Not catalogue count.

---

## 1. Audit — wc_id 55699

| Field | PT / EU source | EU detail API (pre-fix) | Verdict |
|-------|----------------|--------------------------|---------|
| HTTP | — | 200 | Page loads |
| Title | Present | Present | OK |
| `post_content` / description | Title-only or empty | Title echoed / synthesised | **Source genuinely thin** |
| Attributes (`_product_attributes`) | Empty / absent | `[]` | **Source empty — do not invent** |
| Specs | — | 5 identity fields only | Expected when no WC attrs |
| Rich manufacturer copy | Not in source | Not present | Correct |

**Conclusion for 55699:** Not a sync gap for this SKU. Samphone.pt does not carry a rich description or attributes. The system must not invent manufacturer copy.

**Contrast samples (prior live/API evidence):**

| Sample | Behaviour |
|--------|-----------|
| Rich description (e.g. 35518) | Description present in EU DB and returned when hydrated |
| Variable / attrs (e.g. 25044, 22658) | Attributes present in API payload but **dropped by frontend mapper** |
| Empty / title-only | Frontend `buildProductCopy()` invented marketing paragraphs |

---

## 2. Broken layers (ordered)

| Layer | Status | Finding |
|-------|--------|---------|
| Catalogue sync (count) | Working | Products arrive in EU; out of scope for this task |
| Sync meta keys | **Fixed** | Incremental/full sync omitted `_product_attributes` from `CHANGED_META_KEYS` — attrs could go stale or miss catch-up |
| DB hydration | OK | `product_repository._attach_color_attributes` already parses `_product_attributes` on detail hydrate |
| API serialization | **Fixed** | Title-only descriptions were replaced with invented “available at Samphone, Lisboa”; specs ignored real WC attribute options |
| Frontend mapping | **Fixed** | `mapCloudProduct` did not map `attributes` → UI never saw them |
| Frontend copy | **Fixed** | `buildProductCopy` synthesised type-based marketing copy when description was missing |

---

## 3. Fixes applied (local)

### Backend

1. **`woocommerce_classify.is_title_only_description`** — detect empty / title-echo / too-short body.
2. **`catalog_service._row_to_product`**
   - Preserve real cleaned descriptions only.
   - Set `description=""` + `has_catalog_description=false` when source is title-only/empty (**no invented copy**).
   - Fold WooCommerce attribute options into `specs` (Color, Storage, RAM, etc.).
3. **`product_variants.parse_product_attributes_meta`** — decode labels; expose `visible` / `variation`.
4. **`jobs/sync_catalog.CHANGED_META_KEYS`** — include `_product_attributes`.

### Frontend

1. **`samphone-cloud.mapCloudProduct`** — map `attributes` via `mapCloudAttributes`.
2. **`product-copy.buildProductCopy`** — if no genuine description, render factual specs/attributes only with an explicit “not available in source catalogue” note; **never invent manufacturer marketing**.
3. **`woocommerce.WooProductAttribute`** — optional `slug`.

---

## 4. Tests

`backend/tests/test_product_detail_recovery.py` — **6 passed**:

- Title-only detection
- Attribute PHP-serialize parse (options + visibility)
- Empty/title-only product → empty description, no Lisboa filler
- Rich description preserved
- Attributes folded into specs
- `_product_attributes` in `CHANGED_META_KEYS`

---

## 5. Expected public behaviour after deploy (not deployed)

| Product class | Description | Specs / attributes |
|---------------|-------------|--------------------|
| Rich description | Source HTML/text shown | Identity + WC attrs |
| Variable / attributed | Real copy if present | Color, storage, RAM, etc. from WC |
| Genuinely empty (55699) | Honest “not available” + field list | Identity only; no invented manufacturer text |

---

## 6. Explicit non-goals / gates

- No production deployment.
- No production or staging DB writes in this task.
- No catalogue re-sync rewrite.
- LIVE_MYSQL credential issues (if any) remain a separate ops item; attribute catch-up needs a working read-only sync after deploy.
- Clerk TLS / surgical recovery / restore workstreams unchanged and still gated.

---

## 7. Staging verification checklist

1. Hit `GET /products/55699` — `description` empty, `has_catalog_description` false, no Lisboa filler.
2. Hit a known rich product — description matches source, not title-only.
3. Hit a variable product with `_product_attributes` — `attributes[]` non-empty; `specs` includes those option values; frontend PDP shows them.
4. Confirm PDP copy for empty products shows the catalogue-unavailable note, not type-based marketing prose.
