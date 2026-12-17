# SAMPHONE Stage 4 — Authentication & Session Security Hardening

**Scope:** staging / local audit + hardening only.  
**Not done:** production deploy, production DB/VPS/Nginx/DNS, live session changes.

**Baselines preserved:** Stage 2 / 2A / 2B · Stage 3 / 3A (`3768a98`)

## Verdict

Stage 4 **passes staging implementation and tests**. Production remains **not approved**.

| Area | Result |
|------|--------|
| JWT claims (`iss`/`aud`/`iat`/`jti`/`sub`/`exp`) | **Hardened** via `jwt_session.py` |
| Algorithm pinning | **HS256 only** (`pin_jwt_algorithm`) |
| Access-token lifetime | Cap via `JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES` (example default 60 / max 1440) |
| Refresh tokens | **Not used** (by design) — jti + user-wide Redis revoke |
| Logout / revocation | Webapi existing path kept; **myapi parity added** |
| Admin MFA | **Enforced by default** (`REQUIRE_ADMIN_MFA=1`) on password + Clerk admin paths |
| Password reset | Staging-safe OTP + session revoke (`/auth/password-reset/*`) |
| Wholesale suspend | Revokes sessions |
| Clerk linking / email verify / VAT gates | Unchanged (Stages 2–3A) |
| Android native app | **Out of tree** — mobile API (`myapi`) hardened; app storage not auditable here |

---

## Phase A — Audit inventory

### Endpoints (webapi / myapi)

| Path | Role |
|------|------|
| `POST /auth/register` | Issue app JWT (after email-verify gate) |
| `POST /auth/login` | Password login + optional MFA |
| `POST /auth/admin-login` | Admin password login → MFA |
| `POST /auth/clerk-sync` | Clerk → app JWT; admin MFA |
| `POST /auth/mfa/verify` | MFA → app JWT |
| `POST /auth/mfa/setup` | Toggle customer MFA pref |
| `POST /auth/verify-email` / `resend-verification` | Stage 2 OTP |
| `POST /auth/password-reset/request` · `/confirm` | Stage 4 reset |
| `POST /auth/logout` | jti / user revoke |
| `GET /auth/me` · `DELETE /auth/account` | Session + kill-all |
| `POST /admin/wholesale/{id}/suspend` | Privilege + revoke |

### Frontend (samphone.eu)

- `artifacts/samphone/src/config/samphone.ts` — JWT in **sessionStorage** (migrates off localStorage)
- `artifacts/samphone/src/contexts/AuthContext.tsx` — profile in localStorage; token via `setStoredApiJwt`
- `artifacts/samphone/src/lib/admin-session.ts` — admin token sessionStorage
- `ClerkCloudBridge` / Login / Register — Clerk sync then app JWT

### Android

No Android sources in this workspace. Mobile clients call **myapi** (`samphone.cloud`). Stage 4 hardens that API; native SecureStore usage must be verified in the Expo/Android repo separately.

---

## Phase B — Risk findings

| ID | Sev | File / function | Current (pre-fix) | Exploit | Platforms | Correction | Migration | Tests |
|----|-----|-----------------|---------------------|---------|-----------|------------|-----------|-------|
| A1 | **Critical** | `myapi/server.py` `create_token` | Only `sub`+`exp` — no `iat`/`jti` | Logout cannot jti-kill; user-revoke treats missing `iat` as 0 → sticky lockout after any revoke | Mobile API | Encode full claims via `jwt_session` | Re-login after deploy | Stage 4 encode/revoke |
| A2 | **Critical** | `myapi` `_email_from_access_token` | No `assert_token_not_revoked`; no `/auth/logout` | Stolen JWT valid until natural exp after web logout | Mobile | Revoke checks + logout | Clients call logout | logout/jti tests |
| A3 | **High** | `server.create_token` / decode | No `iss`/`aud` | Cross-service JWT confusion if secret shared loosely | Web + mobile | Strict iss/aud | `JWT_ACCEPT_LEGACY_CLAIMS` rollout | issuer/audience tests |
| A4 | **High** | `.env.example` `ACCESS_TOKEN_EXPIRE_MINUTES=10080` | 7-day access tokens | Long theft window | All | Default 60 + max cap 1440 | Env override for soak | expire-cap test |
| A5 | **High** | `admin_login` / clerk-sync admin | MFA optional (`REQUIRE_LOGIN_MFA=0`) | Password/OAuth admin without second factor | Admin web | `REQUIRE_ADMIN_MFA=1` | Admins complete MFA | admin MFA tests |
| A6 | **High** | `password_reset.py` | Pepper check only — no reset API | App-password recovery unclear / unsafe DIY | Web | OTP request/confirm + revoke | Clerk still owns Clerk passwords | reset abuse tests |
| A7 | **Medium** | `mfa.py` | In-memory challenges | Multi-worker split-brain | Web | Document Redis for staging multi-worker; admin still gated | Prefer single worker or shared store | MFA bypass tests |
| A8 | **Medium** | Web JWT storage | sessionStorage (XSS-readable) | XSS → session theft | Website | Kept sessionStorage (not localStorage); HttpOnly cookie deferred | — | storage already migrated |
| A9 | **Medium** | Suspend wholesale | No session kill | Suspended dealer JWT until exp | Admin | `revoke_user_sessions` on suspend | — | covered by revoke unit |
| A10 | **Low** | Refresh tokens | Absent | N/A | — | Do not add second auth model | — | N/A |
| A11 | **Low** | Android SecureStore | Out of tree | Unknown | Android app | Residual — audit Expo repo | — | myapi regression only |
| A12 | **Info** | Concurrent sessions | Allowed until logout/revoke | Shared device | All | Intentional; user-wide revoke on reset/suspend | — | user-wide revoke test |

---

## Phase C — Changes implemented

1. **`backend/jwt_session.py`** — encode/decode, HS256 pin, iss/aud/iat/jti, expire cap, strict/legacy claim flags.
2. **`backend/security_hardening.py`** — `JWT_REVOKE_ALLOW_MEMORY` for local/dev; staging/prod still Redis fail-closed by default.
3. **`backend/server.py`** — create/decode/logout via `jwt_session`; admin + clerk-sync MFA; password-reset routes; suspend revoke.
4. **`backend/mfa.py`** — `REQUIRE_ADMIN_MFA` default on; test helpers.
5. **`backend/password_reset.py`** — enumeration-safe OTP + consume.
6. **`backend/.env.example`** — Stage 4 knobs documented.
7. **myapi parity** (local tree, no git remote): `jwt_session`, MFA, password_reset, revoke section, create_token/decode/logout/admin MFA.

**Database migrations:** none.

---

## Files changed (samphone-main)

- `backend/jwt_session.py` (new)
- `backend/password_reset.py`
- `backend/mfa.py`
- `backend/security_hardening.py`
- `backend/server.py`
- `backend/.env.example`
- `backend/tests/test_auth_session_stage4.py` (new)
- `backend/tests/test_website_routes.py` (test env defaults)
- `SAMPHONE_STAGE4_AUTH_SESSION_SECURITY.md` (this file)

**myapi (Downloads/myapi, not a git repo):** same modules + `server.py` / `security_hardening.py` updates.

Unrelated dirty working-tree files (frontend, shipments, payment docs, etc.) were **not** staged.

---

## Phase D — Tests

### Commands

```bash
cd backend
.venv/bin/python -m pytest \
  tests/test_auth_session_stage4.py \
  tests/test_email_verification_stage2.py \
  tests/test_email_verification_stage2a.py \
  tests/test_clerk_account_linking_stage2b.py \
  tests/test_vat_verification_stage3.py \
  tests/test_vat_verification_stage3a.py \
  -q --tb=line

# myapi
cd /Users/yugrajsingh/Downloads/myapi
.venv/bin/python -m pytest tests/test_auth_session_stage4.py -q --tb=line
```

### Actual results

| Suite | Result |
|-------|--------|
| Stage 4 + 2 + 2A + 2B + 3 + 3A (webapi) | **81 passed** |
| Stage 4 (myapi) | **19 passed** |

Coverage includes: expired/malformed JWT, wrong iss/aud, bad signature, jti replay, user-wide revoke, logout-shaped revoke, password-reset consume + revoke, MFA bypass/mismatch, admin MFA gate, customer≠admin, wholesale-shaped claims, algorithm pin, expire cap.

Full FastAPI TestClient round-trips were skipped where the dirty tree’s unrelated `register_shipment_routes` signature mismatch blocks `import server`; unit tests exercise the same security paths.

---

## Remaining risks

1. **MFA challenges** still process-local — set shared Redis for multi-worker staging before prod.
2. **Legacy JWTs** without iss/aud fail when `JWT_STRICT_CLAIMS=1` — force re-login on staging roll.
3. **Android SecureStore / biometric** not reviewed in-repo.
4. **HttpOnly cookie** transport not implemented (sessionStorage XSS residual).
5. **Clerk password recovery** remains on Clerk; app reset covers Samphone `hashed_password` rows only.
6. **myapi** changes live only on the local Downloads tree until that tree is versioned/deployed separately.

---

## Rollback

```bash
# Revert Stage 4 commit on staging branch
git revert <STAGE4_COMMIT_HASH>

# Or restore modules from Stage 3A baseline
git checkout 3768a98 -- \
  backend/server.py backend/mfa.py backend/security_hardening.py \
  backend/password_reset.py backend/.env.example
rm -f backend/jwt_session.py backend/tests/test_auth_session_stage4.py

# Env: remove JWT_STRICT_CLAIMS / REQUIRE_ADMIN_MFA or set ACCEPT_LEGACY=1 during emergency
```

No DB migration to roll back.

---

## Staging commit hash

`c7af792` (pushed to `origin/main` for staging packaging only — **not** a production deploy).

## Stop

**No production deploy.** Await explicit approval for the next step.
