# SAMPHONE final security report

**Date (UTC):** 2026-12-29  
**Mode:** Read-only inspection of current source, public endpoints, and VPS configuration.  
**Decision companion:** `SAMPHONE_FINAL_LAUNCH_GO_NO_GO.md` → **NO-GO**

No production deploy, DNS change, SSH change, database write, backup deletion, live DPD label, payment charge, frontend overwrite, or store submission was made in this pass.

Secrets, customer records, tokens, and private keys are not recorded here.

The previously proposed multi-agent unit review was **not** started. Owner instruction: do not start that review without separate approval. OSV dependency scanning was **not** run; it needs a separate network approval.

A disposable container or VM is recommended for any later code-execution audit. This pass used source inspection and bounded live read-only probes on the host.

---

## 1. Verdict

SAMPHONE is **not** at a genuine production-ready security standard.

Gate C database recovery remains **PASS**. Clerk TLS on `clerk.samphone.eu`, non-root SSH, scheduled backups, live website API fail-closed stock, live production memory-fallback refusal, live website DPD duplicate prevention, live Stripe durable replay protection, staging payment/auth tests, and signed mobile builds remain unresolved.

A local source fix is not proof that the live website is protected.

---

## 2. Asset inventory

| Asset | Role | Exposure |
|---|---|---|
| `samphone.pt` / `www.samphone.pt` | WooCommerce / PHP shop | Public HTTPS. Hosted off the custom VPS |
| `samphone.eu` / `www.samphone.eu` | Locked Vite storefront + FastAPI `/cloud-api` | Public HTTPS on VPS `72.60.38.143` |
| `samphone.cloud` | App API | Public HTTPS on the same VPS |
| `clerk.samphone.eu` / `accounts.samphone.eu` | Website Clerk custom domains | Cloudflare / Clerk. TLS currently fails |
| `clerk.samphone.cloud` | App Clerk Frontend API | Cloudflare / Clerk. TLS currently valid |
| Website API | `/var/www/samphone-main/backend`, uvicorn `127.0.0.1:8006`, service `samphone-webapi` | Local only; nginx fronts it |
| App API | `/var/www/myapi`, uvicorn `127.0.0.1:8000`, service `myapi` | Local only; nginx fronts it |
| Redis | Cache / optional revoke store | `127.0.0.1:6379` and `::1` only |
| AppDB | `u552904336_samappdb` on remote Hostinger MySQL | Not listening on the VPS |
| Live Woo DB | Separate Hostinger database used for live Woo sync | Remote |
| CSP report sink | `127.0.0.1:8017`, `www-data` | Local only |
| Android / iOS app | Expo client talking to `https://samphone.cloud` | Store builds not produced |
| Admin | Website `/admin` and API `/admin/*` | Auth required |
| Backups | `/root/samphone-db-backups` mode 700, files 600 | Root only |

Sensitive data flows: customer accounts, orders, addresses, Stripe payment intents, DPD shipment records, admin catalog/stock changes, and Woo product webhooks from `samphone.pt`.

Staging: no separate public staging host was found. Scratch MariaDB exists for restore drills only.

---

## 3. Threat model summary

Attackers of interest: anonymous internet users, credential-stuffing bots, a logged-in customer attempting another customer's orders, a stolen admin session, forged Stripe/Woo/Clerk webhooks, and a compromised VPS admin path.

Properties that must hold:

- Unauthenticated callers cannot read orders, shipments, or admin data.
- Checkout prices and stock come from the server.
- Payment webhooks require a valid signature and must not apply twice.
- Production must not silently move users/orders into process memory.
- Admin access must not depend on a single root SSH path.
- Recovery must have a recent, restorable backup.

Existing threat-model file: `THREAT-MODEL.md`. This audit used it as guidance and treated live evidence as the source of truth.

---

## 4. Scorecard

Use PASS only with evidence from this pass or an unchanged preserved proof.

### A. Website security

| Check | Result | Evidence |
|---|---|---|
| `samphone.eu` HTTPS, HSTS, nosniff, frame deny, CSP | **PASS** | Live homepage headers include HSTS, CSP, DENY, nosniff |
| HTTP to HTTPS on `samphone.eu` | **PASS** | `http://samphone.eu/` returns 301 to HTTPS |
| `samphone.pt` HTTPS | **PASS** | TLS 1.3, Let’s Encrypt, valid to 2027-03-21 |
| `samphone.pt` HSTS / nosniff | **FAIL** | Live headers omit HSTS and `X-Content-Type-Options` |
| Locked frontend preserved | **PASS** | This pass did not overwrite `/var/www/samphone-main/artifacts/samphone/dist/public` |
| Indexing still blocked on `samphone.eu` | **PASS** | `robots.txt` `Disallow: /` |
| CAPTCHA | **FAIL** | Public config `recaptcha_enabled: false` |
| Legal terms copy | **FAIL** | Prior live bundle still contains privacy-policy wording; not re-authored this pass |
| Staging XSS/CSRF browser matrix | **NOT TESTED** | No staging login session was exercised |

### B. Backend and API security

| Check | Result | Evidence |
|---|---|---|
| Unauthenticated `/auth/me`, `/orders`, `/admin/products` | **PASS** | Both APIs return 401 |
| Invalid login generic error | **PASS** | Both APIs return 400 `Incorrect email or password` |
| Stripe webhook without signature | **PASS** | Both APIs return 400 `Missing Stripe-Signature header` |
| Woo order webhook bad/missing signature | **PASS** | Both APIs return 401 |
| Website Woo product webhook missing signature | **PASS** | 401 `Missing WooCommerce webhook signature` |
| App Woo product webhook | **NOT TESTED** as a product-sync path | App API returns 404 for `/webhooks/woocommerce/products` |
| Live website stock fail-closed | **FAIL** | Live `decrement_stock` still uses `max(0, current - qty)` and skips missing products |
| Live app stock fail-closed | **PASS** file-level | Live myapi raises `Insufficient stock` |
| Live website production memory fallback refusal | **FAIL** | Live webapi still sets `USE_MEMORY=1` on catalog failure |
| Live app production memory fallback refusal | **PASS** file-level | Live myapi refuses in-memory fallback in production |
| Website DPD duplicate reuse | **FAIL** | Live website shipment create does not return an existing guia |
| App DPD duplicate reuse | **PASS** file-level | Live myapi returns existing shipment with `num_guia` |
| Cloud public health minimisation | **FAIL** | `/api/health` still lists Stripe/Clerk/DPD/webhook flags and product count |
| IDOR / admin 403 matrix with real tokens | **NOT TESTED** | No customer or admin staging tokens were used |
| Rate-limit / brute-force exhaustion test | **NOT TESTED** | Only one invalid login was sent |
| Full SQLi/XSS route review | **NOT TESTED** | Sampled authz only; multi-agent review not approved |

### C. Database security

| Check | Result | Evidence |
|---|---|---|
| Gate C isolated restore | **PASS** | Preserved proof: 157/157 tables, 1,114,568/1,114,568 rows, dump SHA256 unchanged |
| Latest dump integrity | **PASS** | 2026-12-25 dump SHA256 still `8d9a5a78d0610fa0bf9ba0e66029520686acc7c7248b7944b54ec0d4fa6e8cd9` |
| Backup directory permissions | **PASS** | Directory 700, files 600, root only |
| Backup encryption | **FAIL** | Latest dump is gzip, not encrypted |
| Scheduled dump | **FAIL** | Root crontab and `/etc/cron.d` have catalog sync, payment reconcile, and error digest. No dump job |
| Backup age | **FAIL** | Latest dump is 25 December 2026 |
| Failed 19 December scratch restore preserved | **PASS** | `/root/samphone-scratch-mariadb/restore.exit` still present with `141`; Gate C artifacts kept separately |
| Live DB privileges / GRANT review | **NOT TESTED** | Production privilege changes were not approved; grants were not queried |
| Restore onto production | **NOT RUN** | Forbidden |

### D. Server security

| Check | Result | Evidence |
|---|---|---|
| Password SSH disabled | **PASS** | `passwordauthentication no` |
| Key SSH enabled | **PASS** | `pubkeyauthentication yes` |
| Non-root sudo admin | **FAIL** | No UID ≥ 1000 users. `sudo` and `admin` groups have no members |
| Root login still enabled | **FAIL** | `permitrootlogin yes` |
| Firewall | **PASS** | UFW active; inbound 22/80/443 only |
| Public bind of APIs / Redis | **PASS** | 8000, 8006, 6379, 8017 listen on localhost |
| Fail2ban | **FAIL** | Service inactive / not installed |
| Unattended upgrades | **PASS** service enabled | `unattended-upgrades` active |
| Pending OS updates | **FAIL** | 148 pending packages, including OpenSSL security updates |
| API process user | **FAIL** | `samphone-webapi` and `myapi` run as `root` |
| SSH config changed | **NOT RUN** | Approval required; root remains the only admin path |

### E. Authentication security

| Check | Result | Evidence |
|---|---|---|
| `samphone.eu` / `samphone.cloud` TLS | **PASS** | Let’s Encrypt, TLS 1.3 |
| `clerk.samphone.cloud` TLS + JWKS | **PASS** | Valid certificate; JWKS HTTP 200 with 2 RSA keys |
| `clerk.samphone.eu` / `accounts.samphone.eu` TLS | **BLOCKED** | Handshake failure; JWKS unreachable |
| Website API Clerk issuer | **FAIL** | Live issuer remains `https://clerk.samphone.eu` |
| App API Clerk issuer | **PASS** config | Live issuer remains `https://clerk.samphone.cloud` |
| Clerk webhook unsigned request on website API | **PASS** | 400 `Invalid webhook signature` |
| Staging login / logout / refresh / recovery | **NOT TESTED** | No staging accounts used |
| `JWT_REVOKE_REQUIRE_REDIS` | **NOT TESTED** as a live flag | Key absent from both live `.env` files |

### F. Payment security

| Check | Result | Evidence |
|---|---|---|
| Webhook signature required | **PASS** | Missing signature rejected on both APIs |
| Live website durable payment-integrity module | **FAIL** | Live webapi has no `payment_integrity.py`; live handler is the older safety-net path |
| Live app durable payment-integrity path | **FAIL** | File exists, but live `stripe_service.handle_webhook_event` is still the older safety-net handler |
| Local source payment integrity | Present, not live | Local `stripe_service.py` uses `processed_webhook_events` |
| Stripe test-mode replay / duplicate payment | **NOT TESTED** | No test charge or webhook replay was run |
| Server-side price recalculation | Source present; live checkout **NOT TESTED** | No staging order was placed |

### G. DPD security

| Check | Result | Evidence |
|---|---|---|
| Unauthenticated pickup lookup EU | **PASS** | GET `/cloud-api/shipping/dpd-pontos` → 401 |
| Unauthenticated pickup lookup cloud | **PASS** | GET `/api/shipping/dpd-pontos` → 401 |
| `samphone.pt` custom pickup route | **PASS** as absent | 404 |
| Authenticated pickup, create, label, tracking | **NOT TESTED** | Staging only; no live label created |
| Seven-day production log scan | **INCOMPLETE** | Left incomplete on purpose; unrestricted scan was not repeated |
| Website duplicate shipment prevention | **FAIL** | Live website create path does not reuse an existing guia |

### H. Android security

| Check | Result | Evidence |
|---|---|---|
| `SYSTEM_ALERT_WINDOW` on main manifest | **PASS** | Absent from `src/main/AndroidManifest.xml` |
| `SYSTEM_ALERT_WINDOW` on debug manifests | Residual | Still present on debug / debugOptimized only |
| Cleartext HTTP disabled | **PASS** | `usesCleartextTraffic: false` |
| Native token storage | **PASS** source | SecureStore on native; AsyncStorage only for web |
| Release signing | **FAIL** | Local Gradle still falls back to debug signing unless an upload keystore env is set. No signed AAB inspected |
| Production app against live API | **NOT TESTED** | No signed release build |

### I. iOS security

| Check | Result | Evidence |
|---|---|---|
| Signed archive / IPA | **FAIL** | No distribution certificate, profile, or IPA found |
| Device auth / checkout / deletion tests | **NOT TESTED** | No signed build |

### J. Privacy and data protection

| Check | Result | Evidence |
|---|---|---|
| Customer data omitted from this report | **PASS** | No customer records printed |
| Legal entity / terms / privacy owner copy | **FAIL** | Owner legal text still required; wording was not invented |
| Account deletion E2E | **NOT TESTED** | Required before store claim |
| CAPTCHA / abuse controls | **FAIL** | CAPTCHA disabled |

---

## 5. Findings

### FSEC-01 — Clerk custom-domain TLS failure
- **Severity:** Critical
- **Component:** `clerk.samphone.eu`, `accounts.samphone.eu`, website API issuer
- **Evidence:** 2026-12-29 TLS handshake failure. JWKS unreachable. `clerk.samphone.cloud` TLS and JWKS succeed. Website API `CLERK_JWT_ISSUER=https://clerk.samphone.eu`.
- **Root cause:** Clerk custom-hostname certificate provisioning. Traffic does not reach the VPS.
- **Proposed fix:** Repair through the correct Clerk Dashboard production instance. Do not point Clerk domains at the VPS. Do not disable TLS verification. Do not change the live issuer without an approved migration plan.
- **Files affected:** Clerk Dashboard / DNS only. No VPS frontend change.
- **Test method:** External TLS handshake, certificate hostname, JWKS HTTP 200.
- **Rollback method:** Clerk Dashboard revert of the custom-domain change. No VPS rollback.
- **Status:** BLOCKED. Owner / Clerk action.

### FSEC-02 — Root-only SSH administration
- **Severity:** High
- **Component:** VPS SSH
- **Evidence:** `PermitRootLogin yes`, password auth off, no non-root sudo user.
- **Root cause:** Hardening stopped before a second admin path existed.
- **Proposed fix:** Create a named sudo user with key auth, prove a second session, then consider restricting root. Never disable root first.
- **Files affected:** user accounts, sudoers, later `sshd` only after proof.
- **Test method:** Independent SSH session as the new user; sudo works; recovery console confirmed.
- **Rollback method:** Hosting console. Do not edit sshd until the second path works.
- **Status:** Open. Production SSH change requires explicit approval.

### FSEC-03 — No verified backup schedule
- **Severity:** High
- **Component:** AppDB backups
- **Evidence:** Latest dump 2026-12-25. No dump cron. Dump is gzip, mode 600, not encrypted. Gate C restore of that dump remains PASS.
- **Root cause:** Manual dumps only.
- **Proposed fix:** After approval, install a scheduled dump with SHA256, retention, failure alert, encrypted storage, and periodic isolated restore. Do not delete the 19 December scratch restore. Do not modify the original dump. Do not restore into production.
- **Files affected:** backup script schedule, monitoring, retention policy.
- **Test method:** New dump created by the schedule; SHA256 sidecar; isolated restore.
- **Rollback method:** Disable the new timer; keep existing dumps.
- **Status:** Open. Schedule install requires approval.

### FSEC-04 — Live website API can oversell managed stock
- **Severity:** High
- **Component:** Live webapi `services/catalog_service.py`
- **Evidence:** Live code still computes `new_qty = max(0, current - qty)` and skips missing products.
- **Root cause:** Live website API was not given the fail-closed stock patch that the app API already has.
- **Proposed fix:** Surgical live patch after staging: validate all lines, raise `Insufficient stock`, use a conditional stock update.
- **Files affected:** live website `catalog_service.py` only, after approval.
- **Test method:** Staging checkout with insufficient stock returns 400; concurrent checkout cannot go negative.
- **Rollback method:** Restore the dated live file copy and reload webapi.
- **Status:** Open. Local source already raises `Insufficient stock`; live website does not.

### FSEC-05 — Live website API can fall back to in-memory users/orders
- **Severity:** High
- **Component:** Live webapi `server.py`
- **Evidence:** Live file still sets `USE_MEMORY=1` when catalog MySQL is unavailable. Env is currently `USE_MEMORY=0` and `ENVIRONMENT=production`.
- **Root cause:** Production refusal exists in local source and live myapi, not in live webapi.
- **Proposed fix:** Surgical patch: in production/staging, log and return without enabling memory mode.
- **Files affected:** live website `server.py`.
- **Test method:** Staging catalog failure must leave users/orders on MySQL.
- **Rollback method:** Restore previous `server.py` and reload.
- **Status:** Open.

### FSEC-06 — Live website DPD create is not idempotent
- **Severity:** High
- **Component:** Live webapi `services/shipment_service.py`
- **Evidence:** Live create path does not contain `existing = db.get_shipment_by_order`. Live myapi does.
- **Root cause:** Duplicate-reuse patch was applied to the app API only.
- **Proposed fix:** Return an existing non-error shipment with `num_guia` before calling DPD.
- **Files affected:** live website shipment service.
- **Test method:** Staging/mocked create twice returns one guia. No real label.
- **Rollback method:** Restore previous shipment file.
- **Status:** Open.

### FSEC-07 — Live Stripe handlers lack the local durable replay path
- **Severity:** High
- **Component:** Live `stripe_service.py` on both APIs
- **Evidence:** Unsigned webhooks are rejected. Live handlers are the older safety-net implementation. Live webapi has no `payment_integrity.py`. Local source uses `processed_webhook_events`.
- **Root cause:** Payment-integrity code in the working tree is not what production is running.
- **Proposed fix:** After staging test-mode replay, surgically deploy the reviewed payment-integrity hunks. Never trust frontend payment status.
- **Files affected:** live Stripe service and integrity module, after approval.
- **Test method:** Stripe test mode: replay the same event twice; one order; bad signature 400.
- **Rollback method:** Restore previous Stripe files; keep signature verification on.
- **Status:** Open. Staging payment matrix **NOT TESTED**.

### FSEC-08 — API services run as root
- **Severity:** High
- **Component:** systemd `samphone-webapi`, `myapi`
- **Evidence:** both units `User=root`.
- **Root cause:** Services were installed as root.
- **Proposed fix:** Dedicated service users with least privilege, after a rollback plan.
- **Files affected:** systemd units, file ownership.
- **Test method:** Service starts as the new user; APIs healthy; no write access beyond required paths.
- **Rollback method:** Restore previous unit files.
- **Status:** Open. Production change requires approval.

### FSEC-09 — Pending OS security updates
- **Severity:** High
- **Component:** Ubuntu packages
- **Evidence:** 148 pending upgrades, including `libssl3t64` security updates. Unattended upgrades service is active, but the queue is not empty.
- **Root cause:** Updates not fully applied.
- **Proposed fix:** Review and apply approved security updates in a maintenance window.
- **Files affected:** OS packages.
- **Test method:** `apt` security queue reduced; services healthy after reboot if required.
- **Rollback method:** Snapshot / package downgrade plan before applying.
- **Status:** Open. Production change requires approval.

### FSEC-10 — CAPTCHA disabled
- **Severity:** Medium
- **Component:** Website public config
- **Evidence:** `recaptcha_enabled: false`, empty site key, `RECAPTCHA_REQUIRED=0`.
- **Proposed fix:** Owner installs keys, then separately enables enforcement, or signs accepted risk.
- **Status:** Open.

### FSEC-11 — Fail2ban absent
- **Severity:** Medium
- **Component:** VPS
- **Evidence:** Fail2ban inactive / not installed. SSH is key-only, which reduces but does not remove brute-force noise.
- **Proposed fix:** Install and jail SSH after confirming the admin path.
- **Status:** Open. Approval required.

### FSEC-12 — `samphone.cloud` health leaks integration inventory
- **Severity:** Medium
- **Component:** App API `/api/health`
- **Evidence:** Public JSON includes `published_products`, `stripe_configured`, `clerk_configured`, `dpd_configured`, `webhook_configured`.
- **Proposed fix:** Match the EU minimal health payload.
- **Status:** Open.

### FSEC-13 — `samphone.pt` missing HSTS and nosniff
- **Severity:** Medium
- **Component:** WooCommerce host
- **Evidence:** Live headers omit HSTS and `X-Content-Type-Options`. `X-Powered-By: PHP/8.2.37` is present.
- **Proposed fix:** Host/CDN header hardening on the Woo host. Do not change DNS as part of this.
- **Status:** Open.

### FSEC-14 — Redis has no password
- **Severity:** Low
- **Component:** Local Redis
- **Evidence:** Bound to localhost, protected-mode yes, `requirepass` empty.
- **Proposed fix:** Set a Redis password in API env after approval.
- **Status:** Open. Local-only exposure.

### FSEC-15 — Android/iOS release artifacts missing
- **Severity:** High for store launch
- **Component:** Mobile release pipeline
- **Evidence:** No signed AAB/IPA inspected. Local Gradle still has a debug fallback. `SYSTEM_ALERT_WINDOW` remains on debug manifests only.
- **Proposed fix:** Produce signed builds with the private upload key; do not publish yet.
- **Status:** Open.

### FSEC-16 — Legal / privacy copy
- **Severity:** High for launch / GDPR
- **Component:** Website and app legal pages
- **Evidence:** Prior live terms bundle still contains privacy copy. Owner must supply final wording.
- **Status:** Open. Do not invent legal text.

### FSEC-17 — `JWT_REVOKE_REQUIRE_REDIS` unset
- **Severity:** Medium
- **Component:** Both APIs
- **Evidence:** Key absent from live `.env`. Redis itself is up (`redis_ok: true` on EU).
- **Proposed fix:** Confirm revoke behaviour with Redis required in production, then set the flag after staging logout tests.
- **Status:** NOT TESTED as a live control.

---

## 6. What this pass did not do

- No 249-agent unit review.
- No OSV scan.
- No staging login, payment, or DPD label flow.
- No production SSH, backup cron, API, DNS, or frontend change.
- No live database privilege change.
- No seven-day production log scan.

---

## 7. Production changes requiring approval

1. Clerk Dashboard repair for `clerk.samphone.eu`.
2. Non-root sudo SSH user, then any later root-login restriction.
3. Scheduled encrypted backup job and monitoring.
4. Surgical live website API patches for stock, memory fallback, and DPD reuse.
5. Surgical live Stripe integrity deploy after test-mode proof.
6. API process users, Redis password, Fail2ban, OS security updates.
7. CAPTCHA keys and enforcement, or written accepted risk.
8. Any frontend change, which still requires naming `FRONTEND_DEPLOY_LOCK`.
9. Store submission.

---

## 8. Readiness

| Area | Status |
|---|---|
| Backup and recovery | Gate C PASS. Schedule FAIL. Latest dump 25 December 2026 |
| Clerk TLS | `clerk.samphone.cloud` PASS. `clerk.samphone.eu` BLOCKED |
| SSH | Key-only PASS. Non-root admin FAIL |
| Website | Headers mostly PASS on `.eu`. Live API stock/memory/DPD FAIL. CAPTCHA FAIL |
| Android | Source partly hardened. Signed build FAIL |
| iOS | Signed build FAIL |
| Payments | Signature checks PASS. Durable live replay path FAIL. Staging NOT TESTED |
| DPD | Unauthenticated lookup closed. Staging flows NOT TESTED. Website duplicate prevention FAIL |

**Coordinated public launch remains NO-GO.**
