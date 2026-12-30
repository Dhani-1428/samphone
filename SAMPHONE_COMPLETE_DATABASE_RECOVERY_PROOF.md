# Samphone complete database recovery proof

**Date (UTC):** 2026-12-29  
**Mode:** Gate C isolated restore of the latest available dump. Live DB not written.

---

## Verdict

| Checkpoint | Status | Class |
|---|---|---|
| Binary-safe `appdb_backup.py` live | **PASS** SHA `a5ba04f76455aef7…` | VERIFIED LIVE |
| Gate B dump 2026-12-25 | **PASS** SHA `8d9a5a78…`, gzip OK, 157 tables, 1,114,568 rows | VERIFIED |
| Prior scratch restore of 2026-12-19 dump | **FAIL** exit `141` / ERROR 1180, evidence preserved | TEST FAILED |
| Scratch isolation from live | **PASS** socket-only scratch MariaDB; live schema absent | VERIFIED LIVE |
| Gate C scratch restore of 2026-12-25 dump | **PASS** 157 tables, 1,114,568 rows, 0 per-table mismatches, Wordfence hex hash match | VERIFIED SCRATCH |
| Newer dump / scheduled dump | **NOT PRESENT** | OPERATIONAL GAP |
| Live production restore | **NOT RUN** and not authorised | FORBIDDEN THIS PASS |

**Isolated recovery of the latest available backup is proven.** Live restore remains a separate, unapproved operation. Public launch remains **NO-GO**.

See `SAMPHONE_GATE_C_RESTORE_PROOF.md` for counts, timing, and procedure.

---

## Safety result

- Destination: `samphone_scratch_gatec_20261229T164500Z`
- Live schema on scratch: absent
- Original dump SHA256 unchanged
- No customer personal information recorded
- No credentials changed
- No migrations run
