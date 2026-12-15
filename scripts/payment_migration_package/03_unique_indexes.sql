-- Samphone production payment migration — unique indexes
-- DO NOT RUN until Phase B rewrite completed and preflight shows:
--   * 0 remaining cs_ claim PKs
--   * 0 NULL canonical_payment_intent_id on claims
--   * 0 duplicate canonical PI / order PI / order CS values

CREATE UNIQUE INDEX uq_stripe_claims_canonical_pi
  ON stripe_payment_claims (canonical_payment_intent_id);

CREATE UNIQUE INDEX uq_orders_canonical_pi
  ON orders (stripe_payment_intent_id);

CREATE UNIQUE INDEX uq_orders_checkout_session
  ON orders (stripe_checkout_session_id);
