# Samphone — Clean isolated restore report

**Date (UTC):** 2026-12-15  
**Authorization:** Explicit approval for Wordfence investigation + clean restore retry (scratch only).  
**Verdict (this report):** **PASS**

Earlier no-filter attempt on the same dump **FAIL**ed (`ERROR 1180` on `wp_wfblockediplog`). This report covers the approved retry with documented Wordfence binary-data treatment.

---

## Root cause (investigation)

| Finding | Detail |
| --- | --- |
| Failing statement | `INSERT INTO wp_wfblockediplog` |
| Error | `ERROR 1180 (HY000): Got error 1 "Operation not permitted" during COMMIT` |
| Column | `IP binary(16)` (PRIMARY KEY with `unixday`, `blockType`) |
| Dump cause | `appdb_backup.py` sanitizes row text with UTF-8 `replace`, which corrupts binary IP payloads |
| Scope | 12 Wordfence tables declare `binary`/`varbinary` columns |

`--force` was **not** used (would ignore errors and violate the clean gate).

---

## Documented safe treatment

Script: `scripts/appdb_restore_filter_wordfence.py`

1. Discover Wordfence tables whose `CREATE TABLE` includes `binary(` / `varbinary(`.
2. Stream the dump unchanged except **skip INSERT/REPLACE data** for those tables only.
3. Keep **DROP/CREATE** so all 157 table definitions still restore.
4. Never modify the original `.sql.gz` (filter is stream-only).

Binary tables treated as **schema-only** (empty after restore):

`wp_wfblockediplog`, `wp_wfblocks7`, `wp_wfcrawlers`, `wp_wffilemods`, `wp_wfhits`, `wp_wfhoover`, `wp_wflivetraffichuman`, `wp_wflocs`, `wp_wflogins`, `wp_wfls_role_counts`, `wp_wfreversecache`, `wp_wftrafficrates`

Non-binary Wordfence tables still receive their INSERT data (e.g. `wp_wfconfig`, `wp_wfstatus`, `wp_wfknownfilelist`).

---

## Restore target (isolation)

| Field | Value |
| --- | --- |
| Host | Local Mac MariaDB 13.1.2 (Homebrew) |
| Destination | `scratch_samphone_fresh_wf_20261215` |
| Source dump | `appdb-u552904336_samappdb-20261215T172342Z.sql.gz` (SHA-256 unchanged) |
| `--force` | **No** |
| Production / LIVE | **Not targeted** |

---

## Import result

| Field | Value |
| --- | --- |
| Exit code | **0** |
| SQL errors in import log | **0** |
| Base tables | **157 / 157** |
| Original dump SHA-256 after import | **OK** (file not modified) |

---

## Integrity vs production / dump

Payment & order aggregates match the fresh backup fingerprint and live claim cardinality:

| Metric | Scratch | Prod (read-only after restore) |
| --- | ---: | ---: |
| Base tables | 157 | 157 |
| `stripe_payment_claims` | 6 | 6 |
| `cs_` | 5 | 5 |
| `pi_` | 1 | 1 |
| `cs_` ↔ order join | 5 | 5 |
| `orders` | 19 | 19 |
| Claim columns | `payment_id,user_id,status,order_id,created_at,updated_at` | Same |
| Claim indexes | PRIMARY, user, status | Same (no canonical PI) |

Catalog/stock on scratch match the **backup** (products **17 845**, `_stock` **19 991**). Live prod drifted slightly higher after the dump (17 850 / 19 998) — expected sync lag, not restore corruption.

Wordfence binary tables present with **0** rows (schema-only). Sample non-binary WF tables populated (`wp_wfconfig` 286, `wp_wfstatus` 953, `wp_wfknownfilelist` 31 704).

---

## Production / LIVE impact

| Check | Result |
| --- | --- |
| Production writes / DDL | **None** |
| LIVE touched | **None** |
| Service restarts | **None** |
| Deployment | **None** |
| Original backup deleted/modified | **No** |

---

## Restore verdict

**PASS** — complete 157-table restore with zero ignored SQL errors, using a documented schema-only treatment for corrupted Wordfence binary log data; payment/order/stock integrity checks pass against the fresh dump.
