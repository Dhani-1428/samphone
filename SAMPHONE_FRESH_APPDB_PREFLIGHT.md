# Samphone — Fresh AppDB backup & clean restore gate (PREFLIGHT)

**Date (UTC):** 2026-12-15  
**Scope:** Step 1 only — read-only inspection.  
**Status:** Awaiting explicit approval before any fresh production backup.

No production backup created. No restore performed. No payment DDL/DML. No service restarts. No env/nginx/Redis/systemd changes. No secrets or customer PII printed.

---

## 1. Database identity

| Item | Value |
| --- | --- |
| AppDB name | `u552904336_samappdb` |
| Host | `srv1038.hstgr.io:3306` |
| Engine | MariaDB `12.3.4-MariaDB-log` |
| Base tables | **157** |
| `DB_*` ≡ `CATALOG_MYSQL_*` | Same host + same database (verified) |
| App CREATE DATABASE privilege | **False** (cannot create remote scratch on Hostinger with app user) |

### LIVE_MYSQL (separate — not AppDB restore target)

| Item | Value |
| --- | --- |
| LIVE database name | `u552904336_NbzPn` |
| Same host as AppDB | Yes |
| Present in AppDB dump | No |
| LIVE dump under `/root/samphone-db-backups/` | **None** |
| Connect from VPS with configured LIVE user | **FAIL** (`OperationalError`) |
| Role | Upstream sync source only — out of scope for this AppDB payment/stock restore gate |

---

## 2. Production payment/stock fingerprint (aggregates only)

| Metric | Live value |
| --- | --- |
| `stripe_payment_claims` | **6** |
| Claims with `payment_id` prefix `cs_` | **5** |
| Claims with `payment_id` prefix `pi_` | **1** |
| `orders` | **19** |
| `wp_posts` products | **17 841** |
| `wp_postmeta` `_stock` | **19 988** |
| Claim columns (prod) | `payment_id`, `user_id`, `status`, `order_id`, `created_at`, `updated_at` |
| Claim indexes (prod) | `PRIMARY`, `idx_stripe_claim_status`, `idx_stripe_claim_user` |
| Canonical PI columns on prod | **Absent** (expected — migration not deployed) |

Matches prior Phase 1I/1J control baseline cardinality (6 claims / 5 `cs_` / 1 `pi_`).

---

## 3. Existing backup inventory

**Directory:** `/root/samphone-db-backups/` (mode `700`, files `600`)

| File | Size | Notes |
| --- | --- | --- |
| `appdb-…-20261207T150854Z.sql.gz` | ~68 MB | Older |
| `appdb-…-20261207T153033Z.sql.gz` | ~68 MB | Older |
| `appdb-…-20261207T190025Z.sql.gz` | ~68 MB | Latest; gzip OK; sha256 matches sidecar |

| Check | Result |
| --- | --- |
| Age of newest dump | **~8 days** (2026-12-07) — too old for migration gate |
| Scheduled AppDB dump (cron) | **Not found** |
| Tooling | `/var/www/myapi/scripts/appdb_backup.py` (PyMySQL logical dump, Hostinger-safe, no table locks by default) |
| Destination | Timestamped file under `/root/samphone-db-backups/` (does not overwrite) |
| Docs | `/var/www/myapi/docs/APPDB_BACKUP_RESTORE.md` |

---

## 4. Disk & tooling

| Host | Free space | Notes |
| --- | --- | --- |
| VPS `/` | **~153 GB** | Enough for new ~70 MB gzip (+ temp) |
| Mac data volume | **~70 GB** | Enough for ~1.3 GB uncompressed import |

| Tool | VPS | Mac |
| --- | --- | --- |
| `appdb_backup.py` | Present | N/A |
| `mysql` / `mariadb` client | **Missing** | Present (`/opt/homebrew/bin/mariadb`) |
| Local MariaDB server | Inactive on VPS | **Running** (Homebrew) |

---

## 5. Isolated scratch restore plan (post-approval)

Prior Phase 1I established that Hostinger app credentials **cannot** create a remote scratch schema. Safe model:

1. **Fresh dump on VPS** via `appdb_backup.py` (after backup approval).  
2. Verify gzip + SHA-256 sidecar; never overwrite existing dumps.  
3. SCP dump to Mac `.scratch-restore/` (mode `600`).  
4. Create **new empty** local DB, e.g. `scratch_samphone_fresh_20261215` (prefix `scratch_`).  
5. Import **without** `--force` for the gate (any import error = FAIL).  
6. Validate aggregates vs production; produce PASS/FAIL reports.

### Existing local scratches (do not reuse as restore targets)

| Database | Tables | Role |
| --- | --- | --- |
| `scratch_samphone_1i_20261214` | 157 | Prior restore control (baseline claim shape) |
| `scratch_samphone_1j_rehearsal` | 157 | Migration rehearsal (has canonical PI columns) |

New restore must use a **new** empty database name. Do **not** restore into production, LIVE (`u552904336_NbzPn`), or existing scratch schemas.

### Known clean-restore risk

Prior 1I import needed `--force` past Wordfence binary/log table errors. This gate requires **zero ignored errors**. If Wordfence tables again break a no-`--force` import, verdict is **FAIL** for clean restore until a documented exclude/filter strategy is separately approved (payment/stock tables must still prove clean).

---

## 6. Restrictions confirmed for next steps

- READ-ONLY against production until backup approval.  
- Backup (Step 2) only after **explicit** approval in chat.  
- No production payment DDL/DML.  
- No claim deletes/rewrites.  
- LIVE_MYSQL never used as restore target.  
- No automatic production payment migration after this gate.

---

## 7. Approval request

**STOP here.**

Please reply with explicit approval to run **Step 2 only**:

> Create a fresh timestamped AppDB backup with `/var/www/myapi/scripts/appdb_backup.py` into `/root/samphone-db-backups/`, verify gzip + SHA-256, and report size/hash — then proceed to isolated Mac restore into a newly named `scratch_samphone_fresh_*` database and integrity comparison.

Until that approval: **no dump, no restore, no DDL.**
