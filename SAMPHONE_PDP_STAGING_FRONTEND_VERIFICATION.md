# SAMPHONE PDP — Staging Frontend Verification (Check 3)

**Date:** 2026-12-18  
**Status:** **Not executed** — no verified staging website deployment of PDP + Clerk-fixed SHA  
**Production / Vercel Production:** **Not deployed, not promoted**

---

## Frontend code readiness (git only)

On `origin/main` (`cd5bf94`):

| Requirement | Evidence |
|-------------|----------|
| Attributes mapped | `mapCloudAttributes` in `samphone-cloud.ts` (`cb10f0c`) |
| Honest empty copy | `product-copy.ts` factual fallback (`cb10f0c`) |
| Clerk package | `@clerk/clerk-react` only (`d6590d3`+) |
| Stale `@clerk/react` | Absent on `cd5bf94` |
| Vercel stale build | Prior log used `6f88934` — **must not redeploy** |

---

## Deployment identity (Check 1 frontend portion)

| Item | Status |
|------|--------|
| Vercel CLI auth | Logged out |
| Local project link | Missing |
| Staging Preview URL | Unknown |
| Deployed frontend SHA | **Unverified** |
| Build Ready for PDP SHA | **Not confirmed** |

Cannot mark Check 1 or Check 3 passed without a Ready Preview (or dedicated staging) deployment SHA containing `cb10f0c`+`d6590d3`.

---

## Desktop / mobile PDP matrix (not run)

Planned against staging site only:

1. Rich description page  
2. Attribute-rich page  
3. Variation page  
4. Empty/title-only page  
5. Desktop + mobile viewport  
6. Gallery, price, stock, add-to-cart smoke  
7. Console / network error check  
8. Compare UI ↔ staging API JSON  

**Not run** — no staging frontend URL with verified SHA.

---

## Important separation

Public `samphone.eu` / Vercel Production aliases are **production**. This task forbids promoting or redeploying them for PDP verification.

---

## Check 3 verdict

**FAIL / BLOCKED** — awaiting Vercel Preview (or staging host) deploy of `main@cd5bf94` (or newer containing PDP + Clerk fix) pointed at a healthy staging API.
