# Clerk TLS Remediation Report

**Date:** 2026-12-18 · Read-only probes · **Launch blocker**

## Current evidence

| Probe | Result |
|-------|--------|
| `clerk.samphone.eu:443` TLS | **FAIL** — `SSLV3_ALERT_HANDSHAKE_FAILURE` (no usable peer cert) |
| `https://clerk.samphone.eu/.well-known/jwks.json` | Unreachable (TLS) |
| `positive-perch-42.clerk.accounts.dev/.well-known/jwks.json` | **HTTP 200** |
| Application | Must not disable cert validation; must not silently switch issuer |

## Likely root cause (unchanged)

Custom Clerk Frontend API hostname certificate not provisioned/active (Cloudflare for SaaS / Clerk Dashboard), not an application code bug.

## Required owner actions (Clerk Dashboard / DNS — needs approval)

1. Clerk Dashboard → **Domains** → `clerk.samphone.eu` (Frontend API).  
2. Ensure DNS CNAME matches Clerk’s required target (proxied/orange-cloud only if Clerk docs require).  
3. Complete **SSL certificate** provisioning for the FAPI hostname; wait until Active.  
4. Verify from an external host:  
   `openssl s_client -connect clerk.samphone.eu:443 -servername clerk.samphone.eu`  
   and JWKS HTTP 200.  
5. Confirm app `CLERK_JWT_ISSUER` / publishable key still target the **custom** domain once healthy.  
6. Optional after aud known: set `CLERK_JWT_AUDIENCE` on both APIs (code ready).

## Forbidden workarounds

- Pointing production issuer solely at `accounts.dev` to bypass broken custom domain.  
- `verify=False` / custom SSL context that skips hostname checks.  
- Shipping a second untrusted JWKS host without architecture approval.

## Exit criteria

Custom-domain JWKS reachable over valid TLS **and** application issuer config matches that domain **and** regression suite still green.
