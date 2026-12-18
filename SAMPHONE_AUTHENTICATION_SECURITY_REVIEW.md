# Authentication Security Review

**Date:** 2026-12-18 · Local + read-only live probes · No prod changes

## Scope

Webapi (`samphone-main/backend`) and myapi (`Downloads/myapi`): JWT, Clerk, MFA, logout/revocation, registration/reset/OTP.

## JWT (app HS256)

| Control | Evidence |
|---------|----------|
| Algorithm | App path HS256 via `jwt_session`; RS256+kid rejected on bearer without Clerk path |
| Signature | Required (`decode_access_token`) |
| Exp | Enforced on auth paths; logout decode may skip exp to revoke expired |
| Revocation | `assert_token_not_revoked` / jti + user revoke |
| Cross-service | Shared Redis revoke intended; **prod REQUIRE flags unverified** |

Tests: `test_clerk_auth_recovery.py`, Stage 4 / 4B / 4D suites.

## Clerk

| Control | Evidence |
|---------|----------|
| RS256 + kid only on Clerk verify | `_verify_clerk_session_token` |
| Multi-host JWKS + cache + fail-closed | `_fetch_clerk_jwks` + recovery tests |
| Issuer candidates | `_clerk_issuer_candidates` |
| Audience | **Now** enforced when `CLERK_JWT_AUDIENCE` set (webapi + myapi) |
| Custom domain TLS | **FAIL** live — see Clerk TLS report |
| Webhooks | `clerk_webhooks.py` Svix verify (Day 2) |
| Identity linking | Stage 2B tests; permanent Clerk ID binding |

**Do not** switch primary issuer to accounts.dev as a TLS workaround.

## MFA / Redis-backed challenges

| Control | Evidence |
|---------|----------|
| Admin MFA paths | Stage 4D tests |
| Fail-closed without Redis when REQUIRE | `test_shared_redis_required_flags_fail_closed_without_redis` |
| Recovery codes | Hashed single-use (prior remediations) |

## Logout

App jti + user session revoke; optional Clerk sid revoke; security event emit on webapi logout.

## Residual risks

- Live custom-domain JWKS unreachable.  
- `verify_aud` off until env configured.  
- Prod Redis fail-closed not runtime-proven.

## Follow-up hardening (post-baseline)

Frontend `revokeApiSession` now sends `clerk_token` when a Clerk session is registered via `ClerkCloudBridge`, so logout can revoke Clerk sid without relying solely on the Redis email→sid map.
