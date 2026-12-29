# Samphone final launch — GO / NO-GO

**Assessment date (UTC):** 2026-12-29  
**Decision:** **NO-GO**

A successful local build or HTTP 200 on the homepage is not a launch pass. Critical security, recovery, TLS, SSH, legal, payment-test, and mobile-release items remain open.

---

## Scorecard

| # | Criterion | Result | Class |
|---|---|---|---|
| 1 | Live shop still serving; frontend lock respected | **MET** this pass (no UI overwrite) | VERIFIED LIVE |
| 2 | HTTPS + HSTS + basic browser headers | **MET** | VERIFIED LIVE |
| 3 | EU health minimal and catalog/redis ok | **MET** (`catalog_ok` + `redis_ok`) | VERIFIED LIVE |
| 4 | Binary-safe dump exists (Gate B) | **MET** 2026-12-25 | VERIFIED prior |
| 5 | Isolated restore of that dump (Gate C) | **NOT MET** | APPROVAL REQUIRED |
| 6 | Clerk custom-domain TLS | **NOT MET** (alert 40 on 2026-12-29) | RELEASE BLOCKER |
| 7 | SSH root login / alternate sudo admin | **NOT MET** (last verified 2026-12-23; not re-opened) | RELEASE BLOCKER |
| 8 | Checkout stock fail-closed on live APIs | **NOT MET** (local source fix only) | HIGH |
| 9 | Production refuses in-memory user/order fallback | **NOT MET** live (local source fix only) | HIGH |
| 10 | Duplicate DPD prevention live | **NOT MET** (local source fix only) | HIGH |
| 11 | Woo product sync module + `010` tables | **UNVERIFIED live / missing in this checkout** | HIGH |
| 12 | Stripe webhook signature + durable idempotency in source | **MET in source**; live replay **NOT re-tested** | TESTING REQUIRED |
| 13 | robots still private preview | **MET** (`Disallow: /`) — correct until owner launch approval | VERIFIED LIVE |
| 14 | Legal terms/privacy fit for .eu launch | **NOT MET** (terms body is privacy copy in source) | OWNER / LEGAL |
| 15 | Public indexing | **Intentionally off** | OWNER GATE |
| 16 | Mobile store release | **NOT MET** (debug signing, overlay permission, no prod build test) | NO-GO store |
| 17 | CAPTCHA enforced or signed accepted risk | **NOT MET** | CONFIG / OWNER |
| 18 | Full automated + staging payment/auth matrix | **NOT MET** | TESTING REQUIRED |
| 19 | Production p95 / load capacity | **NOT MEASURED** | MISSING |
| 20 | 248-agent unit security review | **NOT RUN** (approval + ~4.5 h) | INCOMPLETE AUDIT DEPTH |

---

## Why this is NO-GO

1. Recovery is unproven (Gate C).  
2. Clerk TLS still fails.  
3. Admin SSH path is still root-only as last verified.  
4. Live APIs have not received the stock / memory-fallback / DPD idempotency patches.  
5. Legal pages are not launch-ready.  
6. Mobile app is not store-ready.  
7. Payment and auth regression were not re-run in staging this pass.

---

## What is already in good shape (do not regress)

- Production frontend lock observed; live UI not overwritten.  
- HTTP→HTTPS, HSTS, CSP, frame deny, nosniff on samphone.eu.  
- EU API health does not leak secrets.  
- Stripe secrets stay server-side in reviewed source; checkout reprices on the server.  
- Woo order webhooks fail closed on bad signatures (source).  
- Native app session storage uses SecureStore.  
- Redis catalog cache already exists; do not add a second cache.  
- Public indexing remains blocked, which is correct before launch approval.

---

## Local work completed 2026-12-29 (not live)

- Audit documents listed in the master prompt.  
- Source patches + unit tests for stock guard and DPD duplicate create (14 tests passed locally).  
- Production `USE_MEMORY` refusal in local API source.  
- App: voice debug tied to `__DEV__`; admin logout calls `/auth/logout`.

These changes are **not** on the VPS.

---

## Minimum path to CONDITIONAL GO

All of the following, each with evidence:

1. Gate C scratch restore PASS.  
2. `clerk.samphone.eu` TLS PASS **or** documented proof that production auth does not depend on that host.  
3. Non-root sudo SSH user proven in a second session.  
4. Surgical live deploy of stock fail-closed + production memory-fallback guard + DPD idempotency, with rollback copies.  
5. Staging: login, IDOR negatives, checkout reprice, oversell reject, Stripe **test** webhook duplicate.  
6. Owner legal copy for terms/privacy.  
7. CAPTCHA enabled **or** written accepted-risk.  
8. robots remains Disallow until a separate public-launch approval.

## Minimum path to GO

CONDITIONAL GO items plus:

- Gate C still valid on a fresh dump  
- Monitoring/alerts in place  
- Mobile production build tested if the app is in launch scope  
- No unresolved Critical/High payment, stock, or auth defects  
- Owner written approval for public indexing and any frontend deploy

---

## Explicit non-actions this pass

No production deploy, no DB migration, no product/price/stock edits, no frontend rsync, no DNS/firewall/SSH change, no real charges or DPD labels.
