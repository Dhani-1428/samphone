# Samphone performance audit

**Date (UTC):** 2026-12-29  
**Mode:** Source + public health. No production load test. No pool-size change.  
**Prior baseline:** `SAMPHONE_PERFORMANCE_AUDIT.md` 2026-12-28 (p95/LCP still unmeasured).

Do not invent “X% faster” numbers. Production capacity is unmeasured this pass.

---

## Measured this pass

| Check | Result | Class |
|---|---|---|
| `https://samphone.eu/` | HTTP 200 | Live |
| `https://samphone.eu/cloud-api/health` | `{ok:true, environment:production, catalog_ok:true, redis_ok:true}` | Live |
| `https://samphone.cloud/api/health` | `catalog_ok:true`, `published_products:16841` | Live |
| Homepage / listing / search p95 | Not measured | Missing |
| Lighthouse LCP/INP/CLS | Not measured | Missing |
| Redis hit ratio dashboard | Response headers only (prior) | Partial |
| Staging load test | Not run | Approval required |

---

## Catalogue scale

Live app API reports **16841** published products. Catalogue handlers must paginate. Loading the full catalogue into memory per request is unacceptable.

---

## Redis / caching

| Item | Status | Evidence |
|---|---|---|
| Redis already used on website API | Verified live | EU health `redis_ok: true` |
| Public catalog TTLs 45–900s | Source | `backend/redis_cache.py` |
| Fail-open if Redis down | Source | Same module |
| Never cache carts/auth/orders | Source comment + design | Same |
| Versioned invalidation | Prior audit | Catalog generation bump |
| Second cache system | **Do not install** | Redis already performs this role |
| `myapi/redis_cache.py` in this local tree | **Missing** | Imports exist in `myapi/server.py`; file absent locally |
| Production myapi Redis file | Not SSH-verified this pass | Cloud health payload omitted `redis_ok` |

**Recommendation:** Keep the existing Redis cache. Copy `redis_cache.py` onto myapi only after comparing live files. Do not silently install Redis on the VPS.

Private data (accounts, carts, checkout, payments, orders, admin) must stay uncached publicly.

Checkout must keep validating price and stock from the database, not from a cache TTL.

---

## Database connections

Hostinger hourly connection quota was previously observed. Current source defaults:

| Pool | Default | File |
|---|---|---|
| Catalog MySQL | 2 (`CATALOG_MYSQL_POOL_SIZE`) | `backend/catalog_db.py` |
| App MySQL | 4 (`APP_MYSQL_POOL_SIZE`) | `backend/app_db.py` |

`_acquire` opens a new connection when the pool is empty, so concurrency can exceed the idle pool size. **Do not raise pool sizes** until live `max_connections`, worker count, and current usage are measured.

---

## Frontend

| Item | Status |
|---|---|
| Route lazy loading | Present (prior) |
| Image lazy/async | Present (prior) |
| Bundle | Prior measure ~1.34 MB raw / ~426 KB gzip — needs improvement |
| Live UI | Frozen by FRONTEND_DEPLOY_LOCK. Local Vite build must not be rsynced |

Add-to-cart layout work exists in git; live storefront stays on the locked public tree until the owner names the lock and approves deploy.

---

## Findings

### PERF-01 — No production latency baseline
- **Severity:** High (launch evidence)
- **Risk:** Cannot claim the shop stays responsive at peak.
- **Fix:** Staging timings for home, listing, PDP, search, checkout. Production load tests only with an agreed traffic cap.
- **Verify:** Record p50/p95 before and after any cache/query change.

### PERF-02 — myapi Redis module missing locally
- **Severity:** Medium
- **Risk:** Local myapi cannot exercise catalog cache; production status unknown this pass.
- **Fix:** Diff live `/var/www/myapi` (or equivalent) against this tree. Do not install a second cache.

### PERF-03 — Homepage duplicate fetches
- **Severity:** Medium
- **Evidence:** Prior audit: children still request new-arrivals/featured/rails after prefetch.
- **Fix:** One home data provider. Staging only.

### PERF-04 — Search debounce / abort
- **Severity:** Low
- **Evidence:** ~80ms debounce; AbortController incomplete.
- **Fix:** Measure first.

### PERF-05 — Connection stampede if Redis fails
- **Severity:** Medium
- **Evidence:** Cache is fail-open. A Redis outage sends catalog reads to MySQL with a tiny pool and Hostinger hourly limits.
- **Fix:** Keep fail-open for availability; add hit/miss/error metrics and a MySQL concurrency guard. Do not make Redis the source of truth.

### PERF-06 — Unmanaged stock sentinel 9999
- **Severity:** Informational
- **Evidence:** `UNMANAGED_IN_STOCK_QTY = 9999`. Checkout cache must never present stale managed quantities.

---

## Safe next measurements (approval)

1. Staging: product list cold vs warm Redis.  
2. Search p95 with realistic query volume.  
3. MySQL `Threads_connected` and hourly connection count.  
4. Redis `INFO memory` and hit ratio.  

No production load test without explicit approval.
