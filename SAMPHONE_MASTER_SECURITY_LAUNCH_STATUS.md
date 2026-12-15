# Samphone security launch status

**NOT READY — CRITICAL ISSUES.** Payment and stock integrity are still the launch gate. Shared lockout and the mobile Woo webhook signature gate are closed on production.

Labels mean: **LOCAL FIXED** (Mac tree), **TESTED IN ISOLATION** (not production), **DEPLOYED**, **VERIFIED IN PRODUCTION**.

## Closed on production

| Control | State |
| --- | --- |
| Admin lockout is checked before the password, with one generic error | VERIFIED IN PRODUCTION |
| Mobile Clerk bootstrap and email enumeration closed | VERIFIED IN PRODUCTION |
| Stock purchase requires an admin | VERIFIED IN PRODUCTION |
| Website Clerk bootstrap stays closed (404) | VERIFIED IN PRODUCTION |
| Shared authentication lockout (`samphone:authlock:`) | VERIFIED IN PRODUCTION (`20261215164012`) |
| Mobile WooCommerce order webhook fail-closed + secret set | VERIFIED IN PRODUCTION (`20261215165533`) |

Backups: `/var/www/myapi/.security-backups/live-auth-20261215160438/`, `/var/www/samphone-main/.security-backups/live-auth-20261215160438/`, shared-lockout `20261215164012`, Woo `woo-failclosed-20261215165533`.

## Remaining launch blockers (recommended order)

| Priority | Issue | Required work | Gate |
| --- | --- | --- | --- |
| 1 Critical | Raw `cs_` / `pi_` payment claims | Canonical PaymentIntent uniqueness + safe migration | Explicit prod approval. No DDL until restore + migration rehearsals are green. |
| 2 Critical | Woo stock idempotency | Durable schema, atomic processing, duplicate-event tests | Separate approval after payment path is settled. |
| 3 Critical | APIs running as root | Dedicated service users and permissions | Separate VPS approval. |
| 4 High | TLS 1.0 / 1.1 enabled | Restrict Nginx to TLS 1.2 / 1.3 | Separate Nginx approval. |
| 5 Critical | Backup / restore | Successful, documented recovery drill | Blocks production payment/stock DDL. |

Do **not** combine these into one change window.

## Payment integrity — current evidence

### Live AppDB (read-only, 2026-12-15)

| Check | Result |
| --- | --- |
| `stripe_payment_claims` columns | `payment_id`, `user_id`, `status`, `order_id`, `created_at`, `updated_at` only |
| Claim counts | **6** total — **5** `cs_`, **1** `pi_` |
| Canonical / checkout columns on claims | **Absent** |
| `orders.stripe_checkout_session_id` | **Absent** |
| Unique on canonical PI | **Absent** (non-unique `idx_orders_stripe_pi` only) |
| Production website create path | Still verifies then reserves the **submitted** string (live code not cut over) |
| Production mobile create path | Verifies payment; **no** `reserve_stripe_payment` claim before stock |

### Isolated rehearsals

| Item | State |
| --- | --- |
| Phase 1J schema + rewrite + uniqueness on scratch MariaDB | **PASS** (2026-12-14). Control DB unchanged. |
| Phase 1I restore mechanics | Partial — not a clean signed recovery drill |
| Mac Phase 1B “claim only via order unique PI” deploy | **Frozen** — do not install as-is over live `stripe_payment_claims` |

### Local application cutover (this pass — NOT deployed)

Website and mobile Mac trees now resolve Checkout Session → PaymentIntent before claim:

- `resolve_canonical_payment(..., owner_email=, owner_user_id=)`
- Reject when resolution fails or refunded
- `reserve_stripe_payment` accepts **only** `pi_`
- Order payload stores canonical `pi_` and optional `cs_` beside it

**Deploy gate:** do not push this cutover to production until the five historical `cs_` claim rows are rewritten to canonical `pi_` (or an equivalent dual-key guard is proven). Otherwise a retry that resolves `cs_` → `pi_` can insert a second claim PK for the same payment.

## Phase 2 — shared lockout

**DEPLOYED and VERIFIED IN PRODUCTION** at 16:40 UTC. Stamp `20261215164012`.

Auth counts use `samphone:authlock:` with a hashed identity, a 5-failure / 900-second lock, and atomic `INCR`. Live re-check after the Woo fix still showed hashed keys and healthy APIs on ports 8000 and 8006.

## Next milestone

Prove **payment and stock integrity** — not features.

1. Finish Stripe canonical payment claims (local cutover already started; prod migration + historical rewrite need approval and a green restore drill).
2. Durable WooCommerce stock idempotency.
3. Move both APIs off root.
4. Harden TLS.
5. Complete and verify the backup/restore drill (also a hard gate for steps 1–2 DDL).

CSP is sent both as an enforced header and as Report-Only. It was not tightened. Android release artifact was not re-audited in this pass.
