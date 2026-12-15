# Samphone security launch status

**NOT READY — CRITICAL ISSUES.** Payment-claim identity is still the raw Checkout Session or PaymentIntent id, and both APIs still run as root. The shared lockout is now on production and was checked on the live ports.

Labels mean: **LOCAL FIXED** (Mac tree), **TESTED IN ISOLATION** (not production), **DEPLOYED**, **VERIFIED IN PRODUCTION**.

## Closed on production

| Control | State |
| --- | --- |
| Admin lockout is checked before the password, with one generic error | VERIFIED IN PRODUCTION |
| Mobile Clerk bootstrap and email enumeration closed | VERIFIED IN PRODUCTION |
| Stock purchase requires an admin | VERIFIED IN PRODUCTION |
| Website Clerk bootstrap stays closed (404) | VERIFIED IN PRODUCTION |
| Mobile WooCommerce order webhook fail-closed + secret set | VERIFIED IN PRODUCTION (`20261215165533`) |

Backups for that deploy: `/var/www/myapi/.security-backups/live-auth-20261215160438/` and `/var/www/samphone-main/.security-backups/live-auth-20261215160438/`. Woo webhook backup: `/var/www/myapi/.security-backups/woo-failclosed-20261215165533/`.

## Phase 2 — shared lockout

**DEPLOYED and VERIFIED IN PRODUCTION** at 16:40 UTC. Stamp `20261215164012`.

Auth counts use `samphone:authlock:` with a hashed identity, a 5-failure / 900-second lock, and atomic `INCR`. Guest login no longer clears the counter first. Clerk sync no longer selects an inbox from the caller-supplied email. The three earlier authentication fixes are still in the same files. JWT revocation and webhook helpers were kept in both `security_hardening.py` files.

Isolated Redis, before the install, was local database 13 (Darwin). Production Redis was not written until this approved restart.

Live checks after restart, using only `@example.com` probes:

| Check | Result |
| --- | --- |
| Five mixed-case mobile logins, then a sixth | 400 five times, then 429. Redis count 5, TTL about 900 seconds |
| Four mobile admin failures, then the website admin route | Fifth attempt 400, sixth 429. Same shared counter |
| Redis keys under `samphone:authlock:` | 4 keys, none contained `@` |
| Unauthenticated stock purchase on both ports | 401 |
| Mobile Clerk bootstrap / email status | 403 and 404 |
| Website Clerk bootstrap | 404 |
| Health on ports 8000 and 8006 | `ok` true. Website health also reported Redis ok |

Rollback copies:

- `/var/www/samphone-main/.security-backups/shared-lockout-20261215164012/`
- `/var/www/myapi/.security-backups/shared-lockout-20261215164012/`

Rollback is those four files copied back over `server.py` and `security_hardening.py`, then a restart of `myapi.service` and `samphone-webapi.service`. The earlier three-fix backup `live-auth-20261215160438` is still in place and was not overwritten.

A missing `jobs.alert_emails` import is logged when the mobile API starts. That import was already in the previous `server.py`. The process still finished startup and served health.

## Still blocking launch

| Issue | State |
| --- | --- |
| Claim primary key is the raw `cs_` or `pi_` id. Five historical `cs_` claims are still present. No canonical column. | Open. Phase 1J rehearsal was on a scratch database only. No production migration. |
| Both API services run as root | Open. Needs a separate VPS approval. |
| Nginx still allows TLS 1.0 and 1.1 | Open. No config change made. |
| Newest AppDB dump is 7 December. No restore drill in this pass. No separate LIVE database dump found. | Open. |
| Shared lockout | Deployed and verified on the live ports. |
| Android release artifact | Not re-audited in this pass. |

CSP is sent both as an enforced header and as Report-Only. It was not tightened.

## Next production change, when approved

Payment-claim migration, Nginx TLS, and the service user are still separate approvals. Do not combine them.
