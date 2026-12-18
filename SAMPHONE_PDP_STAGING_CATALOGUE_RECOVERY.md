# SAMPHONE PDP — Staging Catalogue Recovery

**Date:** 2026-12-18  
**Status:** **Not executed** — no staging catalogue target identified  
**Production catalogue:** Inspected read-only only; **not modified**

---

## Why recovery did not run

Catalogue recovery was authorized only against a verified **staging** MySQL catalogue. Predeploy audit found:

- `samphone.cloud` → `ENVIRONMENT=production`, `catalog_ok=false`
- `samphone.eu` webapi → `ENVIRONMENT=production`, `catalog_ok=true`
- No staging DB host, staging Redis, or staging `_CATALOG_MYSQL_LIVE` plane

Repairing production `catalog_ok` under this task would violate absolute release boundaries.

---

## Observed production catalogue signals (read-only)

| Endpoint | `environment` | `catalog_ok` | `published_products` |
|----------|---------------|--------------|----------------------|
| `https://samphone.cloud/api/health` | production | **false** | null |
| `https://samphone.eu/cloud-api/health` | production | **true** | null |

**Note:** Split health between myapi and webapi is a production ops concern (sticky catalog / DB path). It must be handled under a **production** or separately approved catalogue-recovery change set — not under PDP staging.

---

## What staging recovery would require (when staging exists)

Per task rules (non-destructive):

1. Confirm staging `CATALOG_MYSQL_*` connects and is not production.  
2. Re-probe / clear sticky fail-closed **on staging workers only**.  
3. Confirm `catalog_source=mysql`, real product queries, honest `catalog_ok`.  
4. Do **not** force seed mode, invent counts, truncate, or destructive resync.  
5. Do **not** change production catalogue configuration.

---

## Actions taken

None (no staging catalogue connection attempted; no production restarts/env edits).

---

## Remaining blocker

Provide a staging MySQL + API instance with verifiable non-production identity, then re-run this step.
