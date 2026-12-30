# Samphone disaster recovery verification

**Mode:** Gate C isolated restore completed 2026-12-29. No live DB writes.  
**Date:** 2026-12-29

---

## Verdict

**Isolated DR of the 2026-12-25 dump is proven.**  
Gate C restored that dump into scratch MariaDB only. Tables, rows, and Wordfence binary hashes matched. Live production restore was not performed.

| Checkpoint | Status |
|---|---|
| Binary-safe backup generator on prod | **PASS** — live SHA `a5ba04f7…` matches Gate A |
| Release package binary-safe script | **PASS** — `shared/appdb_backup.py` SHA `a5ba04f7…` |
| Prior scratch restore of 2026-12-19 dump | **FAIL** — exit 141; ERROR 1180 at COMMIT; evidence preserved |
| Live AppDB untouched by restore | **PASS** — 2026-12-29 restore targeted scratch only |
| Binary-safe script live (Gate A) | **PASS** — prod SHA `a5ba04f7…` (2026-12-23) |
| Verified restore of 2026-12-25 dump | **PASS** — Gate C 2026-12-29, see `SAMPHONE_GATE_C_RESTORE_PROOF.md` |

---

## Production backup generator inspection

**Path:** `/var/www/myapi/scripts/appdb_backup.py`  
**Prod SHA256:** `93efc84d110762f6535d2257a50d4d3e0812f753acad4b159f1e3f74a5241446`  
**Release SHA256:** `a5ba04f76455aef7ba030e7de8309a89a3c70e30d062c0fe0f7668296b8a8a98` → **DIFF**

### Unsafe behaviour (production)

```python
elif isinstance(value, bytes):
    value = value.decode("utf-8", "replace")
```

This violates the requirement “Never decode arbitrary binary data using UTF-8 replacement.” Binary columns (including Wordfence `IP`) become corrupted string escapes in SQL.

Missing vs release package:

- `_field_is_binary` / information_schema binary detection  
- `_sql_hex` for `bytes` / `bytearray` / `memoryview`  
- Binary-aware `_sql_literal(..., binary=True)`

### Safe behaviour (release package — not deployed)

- Detects binary columns via charset 63 + type codes / `information_schema`  
- Emits MariaDB hex literals (`0x…` / `X''`) without UTF-8 decoding  
- Still sanitizes **text** surrogates only for non-binary strings  
- Gzip write + integrity verification helpers

---

## Existing dumps

Under `/root/samphone-db-backups/` (examples):

- `appdb-u552904336_samappdb-20261219T162858Z.sql.gz` (+ `.sha256`)  
- Earlier dumps from 2026-12-07 / 12-15 / 12-18  

These dumps were produced with the unsafe generator → **cannot** be trusted for binary fidelity of Wordfence / BLOB columns. Keep them; do not delete. Prefer a **new** dump after deploying the binary-safe script.

---

## Prior scratch restore failure (preserved)

| Item | Value |
|---|---|
| Scratch dir | `/root/samphone-scratch-mariadb/` |
| Dest DB | `samphone_scratch_release_20261219T165148Z` |
| Exit file | `restore.exit` = `141` |
| Failure | `ERROR 1180 (HY000) at line 982067: Got error 1 "Operation not permitted" during COMMIT` |
| Table | `wp_wfblockediplog` INSERT with mojibake/`\0` string literals for `IP` |
| Log note | `Unknown table '…wp_wfblockediplog'` earlier in log (drop/recreate race) then fatal COMMIT |

**Do not delete** this scratch evidence without approval.

---

## Required proof plan (after approvals)

1. **Gate A** — Install binary-safe `appdb_backup.py` (no API restart).  
2. **Gate B** — Run one new dump to `/root/samphone-db-backups/` with chmod 600; record SHA256; gzip `-t`.  
3. **Gate C** — Scratch restore using `scripts/phase1i_scratch_restore.py` with:
   - `--i-approve-scratch-restore`
   - `APPROVE_SCRATCH_RESTORE=YES`
   - dest DB prefix `scratch_` or `samphone_scratch_`
   - never `u552904336_samappdb`
4. Verify:
   - table count vs dump markers  
   - row counts for `users`, `orders`, `wp_posts`, `wp_postmeta`, `wp_wfblockediplog`  
   - spot-check binary `IP` values as hex equality  
   - gzip checksum unchanged  

---

## Classification summary

| Item | Class |
|---|---|
| Release `appdb_backup.py` | FIXED AND VERIFIED LIVE (Gate A) |
| Prod backup script | PASS Gate A, binary-safe SHA `a5ba04f7…` |
| Scratch restore proof | PASS 2026-12-29 on isolated scratch |
| Live customer DB integrity from this audit | Not modified |

---

## Rollback

If Gate A is applied:

```bash
cp -a /root/security-rollback-20261223/myapi-appdb_backup.py.bak \
  /var/www/myapi/scripts/appdb_backup.py
```

(Exact bak name will be created at apply time.)
