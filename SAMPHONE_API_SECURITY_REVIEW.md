# API Security Review

**Date:** 2026-12-18 · Static + unit evidence · Not a full live IDOR campaign against production

## Surfaces

- `samphone.eu` webapi (`backend/server.py` + routers)  
- `samphone.cloud` myapi (`Downloads/myapi/server.py`)

## Controls observed

| Area | Status |
|------|--------|
| Auth dependencies on sensitive routes | Present (FastAPI Depends / get_current_user) |
| Admin gates | Server-side role checks in suites |
| Session security schema | Fail-closed |
| Stripe webhooks | Signature + idempotency modules |
| Clerk webhooks | Svix module |
| Upload Content-Type | Magic-byte checks (Day 1) |
| Health endpoints | Admin-gated on myapi (Day 1) |
| Security headers middleware | API CSP `default-src 'none'` |

## Customer A → B

Unit/integration coverage exists for ownership on checkout poll / orders in payment suites. **Full production IDOR sweep not executed** (forbidden against real accounts). Staging harness recommended before READY.

## Gaps

- Exhaustive route inventory spreadsheet not regenerated this session — prefer OpenAPI export + auth annotation pass in next hardening sprint.  
- Carrier webhooks: rely on prior remediations; mock tests preferred before live enablement.

## Recommendation

Treat API auth as **CONDITIONALLY** verified (code + unit). Require isolated staging IDOR pack before READY.
