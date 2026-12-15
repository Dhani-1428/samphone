-- Samphone production payment migration — Phase A (additive DDL only)
-- DO NOT RUN until explicit production execution approval.
-- Target: AppDB u552904336_samappdb only (never LIVE).

-- Preconditions (manual / preflight script):
--   * Fresh backup verified
--   * Clean restore gate PASS
--   * stripe_payment_claims has exactly 6 rows (5 cs_, 1 pi_)
--   * Columns below do not already exist

ALTER TABLE stripe_payment_claims
  ADD COLUMN canonical_payment_intent_id VARCHAR(128) NULL,
  ADD COLUMN checkout_session_id VARCHAR(128) NULL,
  ADD COLUMN submitted_payment_id VARCHAR(128) NULL;

ALTER TABLE orders
  ADD COLUMN stripe_checkout_session_id VARCHAR(128) NULL
    AFTER stripe_payment_intent_id;
