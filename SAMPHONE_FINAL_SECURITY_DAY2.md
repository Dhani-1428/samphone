# SAMPHONE Final Security Launch Sprint — Day 2

**Scope:** Website, Android (Expo), Stripe (test-mode code paths), Clerk, CTT/DPD.  
**Date:** 2026-12-17  
**Baseline:** Day 1 (`2b16e17` / `SAMPHONE_FINAL_SECURITY_DAY1.md`); Stage 4E auth `f439e1d`.  
**Rules:** No production deploy, DB writes, Nginx/firewall/env changes, or session invalidation. Staging/local fixes only.

## Verdict (Day 2 only)

**Confirmed High findings remediated in staging trees** (webapi + myapi + website + Android).  
**CSP enforcement, live Cloudflare, production Clerk webhook secret wiring, and CTT remain unverified / N/A.**  
Day 2 alone is **not** launch-ready.

---

## A. Website security

### High (fixed in staging)

| ID | Sev | Finding | Fix |
|----|-----|---------|-----|
| D2-H1 | **High** | Hardcoded site-lock password in JS bundle (`RAHASAYA@SAMPHONE`) | `storefront-preview.ts` — password only from `VITE_SITE_LOCK_PASSWORD`; gate off when unset |
| D2-H2 | **High** | Product HTML sanitizer allowed protocol-relative `//evil` hrefs | `product-copy.ts` — require `https?`/`mailto` or same-origin `/…` that is **not** `//` |
| D2-H3 | **High→Med** | Site lock always on even without password | `SiteLockGate.tsx` — gate only when password configured; `/pay` stays public |

### Medium / residual

| ID | Sev | Finding | Status |
|----|-----|---------|--------|
| D2-M1 | Medium | AdminGate is **client-only** (`isAdminRole`); real protection is API `get_current_admin` | Acceptable if API always enforced; UI alone is not a control |
| D2-M2 | Medium | App JWT in `sessionStorage` (XSS → token theft window) | Prefer session over localStorage (already migrated); residual XSS risk |
| D2-M3 | Medium | If `VITE_SITE_LOCK_PASSWORD` is set, it still ships in the client bundle | Prefer server `/preview/unlock` only; avoid embedding password in Vite |
| D2-M4 | Medium | CSP Report-Only + enforced coexist; not tightened this pass | Prior baseline; **do not claim stricter CSP** |
| D2-M5 | Medium | Product pages use `dangerouslySetInnerHTML` after sanitizer | Sanitizer hardened; keep CSP + sanitizer defense-in-depth |

### Passes (code review)

- Open redirects: `safeRedirect.ts` rejects `//` and non-relative `next`
- CSRF: Bearer JWT APIs (no cookie session for app JWT); Clerk cookies are Clerk-managed
- Admin routes behind AdminGate + API admin deps
- Source maps / secrets: no new embedded private API keys found in storefront source (publishable Stripe/Clerk keys expected)

**Environment:** local/staging source. Production header values **not re-probed** this session.

---

## B. Android (Expo) — `samphone-app-main/frontend`

**Tree:** `/Users/yugrajsingh/Downloads/samphone-app-main` (separate git repo).

### High (fixed)

| ID | Sev | Finding | Fix |
|----|-----|---------|-----|
| D2-H4 | **High** | Manifest referenced missing `@xml/secure_store_*` while `allowBackup="true"` | Added `secure_store_backup_rules.xml` + `secure_store_data_extraction_rules.xml`; set `allowBackup="false"` |

### Passes / notes

| Check | Result |
|-------|--------|
| Token storage | Native: `expo-secure-store`; web fallback AsyncStorage; migrates legacy AsyncStorage → SecureStore |
| Cleartext | `usesCleartextTraffic="false"`; NSC allows cleartext only for localhost/10.0.2.2 |
| API base | Defaults to `https://samphone.cloud` |
| Deep links | `samphone` / `com.samphone.app` schemes — no open HTTPS App Links validation audited beyond scheme |
| Secrets in bundle | No private Stripe/Clerk secrets in reviewed source; `EXPO_PUBLIC_*` publishable only |
| MFA / email verify | Client prompts wired via `serverAuth.ts` / MFA payload handling |
| Release signing | **Not modified**; keys not overwritten |

**Unverified:** Play Store signing integrity, production ProGuard/R8, live token revoke UX on device.

---

## C. Stripe (test-mode code paths)

### High (fixed)

| ID | Sev | Finding | Fix |
|----|-----|---------|-----|
| D2-H5 | **High** | Client-supplied `success_url` / `cancel_url` / `return_url` open redirect | `assert_safe_stripe_return_url` allowlist (https + Samphone/config hosts) on **webapi + myapi** |
| D2-H6 | **High** | myapi checkout poll returned `client_secret` without owner bind | Owner metadata check + **omit** `client_secret` on poll (both APIs) |
| D2-H7 | **High** | myapi `POST /orders/{id}/cancel` auto-refunded Stripe | Removed; parity with webapi (admin Return amount only) |

### Confirmed controls (code)

| Control | webapi | myapi |
|---------|--------|-------|
| Webhook signature fail-closed | Pass | Pass |
| Durable replay (`processed_webhook_events`) | Pass | Pass |
| Amount/currency/ownership on order create | Pass (incl. shipping) | Pass (subtotal; shipping gap = Medium) |
| Frontend success ≠ paid | Pass | Pass |

### Medium residual

- PaymentIntent create lacks Idempotency-Key (orphan PI noise)
- myapi intent amount omits shipping vs webapi
- `amount_total_cents` may store subtotal while PI charged full amount (webapi)

---

## D. Clerk

### Critical→High (fixed)

| ID | Sev | Finding | Fix |
|----|-----|---------|-----|
| D2-C1 | **Critical→High** | `POST /webhooks/clerk` imported missing `clerk_webhooks` module | Added `backend/clerk_webhooks.py` — Svix HMAC verify (no extra dep), session revoke, ban/lock/delete hooks |

### Confirmed (Stage 2–4E)

| Control | Result |
|---------|--------|
| JWT JWKS verify (not unverified decode) | Pass |
| Stage 2B strict identity binding | Pass (defaults) |
| MFA + email verification mint gates | Pass |
| Clerk sid revocation + suspended gate | Pass |
| myapi Clerk webhook route | **Absent** — myapi relies on JWT/sid checks at mint; lifecycle sync is webapi-only |

### Residual

- `verify_aud: False` on Clerk JWT (Medium — audience confusion if shared issuer)
- Production `CLERK_WEBHOOK_SIGNING_SECRET` wiring **unverified**
- Webhook user.deleted does not hard-delete app rows (revokes sessions; intentional caution)

---

## E. CTT and DPD

| Check | Result |
|-------|--------|
| CTT integration | **Not present** in webapi/myapi trees — N/A |
| DPD credentials | Env-only (`DPD_USERNAME`/`PASSWORD` or client id/secret) |
| Inbound DPD webhooks | None (outbound API) |
| Shipment create ownership | Pass (owner or admin) |
| Tracking privacy | Authenticated order GET owned; public `/orders/track` helpers still incomplete (Day1 Low) |
| Error leakage | HTTP sanitized; logs may retain provider text (Low) |

Non-admin owners can still create DPD shipments (carrier-cost abuse = Medium, Day1).

---

## F. Fixes implemented (staging / local)

### webapi (`samphone-main`)
- `backend/stripe_service.py` — return URL allowlist; owner-bound checkout status; no `client_secret` on poll
- `backend/clerk_webhooks.py` — new Svix verify + lifecycle handlers
- Website: `storefront-preview.ts`, `product-copy.ts`, `SiteLockGate.tsx`
- Tests: `backend/tests/test_day2_security_remediation.py` (**4 passed**, local venv)

### myapi (`/Users/yugrajsingh/Downloads/myapi` — **not a git repo**)
- `stripe_service.py` — same allowlist + owner poll
- `server.py` — pass owner into checkout status; cancel without auto-refund
- SHA-256 (post-fix):
  - `server.py` → `7a4db656b88aa38a02ee7fa75311563c330af1a35121d3d0e24737931bad68ed`
  - `stripe_service.py` → `441ba91ea71e2e32e1e14ce3d07433bb4f24574c8e29e758fa7ced355acc8e3e`

### Android (`samphone-app-main`)
- `res/xml/secure_store_backup_rules.xml`
- `res/xml/secure_store_data_extraction_rules.xml`
- `AndroidManifest.xml` — `allowBackup="false"`

---

## G. Tests run (Day 2)

```text
# ENV: local — samphone-main/backend/.venv
JWT_SECRET=… ENVIRONMENT=development JWT_REVOKE_ALLOW_MEMORY=1 MFA_ALLOW_MEMORY=1 \
  .venv/bin/python -m pytest tests/test_day2_security_remediation.py -q
# Result: 4 passed
```

Full Stage 2–4E / webapi 105 / myapi 79 suites: **deferred to Day 3**.

---

## H. Unverified production assumptions

1. Cloudflare WAF / bot / origin lock — **unverified**
2. Live CSP Report-Only findings — not re-fetched this session
3. `CLERK_WEBHOOK_SIGNING_SECRET` set on webapi workers
4. Stripe live webhook endpoints + secrets
5. Android release signing / Play App Signing
6. Redis/MySQL network exposure (carry Day 1)

---

## I. Day 2 stop

Day 2 audit + High remediations complete. **Stop for review.**  
Day 3: full regression, failure modes, backup/restore drill, `SAMPHONE_FINAL_SECURITY_LAUNCH_REPORT.md`.

**No production deployment performed or requested.**
