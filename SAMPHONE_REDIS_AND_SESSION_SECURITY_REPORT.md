# Redis and Session Security Report

**Date:** 2026-12-18 · No production Redis access or flush

## Code controls (local)

| Area | Module / env | Behaviour |
|------|--------------|-----------|
| JWT revoke | `JWT_REVOKE_REQUIRE_REDIS` / `JWT_REVOKE_ALLOW_MEMORY` | Fail closed when require=1 and memory=0 |
| MFA | `MFA_REQUIRE_REDIS` / `MFA_ALLOW_MEMORY` | Same |
| Password reset | `PASSWORD_RESET_REQUIRE_REDIS` | Startup abort if pepper/redis weak in prod paths |
| Email verify | `EMAIL_VERIFY_*` | Documented in `.env.example` |
| Clerk link | `CLERK_LINK_*` | Optional |
| Session schema | `session_security.py` | Fail closed if schema unverified |

Local tests use `*_ALLOW_MEMORY=1`. Staging/prod **must** invert.

## Shared state (webapi ↔ myapi)

Intended: same Redis URL + key namespaces for revoke/MFA/OTP.  
**Not verified this mission:** running systemd Environment on VPS workers.

## Failure tests (local)

Covered by Stage 4D: Redis unavailable with REQUIRE → fail closed.  
Not run against production Redis.

## Operator checklist (approval required to apply)

1. Confirm both services: `ENVIRONMENT=production`.  
2. Set `JWT_REVOKE_REQUIRE_REDIS=1`, `JWT_REVOKE_ALLOW_MEMORY=0` (and MFA/password/email equivalents).  
3. Confirm Redis AUTH + network restriction.  
4. Restart **only after** explicit deploy approval.  
5. Smoke: login, MFA, logout, second worker still revoked.
