-- Stage 3 VAT / NIF / VIES (additive). Safe to re-run; ignore duplicate column/index errors.
-- Staging / disposable DB only until production packaging is approved.

ALTER TABLE users ADD COLUMN vat_normalized VARCHAR(32) NULL;
ALTER TABLE users ADD COLUMN vat_verification_status VARCHAR(32) NULL;
ALTER TABLE users ADD COLUMN vat_verified_at DATETIME NULL;
ALTER TABLE users ADD COLUMN vat_vies_name VARCHAR(255) NULL;
ALTER TABLE users ADD COLUMN vat_vies_address TEXT NULL;
ALTER TABLE users ADD INDEX idx_users_vat_normalized (vat_normalized);

CREATE TABLE IF NOT EXISTS vat_verification_events (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  user_id VARCHAR(36) NULL,
  vat_normalized VARCHAR(32) NULL,
  event_type VARCHAR(64) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT '',
  detail VARCHAR(255) NOT NULL DEFAULT '',
  source VARCHAR(32) NOT NULL DEFAULT 'system',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_vat_events_user (user_id, created_at),
  INDEX idx_vat_events_vat (vat_normalized, created_at)
);
