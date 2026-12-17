# SAMPHONE — Production Readiness Checklist

**Date:** 2026-12-17  
**Prior verdict:** Day 3 **CONDITIONALLY READY** (`SAMPHONE_FINAL_SECURITY_DAY3.md` / `SAMPHONE_FINAL_SECURITY_LAUNCH_REPORT.md`)  
**This pass:** Conditional-readiness closure evidence review. **No production deploy. No production config/DNS/DB changes. No Android push. No discard of uncommitted work.**

**Global rule:** Local/unit tests and public header probes are **not** proof that production security is fully verified.

Status vocabulary used below:

| Status | Meaning |
|--------|---------|
| **Verified** | Evidence collected in this pass (or Day 3) for the stated claim |
| **Not verified** | Requirement understood; live/production evidence still missing |
| **Blocked** | Cannot complete without access, approval, or a prohibited action |
| **Evidence required** | Specific next artefact an operator must supply |

---

## Executive status

| Area | Status | Gate for go-live? |
|------|--------|-------------------|
| 1. Redis fail-closed requirements (code + docs) | **Verified** (requirements) | Live worker wiring still **Not verified** — **YES gate** |
| 2. Cloudflare / origin restriction | **Verified** (public probe): EU **not** behind Cloudflare; origin IP reachable | **YES gate** (origin lock residual) |
| 3. CSP Report-Only → enforce | Headers **Verified**; violation log review **Not verified** | Soft gate — see recommendation |
| 4. Clerk / Stripe webhook requirements | Requirements **Verified** in code; live secrets on workers **Not verified** | **YES gate** |
| 5. Android `57f8411` + dirty tree | Commit backup **Verified**; clean release **Not verified** | **YES gate** for app store |
| 6. webapi 3 failures | **Verified** stale assertions; tests fixed locally; suite re-run **Pass** | Closed for this item |
| 7. myapi Stage 4D checksums | **Verified** 11/13 match; 2 explained diffs | Process residual |
| 8. This checklist | Delivered | Awaiting **explicit deployment approval** |

**Launch stance remains CONDITIONALLY READY.** Do not deploy until gates marked **YES** have operator evidence or an accepted risk waiver.

---

## 1. Production Redis configuration & fail-closed behaviour

### Status: Requirements **Verified** (code + `.env.example`). Live worker env **Not verified**.

### Required production / staging topology (no secrets)

Both **webapi** and **myapi** must share **one** Redis and fail closed when it is unavailable:

| Variable | Production expectation |
|----------|------------------------|
| `ENVIRONMENT` | `production` or `staging` (not `development`) |
| `REDIS_URL` | Set (shared between workers); value not recorded here |
| `JWT_REVOKE_ALLOW_MEMORY` | `0` |
| `JWT_REVOKE_REQUIRE_REDIS` | `1` |
| `MFA_ALLOW_MEMORY` | `0` |
| `MFA_REQUIRE_REDIS` | `1` |
| `PASSWORD_RESET_ALLOW_MEMORY` | `0` |
| `PASSWORD_RESET_REQUIRE_REDIS` | `1` |
| `EMAIL_VERIFY_ALLOW_MEMORY` | `0` |
| `EMAIL_VERIFY_REQUIRE_REDIS` | `1` |
| Optional prefixes | `JWT_REVOKE_REDIS_PREFIX`, `MFA_REDIS_PREFIX`, `CLERK_LINK_*` as documented |

**Fail-closed behaviour (code):** When `*_REQUIRE_REDIS=1` / memory disallowed (or `ENVIRONMENT` is staging/production), MFA / revoke / password-reset / email-verify refuse in-memory fallback and surface unavailable rather than silently weakening auth. Unit evidence: Stage 4D + shared lockout suites (Day 3 + this pass’s related suites).

**Also required (ops, not code):** Redis must not be publicly reachable; bind/AUTH/firewall on the host.

### Evidence this pass

- Documented staging block in `backend/.env.example` (lines ~29–44).
- Local Redis bind on this Mac previously Day-3 verified (`127.0.0.1` / `::1`) — **not** production.

### Evidence required (operator)

- [ ] On **both** workers: print **names only** of the flags above (`printenv | rg 'ENVIRONMENT|REQUIRE_REDIS|ALLOW_MEMORY|REDIS_URL'` with values redacted / presence-only).
- [ ] Confirm Redis listen address / firewall (no public `6379`).
- [ ] Confirm webapi + myapi share the same Redis instance/prefix namespace.

| Sub-item | Status |
|----------|--------|
| Required flag matrix documented | **Verified** |
| Code fail-closed when REQUIRE set | **Verified** (local unit) |
| Live production/staging worker flags | **Not verified** |
| Production Redis network exposure | **Not verified** |

---

## 2. Cloudflare / direct origin access

### Status: **Verified** that EU storefront/API DNS is **not** Cloudflare-proxied; direct origin is reachable. Origin lock **Not verified** / residual risk.

### Evidence (read-only; no DNS/firewall changes)

| Check | Result |
|-------|--------|
| `dig` `www.samphone.eu` / `samphone.eu` / `samphone.cloud` | `72.60.38.143` |
| Response `Server` | `nginx` (no `cloudflare`) |
| `cf-ray` / other CF headers | **Absent** |
| `GET http://72.60.38.143/` with `Host: www.samphone.eu` | `301` → `https://www.samphone.eu/` — **origin accepts public Host header** |
| `www.samphone.pt` | Hostinger CDN (`*.cdn.hstgr.net`) — separate stack |

**Conclusion:** Samphone.eu is served directly from the VPS IP. There is **no** Cloudflare orange-cloud / WAF in front of EU based on this probe. “Restrict origin to Cloudflare only” is **not** currently applicable until CF is introduced; today the residual is **raw origin exposure**.

| Sub-item | Status |
|----------|--------|
| Public DNS / header probe | **Verified** |
| Cloudflare proxy active for EU | **Verified — No** |
| Origin IP restricted (firewall allowlist) | **Not verified** / appears open |
| Changing DNS/CF/firewall | **Blocked** (prohibited this pass) |

### Evidence required

- [ ] Operator decision: introduce Cloudflare (or equivalent) **or** host firewall / nginx allowlist documenting accepted risk.
- [ ] If CF adopted later: confirm origin only accepts Cloudflare IP ranges + authenticated origin pull.

---

## 3. CSP Report-Only review & enforcement recommendation

### Status: Live headers **Verified**. Stored violation reports **Not verified**. Enforcement of the *stricter* Report-Only policy **Not verified**.

### Live headers (`https://www.samphone.eu/`, `https://samphone.eu/`)

- **Enforced** `Content-Security-Policy` present (includes Clerk, Stripe, reCAPTCHA; `connect-src` allows broad `https:` / `wss:`).
- **Report-Only** `Content-Security-Policy-Report-Only` present, **stricter** (narrower `img-src` / `connect-src`; `report-uri /csp-report`).
- HSTS + `X-Frame-Options: DENY` present.
- Synthetic probe: `POST /csp-report` → **HTTP 204** (endpoint alive). This probe is **synthetic**, not a genuine browser violation.

### Genuine vs synthetic

| Class | This pass |
|-------|-----------|
| Synthetic agent probe to `/csp-report` | Done (204) — **ignore as security finding** |
| Real browser CSP violation corpus (Clerk/Stripe/Google Translate/DPD) | **Not verified** — no access to production report sink/logs |
| Local historical sink note (Phase 1D) | Prior docs mention a localhost sink — **not** re-validated as current production log store |

### Enforcement recommendation

1. **Keep** the current **enforced** CSP as the floor (already live).
2. **Do not** flip Report-Only → enforce until operators review **≥7 days** of `/csp-report` (or Report-To) volume with:
   - Synthetic/self-tests filtered out
   - Expected first-party + Clerk + Stripe + reCAPTCHA noise classified
   - No unexpected third-party script/connect violations on checkout/login
3. Candidate tighten (after clean window): replace enforced `connect-src … https: wss:` with the Report-Only allowlist; keep `'unsafe-inline'` until a non-inline Clerk/Stripe path is proven.
4. API (`samphone.cloud`) already uses minimal `default-src 'none'; frame-ancestors 'none'` — leave as-is.

| Sub-item | Status |
|----------|--------|
| Enforced + Report-Only headers on EU | **Verified** |
| Violation log review | **Not verified** |
| Promote Report-Only to enforce | **Not verified** — **do not** claim ready |
| Production log access for reports | **Blocked** without ops access |

### Evidence required

- [ ] Export/redacted summary of CSP reports (counts by `violated-directive` / `blocked-uri` host).
- [ ] Sign-off that Clerk login, Stripe Payment Element / Checkout, and reCAPTCHA pass under the candidate enforced policy in staging.

---

## 4. Clerk & Stripe production webhook configuration

### Status: Requirements **Verified** in code. Live secret presence / dashboard endpoint wiring **Not verified**. Secrets **not** printed.

### Clerk

| Requirement | Detail |
|-------------|--------|
| Env var | `CLERK_WEBHOOK_SIGNING_SECRET` (`whsec_…` Svix secret) |
| Endpoint | `POST /api/webhooks/clerk` (EU / cloud-api) |
| Behaviour | Missing secret → fail closed (`503` / verify error); Svix id+timestamp+signature; 5-minute skew window |
| Dashboard | Endpoint URL must match deployed public API; signing secret must match worker env |

### Stripe

| Requirement | Detail |
|-------------|--------|
| Env var | `STRIPE_WEBHOOK_SECRET` (`whsec_…`) |
| Endpoint | Stripe webhook handler on API (`construct_webhook_event` / `STRIPE_WEBHOOK_SECRET`) |
| Behaviour | Unconfigured secret fails verification; no secret values logged by design |
| Dashboard | Live vs test mode endpoint must match `sk_live_` / `sk_test_` mode on the worker |

### WooCommerce (related)

| Requirement | Detail |
|-------------|--------|
| Env | `WOOCOMMERCE_WEBHOOK_SECRET` or `WC_WEBHOOK_SECRET` |
| Behaviour | Missing → `503`; bad HMAC → `401` |

| Sub-item | Status |
|----------|--------|
| Code fail-closed without secrets | **Verified** |
| Secrets present on production workers | **Not verified** |
| Clerk/Stripe dashboard endpoint + mode match | **Not verified** |
| Printing secret values | **Blocked** (prohibited) |

### Evidence required

- [ ] Ops checklist (presence-only): `CLERK_WEBHOOK_SIGNING_SECRET` set on webapi; `STRIPE_WEBHOOK_SECRET` set on payment-handling workers; Woo secret set if PT→EU stock webhook enabled.
- [ ] Dashboard screenshot/redacted confirmation of endpoint URL + “signing secret configured” (no secret body).
- [ ] One successful signed test event in **staging** (not production) after approval.

---

## 5. Android commit `57f8411` & dirty working tree

### Status: Backup hardening at commit **Verified**. Clean reproducible release **Not verified**.

### Commit (HEAD)

- Repo: `/Users/yugrajsingh/Downloads/samphone-app-main`
- `HEAD` = `57f8411` — *Disable Android backup and add SecureStore exclusion rules.*
- Files in commit:
  - `frontend/android/app/src/main/AndroidManifest.xml` — `android:allowBackup="false"` + `fullBackupContent` / `dataExtractionRules`
  - `secure_store_backup_rules.xml` — excludes SecureStore / AsyncStorage / RKStorage / ExponentExperienceData
  - `secure_store_data_extraction_rules.xml` — same excludes for cloud-backup + device-transfer

Working tree still has these backup attributes (**no diff** on those three paths vs `57f8411`).

### Dirty tree inventory (do **not** discard)

| Category | Approx. count | Notes |
|----------|---------------|-------|
| Modified tracked | **169** | Backend, frontend app routes, icons, gradle, yarn.lock, etc. |
| Deleted tracked | **8** | Locale hero banners under `frontend/assets/images/hero/{en,pt}/` |
| Untracked | **91** | Tests, ops scripts, consent, legal, backups (`*.security-backup-*`, `*.backup-before-*`), `.cursor/`, etc. |
| **Total dirty entries** | **~268** | Not a clean release artefact |

### Clean-release checklist (reproducible; no push performed)

1. **Inventory only:** `git status --short > /tmp/android-dirty-$(date -u +%Y%m%dT%H%M%SZ).txt` (keep a copy outside the repo).
2. **Backup the dirty tree** (tar/zip or worktree clone) — do not `git reset --hard` / `clean -fd`.
3. **Create a release branch from `57f8411`:**  
   `git switch -c release/android-backup-57f8411 57f8411`
4. **Optionally cherry-pick** only reviewed commits/files needed for the store build (explicit list, code review).
5. **Re-verify on the clean tree:**
   - `allowBackup="false"`
   - both SecureStore XML files present and referenced
   - `usesCleartextTraffic="false"`
6. **Build** AAB/APK from that clean tree; record gradle/EAS build id + APK/AAB sha256.
7. **Do not push** until explicitly approved; current instruction: **no push**.

| Sub-item | Status |
|----------|--------|
| `57f8411` backup settings | **Verified** |
| Working tree clean | **Verified — No** (dirty) |
| Store-ready reproducible artefact from dirty tree | **Not verified** |
| Discard / reset / push | **Blocked** (prohibited) |

### Evidence required

- [ ] Dirty-tree inventory file retained.
- [ ] Clean branch build + checksum.
- [ ] Explicit approval before any push or Play upload.

---

## 6. webapi three test failures

### Status: **Verified** as stale assertions (API drift), **not** Critical security regressions. Tests updated locally; related suites **39 passed**.

| Test | Day 3 symptom | Root cause | Fix |
|------|---------------|------------|-----|
| `test_phase1_security::…registration…` | Expected `Email already registered` | Intentional anti-enumeration → `Unable to register with this email`; Woo HMAC inlined | Assert new message; assert `hmac.compare_digest` / fail-closed secret |
| `test_phase1b_payments::…phase1_boundaries…` | Missing `retry_order_stock` | Symbol removed; payment claim uses `reserve_stripe_payment` | Assert absence of retry helper; assert admin stock + reserve/replay strings |
| `test_master_auth_lockout::…clerk_sync…` | Expected `guest_allowlist_match` in `clerk_sync` | Moved to `clerk_account_linking.resolve_link_identity` | Assert `resolve_link_identity` + `decision.account_email`; forbid `guest_allowlist_match` in sync |

### Re-run evidence (local)

```text
.venv/bin/python -m pytest \
  tests/test_phase1_security.py \
  tests/test_phase1b_payments.py \
  tests/test_master_auth_lockout.py \
  tests/test_day1_security_remediation.py \
  tests/test_day2_security_remediation.py -q
# → 39 passed
```

| Sub-item | Status |
|----------|--------|
| Stale vs regression determination | **Verified** (stale) |
| Local test fix + re-run | **Verified** |
| Production behaviour change | None (tests only) |

---

## 7. myapi Stage 4D checksum reconciliation (13 entries)

### Status: **Verified** — **11 MATCH**, **2 DIFF**, both explained (Day 1–2 remediations). myapi still **not** a git repo.

Baseline file: `SAMPHONE_STAGE4D_MYAPI_AUTH_SNAPSHOT.sha256`  
Live tree: `/Users/yugrajsingh/Downloads/myapi`

| File | Baseline vs live | Status |
|------|------------------|--------|
| `jwt_session.py` | MATCH | **Verified** |
| `mfa.py` | MATCH | **Verified** |
| `password_reset.py` | MATCH | **Verified** |
| `email_verification.py` | MATCH | **Verified** |
| `clerk_account_linking.py` | MATCH | **Verified** |
| `vat_verification.py` | MATCH | **Verified** |
| `session_security.py` | MATCH | **Verified** |
| `recaptcha.py` | MATCH | **Verified** |
| `tests/test_auth_session_stage4.py` | MATCH | **Verified** |
| `tests/test_auth_session_stage4b.py` | MATCH | **Verified** |
| `tests/test_auth_session_stage4d.py` | MATCH | **Verified** |
| `security_hardening.py` | **DIFF** | Explained |
| `server.py` | **DIFF** | Explained |

### Difference 1 — `security_hardening.py`

- Baseline: `182456cdf24ed988193b683157d33be5ea40d66850394cd3fb86cedfc50912a2`
- Live: `3ab63edc2c1226eefb0619293c170910175d3234dbaac55b8cf7434462dd9ae7`
- **Why:** Day 1 added `sniff_image_extension` / `assert_safe_image_bytes` (magic-byte upload validation). Diff against Stage 4D baseline backup confirms additive hardening only for this delta family.

### Difference 2 — `server.py`

- Baseline: `c2b42b906c07e8a4db9e444ff0876d3fbfe86be61f0268db1c244e6f343d77e7`
- Live: `7a4db656b88aa38a02ee7fa75311563c330af1a35121d3d0e24737931bad68ed`  
  (matches Day 2 documented hash)
- **Why (Day 1–2 remediations):** session-security gates on auth paths; no WordPress password clobber; image magic-byte checks; cancel path without auto-refund; checkout poll without `client_secret`; related hardening. **Expected drift**, not silent corruption.

| Sub-item | Status |
|----------|--------|
| Full 13-way recompute | **Verified** |
| Explanation of both diffs | **Verified** |
| myapi under git / updated manifest committed as new baseline | **Not verified** / process residual |

### Evidence required

- [ ] Optional: publish `SAMPHONE_STAGE4E_or_DAY2_MYAPI_AUTH_SNAPSHOT.sha256` capturing post-remediation live hashes.
- [ ] Decide whether to put myapi under version control (out of scope this pass).

---

## 8. Go / no-go gates (awaiting explicit deployment approval)

**STOP — no deployment from this agent.**

| # | Gate | Status |
|---|------|--------|
| G1 | Redis REQUIRE / memory-deny on **both** live workers | **Not verified** — Evidence required |
| G2 | Origin not publicly unrestricted (CF or firewall) | **Not verified** (currently open) — Evidence required |
| G3 | CSP Report-Only log review + enforce decision | Soft — Evidence required |
| G4 | Clerk + Stripe (+ Woo if used) webhook secrets on workers | **Not verified** — Evidence required |
| G5 | Android clean release from `57f8411` (+ reviewed deltas) | **Not verified** — Evidence required |
| G6 | webapi stale tests corrected | **Verified** (local) |
| G7 | myapi checksum drift explained | **Verified** |
| G8 | Explicit human deployment approval | **Blocked** until granted |

### Explicit non-claims

- This checklist does **not** claim production security is verified from local pytest alone.
- This checklist does **not** authorize production deploy, DNS, firewall, or secret rotation.
- Android dirty work was **not** deleted, reset, or pushed.

---

## Appendix A — Commands used (safe / local)

```bash
# myapi checksums
cd /Users/yugrajsingh/Downloads/myapi && shasum -a 256 <13 files>

# webapi targeted + related suites
cd backend && .venv/bin/python -m pytest tests/test_phase1_security.py \
  tests/test_phase1b_payments.py tests/test_master_auth_lockout.py \
  tests/test_day1_security_remediation.py tests/test_day2_security_remediation.py -q

# Public headers / origin (read-only)
curl -sSI https://www.samphone.eu/
curl -sSI -H 'Host: www.samphone.eu' http://72.60.38.143/

# Android
cd /Users/yugrajsingh/Downloads/samphone-app-main && git rev-parse HEAD && git status --short
```

## Appendix B — Files touched this closure pass

- `backend/tests/test_phase1_security.py` (stale assertion update)
- `backend/tests/test_phase1b_payments.py` (stale assertion update)
- `backend/tests/test_master_auth_lockout.py` (stale assertion update)
- `SAMPHONE_PRODUCTION_READINESS_CHECKLIST.md` (this file)

**Awaiting explicit deployment approval before any production action.**
