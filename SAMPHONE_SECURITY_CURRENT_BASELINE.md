# Samphone production security baseline

Read-only check on 15 December 2026, after the three authentication fixes. No secrets, customer rows, or payment identifiers are included. Live files were not edited for this check.

## Services

| Service | State | User | Bind | Workers | Last start |
| --- | --- | --- | --- | --- | --- |
| `myapi.service` | active | root | 127.0.0.1:8000 | 1 | 16:08:59 UTC |
| `samphone-webapi.service` | active | root | 127.0.0.1:8006 | 2 | 16:09:00 UTC |

Both were restarted at 16:04 UTC for the authentication deploy, then systemd started them again at 16:08–16:09 UTC. The deployed authentication markers were still in the files after that second start. Nothing is listening on 3306. Public listeners are 22, 80, and 443. Redis is 127.0.0.1:6379 and `[::1]:6379`. A CSP report listener is on 127.0.0.1:8017.

## Authentication fixes already in production

Status: **DEPLOYED** and **VERIFIED IN PRODUCTION** at 16:04 UTC, and the source markers were still present on this pass.

- Admin login checks the lock before the password and uses one generic error. The mobile API no longer returns the admin address.
- Mobile Clerk bootstrap calls `reject_public_clerk_bootstrap` and does not call Clerk. Email status returns 404. The website bootstrap route still returns 404.
- Both stock-purchase handlers require an admin. Unauthenticated calls returned 401 on both ports during the deploy check.

Shared lockout, installed at 16:40 UTC from the isolated patch and checked on the live ports:

- Auth counters use `samphone:authlock:` and a hash of the identity. A live scan showed no `@` in those keys.
- Five wrong passwords on the mobile API locked the same identity. Four admin failures on the mobile API plus one on the website locked the sixth attempt on the website.
- Guest login no longer deletes the counter before the password check.
- If Redis is required and down, the new code returns 503. That path was proven on isolated Redis, not by stopping production Redis.

Both services have `REDIS_ENABLED=1`, host `127.0.0.1`, port 6379, database 0. Redis has no password. It is bound to loopback and protected mode is on.

## TLS, headers, firewall

`/etc/nginx/nginx.conf` still allows TLSv1, TLSv1.1, TLSv1.2, and TLSv1.3. The Samphone site file does not override `ssl_protocols`.

The site sends `Content-Security-Policy` and `Content-Security-Policy-Report-Only` together, plus HSTS, `X-Frame-Options: DENY`, nosniff, and a permissions policy on the storefront responses. CSP was not switched to a stricter enforced policy.

UFW allows 22, 80, and 443 from anywhere, IPv4 and IPv6.

## Data

`stripe_payment_claims` columns are `payment_id`, `user_id`, `status`, `order_id`, `created_at`, `updated_at`. `payment_id` is the primary key. There is no canonical PaymentIntent column. Live counts: 6 claims, 5 starting with `cs_`, 1 starting with `pi_`. No claim was modified.

The newest AppDB dump on the server is `appdb-u552904336_samappdb-20261207T190025Z.sql.gz` (7 December). No restore drill was run in this pass. No separate LIVE database dump was found in that backup directory.

The website WooCommerce webhook requires a configured secret and checks the signature. The mobile API still has its own webhook function, and it checks the signature only when a secret is set. A second receiver was not added.

## Not retested in this pass

Android release build, admin MFA, and a full OTP timing measurement were not repeated. Earlier reports still stand for those items.
