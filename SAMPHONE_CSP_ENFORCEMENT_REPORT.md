# CSP Enforcement Report

**Date:** 2026-12-18 · Live header fetch of `https://samphone.eu/`

## Live status

| Header | Present |
|--------|---------|
| `Content-Security-Policy` (enforced) | **Yes** — includes Clerk/Stripe/reCAPTCHA; broad `img-src https:` / `connect-src https: wss:` |
| `Content-Security-Policy-Report-Only` | **Yes** — **stricter** (`report-uri /csp-report`; narrower connect/img) |
| HSTS / XFO / nosniff | **Yes** |

API middleware (`security_hardening.py`): `default-src 'none'; frame-ancestors 'none'`.

## Staged plan (no prod flip this mission)

1. Collect ≥7 days of `/csp-report` (or Report-To) — **not verified this session**.  
2. Diff genuine Clerk/Stripe needs vs noise.  
3. Promote Report-Only allowlists into Enforce only after clean window.  
4. Keep `'unsafe-inline'` until non-inline Clerk/Stripe path proven.  
5. Rollback: restore previous Nginx/header snippet.

## XSS defenses

Prior remediations: protocol-relative hrefs blocked; DOMPurify paths; site-lock env-only. Residual: `dangerouslySetInnerHTML` after sanitizer; JWT in sessionStorage.

## Verdict

CSP **present and dual-mode**. **Not** ready to claim “stricter CSP enforced.” Soft launch gate.
