# SAMPHONE — Mobile Clerk Preservation Report

**Date:** 2026-12-18  
**Requirement:** Clerk remains required **only** in the Samphone mobile app. Website Clerk removed without changing app auth.

---

## Boundaries observed

| Boundary | Observed |
|----------|----------|
| Android / Expo app tree | **Not modified** this task (`samphone-app-main`) |
| Mobile API (`myapi`) Clerk JWT issuer / sync | **Not modified** this task |
| Website backend Clerk routes left in place for app | `/auth/clerk-sync` still on API servers; website frontend no longer calls them |
| Production / VPS / DNS / Clerk Dashboard | **No changes** |
| Website-only edits | `artifacts/samphone` (+ reports at repo root) |

---

## Mobile Clerk stack (unchanged reference)

From the existing mobile app tree (read-only confirmation):

- Package: `@clerk/expo` / `@clerk/shared` in `samphone-app-main/frontend/package.json`
- Env: `EXPO_PUBLIC_CLERK_PUBLISHABLE_KEY` in `eas.json` / `app.config.js` / `_layout.tsx`
- Native load helpers: `frontend/src/clerk/nativeAvailable.ts`

No files under those paths were edited for this website Clerk removal.

---

## Shared backend notes (do not break mobile)

- Mobile continues to exchange Clerk session tokens via **`POST /auth/clerk-sync`** on myapi / webapi as before.
- Website no longer imports Clerk JS and no longer posts `clerk_token` from the browser.
- Do **not**, as part of deploying this website change:
  - Change `CLERK_JWT_ISSUER` / publishable keys used by the app
  - Disable `/auth/clerk-sync` on myapi
  - “Fix” Clerk TLS by rewriting mobile issuer env

Clerk TLS for `clerk.samphone.eu` remains an **infra/Dashboard** concern for the **app**, unrelated to this website removal.

---

## Independence check

| Surface | Auth after this work |
|---------|----------------------|
| Website (samphone.eu) | FastAPI JWT email/password (+ MFA) only |
| Mobile app | Clerk (Google/Apple/email/phone) + clerk-sync → app JWT — **unchanged** |

---

## Residual coupling (acceptable)

- Admin wholesale UI may still **label** customers whose ids look like Clerk `user_…` — display only.
- Website `isClerkSessionJwt()` rejects Clerk JWTs if pasted into website storage — defensive, does not call Clerk.

---

## Deployment guidance

Deploy the **website frontend** build alone. Leave mobile APK/EAS and myapi Clerk configuration as-is unless a separate, approved mobile change is requested.
