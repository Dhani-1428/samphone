# Remaining Security Findings

**Date:** 2026-12-18 · **No production changes**

## Critical (external / operational)

| ID | Finding | Status |
|----|---------|--------|
| R-C1 | `clerk.samphone.eu` TLS handshake failure; JWKS unreachable on custom domain | **OPEN — launch blocker** |
| R-C2 | Production worker Redis REQUIRE/ALLOW_MEMORY flags not runtime-verified | **OPEN — launch blocker** |

## High

| ID | Finding | Status |
|----|---------|--------|
| R-H1 | Dirty working tree / unversioned myapi → unsafe whole-tree deploy | **OPEN — process** |
| R-H2 | Production binaries may still lack catalogue sticky re-probe / Stage 4B bearer separation until surgical deploy | **OPEN — deploy gate** |

## Medium

| ID | Finding | Status |
|----|---------|--------|
| R-M1 | Clerk `verify_aud` only when `CLERK_JWT_AUDIENCE` set (default off) | **Mitigated locally**; set env after Clerk aud known |
| R-M2 | CSP Report-Only stricter than Enforce — not promoted | **OPEN — soft gate** |
| R-M3 | Cloudflare origin IP allowlist not applied | **OPEN — plan only** |
| R-M4 | JWT in sessionStorage XSS window | **Residual** |
| R-M5 | AdminGate client UX only (API must enforce — verified by suites) | **Accepted with API tests** |
| R-M6 | Android dirty/release tree hygiene | **OPEN** |
| R-M7 | Security Centre UI not built — events foundation only | **Partial** |

## Low / carry

| ID | Finding |
|----|---------|
| R-L1 | myapi checksum manifest drift vs Stage 4D snapshot |
| R-L2 | Non-admin DPD shipment create product risk |
| R-L3 | Public track helpers incomplete |

## Closed in prior sprints (not reopened)

Day 1–2 High set (WP password clobber, health auth, session_security soft-open, Stripe return URL, client_secret leak, cancel auto-refund, site-lock, Android allowBackup, Clerk webhook module) — local tests still green this session.
