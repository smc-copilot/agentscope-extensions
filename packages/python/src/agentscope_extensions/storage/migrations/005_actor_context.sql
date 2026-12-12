-- Schema version 5: distinguish Admin Actor vs Runtime Employee in audit.
-- SQLite upgrades apply via experts.db.migrate(); PostgreSQL apply manually.

ALTER TABLE authorization_audit
    ADD COLUMN IF NOT EXISTS actor_context TEXT NOT NULL DEFAULT 'unknown';
