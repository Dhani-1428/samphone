# SAMPHONE.EU ↔ SAMPHONE.PT — Outage Resilience Report

**Scope:** Local/staging only. Samphone.pt was not stopped, changed, or deployed against. No production deploy.

**Date:** 2026-12-17  
**Verdict:** EU continues serving previously synchronised catalogue from local MySQL during simulated PT outages. Resilience is **partially verified by automated tests**; full end-to-end staging against a live clone DB was not run in this pass.

---

## 1. Current architecture

```
samphone.pt (LIVE_MYSQL / Woo REST)
        │  one-way read sync (background)
        ▼
EU catalog MySQL clone  ──►  product listings, search, details, categories, prices, stock meta
        │
        ├── Redis (optional) — public page cache only; NOT durable fallback
        └── In-process caches (_home_rails_cache, etc.)

Checkout / orders ──► recalculate prices from clone via _fetch_product_for_pricing
                   └── decrement_stock on clone (or memory store)
```

| Concern | Source when healthy | Source when PT down |
|--------|---------------------|---------------------|
| Product list / search / detail | Catalog MySQL clone | Same clone (unchanged) |
| Categories / brands / models | Clone | Clone |
| Prices / stock meta | Clone (refreshed by sync) | Last good clone values |
| Images | Attachment GUIDs → `https://www.samphone.pt/wp-content/uploads/...` | Same URLs (browser/CDN may still serve; origin may 404 if PT host down) |
| Home banners | Prefer live Elementor; fallback clone/seed | Clone/seed (live skipped via circuit) |
| Admin WC orders | Prefer live; fallback clone | Clone |
| Redis | Cache of clone-derived JSON | Miss → re-read clone |

**Endpoints that call samphone.pt (directly or via LIVE_MYSQL / Woo REST):**

- Background: `jobs/sync_catalog.py` (`sync_changed_products`, `sync_price_meta*`, `sync_orders`, title sync)
- `live_mysql.connect_live` + REST push helpers (admin price/stock/content mirror to PT)
- `product_repository` homepage banners (live first)
- `catalog_service._woocommerce_orders_connection` (live first)
- Optional banner publish / product webhooks (inbound from PT — not EU→PT reads)

**Customer-facing product APIs do not call PT on each request** when `USE_CATALOG_MYSQL=1`.

---

## 2. Existing fallback mechanisms (before this work)

Already present:

- Catalogue served from EU/clone MySQL (`USE_CATALOG_MYSQL`), not Woo REST reads per page.
- Banners and admin orders: live → clone fallback.
- Catalog MySQL recovery loop if Hostinger quota/blips disable clone temporarily.
- Redis is generation-bumped cache only.

Gaps before this work:

- `connect_live` used long timeouts (20s connect / 120s read) with **no circuit breaker**.
- Price catch-up could **DELETE clone price meta then insert empty** if live returned product IDs with empty meta.
- Term relationships could be wiped when live returned empty `term_rows`.
- Checkout did not distinguish clone-stale vs live-confirmed inventory, and had no explicit reject policy.

---

## 3. Changes made

### New: `backend/pt_source_resilience.py`

- Short MySQL/REST timeouts (env-configurable).
- Bounded retries + exponential backoff + jitter (`call_with_retry`).
- Circuit breaker (closed → open → half-open → closed).
- Stale-if-error helpers: refuse empty meta/term overwrites.
- Checkout policy: `CHECKOUT_WHEN_PT_UNAVAILABLE=allow_clone_stale|reject`.
- Safe `/health` status blob (no secrets).

### `backend/live_mysql.py`

- `connect_live` uses short timeouts + `call_with_retry` / circuit.
- Woo REST helpers: circuit gate + `PT_REST_TIMEOUT_SEC` + success/failure recording.

### `backend/jobs/sync_catalog.py`

- Sync skips cleanly when circuit open (`stale_if_error`); keeps last good clone.
- `_replace_meta_for_products` refuses empty meta wipe.
- Term relationship replace skipped when live returns no rows for a batch.
- Tick includes `pt_source` status; defers further live work when circuit open.
- `mark_sync_ok` on successful sync for recovery signalling.

### `backend/server.py`

- `/health` exposes `pt_source`, `catalog_published_products`, `catalog_serves_during_pt_outage`.
- Stripe intent, checkout session, and `POST /orders` call `assert_checkout_allowed()`.
- Orders/items carry `price_source`, `inventory_confirmed`, `pt_circuit_state`.

### Config: `backend/.env.example`

Documented `LIVE_MYSQL_*` timeouts, circuit, retry, and checkout policy knobs.

### Tests: `backend/tests/test_pt_source_resilience.py`

Simulated failure modes (see §4).

---

## 4. Exact tests and results

Command (local):

```bash
cd backend && .venv/bin/python -m pytest tests/test_pt_source_resilience.py -q --tb=short
```

**Result: 18 passed**

| Simulation | Test | Result |
|------------|------|--------|
| Timeout | `test_circuit_opens_after_threshold_and_fails_fast` | PASS — circuit opens; further calls fail fast |
| Connection refused | `test_connection_refused_opens_circuit` | PASS |
| DNS failure | `test_dns_failure_opens_circuit` | PASS |
| HTTP 500 | `test_http_500_classified_and_trips_circuit` | PASS |
| Empty / partial meta | `test_replace_meta_skips_delete_on_empty_rows`, `test_partial_empty_product_batch_does_not_wipe` | PASS — no DELETE of clone prices |
| Malformed JSON | `test_malformed_json_not_retried_endlessly` | PASS — single attempt, not infinite retry |
| Recovery | `test_recovery_half_open_then_closed` | PASS — half-open probe then closed |
| Checkout allow_stale | `test_checkout_allow_clone_stale_during_outage` | PASS |
| Checkout reject | `test_checkout_reject_policy_blocks` | PASS |
| Healthy checkout | `test_checkout_healthy_when_circuit_closed` | PASS |
| `connect_live` + circuit | `test_connect_live_respects_circuit` | PASS |
| No secrets in status | `test_pt_source_status_has_no_secrets` | PASS |

**Not executed in this pass (remaining staging work):**

- Full API smoke against a real clone DB with product list/search/detail/cart while LIVE_MYSQL host is pointed at a blackhole.
- Browser image load when `samphone.pt` origin is unreachable.
- Live recovery sync against real PT (would touch production-adjacent Hostinger — intentionally skipped).

---

## 5. Pricing and stock safety

| Mode | Behaviour |
|------|-----------|
| PT healthy (circuit closed) | Prices/stock from clone; treated as `clone_synced` / `inventory_confirmed=true`. Normal checkout unchanged. |
| PT down + `allow_clone_stale` (default) | Checkout allowed using **last clone** prices/stock. Lines tagged `price_source=clone_stale`, `inventory_confirmed=false`. Stock still decremented on clone only — **not invented**. |
| PT down + `reject` | Payment intent / checkout session / `POST /orders` return **503** with explicit message. |

Live PT stock is **not** re-validated on every frontend request (by design — that would hammer PT). Confirmation is circuit/sync health based.

---

## 6. Images and assets

- Product images are stored as WordPress attachment IDs/GUIDs on the clone; public URLs are built with `site_url` → typically `https://www.samphone.pt/wp-content/uploads/...`.
- Sync failures do **not** clear `_thumbnail_id` / gallery meta (upsert only; empty meta overwrite refused for price keys; thumb keys follow changed-product upsert, not delete-all).
- **Risk:** If the PT web origin is down, previously synchronised image **URLs may fail to load** even though catalogue JSON still lists them. EU does not currently host a full media mirror. Existing URLs are preserved (not rewritten to empty).

---

## 7. Recovery

When PT recovers:

1. Circuit moves open → half-open after `PT_CIRCUIT_OPEN_SEC`.
2. Successful `connect_live` / REST call closes the circuit.
3. Background `sync_catalog_tick` resumes UPSERTs by product ID (no duplicate product rows — `ON DUPLICATE KEY UPDATE`).
4. Price/stock meta updated from live; EU product IDs preserved.
5. Partial failures leave prior clone data intact (`stale_if_error`).

---

## 8. Remaining risks

1. **Image origin dependency** on samphone.pt CDN/host during PT web outage.
2. **Stale stock oversell** under `allow_clone_stale` if PT sells the last units while EU clone is behind.
3. **Circuit half-open probe** still needs one real LIVE_MYSQL attempt — ensure Hostinger allowlists are correct so recovery can succeed.
4. **Title sync / optional PT pushes** remain best-effort; failures are logged and skipped.
5. Full multi-route staging soak (list/search/detail/cart/checkout against real clone + blackhole LIVE host) not yet evidenced.

---

## 9. Answer: Does EU keep serving previously synchronised products during a PT outage?

**Yes — for catalogue reads** (list, search, detail, categories, clone-backed prices/stock meta), provided the EU catalog MySQL clone is healthy and was previously synced. Redis outage alone does not empty the catalogue.

**Evidence:** architecture (reads from clone) + tests proving circuit fail-fast and refusal to overwrite good clone meta with empty/failed live responses.

**Caveats (do not claim “full resilience”):** image URL origin, stale checkout stock/price under default policy, and lack of full live staging soak in this pass.

---

## 10. Files touched

- `backend/pt_source_resilience.py` (new)
- `backend/live_mysql.py`
- `backend/jobs/sync_catalog.py`
- `backend/server.py`
- `backend/.env.example`
- `backend/tests/test_pt_source_resilience.py` (new)
- `SAMPHONE_EU_PT_OUTAGE_RESILIENCE_REPORT.md` (this file)
