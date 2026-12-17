# SAMPHONE Stage 4A — Independent Authentication Security Review

**Reviewer posture:** independent re-audit of Stage 4 (not a re-run of the Stage 4 author report).  
**References:** `SAMPHONE_STAGE4_AUTH_SESSION_SECURITY.md`, commits `c7af792`, `e43a08c`.  
**Environment:** staging / local only. **No** production access, deploy, merge, or live session invalidation.  
**Baselines preserved in this review:** Stages 2, 2A, 2B, 3, 3A (test suites re-run; no control weakening).

## Verdict

Stage 4 **JWT claim hardening is sound** under staging assumptions (HS256 pin, `iss`/`aud`/`iat`/`jti`/`sub`/`exp`, Redis-backed revoke with fail-closed default).

Stage 4 is **not approved** as “admin MFA enforced” or “full cross-API parity” until the findings below are fixed:

| Gate | Result |
|------|--------|
| JWT create/validate (both APIs) | **Pass** (module parity) |
| Strict claims + algorithm | **Pass** |
| Redis revoke design (shared prefix) | **Pass** (requires shared Redis + secret in real multi-worker) |
| Logout invalidates app JWT | **Pass** (jti/user revoke) — **Clerk RS256 residual** |
| Admin MFA | **Fail** — bypass via `POST /auth/login` |
| Password-reset abuse | **Partial** — OTP TTL/tries OK; **429 enumeration** + memory cooldown |
| Reset revokes sessions (webapi) | **Pass** (confirm path) — **myapi routes missing** |
| Suspend kills sessions | **Partial** — webapi soft-fails revoke; **myapi no revoke** |
| Android / website claim compat | **Pass** (opaque JWT + `exp`/`iss` client checks) |
| myapi committed & pushed | **Fail** — myapi is **not a git repository** |
| Existing Stage 2–4 unit tests | **Pass** (81 + 19) — do **not** cover the `/auth/login` admin bypass |

**STOP.** No production changes. Await approval before remediation or deploy.

---

## Audit matrix (requested items)

### 1–2. JWT creation / validation — issuer, audience, iat, exp, sub, jti, algorithm

| Check | Webapi (`backend/jwt_session.py`) | myapi (`jwt_session.py`) |
|-------|-----------------------------------|---------------------------|
| Encode `sub`/`exp`/`iat`/`jti`/`iss`/`aud` | Yes (`build_access_claims`) | Identical file |
| Decode HS256 only | `pin_jwt_algorithm` + `algorithms=[alg]` | Same |
| Reject `none` / RS256 as app alg | RuntimeError | Same |
| Strict mode requires iss/aud/iat/jti | `JWT_STRICT_CLAIMS` / env staging·prod default | Same |
| Wrong iss/aud → 401 | Yes | Yes (cross-decode smoke OK) |
| `exp`/`sub` required | jose options `require_exp`/`require_sub` | Same |

**Finding:** claim layer matches Stage 4 intent. Files identical across trees (`diff -q` clean).

### 3. Redis revocation across workers / both APIs

| Check | Result |
|-------|--------|
| Shared key prefix | Both use `samphone:authrevoke:` (`JWT_REVOKE_REDIS_PREFIX`) |
| jti key | `jwt:rev:{jti}` |
| user cutover | `jwt:userrev:{email}` + `iat <= cut` |
| Staging/prod fail-closed | Default unless `JWT_REVOKE_ALLOW_MEMORY=1` |
| Memory-only cross-process | **Does not propagate** (confirmed in smoke: separate module instances miss each other’s memory revokes) |

**Requirement for real multi-worker / cross-API:** same Redis, same prefix, same `JWT_SECRET` / issuer / audience. Unit tests use memory mode only — they do **not** prove multi-worker Redis.

### 4. Logout invalidates existing sessions

Webapi + myapi: `POST /auth/logout` → decode (exp optional) → `revoke_jti` (or user revoke if no jti) → clear admin cache.

**Residual (Medium):** webapi `_email_from_access_token` falls through to **Clerk RS256** verification with **no** `assert_token_not_revoked`. After app logout, a still-valid Clerk session JWT can authenticate API calls.

### 5. Admin MFA bypass (password, Clerk, sync)

| Path | MFA gated? | Evidence |
|------|------------|----------|
| `POST /auth/admin-login` | **Yes** (`login_mfa_required`) | `backend/server.py` ~2130; myapi ~1542 |
| `POST /auth/clerk-sync` (admin) | **Yes** | webapi ~2206; myapi ~1611 |
| `POST /auth/login` when `email == ADMIN_EMAIL` | **No — Critical bypass** | webapi **1825–1847** returns `create_token(email)` with no MFA; myapi **1375–1387** same |
| Non-admin password login (webapi) | Customer MFA prefs honored | webapi ~2036 |
| Non-admin password login (myapi) | **No** customer `login_mfa_required` | myapi returns token without MFA check |
| myapi `POST /auth/mfa/verify` | **Missing** | MFA challenges issued on admin-login/clerk-sync cannot be completed on myapi |

Tests assert `login_mfa_required({"role":"admin"})` and challenge shape — **not** the `/auth/login` admin shortcut.

### 6. Password-reset OTP — expiry, replay, brute force, rate limit, enumeration

| Control | Status | Location |
|---------|--------|----------|
| TTL 600s | Pass | `password_reset.py` `TTL_SEC` |
| Single consume / replay | Pass | `_drop` after success |
| Max 5 tries → 429 | Pass | `MAX_ATTEMPTS` |
| IP/account rate limits | Pass | webapi request/confirm routes |
| Unknown email → `{ok:true}` | Intended | `password_reset_request` |
| Known account resend within 60s → **429** | **High — enumeration** | `issue_challenge` raises; route re-raises 429 only when user exists |
| Resend cooldown store | Process-local `_MEM_RESEND` | Multi-worker cooldown bypass |
| Staging logs plaintext OTP | Medium (non-prod) | `_send_reset_email` |
| myapi HTTP routes | **Missing** | Module present; no `/auth/password-reset/*` |

### 7. Password reset revokes sessions across both APIs

| API | Confirm revokes? |
|-----|------------------|
| Webapi | **Yes** — `revoke_user_sessions(verified)` before password write (`server.py` ~2647) |
| myapi | **No route** — cannot complete Stage 4 reset on mobile API |

Cross-API kill works **only if** both share Redis revoke keys (same secret/prefix). Not proven by automated multi-process Redis test in this review.

### 8. Suspended accounts cannot use existing tokens

| API | Behavior |
|-----|----------|
| Webapi suspend | Calls `revoke_user_sessions`; on **503** logs “deferred” and **still returns success** (~5228–5234) |
| myapi suspend | **No** `revoke_user_sessions` (~3446–3452) |
| `get_current_user` | Does **not** independently reject `wholesaleStatus == suspended` |

So suspend **intends** kill-via-revoke on webapi, but soft-fail + myapi gap leave JWTs usable until natural `exp`.

### 9. Android + website compatibility with updated claims

| Client | Compat |
|--------|--------|
| Website (`artifacts/samphone/src/config/samphone.ts`) | Stores opaque JWT; client checks `exp` and rejects Clerk `iss`; does not require absence of `jti`/`aud` → **compatible** |
| Android / Expo | **Out of tree** — no sources in workspace. myapi encode matches webapi → opaque Bearer clients remain compatible; any client that forges tokens without new claims fails under `JWT_STRICT_CLAIMS=1` (intended) |

### 10. myapi changes committed and pushed

| Check | Result |
|-------|--------|
| `/Users/yugrajsingh/Downloads/myapi` is a git repo | **No** (`git rev-parse` → not a git repository) |
| Remote push of Stage 4 myapi | **Impossible / not done** |
| Overwrite of unrelated changes | N/A — no git history; local tree only |

samphone-main Stage 4 commits **are** on `origin/main` (`c7af792`, `e43a08c`) — packaging only; not a production deploy attestation.

---

## Findings (severity ordered)

| ID | Sev | File:lines | Finding | Recommended correction (do not weaken other controls) |
|----|-----|------------|---------|------------------------------------------------------|
| R1 | **Critical** | `backend/server.py:1825-1847`; `myapi/server.py:1375-1387` | Admin password via `POST /auth/login` issues admin JWT **without MFA**, while `/auth/admin-login` requires it. | After admin password success on `/auth/login`, call the same `login_mfa_required` → `issue_challenge` path as admin-login; never `create_token` until MFA verify. Add HTTP regression test. |
| R2 | **High** | `myapi/server.py` (routes) | Stage 4 parity incomplete: **no** `/auth/mfa/verify`, **no** `/auth/password-reset/*`, suspend **without** revoke. Admin-login can return `mfa_required` with no completion endpoint. | Port webapi MFA verify + password-reset routes; call `revoke_user_sessions` on suspend; keep fail-closed Redis behavior. |
| R3 | **High** | `backend/server.py:5228-5234` | Suspend succeeds when Redis revoke returns 503 (“deferred”). Active JWTs remain valid. | Fail closed: return 503 on revoke failure **or** transactional retry; do not report suspend success until revoke persists (or mark account unusable in `get_current_user`). |
| R4 | **High** | `backend/server.py:2623-2625` + `password_reset.py:127-128` | Password-reset **account enumeration** via 429 on known emails during resend cooldown; unknown emails always `{ok:true}`. Cooldown is memory-only. | Always return `{ok:true}` on request; apply cooldown without distinguishable status; store cooldown in Redis with OTP. |
| R5 | **Medium** | `backend/mfa.py` (all) | MFA challenges are **memory-only** despite docs mentioning Redis. Multi-worker staging breaks verify and increases pressure to use the `/auth/login` bypass. Non-prod logs OTP plaintext. | Shared Redis MFA store for staging/prod; stop logging codes on staging or gate behind explicit debug flag. |
| R6 | **Medium** | `backend/server.py:1234-1245` | Clerk RS256 bearer bypasses app JWT revocation after logout. | After successful Clerk verify, map to app user and enforce app-session policy (e.g. require clerk-sync’d app JWT only, or record Clerk-sid revoke). Do not treat Clerk JWT as a full substitute for revoked app sessions on privileged routes. |
| R7 | **Medium** | `myapi/server.py` login | Customer `notificationPrefs.mfaEnabled` ignored on myapi `/auth/login`. | Mirror webapi `login_mfa_required` before issuing token. |
| R8 | **High** (process) | `/Users/yugrajsingh/Downloads/myapi` | myapi Stage 4 code is **unversioned** — not committed/pushed; cannot audit deploy lineage. | Initialize/remote a repo (or submodule), commit Stage 4 modules + server route parity **without** wiping unrelated dirty work; tag staging. |
| R9 | **Low** | Website sessionStorage | XSS can still read app JWT (Stage 4 residual). | Deferred HttpOnly cookie — track; do not regress to localStorage. |
| R10 | **Info** | Android SecureStore | Out of tree — residual. | Audit Expo/Android repo separately. |

---

## What Stage 4 got right (confirmed)

- `jwt_session.encode/decode` claim set and HS256 pin.
- Logout jti revoke + password-reset confirm revoke-before-write (webapi).
- `REQUIRE_ADMIN_MFA` default on admin-login / clerk-sync admin paths (intent correct; undermined by R1).
- Access-token lifetime cap via `JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES`.
- No refresh-token second auth model.
- Stage 2 / 2A / 2B / 3 / 3A unit suites still green alongside Stage 4.

---

## Tests

### Commands run (local)

```bash
# Webapi — Stage 4 + 2 + 2A + 2B + 3 + 3A
cd /Users/yugrajsingh/Downloads/samphone-main/backend
ENVIRONMENT=development JWT_REVOKE_ALLOW_MEMORY=1 PASSWORD_RESET_ALLOW_MEMORY=1 \
  .venv/bin/python -m pytest \
  tests/test_auth_session_stage4.py \
  tests/test_email_verification_stage2.py \
  tests/test_email_verification_stage2a.py \
  tests/test_clerk_account_linking_stage2b.py \
  tests/test_vat_verification_stage3.py \
  tests/test_vat_verification_stage3a.py \
  -q --tb=line

# myapi — Stage 4 unit suite
cd /Users/yugrajsingh/Downloads/myapi
ENVIRONMENT=development JWT_REVOKE_ALLOW_MEMORY=1 PASSWORD_RESET_ALLOW_MEMORY=1 \
  .venv/bin/python -m pytest tests/test_auth_session_stage4.py -q --tb=line
```

### Actual results

| Suite | Result |
|-------|--------|
| Webapi Stage 2–4 (+ VAT) | **81 passed** (1 warning: multipart deprecation) |
| myapi Stage 4 | **19 passed** (1 warning: multipart deprecation) |
| Cross-API claim decode (web encode → myapi decode, same secret) | **OK** |
| Wrong issuer | **401 Invalid token issuer** |
| Same-module jti + user revoke | **401 Token revoked** |
| Cross-module memory revoke | **Does not sync** (expected without Redis) |
| HTTP TestClient admin `/auth/login` MFA bypass | **Not covered** by existing suite (gap) |
| Live multi-worker Redis revoke | **Not executed** (would need staging Redis; no prod) |
| Android native regression | **Not executable** (sources out of tree) |

---

## Unresolved risks

1. **R1** makes “admin MFA enforced” false for the primary password login path used by the same admin inbox.
2. **myapi** can challenge MFA but cannot verify; can suspend without killing JWTs; cannot run app password-reset.
3. **Suspend soft-fail** leaves a window where suspended dealers keep API access.
4. **Password-reset 429** leaks account existence for resettable app passwords.
5. **Clerk JWT fallback** after logout weakens “session invalidation” for website users who still hold a Clerk session.
6. **myapi unversioned** — staging/prod mobile API lineage for Stage 4 is unverifiable from git.
7. Multi-worker MFA memory store + multi-worker reset cooldown remain split-brain risks.

---

## Recommended next step (await approval)

1. Fix **R1** on both APIs + add route-level regression tests.  
2. Complete **myapi** MFA verify + password-reset routes + suspend revoke (**R2**).  
3. Fail-closed suspend revoke (**R3**) and enumeration-safe reset request (**R4**).  
4. Version **myapi** (**R8**) without discarding unrelated local work.  
5. Re-run Stage 2–4 suites + new bypass tests; only then consider staging deploy approval.

**Do not deploy. Do not invalidate production sessions.**

---

## Stop

Stage 4A independent review complete. Awaiting explicit approval before any remediation commit or staging deploy.
