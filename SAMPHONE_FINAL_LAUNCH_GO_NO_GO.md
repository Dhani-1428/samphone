# Samphone final launch — GO / NO-GO

**Assessment date (UTC):** 2026-12-29  
**Pass:** Gate C isolated restore completed. Live production data, DNS, frontend, and store releases were not changed.  
**Decision:** **NO-GO**

A healthy homepage, a local test run, or a partial API patch is not a coordinated launch pass. Website, Android, and iPhone must pass together.

---

## Scorecard

| # | Criterion | Result | Class |
|---|---|---|---|
| 1 | Live shop serving; frontend lock respected | **MET**. Live `index.html` mtime remains 2026-12-29 15:15 UTC. No UI overwrite | VERIFIED LIVE |
| 2 | HTTPS + HSTS + basic browser headers on samphone.eu | **MET**. HSTS, CSP, frame deny, nosniff present. CSP still allows `clerk.samphone.eu` | VERIFIED LIVE |
| 3 | EU and app health, catalog, Redis | **MET**. EU `catalog_ok` + `redis_ok`. App health `published_products` 16846, Redis/Stripe/Clerk/DPD ok | VERIFIED LIVE |
| 4 | Domain roles | **MET as observed**. `samphone.eu` is the custom shop. `www.samphone.pt` redirects to `samphone.pt`, the WooCommerce/PHP site. DNS was not changed | VERIFIED LIVE |
| 5 | Binary-safe dump exists (Gate B, 2026-12-25) | **MET**. SHA256 still `8d9a5a78d0610fa0bf9ba0e66029520686acc7c7248b7944b54ec0d4fa6e8cd9`. No newer dump | VERIFIED LIVE |
| 6 | Isolated restore of latest dump (Gate C) | **MET**. 2026-12-25 dump restored to scratch only. 157 tables, 1,114,568 rows, matching counts and Wordfence hashes. No newer dump exists. See `SAMPHONE_GATE_C_RESTORE_PROOF.md` | VERIFIED SCRATCH |
| 7 | Clerk custom-domain TLS | **BLOCKED**. 29 December recheck: `clerk.samphone.eu` and `accounts.samphone.eu` still fail TLS alert 40 and HTTP 409 / Cloudflare 1001. `clerk.samphone.cloud` remains valid. See `SAMPHONE_CLERK_TLS_ROOT_CAUSE.md` | RELEASE BLOCKER |
| 8 | Website API Clerk issuer | **NOT MET**. Live webapi `CLERK_JWT_ISSUER` is `https://clerk.samphone.eu`. Live homepage bundle did not reference that host | RELEASE BLOCKER until proven unused or repaired |
| 9 | App API Clerk issuer | **PARTIAL**. Live myapi issuer is `https://clerk.samphone.cloud` | VERIFIED LIVE CONFIG |
| 10 | SSH root login / alternate sudo admin | **NOT MET**. `PermitRootLogin yes`, password auth off. `sudo` group exists and has no members | RELEASE BLOCKER |
| 11 | App API stock fail-closed | **MET in live myapi file**. Catalog `decrement_stock` raises `Insufficient stock` | VERIFIED LIVE FILE |
| 12 | Website API stock fail-closed | **NOT MET**. Live web checkout calls catalog `decrement_stock`, which still skips missing products and clamps with `max(0, current - qty)` | HIGH |
| 13 | App API refuses in-memory fallback in production | **MET in live myapi file** | VERIFIED LIVE FILE |
| 14 | Website API refuses in-memory fallback in production | **NOT MET**. Live webapi still sets `USE_MEMORY=1` when catalog MySQL is unavailable. Env is currently `USE_MEMORY=0` | HIGH |
| 15 | App API duplicate DPD shipment reuse | **MET in live myapi file**. Existing shipment with `num_guia` is returned | VERIFIED LIVE FILE |
| 16 | Website API duplicate DPD shipment reuse | **NOT MET**. Live web shipment create builds a new payload and does not return an existing guia | HIGH |
| 17 | DPD pickup lookup | **PARTIAL**. Live checkout bundle includes DPD pickup support (`dpd_ponto`). Unauthenticated `/shipping/dpd-pontos` returns 401 on the EU website API and the app API. `samphone.pt` WooCommerce has no matching pickup route. No live label was created. Seven-day DPD service log scan is incomplete | VERIFIED LIVE / LOG SCAN INCOMPLETE |
| 18 | robots.txt private on samphone.eu | **MET**. `Disallow: /` and homepage `noindex` remain | VERIFIED LIVE |
| 19 | samphone.eu publicly reachable | **OBSERVED**. API `PRIVATE_PREVIEW=0`, public config `site_lock_enabled: false`, and the live gate component renders the shop. Indexing remains blocked | VERIFIED LIVE |
| 20 | samphone.pt indexing | **OPEN**. Woo `robots.txt` allows public crawling except `/wp-admin/` | OWNER GATE |
| 21 | Legal terms | **NOT MET**. Live `LegalPage` bundle still contains “This Privacy Policy explains”. Source also still names Samphone.pt and keeps B2B terms as a draft | OWNER / LEGAL |
| 22 | CAPTCHA | **NOT MET**. Public config `recaptcha_enabled: false` | CONFIG / OWNER |
| 23 | Stripe config endpoints | **MET**. Card, MB WAY, Multibanco reported available on both APIs. No payment was charged | VERIFIED LIVE |
| 24 | Live website B2B cash button | **NOT MET**. Live checkout bundle has no cash option | FRONTEND LOCK |
| 25 | Staging payment and auth matrix | **NOT MET**. Not run with test credentials in this pass | TESTING REQUIRED |
| 26 | Android release signing | **NOT MET**. Local Gradle refuses debug signing and requires an upload keystore. A root-only `samphone.jks` exists on the VPS, dated 2026-10-20. No signed AAB/APK was found or built. Local Gradle still says versionCode 1 / 1.0.0 while `app.json` says 1.0.8 / 11 | NO-GO store |
| 27 | `SYSTEM_ALERT_WINDOW` | **PARTIAL**. Absent from the main manifest and `app.json`. Still present on debug manifests | SOURCE ONLY |
| 28 | iOS signed archive | **NOT MET**. No distribution certificate, provisioning profile, or IPA found locally | NO-GO store |
| 29 | Production p95 / load | **NOT MEASURED** | MISSING |
| 30 | 248-agent review and OSV scan | **NOT RUN**. Separate approval required | NOT APPROVED |

Local website source already contains fail-closed stock and production memory-fallback refusal. Those local files are not what the live website API is running.

---

## DPD live audit update — 29 December 2026

| Check | Result |
|---|---|
| Live checkout bundle includes DPD pickup support | Confirmed. Live `CheckoutPage` bundle contains `dpd_ponto` |
| Seven-day DPD service log scan | Incomplete. The scan was started, hung, and was terminated |
| Unauthenticated pickup lookup on EU website API | Rejected with 401 |
| Unauthenticated pickup lookup on app API (`samphone.cloud`) | Rejected with 401 |
| Unauthenticated pickup lookup on `samphone.pt` | No DPD pickup API route. WooCommerce returned 404 for `/cloud-api/shipping/dpd-pontos` and `/api/shipping/dpd-pontos` |
| Live DPD label created during checks | No |

These checks show that pickup support is present in the live checkout bundle and that unauthenticated pickup lookup is closed on the two custom APIs. They do not prove authenticated pickup lookup, shipment creation, duplicate prevention, label retrieval, or tracking.

Do not describe the seven-day log review as completed. Do not infer that DPD shipment creation or tracking is fully functional from these checks.

Next DPD work belongs in staging: authenticated pickup lookup, shipment creation, duplicate prevention, label retrieval, and tracking. Use mocked or staging labels only. Never create a real shipping label for testing. Preserve existing customer orders and shipping records. Do not change production DPD configuration. Do not repeat an unrestricted seven-day production log scan. If a later log check is required, use a bounded time window, pagination, a strict timeout, and limited output.

---

## Why this is NO-GO

1. `clerk.samphone.eu` TLS still fails, and the website API still names that issuer.
2. Admin SSH is still root-only.
3. The live website API still has the old stock clamp, in-memory fallback, and non-idempotent DPD create.
4. Legal terms are still privacy copy.
5. Payment and authentication staging tests were not completed.
6. Android and iPhone signed release builds were not produced or verified.
7. Public launch, indexing, frontend publish, and store submission remain unapproved.
8. No dump newer than 2026-12-25 exists, and no dump cron was found. Gate C still stands; a verified backup schedule is required before launch.

The app API is further along than the morning audit recorded: stock fail-closed, production memory-fallback refusal, and duplicate DPD reuse are present on the live myapi files. That does not clear the website API, and file presence is not a staging checkout test.

---

## What stayed unchanged

- Live catalogue, prices, stock, accounts, orders, and payment records
- Locked frontend at `/var/www/samphone-main/artifacts/samphone/dist/public`
- DNS and domain routing
- `robots.txt` Disallow on samphone.eu
- Production database schema

---

## Minimum path to GO

All of the following, each with evidence and a separate approval where production is touched:

1. Gate C scratch restore PASS. Completed 2026-12-29 on the latest available dump. A newer dump is still recommended before production changes.
2. `clerk.samphone.eu` TLS PASS, or documented proof that production auth does not depend on that host.
3. Non-root sudo SSH user proven in a second session.
4. Live website API stock fail-closed, production memory-fallback refusal, and DPD duplicate reuse, with rollback copies. App API file patches still need a staging checkout test.
5. Staging: registration, login, logout, recovery, card success, failure, cancellation, duplicate-payment prevention, and order reconciliation, using test mode only. Also staging DPD: authenticated pickup lookup, shipment creation, duplicate prevention, label retrieval, and tracking, with no real shipping label.
6. Owner legal copy for terms and B2B terms.
7. CAPTCHA enabled, or a written accepted-risk.
8. Signed Android and iOS release builds, tested, and not submitted until approval.
9. `robots.txt` stays `Disallow: /` until a separate public-launch approval.
10. Website, Android, and iPhone all pass their launch checks before any coordinated public release.

## Next approval needed

Clerk TLS on `clerk.samphone.eu`, then a non-root sudo SSH account. Do not restore onto the live database.
