-- Additive PostgreSQL migration for email/password authentication.
-- Back up the database before applying this migration.
-- Existing evaluation-token users remain valid because both columns are nullable.

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS email VARCHAR(255);

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email
    ON users (email);
