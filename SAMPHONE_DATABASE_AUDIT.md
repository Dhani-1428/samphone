# Samphone database audit

**Date (UTC):** 2026-12-29  
**Mode:** Gate C isolated restore. Live AppDB was not written. No schema change. No product/price/stock/order writes.

The production database is protected. This pass restored the latest dump into isolated scratch MariaDB only.

---

## Inventory (from source / prior audits)

| Store | Role |
|---|---|
| `u552904336_samappdb` (typical name; confirm on VPS, do not print credentials) | Woo clone catalog + app users/orders |
| Catalog access | `backend/catalog_db.py`, `services/catalog_service.py` |
| App access | `backend/app_db.py` |
| Hosting constraint | Hostinger-style hourly connection cap previously reported (~500/hour) |

---

## Connection management

| Item | Status | Evidence |
|---|---|---|
| Catalog pool default 2 | Source-verified | `CATALOG_MYSQL_POOL_SIZE` default `"2"` |
| App pool default 4 | Source-verified | `APP_MYSQL_POOL_SIZE` default `"4"` |
| Ping before reuse | Source-verified | `catalog_db._acquire` |
| Extra connections when pool empty | Source-verified | `_acquire` calls `_new_connection()` |
| Autocommit catalog connections | Source-verified | `autocommit=True` |
| Pool increase this pass | **Not done** | Requires live limit measurement |

**PERF/DB-01 — Severity Medium.** Opening a connection per concurrent request can recreate the hourly-quota failure. Measure first.

---

## Query / stock correctness

### DB-02 — Checkout stock clamp (High, local source)
Previous `CatalogService.decrement_stock` wrote `max(0, current - qty)` and skipped missing products. Checkout catches `ValueError` as HTTP 400, but the catalog path did not raise.

Local working-tree fix: validate, then raise. **Not deployed.** Concurrent checkouts can still race because validation and `_set_postmeta` are not a single `UPDATE … WHERE stock >= qty`. `apply_idempotent_decrement` has a stronger `CAST(_stock) >= qty` path used by payment integrity, but `POST /orders` calls `get_woo_db().decrement_stock`.

**Recommended next code fix (staging):** make checkout decrement a conditional SQL update. Do not bulk-update product rows.

### DB-03 — USE_MEMORY fallback (High, local source)
Catalog MySQL failure previously set `USE_MEMORY=1`, moving users/orders off AppDB. Local guard refuses that in production/staging. **Not deployed.**

### DB-04 — Indexes / slow queries
Live `EXPLAIN` / slow-query log **not collected** (no DB session this pass).  
**Severity:** Medium (unknown). Action: read-only `SHOW INDEX` and slow log on staging or a read replica. No index create on production without approval.

### DB-05 — Permissions
Production DB user grants **not inspected** this pass. Requirement: app user must not be a global admin; no public MySQL bind.

---

## Protected operations (must never run)

- DROP / TRUNCATE / recreate database  
- Bulk product, price, stock, SKU, image updates  
- Change Woo product IDs  
- Rewrite customer orders or payment records  
- Apply unapproved migrations  

---

## Migrations present locally

Additive files exist, including `phase2_payment_integrity.sql`, `007_qr_shop_payments.sql`, `008_platform_sync.sql` (comment: not executed by the application).

**Missing from this checkout:** `010_wc_product_sync.sql` and tables `samphone_wc_sync_map`, `samphone_wc_sync_outbox`, `samphone_wc_sync_events`.

**Do not apply `010` automatically.** Inspect live `SHOW TABLES` first (read-only, owner-approved SSH). If tables are missing, propose a reversible migration after backup.

---

## Backup and restore

| Gate | Status |
|---|---|
| Binary-safe backup script | PASS Gate A (prior) |
| Binary-safe dump | PASS Gate B 2026-12-25 SHA `8d9a5a78…` |
| Scratch restore of that dump | **PASS** Gate C 2026-12-29. See `SAMPHONE_GATE_C_RESTORE_PROOF.md` |
| Older restore | FAIL (Wordfence binary IPs), evidence preserved |

Isolated restore of the 25 December dump succeeded: 157 tables, 1,114,568 rows, matching per-table counts, matching Wordfence hex hashes. Live AppDB was not a restore target.

**RPO/RTO:** restore wall time was about 70 seconds on scratch. RPO is the latest manual dump. No dump cron was found, and no dump newer than 2026-12-25 exists. Do not publish a 24-hour RPO as achieved.

---

## Restore test procedure (completed on scratch 2026-12-29)

1. Confirmed Gate B dump present, mode `600`, SHA matches sidecar.  
2. Used isolated scratch MariaDB on a unix socket with networking skipped.  
3. Imported the dump into `samphone_scratch_gatec_20261229T164500Z` only.  
4. Compared table count, row counts, and Wordfence `0x` binary hashes.  
5. Live APIs remained pointed at the live AppDB.  
6. Recorded PASS in `SAMPHONE_GATE_C_RESTORE_PROOF.md`.

---

## Rules for any future migration

1. Written reason.  
2. Reversible SQL.  
3. Backup verified by restore.  
4. Staging apply.  
5. Compatibility with current website + app APIs.  
6. Rollback instructions.  
7. Explicit owner approval before production.
