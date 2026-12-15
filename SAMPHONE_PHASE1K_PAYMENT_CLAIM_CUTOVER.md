# Samphone Phase 1K — Payment claim application cutover (local)

**Scope:** Mac trees only. **No production deploy. No production DDL.**

## Goal

Every paid order claim uses the canonical Stripe PaymentIntent (`pi_`). A Checkout Session id may be stored for audit, never as the claim primary key.

## Why this is separate from Phase 1J

Phase 1J proved additive columns, historical rewrite, and unique indexes on a scratch database. Production still has:

- 6 claims (5 `cs_`, 1 `pi_`)
- No `canonical_payment_intent_id` / `checkout_session_id` columns
- Website claims the submitted string; mobile does not claim before stock

Application cutover without rewriting those five `cs_` rows is unsafe to deploy: resolving `cs_` → `pi_` would allow a second claim row for the same payment.

## Local changes in this pass

| Area | Change |
| --- | --- |
| `backend/server.py` / `myapi/server.py` `create_order` | `resolve_canonical_payment` with owner email + user id; reserve by `pi_` only |
| `app_db.reserve_stripe_payment` | Reject non-`pi_` ids |
| `data_store` | Expose reserve / mark helpers on both APIs |
| Order payload | `stripe_payment_intent_id = pi_`, `stripe_checkout_session_id = cs_` when known |

## Explicitly not done

- Production file sync or service restart
- AppDB / catalog DDL
- Historical `cs_` → `pi_` rewrite on live data
- Unique indexes on live claims or orders
- Woo durable stock ledger
- Mac Phase 1B “order row is the only claim” schema install

## Required before production

1. Fresh AppDB backup + documented restore drill (Phase 1I completion).
2. Approved Phase 1J-style migration on production (additive columns → per-row rewrite → unique indexes).
3. Then deploy this application cutover (both APIs), with backups of `server.py` / `app_db.py` / `data_store.py`.
4. Live probes: unsigned duplicate `cs_` + matching `pi_` → single claim; second attempt → 409; refunded PI rejected.

## Verdict

**LOCAL FIXED (cutover code). NOT DEPLOYED. NOT LAUNCH-READY.**
