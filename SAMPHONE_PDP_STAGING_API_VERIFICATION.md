# SAMPHONE PDP — Staging API Verification (Check 2)

**Date:** 2026-12-18  
**Status:** **Not executed** — no staging API with healthy catalogue  
**Production API probes:** Used only to document blockers; not treated as PDP pass/fail evidence

---

## Gate

Check 2 requires:

1. Staging backend SHA ≥ `cb10f0c`  
2. Staging `catalog_ok=true` with MySQL source  
3. Read-only product matrix against **staging**

None of (1)–(2) are available. Matrix **blocked**.

---

## Planned sample matrix (not run on staging)

| Class | Intended sample | Expectation after PDP deploy |
|-------|-----------------|------------------------------|
| A Rich description | Long `post_content` SKU | `has_catalog_description=true`, real text |
| B Short + attributes | Attributed accessory | attributes[] + specs populated |
| C Multi-attr | Colour / RAM / Storage | Real options only |
| D Variations | Variable parent | Real variation attrs |
| E Empty / title-only | `55699` if present | `has_catalog_description=false`, no Lisboa filler |
| F Partial specs | Sparse meta | No invented manufacturer fields |

---

## Production cloud spot-check (explicitly **not** staging proof)

Against `https://samphone.cloud/api` while `catalog_ok=false`:

| wc_id | Result |
|-------|--------|
| 55699 | HTTP **404** |
| 35518 | HTTP **404** |
| 25044 | HTTP **404** |
| 22658 | HTTP **404** |

This proves catalogue outage on that host, **not** that PDP serialization is broken.

---

## Local regression (code-level only)

```
pytest tests/test_product_detail_recovery.py → 6 passed
```

Covers title-only honesty, attribute→specs fold, `_product_attributes` meta key, rich description preserve. **Does not** prove live staging pipeline.

---

## Check 2 verdict

**FAIL / BLOCKED** — awaiting staging deploy + catalogue health.
