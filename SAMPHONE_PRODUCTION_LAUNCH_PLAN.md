# Samphone production launch plan

**Date (UTC):** 2026-12-29  
**Decision companion:** `SAMPHONE_FINAL_LAUNCH_GO_NO_GO.md` → **NO-GO**  
**Rule:** Audit and staging first. No live frontend overwrite. No production DB writes. GitHub push does not update samphone.eu.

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

Next gated steps: Clerk TLS, non-root SSH, then an approved backup schedule. Do not deploy yet.

## Re-inspection 2026-12-29 evening

This pass was read-only. It did not create a backup, restore a database, deploy code, change DNS, publish the frontend, or submit apps.

Updated live facts:

- `samphone.eu` shop and `samphone.pt` WooCommerce both returned HTTP 200. Roles were observed, not changed.
- EU `robots.txt` remains `Disallow: /`. Homepage remains `noindex`.
- App API files now contain stock fail-closed, production memory-fallback refusal, and duplicate DPD reuse.
- Website API files still clamp stock, still enable in-memory fallback, and still create DPD shipments without returning an existing guia.
- `clerk.samphone.eu` TLS still fails. Website API issuer is still that host. App API issuer is `clerk.samphone.cloud`.
- SSH remains root-only. The `sudo` group has no members. Gate C isolated restore of the 2026-12-25 dump **PASS**. Latest dump remains 2026-12-25. No dump cron was found.
- Live terms bundle still contains privacy-policy copy. Live checkout bundle still has no B2B cash button.
- A root-only Android keystore exists on the VPS. No signed Android or iOS release artifact was found or built.
- Local website source already refuses production memory fallback and fail-closes stock. The live website API does not.
- DPD: live checkout bundle includes pickup support. Unauthenticated pickup lookup returns 401 on the EU website API and the app API. No live label was created. The seven-day DPD service log scan is incomplete and must not be treated as completed.

Next gated step is Clerk TLS and non-root SSH. Gate C isolated restore is recorded in `SAMPHONE_GATE_C_RESTORE_PROOF.md`.

## Backup schedule risks — 29 December 2026

Gate C proved that the 25 December dump can be restored on scratch. Two launch risks remain:

1. The latest available backup is from 25 December.
2. No scheduled dump cron was found.

These do not invalidate Gate C. Before launch, add a verified backup schedule, confirm each dump with SHA256 and gzip checks, and keep at least one recent dump that has passed an isolated restore. Do not restore onto the live database.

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

## Phase A — Audit (this pass)

Done: source inspection, public HTTP/TLS checks, VPS read-only re-audit, documents listed in the master prompt.

Done later the same day: Gate C isolated restore of the 2026-12-25 dump.

Not done: 248-agent unit review, OSV scan, payment and authentication staging tests, signed store builds.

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
- Authenticated DPD pickup lookup, shipment create, duplicate prevention, label retrieval, and tracking, using staging or mocked labels only
- Never create a real DPD shipping label for testing

---

## Phase F — Production release (approval gates)

Each gate is a separate owner sentence. One approval does not cover the next.

| Order | Gate | Purpose |
|---|---|---|
| 1 | Scratch restore Gate C | Prove backup |
| 2 | Clerk Dashboard TLS for `clerk.samphone.eu` | Auth domain |
| 3 | Create + prove non-root sudo SSH user | Access safety |
| 4 | Optional: `PermitRootLogin no` after (3) | Hardening |
| 5 | Approved backup schedule, encryption, retention, alert, and a newer isolated restore | Recovery point age |
| 6 | Surgical website API patch deploy (stock, USE_MEMORY, DPD idempotency). App API already has these file-level patches | Oversell / session integrity |
| 7 | Surgical live Stripe payment-integrity deploy after test-mode replay | Duplicate payment protection |
| 8 | CAPTCHA keys, then separately enforce **or** signed accepted risk | Abuse |
| 9 | Legal page copy supplied by owner | GDPR / consumer law |
| 10 | Named `FRONTEND_DEPLOY_LOCK` override if UI must change | Storefront |
| 11 | Owner approves public indexing | SEO |
| 12 | Store submission | Mobile |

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
