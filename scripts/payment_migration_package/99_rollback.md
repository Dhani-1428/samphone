# Rollback plan — production Stripe claim migration

**Do not invent ad-hoc deletes.** Prefer restore from the verified fresh backup.

## Immediate stop conditions

Abort and do not continue to unique indexes / app cutover if any of:

- Claim count ≠ 6 mid-migration
- Order count changes unexpectedly
- A Phase B row transaction fails
- Stripe re-retrieve shows refunded / unpaid / PI mismatch
- Unique index creation hits duplicate key

## Rollback tiers

### Tier 0 — before any DDL

No DB change. Discard the execution window.

### Tier 1 — after Phase A only (columns added, no PK rewrite)

Safe reverse (if columns unused by app):

```sql
ALTER TABLE stripe_payment_claims
  DROP COLUMN canonical_payment_intent_id,
  DROP COLUMN checkout_session_id,
  DROP COLUMN submitted_payment_id;

ALTER TABLE orders
  DROP COLUMN stripe_checkout_session_id;
```

Only if application code was **not** deployed to depend on these columns.

### Tier 2 — after Phase B (cs_ PK → pi_ PK rewrite)

Row-level undo is error-prone. **Preferred:** restore AppDB from  
`/root/samphone-db-backups/appdb-u552904336_samappdb-20261215T172342Z.sql.gz`  
using the documented Wordfence binary schema-only filter into a staging validation, then Hostinger-approved production restore procedure.

Do **not** attempt to recreate `cs_` PKs from memory.

### Tier 3 — after unique indexes

```sql
DROP INDEX uq_stripe_claims_canonical_pi ON stripe_payment_claims;
DROP INDEX uq_orders_canonical_pi ON orders;
DROP INDEX uq_orders_checkout_session ON orders;
```

Then apply Tier 1 or Tier 2 as appropriate.

## Application

If Phase 1K application cutover was deployed in the same window, roll back those binaries to the pre-cutover backup **before** or **with** DB restore so the app does not claim by `pi_` against a still-`cs_` schema (or the reverse).
