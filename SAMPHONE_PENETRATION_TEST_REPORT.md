# Penetration Test Report (Independent Adversarial Review)

**Date:** 2026-12-18  
**Scope:** Local/unit adversarial tests + limited external TLS/header probes  
**Not claimed:** Full network penetration of production, customer-account IDOR campaign, or ZAP authenticated crawl of live systems.

## Methodology

1. Re-run auth/JWT/Clerk/MFA/Redis fail-closed suites (bypass attempts encoded as unit tests).  
2. Payment webhook replay / ordering attacks via `test_phase2_payment_integrity.py`.  
3. External probe: Clerk custom-domain TLS, JWKS hosts, storefront CSP headers.  
4. Review trust boundaries: app JWT vs Clerk RS256; memory fallback vs REQUIRE Redis; frontend filters vs API auth.

## Attempted bypasses (local)

| Attack | Result |
|--------|--------|
| RS256 bearer on app path without JWKS | Rejected |
| Invalid/tampered app JWT | Rejected without Clerk fallback |
| JWKS all hosts fail, empty cache | Fail closed |
| MFA/revoke with REQUIRE Redis and no Redis | Fail closed |
| Duplicate Stripe webhook | Idempotent skip |
| Out-of-order payment succeeded after refund | Does not unrefund |
| Cancel order → auto refund | Blocked (Day 2) |
| Clerk custom domain as issuer without TLS | **Infrastructure broken** (external) |

## Trust-boundary notes

- Frontend AdminGate is not authorization.  
- Catalogue `require_image` is not auth.  
- Dirty-tree deploy is an integrity attack against yourself — refuse.

## Findings to escalate

1. Clerk TLS outage → auth UX / JWKS path risk for custom issuer.  
2. Unverified production Redis REQUIRE → potential fail-open if misconfigured.  
3. Release integrity / myapi unversioned.

## Honesty statement

This is an **adversarial verification pass**, not a certified third-party pentest. Schedule OWASP ZAP + authenticated IDOR pack on **isolated staging** before READY.
