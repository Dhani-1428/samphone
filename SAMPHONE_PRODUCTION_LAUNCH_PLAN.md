# Samphone production launch plan

**Date (UTC):** 2026-12-29  
**Decision companion:** `SAMPHONE_FINAL_LAUNCH_GO_NO_GO.md` → **NO-GO**  
**Rule:** Audit and staging first. No live frontend overwrite. No production DB writes. GitHub push does not update samphone.eu.

---

## Current public posture (keep until owner approves launch)

- Live `robots.txt`: `Disallow: /`
- Live/local `index.html`: `noindex, nofollow`
- White-cover / private preview remains on
- Do **not** switch robots to Allow without owner approval

---

## Phase A — Audit (this pass)

Done: source inspection, public HTTP/TLS checks, local safety patches, documents listed in the master prompt.

Not done: 248-agent unit review, OSV scan, VPS SSH re-audit, Gate C restore, payment live tests.

---

## Phase B — Safe code (local / git only)

Allowed without production approval:

- Checkout stock fail-closed
- Production `USE_MEMORY` guard
- Duplicate shipment short-circuit
- App debug log / admin logout revoke
- Unit tests
- Audit documents

Forbidden in this phase:

- Deploy local `server.py` trees over live APIs
- `rsync` / rebuild into `/var/www/samphone-main/artifacts/samphone/dist/public`
- Product/price/stock data changes
- Stripe/Clerk/DPD/Woo disablement

Backend files in this checkout also contain unrelated catalogue WIP. Any API deploy must be a **surgical** patch of reviewed hunks, not a full tree copy.

---

## Phase C — Database and cache

1. Read-only live table check for Woo sync tables (owner SSH).  
2. Do not apply `010_wc_product_sync.sql` until backup + staging + approval.  
3. Keep existing Redis catalog cache. Do not install a second cache.  
4. Restore missing `redis_cache.py` on myapi only after live file comparison.  
5. Do not raise MySQL pool sizes until limits are measured.  
6. Gate C scratch restore.

---

## Phase D — Mobile

1. Confirm EAS signing vs local debug keystore.  
2. Remove `SYSTEM_ALERT_WINDOW` from release.  
3. Align legal entity strings.  
4. Internal EAS build against `https://samphone.cloud`.  
5. Test auth, cart, checkout (Stripe **test** mode), orders, deletion.  
6. Do not submit to stores until that evidence exists.

---

## Phase E — Staging QA

Separate staging host or local compose. Compare with live behaviour. Fix regressions. Never load-test production without a written traffic cap.

Minimum staging suite:

- Auth / admin 403 / order IDOR  
- Product list pagination at real catalogue size  
- Search  
- Checkout reprice + stock reject  
- Stripe test webhook replay (duplicate event → one order)  
- Woo order webhook bad signature → 401  
- Redis down → storefront still serves from MySQL  
- DPD create twice → one shipment (mocked)

---

## Phase F — Production release (approval gates)

Each gate is a separate owner sentence. One approval does not cover the next.

| Order | Gate | Purpose |
|---|---|---|
| 1 | Scratch restore Gate C | Prove backup |
| 2 | Clerk Dashboard TLS for `clerk.samphone.eu` | Auth domain |
| 3 | Create + prove non-root sudo SSH user | Access safety |
| 4 | Optional: `PermitRootLogin no` after (3) | Hardening |
| 5 | Surgical API patch deploy (stock, USE_MEMORY, DPD idempotency) | Oversell / session integrity |
| 6 | CAPTCHA keys, then separately enforce **or** signed accepted risk | Abuse |
| 7 | Legal page copy supplied by owner | GDPR / consumer law |
| 8 | Named `FRONTEND_DEPLOY_LOCK` override if UI must change | Storefront |
| 9 | Owner approves public indexing | SEO |
| 10 | Store submission | Mobile |

---

## Deployment checklist (API surgical)

- [ ] Backup AppDB + confirm SHA  
- [ ] Record current live file hashes  
- [ ] Diff only the approved files  
- [ ] Staging smoke: health, login, product list, checkout reject oversell  
- [ ] Rollback files staged on VPS  
- [ ] Reload one API worker group; watch 5xx  
- [ ] Confirm live frontend tree timestamps unchanged  

## Monitoring before public launch

Website/API uptime, 5xx, MySQL connections, Redis, Stripe webhook failures, Woo sync failures, DPD failures, disk. Dashboards authenticated. Alert on health `ok != true` and webhook 401/5xx spikes.

## SEO (prepare, do not enable)

Production robots Allow + sitemap is drafted only after legal pages and checkout QA. Until then keep `Disallow: /`.

## Owner / legal review list

- Terms page currently contains privacy-policy copy (source).  
- Privacy/terms still refer to Samphone.pt.  
- Cookie / marketing consent.  
- Account deletion and data export.  
- App legal entity mismatch.  
- B2B terms draft status.  
- Retention periods.  

Do not invent legal text.
