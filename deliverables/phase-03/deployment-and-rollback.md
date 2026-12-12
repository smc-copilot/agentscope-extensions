# Deployment and rollback — Phase 03

## Enable

1. Deploy Extension **0.7.0** with DB migrate to schema **v7** (automatic on API start for SQLite).
2. Set `ASEXT_EXTENSION_BASE_URL` to the URL AgentScope workspaces can reach for MCP proxy links.
3. Configure `ASEXT_CRED_*` for MCP upstream auth refs (never commit values).
4. Activate resource plan per expert after validate in Console.

## Rollback

1. Revert application image to **0.6.0** if needed — v7 tables are additive; old binary ignores them.
2. Activate previous resource plan revision (re-save draft from prior digest if retained).
3. Stop activating broken revisions; existing sessions keep locked assembly revision per FR-03-02.
4. Revoked access still enforced via Phase 2 authz regardless of assembly state.

## PostgreSQL

Apply DDL from `storage/postgresql_schema.sql` (resource_* section) or note in `storage/migrations/007_resources.sql`.