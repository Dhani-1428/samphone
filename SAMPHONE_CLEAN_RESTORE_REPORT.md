# Samphone — Clean isolated restore report

**Date (UTC):** 2026-12-15  
**Authorization:** Explicit Step‑2 approval.  
**Verdict (this report):** **FAIL**

---

## Restore target (isolation)

| Field | Value |
| --- | --- |
| Host | Local Mac MariaDB (Homebrew) |
| Destination DB | `scratch_samphone_fresh_20261215` |
| Prefix rule | `scratch_*` — **satisfied** |
| Equals production `u552904336_samappdb` | **No** |
| Equals LIVE `u552904336_NbzPn` | **No** |
| Dump `USE` / `CREATE DATABASE` directives | **None** (line-start scan) |
| `--force` used | **No** (forbidden for this gate) |

Source dump: `appdb-u552904336_samappdb-20261215T172342Z.sql.gz` (verified gzip + SHA-256).

Local copy kept under `.scratch-restore-fresh/` (mode `600`; not for commit).

---

## Import result

| Field | Value |
| --- | --- |
| Client | `mariadb --binary-mode --max_allowed_packet=512M` |
| Exit code | **1** |
| Error | `ERROR 1180 (HY000) at line 973665: Got error 1 "Operation not permitted" during COMMIT` |
| Failing table | `wp_wfblockediplog` (Wordfence blocked-IP log; binary primary keys) |
| Ignored errors | **0** (import stopped on first error — correct for clean gate) |
| Base tables after abort | **104 / 157** |

### Missing tables after abort (sample)

All remaining Wordfence tables after `wp_wfblockediplog`, plus later WooCommerce / plugin tables (e.g. `wp_woocommerce_*`, `wp_wpforms_*`, `wp_yith_*`, …). Full missing list recorded in execution log; **53 tables** absent vs complete 1I scratch reference.

---

## Payment / stock aggregates on partial scratch (informational only)

These critical objects **did** load before the Wordfence failure and match production aggregates, but this **does not** convert a failed clean restore into a PASS:

| Metric | Production | Scratch (partial) |
| --- | --- | --- |
| Base tables | 157 | **104** |
| `stripe_payment_claims` | 6 | 6 |
| `cs_` | 5 | 5 |
| `pi_` | 1 | 1 |
| `cs_` ↔ order join | 5 | 5 |
| `orders` | 19 | 19 |
| products | 17 845 | 17 845 |
| `_stock` meta | 19 991 | 19 991 |
| Claim indexes | PRIMARY, user, status | Same (no canonical PI index) |

---

## Production / LIVE impact

| Check | Result |
| --- | --- |
| Production writes / DDL | **None** |
| LIVE database touched | **None** |
| Services restarted | **None** |
| Deploy performed | **None** |
| Post-restore prod claims | Still **6** (5 `cs_` / 1 `pi_`) |

---

## Why FAIL

Gate requirement: **clean restore with zero ignored errors** and complete import.

Observed: import aborted on Wordfence `wp_wfblockediplog` binary COMMIT (`ERROR 1180`). Using `--force` would violate the approved clean-restore rules (same class of noise as Phase 1I). Incomplete schema (104/157) means the restore is **not** a signed clean recovery proof.

---

## Recommended next step (needs separate approval)

Choose one explicitly authorized path:

1. **Exclude Wordfence log tables** from a filtered restore dump (payment/catalog/stock only), then re-validate clean import with zero errors; or  
2. Approve a documented Wordfence-skip importer that still hard-fails on any non-Wordfence error.

Do **not** treat a `--force` full import as satisfying this clean gate.
