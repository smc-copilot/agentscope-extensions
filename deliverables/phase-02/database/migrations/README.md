# Phase-02 migrations

| Version | Change | Source |
| --- | --- | --- |
| 4 | Authz tables (grants, subscriptions, epoch, bindings, audit, outbox) | `authz/schema.sql` via `experts.db.migrate` |
| 5 | `authorization_audit.actor_context` | `storage/migrations/005_actor_context.sql` + SQLite migrate branch |

Enterprise PostgreSQL: apply `storage/postgresql_schema.sql` (includes `actor_context`)
on empty DB; for upgrades run `005_actor_context.sql` equivalent.
