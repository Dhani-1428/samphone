# Final Production Readiness Checklist

**Date:** 2026-12-18  
**Overall:** **CONDITIONALLY READY** (code) — **NOT** approved for unsupervised production deploy

| # | Gate | Status |
|---|------|--------|
| 1 | No known Critical/High code bugs in remediations (local tests) | **PASS** |
| 2 | Clerk custom-domain TLS + JWKS | **FAIL** |
| 3 | Live Redis REQUIRE/ALLOW_MEMORY on all workers | **NOT VERIFIED** |
| 4 | Surgical release manifest (not dirty tree) | **NOT READY** |
| 5 | myapi version control | **GAP** |
| 6 | AppDB scratch restore (historical) | **PASS** (Dec 7 dump); refresh on Dec 18 dump |
| 7 | CSP dual headers live | **PASS**; Report-Only promote **NOT DONE** |
| 8 | Cloudflare origin lock | **PLAN ONLY** |
| 9 | Stripe/webhook local integrity tests | **PASS** |
| 10 | Android source markers | **PASS**; release AAB **NOT BUILT** |
| 11 | Security event foundation | **PARTIAL** (code); Centre UI **NO** |
| 12 | Independent staging IDOR/ZAP | **NOT DONE** |
| 13 | Explicit written deploy approval | **REQUIRED** |
| 14 | Rollback artefact prepared | **REQUIRED before deploy** |

## Owner actions before READY

1. Fix Clerk FAPI certificate for `clerk.samphone.eu`.  
2. Prove Redis fail-closed env on live workers (read-only process inspect).  
3. Build surgical SHA256 manifest for webapi+myapi.  
4. Init/commit myapi git with approval.  
5. Restore Dec 18 AppDB dump into disposable DB.  
6. Build/sign Android release and MobSF.  
7. Review CSP reports ≥7 days; then promote.  
8. Cloudflare plan with rollback.  
9. Staging IDOR pack.  
10. Written deploy approval.
