# Samphone — Payment migration gate

**Date (UTC):** 2026-12-15  
**Scope:** Fresh AppDB backup + clean isolated restore proof before any production Stripe claim migration.  
**Overall verdict:** **PASS**

Production payment DDL/DML remains **not executed**. This gate only authorizes readiness evidence — migration still needs a **separate explicit** production approval.

---

## Gate checklist

| # | Requirement | Result |
| --- | ---: | --- |
| 1 | Fresh backup integrity verified | **PASS** — `…20261215T172342Z.sql.gz`, gzip OK, SHA-256 OK |
| 2 | Clean restore with zero ignored errors | **PASS** — filtered import exit 0; SQL errors 0; Wordfence binary tables schema-only (documented) |
| 3 | Six baseline claims preserved (prod) | **PASS** — still 6 |
| 4 | Five historical CS↔order relationships preserved | **PASS** — still 5 on prod and scratch |
| 5 | Scratch data integrity checks pass | **PASS** — `scratch_samphone_fresh_wf_20261215` has **157/157** tables; claims/orders match dump |
| 6 | No production writes or DDL occurred | **PASS** |

**PASS requires all six.** → **PASS**.

---

## Supporting reports

- `SAMPHONE_FRESH_APPDB_BACKUP_REPORT.md` — backup **PASS**
- `SAMPHONE_CLEAN_RESTORE_REPORT.md` — restore **PASS** (after Wordfence filter retry)
- `SAMPHONE_FRESH_APPDB_PREFLIGHT.md` — preflight
- `scripts/appdb_restore_filter_wordfence.py` — documented Wordfence binary-data treatment

---

## Scratch artifact

| Field | Value |
| --- | --- |
| Database | `scratch_samphone_fresh_wf_20261215` (local Mac MariaDB only) |
| Treatment | Schema-only for 12 Wordfence `binary`/`varbinary` tables |
| Payment claims on scratch | 6 (5 `cs_` / 1 `pi_`) |

---

## Isolated migration evidence (prior; still valid)

| Item | Status |
| --- | --- |
| Phase 1J scratch rehearsal | Prior **PASS** |
| Concurrent same-canonical-PI insert | 1 winner / 11× `1062` |
| Production payment DDL | **Not executed** |

---

## Production posture

| Item | Value |
| --- | --- |
| AppDB | `u552904336_samappdb` |
| Claims | 6 · 5 `cs_` · 1 `pi_` |
| Canonical PI columns | **Absent** |
| Fresh backup | `/root/samphone-db-backups/appdb-…-20261215T172342Z.sql.gz` |

---

## Next step (not authorized by this gate)

Await **separate explicit** approval for production canonical PaymentIntent migration only:

- Add canonical PaymentIntent data  
- Reconcile five historical Checkout Sessions  
- Preserve all six claims  
- Install uniqueness protection  
- Verify duplicate-payment rejection  

Do **not** auto-start that migration.
