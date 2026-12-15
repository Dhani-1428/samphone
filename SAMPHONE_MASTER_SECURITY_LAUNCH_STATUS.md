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
| Mobile `jobs.alert_emails` background loop import/runtime | VERIFIED IN PRODUCTION (`20261215170717`) — auth files untouched |

Backups: `/var/www/myapi/.security-backups/live-auth-20261215160438/`, `/var/www/samphone-main/.security-backups/live-auth-20261215160438/`, shared-lockout `20261215164012`, Woo `woo-failclosed-20261215165533`, alert-job `jobs-alert-emails-20261215170631` + `jobs-alert-emails-datastore-20261215170717`.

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
| Phase 1J concurrent same-canonical-PI claim (12 threads) | **PASS** re-check 2026-12-15 on `scratch_samphone_1j_rehearsal`: 1 winner / 11×1062; baseline **6** claims preserved; control `scratch_samphone_1i_20261214` still **5** `cs_` / **1** `pi_`. |
| Phase 1I restore mechanics | PASS on payment/order/stock gates with Wordfence `--force` noise — not a clean signed recovery drill; fresh live backup still required before prod DDL. |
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

Prove **payment and stock integrity** — not features. Do not launch.

1. ~~**Fresh AppDB backup + clean restore drill**~~ → **PASS** (2026-12-15). Production payment package prepared; execution **not** approved.
2. **Production PaymentIntent migration** — package ready (`SAMPHONE_PRODUCTION_PAYMENT_MIGRATION_PACKAGE.md`); awaits separate explicit approval.
2. **Canonical PaymentIntent migration** on an approved window only: preserve all six claims; reconcile the five historical `cs_` rows to their PaymentIntents (no deletes, no blind rewrite); then unique-index + deploy the local resolve/claim cutover.
3. Durable WooCommerce stock idempotency.
4. Move both APIs off root.
5. Harden TLS.

Isolated proof already in hand: the same canonical `pi_` cannot be claimed twice under 12 concurrent inserts on the Phase 1J scratch database.

CSP is sent both as an enforced header and as Report-Only. It was not tightened. Android release artifact was not re-audited in this pass.
