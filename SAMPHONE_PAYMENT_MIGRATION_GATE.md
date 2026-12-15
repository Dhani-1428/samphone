# Samphone — Payment migration gate

**Date (UTC):** 2026-12-15  
**Scope:** Fresh AppDB backup + clean isolated restore proof before any production Stripe claim migration.  
**Overall verdict:** **FAIL**

Production payment DDL/DML remains **blocked**.

---

## Gate checklist

| # | Requirement | Result |
| --- | ---: | --- |
| 1 | Fresh backup integrity verified | **PASS** — `…20261215T172342Z.sql.gz`, gzip OK, SHA-256 OK |
| 2 | Clean restore with zero ignored errors | **FAIL** — `ERROR 1180` on `wp_wfblockediplog`; import aborted; **no `--force`** |
| 3 | Six baseline claims preserved (prod) | **PASS** — still 6 (read-only confirm) |
| 4 | Five historical CS↔order relationships preserved (prod) | **PASS** — still 5 |
| 5 | Scratch data integrity checks pass (complete restore) | **FAIL** — only **104/157** tables restored |
| 6 | No production writes or DDL occurred | **PASS** |

**PASS requires all six.** → **FAIL**.

---

## Supporting reports

- `SAMPHONE_FRESH_APPDB_BACKUP_REPORT.md` — backup **PASS**
- `SAMPHONE_CLEAN_RESTORE_REPORT.md` — restore **FAIL**
- `SAMPHONE_FRESH_APPDB_PREFLIGHT.md` — preflight (prior)

---

## Isolated migration evidence (unchanged; not a substitute for this gate)

| Item | Status |
| --- | --- |
| Phase 1J scratch rehearsal | Prior **PASS** on `scratch_samphone_1j_rehearsal` |
| Concurrent same-canonical-PI insert | 1 winner / 11× duplicate key `1062` |
| Production payment DDL | **Not executed** |

---

## Production posture (confirmed after this drill)

| Item | Value |
| --- | --- |
| AppDB | `u552904336_samappdb` |
| Claims | 6 total · 5 `cs_` · 1 `pi_` |
| Canonical PI columns | **Absent** |
| LIVE DB | Untouched |
| Fresh backup on VPS | Present under `/root/samphone-db-backups/` |

---

## Stop condition

Stopped after clean-restore failure, as authorized. Did **not**:

- Retry with `--force`
- Run production payment SQL/DDL/DML
- Modify LIVE
- Restart services
- Deploy
- Auto-start payment migration

---

## What is still needed before production payment migration

1. A separately approved **clean** restore method that completes **157/157** tables with **zero** ignored errors (likely Wordfence log exclusion or equivalent).  
2. Re-run integrity comparison on that complete scratch.  
3. Then a **separate explicit** approval for production canonical PaymentIntent migration only.

**Current launch posture:** not launch-ready for payment claim cutover. Fresh backup exists; clean restore gate is open.
