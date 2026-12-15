# Samphone security launch status

**NOT READY — CRITICAL ISSUES.** Payment-claim identity is still the raw Checkout Session or PaymentIntent id, both APIs run as root, and the shared lockout patch is tested but not deployed.

Labels mean: **LOCAL FIXED** (Mac tree), **TESTED IN ISOLATION** (not production), **DEPLOYED**, **VERIFIED IN PRODUCTION**.

## Closed on production

| Control | State |
| --- | --- |
| Admin lockout is checked before the password, with one generic error | VERIFIED IN PRODUCTION |
| Mobile Clerk bootstrap and email enumeration closed | VERIFIED IN PRODUCTION |
| Stock purchase requires an admin | VERIFIED IN PRODUCTION |
| Website Clerk bootstrap stays closed (404) | VERIFIED IN PRODUCTION |

Backups for that deploy: `/var/www/myapi/.security-backups/live-auth-20261215160438/` and `/var/www/samphone-main/.security-backups/live-auth-20261215160438/`.

## Phase 2 — shared lockout

**TESTED IN ISOLATION. Not deployed.**

The live counter is split by API namespace and falls back to each worker if Redis errors. Guest login still clears it first.

A patch was built on copies of the current live files, not by copying the Mac trees over production. It keeps the three fixes above. Auth counts move to `samphone:authlock:` with a hashed identity, a 5-failure / 900-second lock, atomic `INCR`, and HTTP 503 when Redis is required and down. Guest login no longer clears the counter first. New signups are capped per address. Clerk sync no longer selects an inbox from the caller-supplied email.

Isolated Redis was local database 13 on this Mac (Darwin, 127.0.0.1:6379), prefix `samphone:authlock:p2launch:`. Production Redis was not written.

| Check | Result |
| --- | --- |
| Five failures on one copy lock the other copy, including `Admin@Example.com` | Pass, then clear allows again |
| 20 concurrent failures from both copies | Count was 20, then 429 |
| Redis port 6399 | Backend `unavailable`, write returned 503 |
| Port restored | Backend `redis`, write and clear succeeded |
| Signup cap of 2 | Third attempt from the same address returned 429 on the other copy |
| Redis key names | No `@` in the keys |

The copies compile. Live `security_hardening.py` on both APIs still has zero mentions of `lockout_backend`. Pending files, not installed:

- `/tmp/samphone-phase2-proposed/web/server.py`
- `/tmp/samphone-phase2-proposed/web/security_hardening.py`
- `/tmp/samphone-phase2-proposed/mobile/server.py`
- `/tmp/samphone-phase2-proposed/mobile/security_hardening.py`

Approval is required before backup, install, or restart. After approval the rollback is those four live files restored from a new backup directory and the two services restarted. Health checks stay `GET /api/health` on ports 8000 and 8006.

## Still blocking launch

| Issue | State |
| --- | --- |
| Claim primary key is the raw `cs_` or `pi_` id. Five historical `cs_` claims are still present. No canonical column. | Open. Phase 1J rehearsal was on a scratch database only. No production migration. |
| Both API services run as root | Open. Needs a separate VPS approval. |
| Nginx still allows TLS 1.0 and 1.1 | Open. No config change made. |
| Newest AppDB dump is 7 December. No restore drill in this pass. No separate LIVE database dump found. | Open. |
| Mobile WooCommerce webhook still exists and checks a signature only when a secret is present | Open. The website receiver remains the verified one. No second receiver was added. |
| Shared lockout | Tested in isolation, not deployed. |
| Android release artifact | Not re-audited in this pass. |

CSP is sent both as an enforced header and as Report-Only. It was not tightened.

## Next production change, when approved

Install only the four Phase 2 files above, then restart `myapi.service` and `samphone-webapi.service`. Do not combine that with payment SQL, Nginx, or the service user.
