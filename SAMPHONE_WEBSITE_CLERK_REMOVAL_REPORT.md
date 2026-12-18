# SAMPHONE — Website Clerk Removal Report

**Date:** 2026-12-18  
**Scope:** Local website frontend only (`artifacts/samphone`)  
**Production:** No deploy, no VPS/DNS/Nginx/env changes  
**Mobile app / myapi Clerk:** Untouched

---

## Verdict

Clerk has been removed from the website runtime and build. The storefront no longer mounts `ClerkProvider`, does not download `@clerk/clerk-react` / clerk-js, and does not request `clerk.samphone.eu`. Website authentication continues via FastAPI JWT (`/auth/login`, `/auth/register`, `/auth/admin-login`, MFA, `/auth/me`, logout).

---

## What was removed

| Area | Change |
|------|--------|
| Dependency | Removed `@clerk/clerk-react` from `package.json` / lockfile |
| Provider | Removed `ClerkGate` + `ClerkProvider` from `App.tsx` |
| Bridge | Deleted `ClerkCloudBridge.tsx` |
| Social UI | Deleted `ClerkSocialHost.tsx`, removed Google/Apple/Phone Clerk widgets from Login/Register |
| SSO | `SsoCallback` now redirects to `/login` (no `AuthenticateWithRedirectCallback`) |
| Runtime | Deleted `clerk-runtime.ts`, `clerk-error.ts`, `session-signout.ts` |
| Config | Removed `VITE_CLERK_*` from `.env.example`, local `.env` / `.env.local`, `vite.config.ts`, `env.d.ts` |
| CSS | Removed `.login-clerk-social` Clerk chrome overrides from `index.css` |
| Cloud client | Removed unused `clerkSync` / `clerkBootstrap` website callers |

## Files changed (primary)

- `artifacts/samphone/src/App.tsx`
- `artifacts/samphone/src/main.tsx`
- `artifacts/samphone/src/pages/Login.tsx`
- `artifacts/samphone/src/pages/Register.tsx`
- `artifacts/samphone/src/pages/RegisterBusiness.tsx`
- `artifacts/samphone/src/pages/SsoCallback.tsx`
- `artifacts/samphone/src/pages/AuthContinue.tsx`
- `artifacts/samphone/src/pages/Account.tsx`
- `artifacts/samphone/src/components/RegisterAuthExtras.tsx`
- `artifacts/samphone/src/components/Navbar.tsx`
- `artifacts/samphone/src/components/SiteNavAuth.tsx` (renamed from `ClerkNavAuth.tsx`)
- `artifacts/samphone/src/contexts/AuthContext.tsx`
- `artifacts/samphone/src/lib/shared-identity-auth.ts`
- `artifacts/samphone/src/lib/samphone-cloud.ts`
- `artifacts/samphone/src/config/samphone.ts`
- `artifacts/samphone/src/index.css`
- `artifacts/samphone/src/env.d.ts`
- `artifacts/samphone/vite.config.ts`
- `artifacts/samphone/package.json`
- `artifacts/samphone/.env.example`
- Locales: `en/pt/es/fr/nl/hi/pa/ur.json`
- `artifacts/samphone/src/data/legal-pages.ts` (cookie copy)

## Files deleted

- `src/components/ClerkCloudBridge.tsx`
- `src/components/ClerkGate.tsx`
- `src/components/ClerkSocialHost.tsx`
- `src/components/AuthSocialCircles.tsx` (Clerk-era fallback only)
- `src/lib/clerk-runtime.ts`
- `src/lib/clerk-error.ts`
- `src/lib/session-signout.ts`

## Bundle validation

| Check | Result |
|-------|--------|
| `pnpm build` | Pass |
| `@clerk` / `ClerkProvider` / `clerk.samphone` / `clerk-js` in `dist` | **Absent** |
| `/auth/clerk-sync` string in main index chunk | **Absent** |
| Main index size | ~850 KB (was ~922 KB with Clerk) |
| Remaining “clerk” substrings | Locale key `auth_clerk_same` + `isClerkSessionJwt` issuer guard (rejects Clerk JWTs if ever stored) |

## Intentionally preserved (non-runtime)

- Admin wholesale labels that classify API rows with `source === "clerk"` / `user_` ids (data taxonomy, not Clerk JS).
- `isClerkSessionJwt()` guard so a Clerk session token cannot be treated as a website FastAPI JWT.
- Backend `/auth/clerk-sync` on the API still exists for the **mobile app**; the website no longer calls it.

## Website flows that depended on Clerk and were not reimplemented

| Flow | Status |
|------|--------|
| Google / Apple OAuth on website | **Removed** — no website OAuth endpoint exists; users are directed to the mobile app |
| Phone OTP login on website | **Removed** — was Clerk-only; no FastAPI phone-OTP login for the shop |
| Email/password login + register | **Preserved** via JWT APIs |
| Admin login + MFA | **Preserved** |

## Remaining risks

1. Customers who only ever used Google/Apple on the **website** must use email/password (or the mobile app).  
2. Deploying only frontend is enough for this change; do **not** change mobile Clerk keys or `CLERK_JWT_ISSUER` on myapi.  
3. `pnpm typecheck` still fails on **pre-existing** unrelated errors (Footer/Navbar/BookRepair/etc.); not introduced by this work.  
4. Stale hashed assets under `public/assets` may remain until the next clean deploy sync.

## Later deployment steps (review only — not executed)

1. Build website: `cd artifacts/samphone && pnpm build`  
2. Deploy `dist/public` (or synced `public`) to the website static host / VPS path used for samphone.eu.  
3. Confirm Network tab: no requests to `clerk.samphone.eu`.  
4. Smoke-test `/login`, `/register`, `/account`, checkout while signed in, admin login.  
5. Do **not** restart myapi or change Clerk Dashboard for this website change.
