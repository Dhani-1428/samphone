# SAMPHONE — Account crash root cause

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`  
**Scope:** Frontend only (`artifacts/samphone`). No production deploy.

## Symptom

Signed-in `/account` showed the route error boundary:

- “This page could not be shown.”
- “Reload to fetch the latest version of this page.”
- “Try again” / “Back to the shop”

Logged-out `/account` (login CTA) continued to work. Home and brand pages loaded.

## Root causes (evidence-based)

### 1. Unsafe account data shape (primary application crash)

Signed-in rendering assumes `AccountData` arrays and nested `address` always exist. Corrupt or partial `localStorage` blobs (or mid-hydration merges) could yield:

- `paymentMethods` / `restockAlerts` / `creditNotes` / `warrantyReturns` as `null` or non-arrays → `.length` / `.map` throws
- Missing `address` fields during form render

`loadAccountData()` already normalises many cases, but signed-in UI paths (especially `AccountSectionPanels` payment section) still called `.length` / `.map` on values that could be non-arrays after state merges or cloud preference merges.

**Fix:** Defensive `safeData` merge in `Account.tsx` before dashboard/panels; array guards in `AccountSectionPanels`; null-safe `AccountAddressForm` (`address?.…`); `shippingCountryName` moved to light `@/lib/shipping-country` (keeps Account off the heavy `RegisterAuthExtras` graph).

### 2. Cloud order mapping / type gaps

Cloud orders were mapped into `StoredOrder` with fields (`productId`, `orderNumber`, tracking metadata) that were not on the TypeScript type and could surface as unexpected shapes in reorder/stats UI.

**Fix:** Extended `OrderLine` / `StoredOrder` in `orders.ts`; `cloudToStoredOrder` already coerces lines/qty/totals safely.

### 3. Error boundary behaviour (not the throw, but the UX)

Production `AppErrorBoundary` copy matches the symptom. Auto-reload is intended for **chunk load** failures only. Ordinary render errors must not reload-loop.

**Fix:** Shared `redactErrorText` / `isChunkLoadError` in `safe-error.ts`; boundary stores redacted message + component stack; reload only on chunk regex; once-per-tab guard retained.

## What was ruled out (insufficient evidence)

- No live signed-in Clerk session in this agent environment → could not capture a browser stack from production credentials.
- Not assumed to be Clerk TLS, API rate limits, or React itself without a stack.
- Production Account chunk (~505 KB historically) pulled large auth extras; local Account lazy chunk is now ~34 KB after shipping-country split + route lazy — size was a risk factor for stale chunks, not proven as the sole throw.

## Files changed (account)

- `src/pages/Account.tsx`
- `src/components/account/AccountAddressForm.tsx`
- `src/components/account/AccountSectionPanels.tsx`
- `src/components/AppErrorBoundary.tsx`
- `src/lib/safe-error.ts`
- `src/lib/orders.ts`
- `src/lib/account-safe.test.ts`

## Tests

- Corrupt / partial localStorage → safe defaults
- Empty orders / malformed lines → `computeOrderStats`
- Redaction of email/JWT; chunk vs non-chunk classification

## Remaining risk

- Signed-in E2E against live Clerk was **not** executed here. Confirm on staging with a real session after frontend deploy approval.
- Genuine API/auth failures should surface as empty/error UI, not a white crash; if a new throw appears, read `sessionStorage.samphone-debug-error` (redacted).
