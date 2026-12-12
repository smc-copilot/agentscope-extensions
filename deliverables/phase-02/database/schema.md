# Database schema — Phase 02

## SQLite (runtime default)

| Component | Location |
| --- | --- |
| Expert + taxonomy base | `packages/python/.../experts/schema.sql` |
| Authz extension | `packages/python/.../authz/schema.sql` |
| Migration orchestration | `packages/python/.../experts/db.py` (`SCHEMA_VERSION = 4`) |

### Version history

| Version | Change |
| --- | --- |
| 1 | Initial experts/taxonomy |
| 2 | `experts.deleted_at` soft archive |
| 3 | `orphan_agents`, `uq_folders_category_name` |
| **4** | All Phase 2 authz tables (see below) |

### Authz tables (v4)

`employee_identity`, `department`, `role_binding`, `expert_grant`, `subscription_request`, `approval_record`, `auth_subject_version`, `auth_expert_version`, `session_binding`, `workspace_binding`, `authorization_audit`, `outbox_event`, `revoke_barrier`.

Fresh install: base `schema.sql` + migration ensures v4 authz script applied once.

## PostgreSQL (enterprise reference)

Canonical DDL: `packages/python/src/agentscope_extensions/storage/postgresql_schema.sql`

- Mirrors SQLite authz model with `TIMESTAMPTZ` / `JSONB`.
- Includes Phase 1 expert tables for single-database deployments.
- **Not** selected automatically in 0.5.0 (`ASEXT_STORAGE_BACKEND=sqlite` default; `postgresql` path reserved).

## Migrations note

No Flyway/Alembic wiring in repo yet. Operators should:

1. **SQLite**: start app — `migrate()` runs on connection open.
2. **PostgreSQL**: apply `postgresql_schema.sql` via your tool; set `ASEXT_DATABASE_URL` when driver integration is enabled in a future release.

Do not mix production AgentScope volumes with Phase 02 harness compose (`tests/integration/phase02/compose.yaml`).