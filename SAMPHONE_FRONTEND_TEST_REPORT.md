# SAMPHONE — Frontend test report

**Date:** 2026-12-18  
**Package:** `artifacts/samphone`

## Commands executed

| Command | Result |
|---------|--------|
| `node --experimental-strip-types --test` (search, model-aliases, nav-model-menu, catalog-image, model-route-params, account-safe) | **PASS** (33 tests in combined search run; new suites green) |
| `pnpm test:frontend` | Added; covers the suites above (+ customer-price is vitest — run separately if vitest is configured) |
| `pnpm build` | **PASS** |
| `node ./scripts/measure-bundle.mjs` | **PASS** (writes `bundle-measure.json`) |
| `pnpm typecheck` | **Not clean** — pre-existing errors across Footer/Navbar/Checkout/RegisterAuthExtras/etc. Account order typing gaps addressed; full tsc green was not a mission gate historically |

## New regression tests

| File | Covers |
|------|--------|
| `src/lib/account-safe.test.ts` | Empty/corrupt/partial account data; order stats; error redaction; chunk vs app error |
| `src/lib/model-route-params.test.ts` | Two-segment model, three-segment, invalid model, brand redirect path |
| `src/lib/catalog-image.test.ts` | Sized uploads, banners untouched, query string preserved, original size |

## Not executed (limitations)

- Signed-in Clerk E2E for `/account`
- Playwright/Cypress route suite (none configured for Account)
- Live Lighthouse / WebPageTest against samphone.eu
- Payment (Stripe / MB WAY / Multibanco) checkout E2E
- Admin authorised flows (only confirmed AdminGate still wraps lazy admin routes)

## Manual / static verification checklist

| Surface | Status |
|---------|--------|
| Logged-out account UI path | Code path preserved (`!user` login CTA) |
| Signed-in account crash hardening | Unit + defensive merge; **needs live session confirm** |
| Two-segment model params | Unit + `50ddb82` logic |
| Brand→model redirect | Unit + `App.tsx` route order |
| Product card image sizing | Code review + unit URL helpers |
| Production build | Pass |
