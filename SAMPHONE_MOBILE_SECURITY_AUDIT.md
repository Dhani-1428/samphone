# Samphone mobile security audit

**Date (UTC):** 2026-12-29  
**App repo:** `/Users/yugrajsingh/Downloads/samphone-app-main`  
**Version (app.json):** 1.0.8 / Android `versionCode` 11 / `com.samphone.app`  
**API:** `https://samphone.cloud` (EAS production env)  
**Mode:** Source inspection. No store build submitted. No production app binary tested this pass.

The app is **not** ready to claim public Android/iOS release. Store builds have not been production-tested in this audit.

---

## Findings

### MOB-01 — Release Android build signs with the debug keystore
- **Severity:** Critical (store release)
- **Evidence:** `frontend/android/app/build.gradle` `release { signingConfig signingConfigs.debug }` using `debug.keystore` / password `android`.
- **Risk:** Anyone can rebuild a look-alike APK; Play upload must use a private upload key. EAS production may use remote credentials — **unverified** until an EAS production build is inspected.
- **Fix:** Confirm EAS credentials. Never ship a local Gradle release signed with debug.
- **Verify:** `jarsigner`/`apksigner` on the production AAB shows the upload cert, not the Android debug cert.

### MOB-02 — `SYSTEM_ALERT_WINDOW` on the main manifest
- **Severity:** High
- **Evidence:** `frontend/android/app/src/main/AndroidManifest.xml` includes `android.permission.SYSTEM_ALERT_WINDOW`. Debug manifests also declare it.
- **Risk:** Overlay permission is unnecessary for a shop app and is a Play policy / abuse concern.
- **Fix:** Remove from release/main; keep only if a debug overlay truly needs it.
- **Verify:** Release merged manifest has no `SYSTEM_ALERT_WINDOW`.

### MOB-03 — Auth tokens: native SecureStore, web AsyncStorage
- **Severity:** Medium (web) / Informational (native)
- **Evidence:** `serverAuth.ts` uses SecureStore on native and AsyncStorage on web. Legacy AsyncStorage sessions migrate to SecureStore.
- **Risk:** Expo web is not a store target; tokens in AsyncStorage are weaker on rooted devices if web storage is used.
- **Fix:** Keep native SecureStore. Do not persist JWTs in AsyncStorage on native.
- **Status:** Native path source-verified.

### MOB-04 — Admin logout now calls server revoke (local)
- **Severity:** High (session)
- **Evidence:** Previous `AdminContext.logout` only cleared local storage. Local patch calls `api.logoutServer(current)` after clearing storage.
- **Risk:** Stolen admin JWT remained valid until expiry.
- **Status:** Local app source only. Not in a store build.

### MOB-05 — Voice search debug logging
- **Severity:** Medium
- **Evidence:** `DEBUG_VOICE_SEARCH` was unconditionally `true`. Local patch ties it to `__DEV__`.
- **Risk:** Transcripts/search terms in device logs on production builds.
- **Status:** Local source only.

### MOB-06 — Demo local auth gated to `__DEV__`
- **Severity:** Informational
- **Evidence:** `localDemoAllowed()` returns `__DEV__`. `ensureDemoUser` no-ops otherwise. Local demo users store passwords in AsyncStorage — acceptable only in development.
- **Verify:** Production bundle must not enable local password store.

### MOB-07 — No private API secrets in app greps
- **Severity:** Informational
- **Evidence:** Grep for `sk_live`, `sk_test`, `CLERK_SECRET`, `STRIPE_SECRET` in app TS/JSON found none. EAS env uses publishable keys and HTTPS API URLs.
- **Publishable keys in `eas.json`:** expected for client SDKs. Do not add secret keys.

### MOB-08 — Cleartext HTTP disabled
- **Severity:** Informational
- **Evidence:** `usesCleartextTraffic: false`. `getBackendUrl` / api layer require HTTPS outside `__DEV__`.

### MOB-09 — Client must not be trusted for money/stock
- **Severity:** Informational (backend)
- **Evidence:** Server `recalculate_line_items` ignores client subtotal. Stock fail-closed is a **local API** patch, not yet live. App checkout must keep using server totals.

### MOB-10 — Minify / shrink disabled
- **Severity:** Low
- **Evidence:** `enableMinifyInReleaseBuilds: false`. Easier reverse engineering; not a secret leak by itself.
- **Fix:** Enable R8 after a staging build proves Stripe/Clerk still work.

### MOB-11 — Legal entity mismatch
- **Severity:** High (store / GDPR)
- **Evidence:** `eas.json` submit `companyName`: `BONUS INADIAVEL, UNIPESSOAL, LDA`. `app.json` / `legal.ts`: `RECURSÓBVIO – UNIPESSOAL LDA`.
- **Risk:** Store listing and privacy identity disagree.
- **Fix:** Owner confirms the legal entity. Do not invent wording.

### MOB-12 — Deep links not auto-verified
- **Severity:** Medium
- **Evidence:** Android intent filters `autoVerify: false` for `samphone` and `com.samphone.app`.
- **Risk:** Link hijack on custom schemes. Prefer verified `https` app links.

### MOB-13 — Clerk custom domain TLS
- **Severity:** Critical if the production app uses `clerk.samphone.eu`
- **Evidence:** TLS alert 40 on 2026-12-29. EAS Clerk publishable key decodes to a clerk host — confirm whether production uses the broken custom domain or `*.clerk.accounts.dev`.
- **Do not** print the full key in tickets.

### MOB-14 — Account deletion / privacy
- **Severity:** High (store requirement)
- **Evidence:** Store policies require in-app account deletion. Not re-tested end-to-end this pass.
- **Status:** TESTING REQUIRED.

### MOB-15 — Backend URL in extra config
- **Severity:** Low
- **Evidence:** `app.json` extra still lists `backendHost: 192.168.1.62` and `backendPort: 8006` beside production `backendUrl: https://samphone.cloud`.
- **Risk:** A debug fallback could point a non-dev build at LAN HTTP if the HTTPS guard regresses.
- **Verify:** Production runtime URL is `https://samphone.cloud` only.

---

## Functional tests required before store claim

Registration, login, logout, password recovery, browse, search, categories, PDP, cart, checkout, payment (test mode), order history, tracking, profile, network failure, restart/session recovery, account deletion.

None of these were executed as production EAS builds in this pass.

## Release recommendation

**NO-GO for store submission** until: production signing verified, overlay permission removed, Clerk TLS or confirmed non-custom issuer, legal entity aligned, account deletion tested, and a production AAB/IPA exercised against `https://samphone.cloud`.
