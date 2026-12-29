# Samphone security audit

**Date (UTC):** 2026-12-29  
**Mode:** Phase A source + public HTTP inspection. No production mutation. No secret values printed.  
**Scope:** `samphone-main` (website + webapi), `/Users/yugrajsingh/Downloads/myapi` (app API), `/Users/yugrajsingh/Downloads/samphone-app-main` (Expo app).  
**Live checks:** `https://samphone.eu`, `https://samphone.eu/cloud-api/health`, `https://samphone.cloud/api/health`, `clerk.samphone.eu` TLS.

Classification: **Critical / High / Medium / Low / Informational**.  
A control is marked verified only when it was observed in current source or a live public response this pass.

The skill-driven 248-agent unit review was **not** launched. That run needs owner approval (~4.5 h, 4 agents at a time). OSV dependency scanning was **not** run (network + approval). This document is a source-and-ops audit, not a full pentest ledger.

---

## Architecture (verified)

| Component | Location | Live |
|---|---|---|
| Storefront | `artifacts/samphone` Vite SPA | VPS `/var/www/samphone-main/artifacts/samphone/dist/public` (FRONTEND_DEPLOY_LOCK) |
| Website API | `backend/` FastAPI | `https://samphone.eu/cloud-api` |
| App API | `myapi` FastAPI | `https://samphone.cloud` (`/api/health`) |
| Catalog | MySQL Woo clone | Live cloud health: 16841 published products |
| Auth | JWT + Clerk | Clerk custom domain TLS still failing |
| Payments | Stripe | Server-side secret + webhook signature |
| Shipping | DPD | Credentials server-side |
| Cache | Redis public catalog on webapi | Live EU health `redis_ok: true` |

---

## Findings

### SEC-01 — Clerk custom-domain TLS handshake failure
- **Severity:** Critical
- **Component:** `clerk.samphone.eu` / `accounts.samphone.eu`
- **Evidence:** 2026-12-29 `openssl s_client` still returns TLS alert 40; no peer certificate. Website CSP still allows `https://clerk.samphone.eu`.
- **Risk:** Browser Clerk flows that depend on the custom domain can fail. Shopper UI previously sealed Clerk off (`noclerk`), but issuer/CSP still reference the broken host.
- **Fix:** Clerk Dashboard certificate/domain retry. No VPS frontend overwrite.
- **Verify:** External `openssl s_client -connect clerk.samphone.eu:443 -servername clerk.samphone.eu` shows a valid cert and HTTP 200.
- **Status:** Open. Owner/Clerk Dashboard action required.

### SEC-02 — Disaster recovery restore unproven
- **Severity:** Critical (launch)
- **Component:** AppDB backups
- **Evidence:** Gate B dump PASS 2026-12-25. Gate C scratch restore still not run. Prior restore failed on Wordfence binary IPs. See `SAMPHONE_DISASTER_RECOVERY_VERIFICATION.md`.
- **Risk:** A backup that has never been restored is not a recovery capability.
- **Fix:** Isolated scratch restore of the Gate B dump. Do not restore onto live AppDB.
- **Verify:** Scratch import completes; sampled binary columns match dump hashes.
- **Status:** Open. Approval required.

### SEC-03 — Root SSH still the documented admin path
- **Severity:** High
- **Component:** VPS SSH
- **Evidence:** Last verified 2026-12-23: `PermitRootLogin yes`, password auth off, no non-root sudo user. Not re-SSH’d this pass (no production access mutation).
- **Risk:** Single privileged login path. Disabling root now would lock the owner out.
- **Fix:** Create `samphoneadmin` with key + sudo, prove a second session, then consider `PermitRootLogin no`.
- **Verify:** Second SSH session as the new user; sudo works; recovery path documented.
- **Status:** Open. Do not change sshd without the multi-step gate.

### SEC-04 — Catalog checkout stock decrement could oversell (local source)
- **Severity:** High
- **Component:** `backend/services/catalog_service.py` `decrement_stock`; same in `myapi`
- **Evidence:** Previous source clamped `new_qty = max(0, current - qty)` and skipped missing products, so `create_order` never received `ValueError`. Checkout recalculates prices server-side (`recalculate_line_items`) but inventory was not fail-closed.
- **Risk:** Concurrent or stale carts could sell more units than managed stock.
- **Fix (local, not deployed):** Validate all lines first; raise `ValueError("Insufficient stock")` for missing/insufficient managed stock. Woo clone webhook path stays best-effort (`strict=False`) because live Woo already reduced stock.
- **Verify:** `backend/tests/test_catalog_stock_guard.py` (local pytest pass 2026-12-29). Production still runs the previous clamp until an approved API deploy.
- **Status:** Local fix present. Live APIs unchanged.

### SEC-05 — Catalog MySQL failure flipped auth/orders to in-memory
- **Severity:** High
- **Component:** `_enable_memory_catalog_fallback` in `backend/server.py` and `myapi/server.py`
- **Evidence:** Catalog failure set `USE_MEMORY=1`, which also switches user/order persistence.
- **Risk:** Production could accept logins/orders into process memory and lose them on restart, or diverge from MySQL.
- **Fix (local, not deployed):** In `production` / `prod` / `staging`, log and return without enabling memory user/order mode.
- **Verify:** Unit/ops: with `ENVIRONMENT=production`, catalog failure must leave `USE_MEMORY` unset. Live processes unchanged until approved deploy.
- **Status:** Local fix present.

### SEC-06 — Duplicate DPD shipment creation
- **Severity:** High
- **Component:** `services/shipment_service.py` `create_shipment_for_order`
- **Evidence:** Unique key is `num_guia`, not `order_id`. A second admin click could create a second real label.
- **Fix (local, not deployed):** If a non-error shipment with `num_guia` already exists for the order, return it and skip DPD.
- **Verify:** `test_create_shipment_returns_existing_without_new_dpd_call` (local pass).
- **Status:** Local fix present. No real DPD labels created.

### SEC-07 — Woo product webhook module missing from this checkout
- **Severity:** High
- **Component:** `POST /webhooks/woocommerce/products` imports `wc_product_sync`
- **Evidence:** `backend/wc_product_sync.py` is absent locally; `myapi/wc_product_sync.py` is absent locally. Migration `010_wc_product_sync.sql` and tables `samphone_wc_sync_*` are not in this tree. `008_platform_sync.sql` exists and is marked “do not execute automatically”.
- **Risk:** Product webhook handler can 500 if this checkout is deployed as-is. Prior ops note: product webhook HTTP 401 (signature), REST product check HTTP 200.
- **Fix:** Restore the module from the live tree or a known-good backup. Do **not** apply `010` without backup + staging + approval. Do not disable Woo.
- **Verify:** Signed webhook on staging returns 2xx; bad signature returns 401.
- **Status:** Open. Live module presence not SSH-verified this pass.

### SEC-08 — `samphone.cloud` public health is more verbose than EU
- **Severity:** Medium
- **Component:** App API health
- **Evidence:** Live `https://samphone.cloud/api/health` returns `published_products`, `live_sync_configured`, `stripe_configured`, `clerk_configured`, `dpd_configured`, `webhook_configured`. EU `/cloud-api/health` returns only `{ok, environment, catalog_ok, redis_ok}`. Local webapi source still has a verbose health payload; live EU is already minimized.
- **Risk:** Integration inventory helps reconnaissance. No secrets observed.
- **Fix:** Align cloud health with the EU minimal payload after approval.
- **Verify:** Public health JSON contains no secrets and no infra inventory.
- **Status:** Open. Do not restart production APIs in this pass.

### SEC-09 — CAPTCHA not enforced
- **Severity:** Medium
- **Component:** webapi `recaptcha.py`
- **Evidence:** Prior production status: keys empty, `RECAPTCHA_REQUIRED=0`. Not reconfigured this pass.
- **Risk:** Credential stuffing / registration abuse. Rate limits exist but are partly in-process.
- **Fix:** Install keys, then separately enable enforcement. Or written accepted-risk sign-off.
- **Verify:** Production login without token rejected when required=1.
- **Status:** Configuration blocked / accepted-risk candidate.

### SEC-10 — Public health / API debug surfaces
- **Severity:** Low
- **Component:** Local `backend/server.py` `/health` still spreads catalog diagnostics.
- **Evidence:** Live EU health is already minimal. Local tree has drifted from live.
- **Risk:** Deploying the local full `server.py` could regress live hardening.
- **Fix:** Never overwrite live APIs with the full local tree. Surgical patches only.
- **Status:** Process control. No deploy this pass.

### SEC-11 — myapi CORS default omits `https://samphone.eu`
- **Severity:** Low (native app) / Medium if the website ever calls myapi from the browser
- **Component:** `myapi/security_hardening.py` `DEFAULT_CORS_ORIGINS`
- **Evidence:** Defaults list samphone.pt, samphone.cloud, localhost. App uses `https://samphone.cloud`. Website uses same-origin `/cloud-api`.
- **Risk:** Browser calls from samphone.eu to myapi would fail CORS unless env allowlist includes it.
- **Fix:** Confirm production `CORS_ALLOW_ORIGINS`. Add samphone.eu only if a browser client needs it.
- **Status:** Informational pending env confirmation.

### SEC-12 — Admin authorization
- **Severity:** Informational (control present)
- **Evidence:** `get_current_admin` requires `role == "admin"` after authenticated user load (`backend/server.py`). Admin product/stock routes use `Depends(get_current_admin)`.
- **Verify:** Customer JWT on `/admin/*` returns 403.
- **Status:** Source-verified. Full negative matrix not re-run against production.

### SEC-13 — Order IDOR controls
- **Severity:** Informational (control present)
- **Evidence:** Order fetch is user-scoped. Shipment access uses `user_can_access_order` / `require_shipment_access`. Unauthenticated shipment routes previously returned 401.
- **Status:** Source-verified. Production negative tests still required before GO.

### SEC-14 — Stripe
- **Severity:** Informational (controls present) with remaining test gap
- **Evidence:** `stripe.Webhook.construct_event`; webhook secret required; `processed_webhook_events` durable replay; checkout totals from `recalculate_line_items`; client subtotal ignored. No `sk_live` in app TS greps.
- **Risk remaining:** Payment regression suite not re-run this pass. Do not create live charges.
- **Status:** Source-verified. Test-mode webhook replay still required before GO.

### SEC-15 — JWT / logout
- **Severity:** Informational with Redis dependency
- **Evidence:** HS256 pinned; logout/revocation implemented. Multi-instance revoke needs Redis. Live EU `redis_ok: true`.
- **Status:** Source-verified. Confirm `JWT_REVOKE_REQUIRE_REDIS` on both APIs without printing secrets.

### SEC-16 — SQL injection
- **Severity:** Informational
- **Evidence:** Reviewed order/user paths use `%s` placeholders. No user-controlled raw SQL concatenation found in reviewed files.
- **Status:** Sampled, not a full 236-route review.

### SEC-17 — CORS / headers (website)
- **Severity:** Informational
- **Evidence:** Live HTTPS 200 with HSTS, CSP, nosniff, DENY frame, Referrer-Policy. HTTP 301 to HTTPS. CORS allowlist + samphone domain regex. CSP is not a breaking lock-down (`unsafe-inline` still present; Stripe/Clerk hosts allowed).
- **Status:** Live-verified for headers. CSP still allows broken `clerk.samphone.eu` (correct until TLS is fixed).

### SEC-18 — Secrets in git
- **Severity:** Medium
- **Evidence:** Local `backend/.env` exists. Must never be committed. App `eas.json` contains **publishable** Clerk/Stripe keys (public by design) but also live key material in the repo.
- **Fix:** Keep `.env` gitignored. Rotate any secret that was ever committed. Do not paste keys into tickets.
- **Status:** Ongoing hygiene.

### SEC-19 — Fail2ban inactive
- **Severity:** Medium
- **Component:** VPS
- **Evidence:** Prior audit: Fail2ban inactive; UFW 22/80/443. Not re-inspected over SSH this pass.
- **Fix:** Review jail config before enable. Do not change firewall without rollback.
- **Status:** Open ops item.

### SEC-20 — Legal pages
- **Severity:** High (launch / GDPR), not a code RCE
- **Evidence:** `artifacts/samphone/src/data/legal-pages.ts` terms document body is Privacy Policy copy (starts “Welcome to Samphone.pt… This Privacy Policy…”). Privacy page is also .pt-oriented. Owner/legal review required. Do not invent legal wording. Live UI is locked; source change would not go live without FRONTEND_DEPLOY_LOCK override.
- **Status:** Open.

---

## What was not done

- No production deploy, restart, migration, or frontend overwrite.
- No 248-agent unit review.
- No OSV scan.
- No live payment, DPD label, or customer-account tests.
- No SSH reconfiguration.

## Local-only safety patches (not live)

Present in the working tree; **not** deployed:

1. Catalog `decrement_stock` fail-closed on checkout.
2. Production catalog fallback refuses `USE_MEMORY`.
3. DPD create returns existing shipment.
4. Unit tests for (1) and (3).

Those backend files also contain unrelated uncommitted catalogue WIP. Do not deploy them wholesale.
