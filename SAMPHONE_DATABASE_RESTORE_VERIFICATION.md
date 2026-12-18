# Database Restore Verification

**Date:** 2026-12-18

## Proven (Phase 1I — 2026-12-14)

Isolated local MariaDB scratch restore from checksum-verified dump:

| Gate | Result |
|------|--------|
| Tables | 157/157 |
| `stripe_payment_claims` | 6 |
| Orders | 19 |
| Products / stock meta | >0 |
| Production writes | None |

Report: `SAMPHONE_PHASE1I_SCRATCH_RESTORE_EXECUTION.md`

## This session

| Check | Result |
|-------|--------|
| Dump sha256 re-verify | **OK** (`.scratch-restore/appdb-…20261207….sql.gz`) |
| Re-import into disposable DB | **Not re-run** — local MariaDB `root@localhost` access denied (ERROR 1698) |
| Fresh 2026-12-18 backup | Referenced in release gate (`appdb-…145256Z`); not restored here |

## Verdict

Disaster recovery is **previously proven** for the Dec 7 dump. For launch: re-run scratch restore on the **fresh** Dec 18 backup under an approved local/staging MariaDB role. Do not restore over production.
