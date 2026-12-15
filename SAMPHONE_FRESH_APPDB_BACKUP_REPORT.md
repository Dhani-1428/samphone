# Samphone — Fresh AppDB backup report

**Date (UTC):** 2026-12-15  
**Authorization:** Explicit Step‑2 approval (fresh backup + isolated Mac restore + integrity compare only).  
**Verdict (this report):** **PASS**  
*(Unchanged after Wordfence clean-restore retry — original dump file was not modified.)*

---

## Constraints observed

- Production AppDB read for dump only (logical backup via established tool).
- No production payment DDL/DML.
- No LIVE database changes.
- No service restarts.
- No deployment.
- No secrets or customer PII printed.

---

## Source identity

| Field | Value |
| --- | --- |
| Database | `u552904336_samappdb` |
| Host | `srv1038.hstgr.io:3306` |
| Engine | MariaDB `12.3.4-MariaDB-log` |
| Base tables (pre-backup) | **157** |

### Pre-backup aggregates (read-only)

| Metric | Value |
| --- | --- |
| `stripe_payment_claims` | 6 |
| `cs_` claims | 5 |
| `pi_` claims | 1 |
| `cs_` ↔ order joins | 5 |
| `orders` | 19 |
| `wp_posts` products | 17 845 |
| `wp_postmeta` `_stock` | 19 991 |

---

## Backup artifact

| Field | Value |
| --- | --- |
| Tool | `/var/www/myapi/scripts/appdb_backup.py` |
| Path | `/root/samphone-db-backups/appdb-u552904336_samappdb-20261215T172342Z.sql.gz` |
| Sidecar | `…20261215T172342Z.sql.gz.sha256` |
| Size | **70 790 879** bytes (~68 MB) |
| SHA-256 | `2ca0a3ccf39f7a62d19159628314f8c7ad8b9fe6cec1e9fa66d8274a26b1f534` |
| gzip -t | **OK** (VPS + Mac) |
| sha256 verify | **OK** (VPS tool + Mac `sha256sum -c`) |
| `backup_meta` | `tables=157 rows=1081267 triggers=0 routines=0` |
| Consistent snapshot | **True** |
| Elapsed | ~73 s |
| Overwrote prior dump | **No** (new timestamp) |

Older dumps from 2026-12-07 remain intact alongside this file.

---

## Post-backup production check (read-only)

| Check | Result |
| --- | --- |
| `stripe_payment_claims` still 6 | **Yes** |
| Claim columns unchanged (no canonical PI cols) | **Yes** |
| Base tables still 157 | **Yes** |

---

## Backup verdict

**PASS** — fresh timestamped AppDB backup created, integrity verified, prior dumps preserved, production claim cardinality unchanged.
