# Samphone production launch plan

**Date (UTC):** 2026-12-29  
**Decision companion:** `SAMPHONE_FINAL_LAUNCH_GO_NO_GO.md` → **NO-GO**  
**Rule:** Inspect and prepare first. No live frontend overwrite. No production DB writes. GitHub push does not update samphone.eu.

## Revised launch priorities — 29 December 2026 evening

This pass updated the launch order. It did **not** repeat the full security audit, repair Clerk certificates, change DNS, deploy, alter customer data, apply migrations, remove Clerk domains, or change mobile authentication.

Business decision: investigate retirement of unused EU Clerk dependencies. Do **not** treat Clerk TLS repair as the next task.

Keep `clerk.samphone.cloud` and mobile authentication working.

### Priority 1 — Can EU Clerk be retired safely?

**Current answer: not yet.**

Re-verified 2026-12-29 ~18:18 UTC, read-only:

| Check | Result |
|---|---|
| Live EU login page | Email and password. No Clerk widget |
| `POST /cloud-api/auth/login` invalid credentials | 400 Incorrect email or password |
| Unauthenticated `/cloud-api/auth/me` | 401 |
| Live homepage | Loads Clerk stubs (`clerk-noclerk`). No `clerk.samphone.eu` in `index.html` |
| Live account chunk | Still contains `/auth/clerk-sync` and `/auth/clerk-bootstrap` helpers |
| Website API issuer | Still `https://clerk.samphone.eu` |
| Website API systemd fallback | Still `https://positive-perch-42.clerk.accounts.dev` |
| Website API `/auth/clerk-sync` | Live. Dummy token → 401 Invalid session |
| App API issuer | `https://clerk.samphone.cloud` |
| `clerk.samphone.cloud` TLS / JWKS | Valid. JWKS 200, 2 keys |
| `clerk.samphone.eu` / `accounts.samphone.eu` TLS | Handshake failure. JWKS unreachable |
| Shared publishable-key host on **both** APIs | Still decodes to `clerk.samphone.eu` |
| `accounts.samphone.eu` code references | None found in current live API/frontend scan. DNS remains |

Shopper login is email/password. The website API still names the broken EU Clerk issuer, still accepts Clerk JWT fallback, and still exposes Clerk sync/webhook paths. Both APIs still carry a publishable key whose Frontend API host is `clerk.samphone.eu`.

Therefore:

- Do **not** repair `clerk.samphone.eu` certificates as the launch path.
- Do **not** retire `clerk.samphone.eu` or `accounts.samphone.eu` yet.
- Keep the Clerk production instance, shared secret, and `clerk.samphone.cloud`.
- Next proof required: production Android/iOS Clerk Frontend API host, then an approved website-API-only decoupling.

Detail: `SAMPHONE_EU_CLERK_REMOVAL_AUDIT.md`.

### Priority 2 — Secure non-root SSH

Still required. Re-checked: `PermitRootLogin yes`, password auth off, empty sudo group, no UID ≥ 1000 users.

Prepare a named non-root sudo user and prove a second session **before** any root-login change. Confirm hosting-console recovery first.

### Priority 3 — Encrypted automated backups

Still required. Latest dump remains `2026-12-25`. No dump cron. Dumps are gzip mode 600, not encrypted. Gate C isolated restore remains PASS and is not a substitute for a current schedule.

Prepare daily encrypted dumps, independent storage, SHA256 + gzip checks, retention, failure alerts, and a newer isolated restore. Never restore onto live AppDB as a drill.

### Priority 4 — Live website API stock, memory fallback, DPD

Still required. Re-checked live website API files:

- Stock still clamps with `max(0, current - qty)`.
- Catalog failure path still sets `USE_MEMORY=1`.
- `create_shipment_for_order` still calls DPD without returning an existing shipment first.

Prepare surgical, staging-tested patches. Do not copy the whole local backend tree. App API already has file-level stock fail-closed, production memory-fallback refusal, and DPD reuse; leave `samphone.cloud` auth unchanged.

### Priority 5 — Durable Stripe webhook protection

Still required on both APIs. Unsigned webhooks are already rejected. Live handlers remain the older safety-net path. Website API has no live `payment_integrity.py`. Prepare durable replay protection and test-mode replay before any live deploy.

### Priority 6 — Staging authentication, payments, and DPD

Still required. No public staging host was found. Use test credentials and mocked DPD labels only. Never create a real shipping label. Never charge a live card.

Also observed, outside the seven priorities but still a launch gap: live `POST /cloud-api/auth/password-reset/request` returns 404.

### Priority 7 — Android and iOS security and signed builds

Still required. No signed store builds. Keep `clerk.samphone.cloud` in the production app. Confirm the production publishable-key host before any EU Clerk domain retirement.

---

## Approval gates, revised order

Each gate is a separate owner sentence. One approval does not cover the next. This pass executed none of them.

| Order | Gate | Status |
|---|---|---|
| 1 | Confirm production mobile Clerk host; approve website-API-only EU Clerk decoupling; retire EU Clerk domains only after proof | Investigate. Domains stay |
| 2 | Create and prove non-root sudo SSH user | Required. Not started |
| 3 | Optional `PermitRootLogin no` after gate 2 proof | Later |
| 4 | Encrypted backup schedule, independent storage, newer isolated restore | Required. Not installed |
| 5 | Surgical live website API patch: stock, memory fallback, DPD reuse | Required. Not deployed |
| 6 | Durable Stripe webhook protection on both APIs after test-mode replay | Required. Not deployed |
| 7 | Staging auth, payment, and mocked DPD tests | Required. Not run |
| 8 | Signed Android and iOS security/release testing | Required. Not built |
| 9 | Owner legal copy and CAPTCHA decision | Still open |
| 10 | Named `FRONTEND_DEPLOY_LOCK` override if UI must change | Separate |
| 11 | Owner approves public indexing | Keep `Disallow: /` |
| 12 | Store submission | Separate |

Clerk TLS repair is **removed** from this sequence unless a later proof shows the EU issuer is still required.

---

## Actions requiring separate approval

1. Confirm the production Android/iOS Clerk publishable-key / Frontend API host.
2. Website-API-only change that stops depending on `clerk.samphone.eu`, without touching `samphone.cloud`.
3. Clerk Dashboard retirement of `clerk.samphone.eu` and `accounts.samphone.eu`, only after gate 1 proof.
4. DNS changes. None are approved.
5. Create a non-root sudo SSH administrator and prove access.
6. Disable root SSH login, only after gate 5 proof and console recovery.
7. Install encrypted scheduled backups and independent storage.
8. Take a fresh production dump.
9. Isolated restore of that newer dump. Never onto live AppDB.
10. Staging deploy of website API stock / memory / DPD fixes.
11. Live surgical website API deploy of those fixes.
12. Staging Stripe test-mode replay of durable webhook protection.
13. Live Stripe integrity deploy on both APIs.
14. Staging authentication, payment, and mocked DPD tests that use test accounts.
15. Password-reset API repair, if the owner wants that gap closed before launch.
16. Signed Android and iOS builds.
17. Store submission.
18. Frontend publish, only with a named `FRONTEND_DEPLOY_LOCK` override.
19. Public indexing / robots Allow.
20. 249-agent review or OSV scan.
21. CAPTCHA enforcement or signed accepted risk.
22. Owner-supplied legal copy.

Not approved in this pass: production mutation, DNS, deploy, customer-data changes, migrations, Clerk domain removal, mobile auth changes.

---

## Final security re-inspection 2026-12-29 evening

This security pass was read-only. It did not create a backup, restore a database, deploy code, change DNS, change SSH, publish the frontend, or submit apps.

Updated live facts:

- Gate C remains PASS. The 2026-12-25 dump SHA256 is unchanged. The 19 December scratch restore leftovers are still present.
- No dump cron exists. Latest dump is still 25 December 2026. Dumps are gzip, mode 600, not encrypted.
- `clerk.samphone.eu` and `accounts.samphone.eu` still fail TLS. `clerk.samphone.cloud` TLS and JWKS succeed.
- Website API issuer is still `https://clerk.samphone.eu`. App API issuer is still `https://clerk.samphone.cloud`.
- SSH remains root-only. No UID ≥ 1000 users. Empty sudo group. Password auth remains off. UFW still allows 22/80/443 only.
- Fail2ban is not installed. Unattended upgrades are active, but 148 package updates are pending, including OpenSSL.
- Website API and app API still run as root.
- Live website API still clamps stock, still enables in-memory fallback, and still lacks DPD duplicate reuse.
- Live app API still has file-level stock fail-closed, production memory-fallback refusal, and DPD reuse.
- Unsigned Stripe webhooks are rejected. Live Stripe handlers on both APIs are still the older safety-net implementation, not the local durable payment-integrity path.
- Unauthenticated DPD pickup lookup returns 401 on both custom APIs. No live label was created. The seven-day DPD log scan remains incomplete.
- CAPTCHA remains disabled. Android and iOS signed builds were not produced.
- `SYSTEM_ALERT_WINDOW` is absent from the Android main manifest and still present on debug manifests.

See `SAMPHONE_FINAL_SECURITY_REPORT.md` and `SAMPHONE_SECURITY_REMEDIATION_REPORT.md`.

The evening security report remains the evidence base. This revision changes the **order**, not the audit result. Coordinated launch remains **NO-GO**.

## Backup schedule risks — 29 December 2026

Gate C proved that the 25 December dump can be restored on scratch. Two launch risks remain:

1. The latest available backup is from 25 December.
2. No scheduled dump cron was found.

These do not invalidate Gate C. Before launch, add a verified encrypted backup schedule, confirm each dump with SHA256 and gzip checks, store a copy independently of the VPS, and keep at least one recent dump that has passed an isolated restore. Do not restore onto the live database.

## DPD live audit update — 29 December 2026

Confirmed:

1. The live checkout bundle includes DPD pickup support.
2. Unauthenticated pickup lookup is rejected by the EU website API.
3. Unauthenticated pickup lookup is rejected by the app API on `samphone.cloud`.
4. No live DPD shipping label was created during the checks.

Incomplete:

1. The seven-day live DPD service log scan was started and did not finish.
2. The scan was terminated after hanging.
3. The seven-day log review is incomplete.
4. Authenticated pickup lookup, shipment creation, duplicate prevention, label retrieval, and tracking still need staging verification.

`samphone.pt` is the WooCommerce site. It does not serve the custom `/shipping/dpd-pontos` route.

Next steps:

- Keep the seven-day unrestricted production log scan closed.
- If a later log check is required, use a bounded time window, pagination, a strict timeout, and limited output.
- Prefer staging tests for authenticated pickup lookup, shipment creation, duplicate prevention, label retrieval, and tracking.
- Never create a real shipping label for testing.
- Preserve existing customer orders and shipping records.
- Do not change production DPD configuration.

---

## Current public posture (keep until owner approves launch)

- Live `robots.txt`: `Disallow: /`
- Live `index.html`: `noindex`
- API `PRIVATE_PREVIEW=0` and public config `site_lock_enabled: false`. The shop HTML is reachable. Search indexing stays blocked.
- Do **not** switch robots to Allow without owner approval

---

## Phase A — Audit

Done: source inspection, public HTTP/TLS checks, VPS read-only re-audit, Gate C isolated restore, EU Clerk dependency re-check.

Not done: 249-agent unit review, OSV scan, payment and authentication staging tests, signed store builds.

Do not repeat the full security audit unless the owner asks.

---

## Phase B — Safe code (local / git only)

Allowed without production approval:

- Checkout stock fail-closed
- Production `USE_MEMORY` guard
- Duplicate shipment short-circuit
- Durable Stripe webhook helpers
- Website-only Clerk decoupling drafts
- Unit tests
- Launch documents

Forbidden in this phase:

- Deploy local `server.py` trees over live APIs
- `rsync` / rebuild into `/var/www/samphone-main/artifacts/samphone/dist/public`
- Product/price/stock data changes
- Stripe/Clerk/DPD/Woo disablement
- Mobile Clerk issuer or publishable-key changes

Backend files in this checkout also contain unrelated catalogue WIP. Any API deploy must be a **surgical** patch of reviewed hunks, not a full tree copy.

---

## Phase C — Database and cache

1. Read-only live table check for Woo sync tables (owner SSH).  
2. Do not apply `010_wc_product_sync.sql` until backup + staging + approval.  
3. Keep existing Redis catalog cache. Do not install a second cache.  
4. Restore missing `redis_cache.py` on myapi only after live file comparison.  
5. Do not raise MySQL pool sizes until limits are measured.  
6. Gate C scratch restore remains the preserved proof. A newer dump still needs its own isolated restore after the backup schedule exists.

---

## Phase D — Mobile

1. Confirm EAS signing vs local debug keystore.  
2. Confirm production Clerk Frontend API host. Keep `clerk.samphone.cloud`.  
3. Remove `SYSTEM_ALERT_WINDOW` from release.  
4. Align legal entity strings.  
5. Internal EAS build against `https://samphone.cloud`.  
6. Test auth, cart, checkout (Stripe **test** mode), orders, deletion.  
7. Do not submit to stores until that evidence exists.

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
- Authenticated DPD pickup lookup, shipment create, duplicate prevention, label retrieval, and tracking, using staging or mocked labels only
- Never create a real DPD shipping label for testing
- EU email/password login after any website Clerk decoupling
- Mobile Clerk login against `https://samphone.cloud` and `clerk.samphone.cloud`

---

## Deployment checklist (API surgical)

- [ ] Backup AppDB + confirm SHA  
- [ ] Record current live file hashes  
- [ ] Diff only the approved files  
- [ ] Staging smoke: health, login, product list, checkout reject oversell  
- [ ] Rollback files staged on VPS  
- [ ] Reload one API worker group; watch 5xx  
- [ ] Confirm live frontend tree timestamps unchanged  
- [ ] Confirm `clerk.samphone.cloud` JWKS and app `/api/auth/clerk-sync` still work  

## Monitoring before public launch

Website/API uptime, 5xx, MySQL connections, Redis, Stripe webhook failures, Woo sync failures, DPD failures, disk, backup age. Dashboards authenticated. Alert on health `ok != true` and webhook 401/5xx spikes.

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
