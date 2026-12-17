-- Stage 3 VAT rollback (disposable / staging only).
-- Drops Stage 3 objects only. Leaves Stage 2 / 2B auth columns untouched.

DROP TABLE IF EXISTS vat_verification_events;

ALTER TABLE users DROP INDEX idx_users_vat_normalized;
ALTER TABLE users DROP COLUMN vat_vies_address;
ALTER TABLE users DROP COLUMN vat_vies_name;
ALTER TABLE users DROP COLUMN vat_verified_at;
ALTER TABLE users DROP COLUMN vat_verification_status;
ALTER TABLE users DROP COLUMN vat_normalized;
