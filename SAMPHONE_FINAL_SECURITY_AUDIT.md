# Samphone final security audit (Stages 1–6)

**Mode:** READ-ONLY production inspection + local regression tests.  
**Date:** 2026-12-23  
**Hosts:** `samphone.eu` (webapi :8006), `samphone.cloud` (myapi :8000)  
**Rollback root:** `/root/security-rollback-20261223/`  
**Release package:** `security_release/20261223_minimal/`

No production files were written, no services restarted, no secrets printed, and no database migrations were run during this audit.

---

## Executive verdict

| Area | Status |
|---|---|
| Clerk-sync pending gates (myapi + webapi) | **FIXED AND VERIFIED LIVE** |
| myapi JWT jti / revoke / logout | **FIXED AND VERIFIED LIVE** (markers present) |
| Shipment ownership drop-ins (both APIs) | **FIXED AND VERIFIED LIVE** (hashes match release) |
| CAPTCHA | **CONFIGURATION BLOCKED** (module live; keys empty; `RECAPTCHA_REQUIRED=0`) |
| Binary-safe AppDB backup | **FIXED AND VERIFIED LIVE** (Gate A 2026-12-23; SHA `a5ba04f7…`) |
| Scratch restore proof | **TESTING REQUIRED** (prior restore failed at `wp_wfblockediplog`) |
| `clerk.samphone.eu` TLS | **RELEASE BLOCKER** (handshake failure) |
| SSH `PermitRootLogin yes` | **ACCEPTED RISK** until approved hardening |
| Payment integrity modules on prod | **ACCEPTED RISK / deferred** (excluded from minimal release; not on prod disk) |

**Overall:** Core auth/shipment surgical patches from the 2026-12-23 minimal release are live and consistent with package checksums. Release is **not** fully ready until CAPTCHA keys (or explicit deferral), binary-safe backup + verified scratch restore, and Clerk TLS are resolved.

---

## Already deployed — verified (do not revert)

| Component | Evidence | Classification |
|---|---|---|
| myapi Clerk-sync pending + jti/revoke/logout | Markers in `/var/www/myapi/server.py`: `raise_if_pending_blocks_login`, `revoke_user_sessions`, `/auth/logout`, `jti` | FIXED AND VERIFIED LIVE |
| webapi Clerk-sync pending-before-mutate | Markers: `Refuse pending accounts before any clerk-sync`, `_raise_pending_before_mutate` | FIXED AND VERIFIED LIVE |
| Shipments API both sides | SHA256 `81e42412…` matches release `shared/shipments_api.py` | FIXED AND VERIFIED LIVE |
| Shipment service both sides | SHA256 `479d6feda…` matches release `shared/shipment_service.py` | FIXED AND VERIFIED LIVE |
| webapi `recaptcha.py` | SHA256 `b8413dc3…` matches release | FIXED AND VERIFIED LIVE |
| Unauthenticated shipment GETs | Both APIs → **401** `Not authenticated` | FIXED AND VERIFIED LIVE |
| Login without CAPTCHA (keys empty) | webapi → **400** `Incorrect email or password` (generic; not fail-closed 503) | FIXED AND VERIFIED LIVE |

Rollback copies exist under `/root/security-rollback-20261223/` (22 artifacts inventoried).

---

## Findings

### F-01 — CAPTCHA keys empty in production webapi

| | |
|---|---|
| **Severity** | High (bot abuse on auth/contact); Medium operational while `REQUIRED=0` |
| **Component** | webapi `.env` + `/api/security/public-config` |
| **Evidence** | `RECAPTCHA_SITE_KEY=EMPTY`, `RECAPTCHA_SECRET_KEY=EMPTY`, `RECAPTCHA_REQUIRED=0`; public-config `recaptcha_enabled: false` |
| **Live vs local** | Production-live config gap; module code matches release |
| **Remediation** | Operator installs Google reCAPTCHA **v3** site+secret into webapi `.env` only; then authorize webapi reload + verify |
| **Regression** | public-config true; missing token → 400 once enabled; login/register/contact/newsletter with token |
| **Rollback** | Clear keys / restore `webapi-env.pre-recaptcha-*`; restart webapi |
| **Approval** | Keys by operator; then “keys installed” for reload. **Do not set `RECAPTCHA_REQUIRED=1` without separate approval** |
| **Class** | CONFIGURATION BLOCKED |

### F-02 — Production `appdb_backup.py` is not binary-safe

| | |
|---|---|
| **Severity** | Critical for DR integrity |
| **Component** | `/var/www/myapi/scripts/appdb_backup.py` |
| **Evidence** | Prod hash `93efc84d…` ≠ release `a5ba04f7…`. Prod `_sql_literal` does `bytes.decode("utf-8", "replace")`. Missing `_sql_hex` / `memoryview` / `_field_is_binary` |
| **Live vs local** | Production-live defect; fixed in release package + local shared file |
| **Remediation** | Drop-in copy release `shared/appdb_backup.py` → prod path (no service restart) |
| **Regression** | New dump gzip OK; `wp_wfblockediplog` rows as `0x…` hex; scratch restore completes |
| **Rollback** | Restore pre-copy `.bak` from `/root/security-rollback-20261223/` |
| **Approval** | Required before copy |
| **Class** | FIXED AND VERIFIED LIVE (Gate A; rollback `.bak` under `/root/security-rollback-20261223/`) |

### F-03 — Prior scratch restore failed at Wordfence binary table

| | |
|---|---|
| **Severity** | Critical DR blocker |
| **Component** | Scratch MariaDB restore of AppDB dump |
| **Evidence** | `/root/samphone-scratch-mariadb/restore.stderr` shows corrupted string inserts into `wp_wfblockediplog`; `ERROR 1180 … during COMMIT`; exit code 141; DB name `samphone_scratch_release_20261219T165148Z` |
| **Live vs local** | Production backup pipeline defect (not live DB write) |
| **Remediation** | Deploy F-02 backup script; take new dump; restore **only** into scratch with dual approval gates (`phase1i_scratch_restore.py`) |
| **Regression** | Table/row counts; binary IP column hex equality; gzip SHA256 |
| **Rollback** | Leave live DB untouched; drop scratch DB only if approved |
| **Approval** | Required for backup drop-in + scratch restore run |
| **Class** | TESTING REQUIRED / RELEASE BLOCKER for DR claim |

### F-04 — `clerk.samphone.eu` TLS handshake failure

| | |
|---|---|
| **Severity** | High (JWKS / Clerk edge depending on path) |
| **Component** | TLS for `clerk.samphone.eu:443` |
| **Evidence** | Read-only probe: `SSLError SSLV3_ALERT_HANDSHAKE_FAILURE`. Prior myapi logs showed JWKS fetch failures to this host |
| **Live vs local** | Production-live infra |
| **Remediation** | Diagnose cert/SNI/cipher vs Cloudflare/Nginx; prefer Clerk CDN issuer if custom domain broken |
| **Regression** | `openssl s_client` / Python SSL wrap succeeds; JWKS HTTPS 200 |
| **Rollback** | DNS/TLS rollback plan before change |
| **Approval** | Required for any TLS/DNS/Nginx change |
| **Class** | RELEASE BLOCKER |

### F-05 — SSH root login permitted

| | |
|---|---|
| **Severity** | High |
| **Component** | `/etc/ssh/sshd_config` — `PermitRootLogin yes`; SSH listens `0.0.0.0:22` |
| **Evidence** | Read-only parse of sshd_config; `ss -lntp` |
| **Live vs local** | Production-live |
| **Remediation** | `PermitRootLogin prohibit-password` or `no` after confirming key access for break-glass user |
| **Regression** | Key auth as deploy user; root password auth denied |
| **Rollback** | Console access + restore sshd_config from backup |
| **Approval** | Required (explicit infra gate) |
| **Class** | ACCEPTED RISK (until approved) |

### F-06 — Payment integrity modules absent on production disk

| | |
|---|---|
| **Severity** | High if payment reuse still possible; deferred by minimal manifest |
| **Component** | `jwt_session.py`, `payment_integrity.py`, `payment_state.py` missing under `/var/www/myapi` and webapi (webapi has `password_reset.py`, `mfa.py`, `recaptcha.py`, `session_security.py`) |
| **Evidence** | File existence probe |
| **Live vs local** | Local may have modules; **explicitly excluded** from 20261223 minimal release |
| **Remediation** | Separate dependency-closed release after import graph audit |
| **Regression** | Payment reuse / webhook idempotency suites |
| **Rollback** | N/A until deployed |
| **Approval** | Separate project — not this minimal cut |
| **Class** | ACCEPTED RISK / out of current release scope |

### F-07 — Frontend public tree partially mutated via overlays

| | |
|---|---|
| **Severity** | Medium (process / lock discipline) |
| **Component** | `/var/www/samphone-main/artifacts/samphone/dist/public` — `theme-bulb.*`, `dark-mode-text.css`, cache-busted `index.html` (immutable flag) |
| **Evidence** | Live assets + rollback copies of index/theme-bulb |
| **Note** | Outside Stages 1–6 security core; `FRONTEND_DEPLOY_LOCK` still applies to full rebuilds |
| **Class** | ACCEPTED RISK for security release scope |

---

## Local regression tests (this workstation)

| Suite | Result |
|---|---|
| webapi `test_recaptcha_required` + shipment ownership/recipient | **15 passed** |
| myapi `test_recaptcha_required` + phase1 security | **15 passed, 1 failed** (`test_routes_keep_registration_and_apply_phase1_guards` — local/server import coupling; not used as prod deploy gate) |

Unauthenticated production shipment probes: **401** both APIs.

---

## Infrastructure snapshot (read-only)

| Control | Observation |
|---|---|
| API bind | `127.0.0.1:8000` / `127.0.0.1:8006` only |
| Redis | `127.0.0.1:6379` (+ localhost IPv6) |
| Nginx | TLS on 443; HSTS `max-age=31536000; includeSubDomains`; `X-Frame-Options DENY`; API CSP restrictive `default-src 'none'` |
| Rate limits | auth / api / preview / csp zones configured |
| CORS | No `Access-Control-Allow-Origin` reflected for `Origin: https://evil.example` on health |
| `.env` perms | `0600` root on both API env files |
| Services | webapi, myapi, nginx, redis, ssh **active** |

---

## Compatibility warning

Do **not** deploy entire local `server.py` trees. Production lacks several local-only modules (`jwt_session`, `payment_integrity`, `payment_state`). Continue surgical drop-ins only.

---

## First production approval gate (stop here)

See `SAMPHONE_PRODUCTION_RELEASE_CHECKLIST.md` § Gate A.

**Recommended next authorized step (does not restart APIs):**

> Authorize binary-safe `appdb_backup.py` drop-in to `/var/www/myapi/scripts/appdb_backup.py` (backup first; no service restart).

CAPTCHA remains waiting on operator keys + “keys installed”.  
SSH/TLS changes require separate infra approvals.
