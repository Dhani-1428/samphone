# Gate C — Isolated AppDB restore proof

**Date (UTC):** 2026-12-29  
**Result:** **PASS**  
**Scope:** Restore the latest available production dump into isolated scratch MariaDB only.  
**Live database:** not restored, not written, not migrated.

No customer names, emails, addresses, phone numbers, or payment identifiers are recorded here.

---

## Backup procedure inspected

| Item | Finding |
|---|---|
| Generator | `/var/www/myapi/scripts/appdb_backup.py` SHA256 `a5ba04f76455aef7ba030e7de8309a89a3c70e30d062c0fe0f7668296b8a8a98` |
| Output directory | `/root/samphone-db-backups/` mode `600` |
| Scheduled dump cron | None found. `/etc/cron.d/samphone-myapi` runs payment reconcile and error digest only |
| Latest dump | `/root/samphone-db-backups/appdb-u552904336_samappdb-20261225T163543Z.sql.gz` |
| Newer dump | None |

A new dump was not created in this pass. Recovery was proven against the latest available backup.

---

## Integrity of the original dump

| Check | Result |
|---|---|
| Size | 72,932,669 bytes |
| Mode | `600` |
| SHA256 | `8d9a5a78d0610fa0bf9ba0e66029520686acc7c7248b7944b54ec0d4fa6e8cd9` matches sidecar |
| `gzip -t` | OK |
| Header | Samphone AppDB backup, created `2026-12-25T16:35:43Z`, MariaDB `12.3.4` |
| `backup_meta` | tables=157 rows=1114568 triggers=0 routines=0 |
| Required tables | `users`, `orders`, `wp_posts`, `wp_postmeta`, `stripe_payment_claims` present |
| Wordfence binary IPs | 59 `0x` hex literals; no `\0` string escapes |
| Dump after restore | SHA256 unchanged |

---

## Isolated scratch environment

| Check | Result |
|---|---|
| Process | `sampscratch` running `/opt/samphone-scratch-mariadb/bin/mariadbd` |
| Socket | `/run/samphone-scratch-mariadb/mysql.sock` |
| Networking | `skip-networking`; no local MySQL TCP listener |
| Live AppDB host | Remote Hostinger host, not localhost |
| Live schema on scratch | Absent |
| Destination | `samphone_scratch_gatec_20261229T164500Z` |
| Prior failed scratch DB | `samphone_scratch_release_20261219T165148Z` preserved, 104 tables |

The existing `phase1i_scratch_restore.py` helper expects TCP. Scratch MariaDB is socket-only, so the restore used the isolated scratch socket and scratch root account. The live AppDB was not a restore target.

---

## Restore

| Item | Value |
|---|---|
| Start | 2026-12-29T16:42:13Z |
| Wall time | About 70 seconds |
| Import stderr | Empty |
| Evidence directory | `/root/samphone-scratch-mariadb/gatec-20261229/` |
| Live health after restore | EU API ok; app API ok, still pointing at the live AppDB |

The wrapper that launched the import did not capture the MariaDB client exit code. Verification below is the pass evidence: empty stderr, matching table counts, matching row counts, and matching binary hashes.

---

## Verification against backup metadata

| Check | Dump | Scratch | Match |
|---|---|---|---|
| Base tables | 157 | 157 | Yes |
| Total rows | 1,114,568 | 1,114,568 | Yes |
| Per-table row counts | 157 tables | 157 tables | Yes, 0 mismatches |
| `users` | 341 | 341 | Yes |
| `orders` | 20 | 20 | Yes |
| `wp_posts` | 49,311 | 49,311 | Yes |
| `wp_postmeta` | 728,363 | 728,363 | Yes |
| `stripe_payment_claims` | 6 | 6 | Yes |
| `wp_wfblockediplog` | 59 | 59 | Yes |
| Wordfence `IP` hex hash | 59 values | 59 values | Yes |

Recovered catalogue checks on scratch only:

- product posts: 17,473
- published product posts: 16,764
- `_stock` meta rows: 20,260

Live app health after the restore reported 342 users and 20 orders. That live count is current production state, not the 25 December dump.

---

## Recovery procedure

1. Confirm the dump file and sidecar SHA256. Do not modify the original.
2. Confirm scratch MariaDB is socket-only and does not contain the live schema.
3. Create a new database whose name starts with `samphone_scratch_` or `scratch_`.
4. Stream `gzip -dc` of the dump into that scratch database only.
5. Compare table count, total rows, per-table counts, and Wordfence hex hashes.
6. Leave the live API pointed at the live AppDB.

## Rollback limitations

- This proof does not restore production.
- A live restore still needs a separate owner approval and a tested runbook.
- The 25 December dump is four days older than this proof. Changes after that dump are not in the recovered copy.
- There is no daily dump schedule, so the recovery point is the latest manual dump, not a guaranteed 24-hour window.
- Do not drop the preserved 19 December failed scratch database without approval.
- Do not point website or app APIs at scratch credentials.

## Launch impact

Gate C isolated restore of the latest available dump is **PASS**. The coordinated public launch remains **NO-GO** until the other critical blockers are resolved.
