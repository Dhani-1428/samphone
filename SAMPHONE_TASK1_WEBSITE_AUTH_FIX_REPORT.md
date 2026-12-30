# SAMPHONE Task 1 — Website authentication crash and Clerk removal

**Status:** Local source, local build, and local tests are complete. **Production samphone.eu is not fixed.** This task did not deploy, restart services, or modify the VPS.

**Date:** 19 December 2026

## Root cause of the live website crash

The live homepage at `https://samphone.eu/` still serves an older Clerk-dependent bundle:

- HTML entry: `/assets/index-17efix3-na200.js`
- Clerk chunk preload/reference: `clerk-FYieCw1L-na200.js`
- Runtime then requests `https://clerk.samphone.eu/npm/@clerk/clerk-js@6/dist/clerk.browser.js`
- That custom Clerk host fails TLS handshake (`SSLV3_ALERT_HANDSHAKE_FAILURE` / browser `ERR_SSL_VERSION_OR_CIPHER_MISMATCH`)

When Clerk JS cannot load, the frozen production UI crashes with:

> This page could not be shown. Reload to fetch the latest version of this page.

This is an origin/runtime failure, not a browser-cache-only issue. Live response headers include `Cache-Control: no-cache, no-store, must-revalidate`, and the HTML itself still points at the Clerk bundle.

Local website source is already JWT-only. The local Vite production build no longer contains Clerk runtime, ClerkProvider, or a Clerk chunk.

## Why the old Clerk bundle is still served

Production frontend files are served from the frozen VPS directory:

`/var/www/samphone-main/artifacts/samphone/dist/public`

GitHub `git push` does not update that directory. The production frontend lock forbids overwriting it unless an approved deploy names `FRONTEND_DEPLOY_LOCK`.

Local investigation of the current repository showed:

| Item | Local value |
|------|-------------|
| Vite `outDir` | `artifacts/samphone/dist/public` |
| Post-build sync | `artifacts/samphone/public` via `scripts/sync-public-output.mjs` |
| Local production HTML | `/assets/index-DMdG0M_q.js` |
| Website `package.json` | no `@clerk/*` dependency |
| `App.tsx` providers | `AuthProvider` only; no `ClerkProvider` |

The local generated build and the live production directory are different artifacts. The live crash continues because production is still serving the frozen Clerk UI.

## Files changed

### Website

- `artifacts/samphone/src/pages/ForgotPassword.tsx` — email → 60s OTP → verify → new password
- `artifacts/samphone/src/pages/Login.tsx` — lost-password link now goes to `/forgot-password`
- `artifacts/samphone/src/App.tsx` — `/forgot-password` route
- `artifacts/samphone/src/lib/route-pages.ts` — lazy `ForgotPassword` page
- `artifacts/samphone/src/lib/samphone-cloud.ts` — verify posts email+code; confirm posts email+code+password
- `artifacts/samphone/src/locales/en.json` and `pt.json` — reset copy including 60-second expiry text
- `.gitignore` — keep this report trackable

### Website API (`samphone-main/backend`)

- `backend/password_reset.py` — TTL 60 seconds, HMAC storage, verify-without-consume, expiry `>=`, max 5 wrong attempts, no OTP logging
- `backend/server.py` — `POST /auth/password-reset/verify`
- `backend/tests/test_password_reset_otp_60s.py`
- `backend/tests/test_password_reset_http_60s.py`
- Restored missing local modules required by current `server.py` imports: `backend/recaptcha.py`, `backend/session_security.py`, `backend/email_verification.py` (copied from myapi; not previously present in this local tree)

### Shared/mobile API (local `myapi`, not a git repository)

- `password_reset.py` — same 60-second OTP contract
- `server.py` — `POST /auth/password-reset/verify`
- `tests/test_password_reset_otp_60s.py`
- `tests/test_password_reset_http_60s.py`

The website browser path is `/cloud-api` → `https://samphone.cloud/api`, so the FastAPI password-reset change must exist on myapi for the website flow. Mobile password recovery remains Clerk `signIn.resetPasswordEmailCode` and was not modified.

### Baseline hashes

- `SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256`
- `SAMPHONE_STAGE4D_MYAPI_AUTH_SNAPSHOT.sha256`

Only the `password_reset.py` digest was updated, because Task 1 required that file to change. `session_security.py` still drifts from the Stage 4C snapshot; that drift was already present and was not introduced by this task.

## Files deliberately left unchanged

- Mobile app source, including `frontend/app/login.tsx`, Clerk provider, Google/Apple/phone auth, SecureStore, and `/auth/clerk-sync`
- Mobile Clerk packages: `@clerk/expo` `4.16.2`, `@clerk/shared` `4.46.0`
- Backend Clerk endpoints used by mobile: `/auth/clerk-sync`, clerk session handling
- Production VPS files, Nginx, DNS, Cloudflare, environment variables, databases
- Website UI layout, colours, and navigation besides the new forgot-password page and login link target
- `docs/AUTH.md` still describes the old Clerk website flow; it was left as documentation debt rather than a runtime dependency

Pre-existing mobile working-tree edits in `samphone-app-main` were left untouched.

## Website Clerk references removed

Local website source and the new local build contain:

- no `ClerkProvider`
- no `@clerk/*` imports
- no Clerk JS runtime
- no Clerk chunk
- no Google/Apple Clerk website login
- no website Clerk bootstrap or clerk-sync calls

Remaining “clerk” strings in the local bundle are non-runtime:

- locale key names such as `auth_clerk_same`
- defensive JWT rejection in `isClerkSessionJwt`
- admin labels for mobile Clerk accounts

`/sso-callback` now redirects to `/login`.

## Mobile Clerk preservation verification

- `samphone-app-main/frontend/package.json` still declares `@clerk/expo` and `@clerk/shared`
- Mobile login still uses Clerk password reset
- Mobile auth still exchanges Clerk sessions through `/auth/clerk-sync`
- myapi Clerk recovery tests passed: `tests/test_clerk_auth_recovery.py`
- This task did not rebuild or deploy the mobile app

## OTP implementation and exact expiry verification

Password-reset OTP:

- cryptographically generated 6-digit code
- HMAC-SHA256 stored, not plaintext
- TTL exactly 60 seconds (`TTL_SEC = 60`)
- Redis `SETEX` TTL 60 when Redis is available
- expiry enforced on the server with `time.time() >= exp`
- frontend countdown is informational only
- single-use on confirm
- resend overwrites/invalidates the previous code
- maximum 5 wrong verification attempts
- request/verify/confirm rate limits by IP and account
- request path remains enumeration-safe (`{"ok": true}` for well-formed emails)
- Redis required + unavailable fails closed
- confirm hashes the new password with bcrypt and revokes existing app sessions
- OTPs, passwords, and tokens are not logged by the reset module

Automated checks:

- valid at 59 seconds
- rejected at 60 seconds
- wrong code rejected
- reused code rejected
- resend invalidates the previous code
- HTTP flow: verify → confirm → new password works → old password fails → old JWT revoked → logout revokes the new JWT

## Tests executed and results

### Website

- `pnpm run build` in `artifacts/samphone`: succeeded
- Generated JS grep: no Clerk runtime, no Clerk chunks, entry `/assets/index-DMdG0M_q.js`
- `pnpm run test:frontend`: 38 passed
- Local preview at `http://localhost:5173`:
  - `/login` rendered JWT email/password form
  - `/register` rendered
  - `/register/business` rendered
  - `/forgot-password` rendered
  - logged-out `/account` showed the login prompt
  - `/sso-callback` redirected to `/login`
  - no crash screen, no Clerk script

Browser login/register/reset submissions were not sent from the local preview, because local Vite `/cloud-api` currently proxies to production `https://samphone.cloud`. Those flows were verified with local FastAPI TestClient instead.

### Backend / shared API

Passed:

- webapi: password-reset OTP 60s, HTTP reset flow, Stage 4 / 4B, master lockout, day-1 security
- myapi: password-reset OTP 60s, HTTP reset flow, Stage 4 / 4B, Clerk recovery, day-1 security, session-security schema tests

Not fully green, and not caused by claiming production success:

- Stage 4D checksum test still fails on pre-existing `session_security.py` drift
- `backend/tests/test_website_routes.py` register cases still fail in this local webapi tree because register now requires email verification and local `email_service.py` has no `send_email_verification`
- `backend/tests/test_phase1_security.py` still fails collection on an unrelated shipment helper import
- website `pnpm run typecheck` still reports pre-existing errors outside this auth task; Vite build does not run that typecheck

## Build output directory

Local production build output:

`/Users/yugrajsingh/Downloads/samphone-main/artifacts/samphone/dist/public`

The build also syncs a copy to:

`/Users/yugrajsingh/Downloads/samphone-main/artifacts/samphone/public`

## Exact production deployment directory

Live samphone.eu static UI:

`/var/www/samphone-main/artifacts/samphone/dist/public`

Golden restore copy:

`/root/samphone-frontend-backups/GOLDEN-LIVE-UI-DO-NOT-OVERWRITE`

This task did not write to either path.

## Remaining risks

1. **Production is still crashing.** Live HTML still references `index-17efix3-na200.js` and the Clerk chunk. A locked production frontend deploy is required before samphone.eu can serve the local Clerk-free build.
2. **Production API is unchanged.** Local myapi/webapi code now has 60-second OTP and `/auth/password-reset/verify`, but those backend changes are not deployed.
3. **myapi is not a git repository.** Shared API password-reset changes exist only on the local myapi tree until they are deployed through the existing myapi process.
4. **Do not overlay a local Mac Vite build onto production** without explicit `FRONTEND_DEPLOY_LOCK` approval. Local layout can differ from the frozen live UI.
5. Local website `.env` proxies `/cloud-api` to production cloud. Local interactive login/reset against preview would hit production APIs; that was avoided.
6. Local webapi tree is incomplete versus myapi (`qr_shop_payments.py` still missing; `email_service.send_email_verification` missing). Production website auth uses samphone.cloud/myapi.
7. Stage 4C checksum still fails on unrelated `session_security.py` drift.
8. `docs/AUTH.md` is stale and still describes Clerk website login.
9. After a future approved frontend deploy, Nginx/CSP on production still allows Clerk hosts until separately updated. CSP was not changed in this task.
