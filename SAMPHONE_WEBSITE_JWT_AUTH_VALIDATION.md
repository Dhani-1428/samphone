# SAMPHONE — Website JWT Auth Validation

**Date:** 2026-12-18  
**Scope:** Local website after Clerk removal  
**Production smoke:** Not run (no deploy)

---

## Auth contract used by the website

| Action | Endpoint | Client entry |
|--------|----------|--------------|
| Customer login | `POST /auth/login` | `loginWithSharedIdentity` → `cloudAuth` |
| Admin login | `POST /auth/admin-login` then `/auth/login` | Same (store admin inbox) |
| Register B2C/B2B | `POST /auth/register` | `registerWithSharedIdentity` |
| MFA | `POST /auth/mfa/verify` | `MfaChallenge` / `cloudMfaVerify` |
| Profile | `GET /auth/me`, `PATCH /auth/profile` | `AuthContext.refreshProfile`, Account |
| Logout | `POST /auth/logout` | `revokeApiSession` |
| Session storage | sessionStorage `samphone-api-jwt` | `getStoredApiJwt` / `setStoredApiJwt` |

Clerk session tokens are rejected by `isClerkSessionJwt()` and never stored as the shop JWT.

---

## Preserved functionality (code-level)

| Feature | Status | Notes |
|---------|--------|-------|
| Email/password login | Preserved | `/login` |
| Registration (personal) | Preserved | `/register` |
| Registration (business) | Preserved | `/register/business` |
| MFA challenge | Preserved | Admin / gated logins |
| Account page / profile | Preserved | Uses JWT + `/auth/me` |
| Logout | Preserved | Revokes JWT then clears local |
| Checkout / cart auth gates | Preserved | `useAuth()` JWT user |
| Admin gate / admin lanes | Preserved | FastAPI admin JWT only |
| Auth continue redirect | Preserved | `/auth/continue` for post-login admin routing |
| Lost password UI | Mailto to store (unchanged) | API helpers `requestPasswordReset*` exist in `samphone-cloud.ts` but Login still uses `mailto:` — not a Clerk regression |

---

## Intentionally dropped (Clerk-only; no safe JWT migration)

| Feature | Reason |
|---------|--------|
| Google / Apple on website | Required Clerk UI + OAuth redirect; no website-native OAuth API |
| Phone OTP login on website | Implemented only via Clerk SignIn/SignUp factors |

UI copy points users to the Samphone **mobile app** for those methods (`auth_app_social_hint`).

---

## Automated validation run

| Check | Result |
|-------|--------|
| `pnpm build` | **Pass** |
| `pnpm test:frontend` | **Pass** (36/36) |
| `pnpm typecheck` | **Fail** — pre-existing errors unrelated to auth (Footer keys, Navbar props, BookRepair locale keys, etc.) |
| Bundle: no `@clerk` / `clerk.samphone.eu` | **Pass** |

---

## Manual validation checklist (post-deploy)

- [ ] Guest can open home / model / product without Clerk network calls  
- [ ] `/login` with known B2C email/password → account pricing + `/account`  
- [ ] `/register` creates account and lands with session  
- [ ] `/register/business` creates pending B2B  
- [ ] Admin inbox + MFA still reaches `/admin`  
- [ ] Logout clears session; protected checkout prompts login  
- [ ] DevTools Network: zero requests to `clerk.samphone.eu`

---

## Risks

- Users who registered only via website Google/Apple historically may need password reset / mobile app — not inventable without Clerk.  
- Password-reset **API** is available on the backend; website UI still uses email-to-store for “Lost password” (pre-existing).
