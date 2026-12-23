# Samphone complete database recovery proof

**Date (UTC):** 2026-12-23  
**Mode:** READ-ONLY diagnosis after Gate A. No new dump. No restore. Live DB not written.

---

## Verdict

| Checkpoint | Status | Class |
|---|---|---|
| Binary-safe `appdb_backup.py` live | **PASS** SHA `a5ba04f76455aef7…` matches release | VERIFIED LIVE |
| Prior dumps binary-safe | **FAIL** — latest dump still uses quoted/`\0` string literals for `wp_wfblockediplog.IP` | RELEASE BLOCKER for recovery claim |
| Prior scratch restore complete | **FAIL** exit `141` / ERROR 1180 at COMMIT | TEST FAILED (preserved) |
| Scratch isolation from live | **PASS** — dedicated `/opt/samphone-scratch-mariadb` + unix socket; AppDB user sees **zero** scratch schemas | VERIFIED LIVE |
| Fresh dump after Gate A | **NOT RUN** | APPROVAL REQUIRED (Gate B) |
| Fresh scratch restore + binary hash compare | **NOT RUN** | APPROVAL REQUIRED (Gate C) |

**DR is not proven until Gate B + Gate C succeed.**

---

## 1. Deployed backup script (Gate A — already applied)

| Item | Value |
|---|---|
| Path | `/var/www/myapi/scripts/appdb_backup.py` |
| Prod SHA256 | `a5ba04f76455aef7ba030e7de8309a89a3c70e30d062c0fe0f7668296b8a8a98` |
| Release SHA256 | identical |
| Markers | `_sql_hex`, `memoryview`, `bytearray`, `_binary_column_flags` present |
| Rollback | `/root/security-rollback-20261223/myapi-appdb_backup.py.bak` (old `93efc84d…`) |
| Service impact | none (script-only; myapi/webapi remained active) |

Live AppDB sample (read-only): `wp_wfblockediplog.IP` is `binary(16)`; sample HEX rows look like `00000000000000000000FFFF053E1405` (IPv4-mapped).

---

## 2. Root cause of prior scratch restore failure

| Item | Evidence |
|---|---|
| Dest DB | `samphone_scratch_release_20261219T165148Z` |
| Artifact dir | `/root/samphone-scratch-mariadb/` (`restore.exit=141`, `restore.stderr`, `restore.log`) |
| Dump used | `/root/samphone-db-backups/appdb-u552904336_samappdb-20261219T162858Z.sql.gz` (pre–Gate A generator) |
| Failure | `ERROR 1180 (HY000) … Operation not permitted during COMMIT` at ~line 982067 while inserting `wp_wfblockediplog` |
| Warnings | `Data truncated for column 'IP'` across many rows |
| Dump format | `INSERT … VALUES ('\0\0…', 'IS', …)` — **not** `0x…` hex literals (`has_0x=False`) |

**Cause:** Unsafe generator UTF-8-replaced / string-escaped binary `IP` values → invalid/truncated binary inserts → COMMIT failure.

**Resume?** **No.** Do not resume that import. Preserve artifacts. Take a **new** dump with the live binary-safe script, then restore into a **new** scratch DB name.

---

## 3. Scratch isolation (verified)

- Process: `sampscratch` user runs `/opt/samphone-scratch-mariadb/bin/mariadbd --defaults-file=/etc/samphone-scratch-mariadb.cnf`
- Socket-only (`/run/samphone-scratch-mariadb/mysql.sock`) — not the Hostinger live TCP AppDB
- Connecting with production AppDB credentials lists **no** `*scratch*` databases
- Live schema `u552904336_samappdb` still present (157 tables) — untouched by this audit

---

## 4. Existing dumps (keep; do not delete)

Under `/root/samphone-db-backups/` (~68MB each, mode `600`), including:

- `appdb-u552904336_samappdb-20261219T162858Z.sql.gz` (+ `.sha256`) — **unsafe binary encoding**
- Earlier dumps from 2026-12-07 / 12-15 / 12-18

Latest dump: `gzip -t` OK; 157 `CREATE TABLE` markers. Binary fidelity of Wordfence/BLOB columns: **not trustworthy**.

---

## 5. Required next operations (separate approvals)

### Gate B — new dump

Authorize with:

```text
Authorize new AppDB gzip dump with binary-safe script
```

| | |
|---|---|
| Command | `/var/www/myapi/venv/bin/python /var/www/myapi/scripts/appdb_backup.py` (or documented CLI) → `/root/samphone-db-backups/` |
| Risk | Read load on AppDB; no schema change; no API restart |
| Verify | `gzip -t`; SHA256 sidecar; sample `wp_wfblockediplog` INSERT contains `0x` hex; chmod 600 |
| Rollback | Keep prior dumps; delete new dump only if separately approved |

### Gate C — scratch restore proof

Authorize with:

```text
Authorize scratch-only AppDB restore + verification (not live DB)
```

| | |
|---|---|
| Tool | `scripts/phase1i_scratch_restore.py` with `--i-approve-scratch-restore` + `APPROVE_SCRATCH_RESTORE=YES` |
| Dest | new `scratch_*` / `samphone_scratch_*` on **scratch** MariaDB only |
| Forbidden | `u552904336_samappdb` |
| Verify | table/row counts; HEX equality for sample `IP` rows; required tables from phase1i |
| Preserve | failed 20261219 scratch evidence until separately approved for cleanup |

---

## Rollback (Gate A only)

```bash
cp -a /root/security-rollback-20261223/myapi-appdb_backup.py.bak \
  /var/www/myapi/scripts/appdb_backup.py
```
