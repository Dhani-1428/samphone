-- Post-migration verification (aggregates / existence only — safe to run read-only)
-- Expect: claims=6, cs_pk=0, pi_pk=6, canonical_set=6, cs_join via checkout_session_id = 5

SELECT 'claims_total' AS metric, COUNT(*) AS n FROM stripe_payment_claims
UNION ALL
SELECT 'claims_cs_pk', COUNT(*) FROM stripe_payment_claims WHERE payment_id LIKE 'cs_%'
UNION ALL
SELECT 'claims_pi_pk', COUNT(*) FROM stripe_payment_claims WHERE payment_id LIKE 'pi_%'
UNION ALL
SELECT 'canonical_set', COUNT(*) FROM stripe_payment_claims
  WHERE canonical_payment_intent_id IS NOT NULL AND canonical_payment_intent_id <> ''
UNION ALL
SELECT 'canonical_null', COUNT(*) FROM stripe_payment_claims
  WHERE canonical_payment_intent_id IS NULL OR canonical_payment_intent_id = ''
UNION ALL
SELECT 'orders_total', COUNT(*) FROM orders
UNION ALL
SELECT 'orders_with_pi', COUNT(*) FROM orders
  WHERE stripe_payment_intent_id IS NOT NULL AND stripe_payment_intent_id <> ''
UNION ALL
SELECT 'orders_with_cs_col', COUNT(*) FROM orders
  WHERE stripe_checkout_session_id IS NOT NULL AND stripe_checkout_session_id <> '';

-- Duplicate detectors (must return 0 rows)
SELECT canonical_payment_intent_id, COUNT(*) AS cnt
FROM stripe_payment_claims
WHERE canonical_payment_intent_id IS NOT NULL AND canonical_payment_intent_id <> ''
GROUP BY canonical_payment_intent_id
HAVING COUNT(*) > 1;

SELECT stripe_payment_intent_id, COUNT(*) AS cnt
FROM orders
WHERE stripe_payment_intent_id IS NOT NULL AND stripe_payment_intent_id <> ''
GROUP BY stripe_payment_intent_id
HAVING COUNT(*) > 1;

SELECT stripe_checkout_session_id, COUNT(*) AS cnt
FROM orders
WHERE stripe_checkout_session_id IS NOT NULL AND stripe_checkout_session_id <> ''
GROUP BY stripe_checkout_session_id
HAVING COUNT(*) > 1;

-- Index presence
SHOW INDEX FROM stripe_payment_claims WHERE Key_name = 'uq_stripe_claims_canonical_pi';
SHOW INDEX FROM orders WHERE Key_name IN ('uq_orders_canonical_pi', 'uq_orders_checkout_session');
