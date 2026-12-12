# Database schema (SQLite, schema version 3)

Tables: `categories`, `folders`, `tags`, `experts`, `expert_tags`, `orphan_agents`, `schema_version`.

## v3 changes

- `orphan_agents(id, agent_id, owner_id, error, created_at)` for failed post-create cleanup.
- Unique index `uq_folders_category_name` on `folders(category_id, name)`.

Soft delete: `experts.status='archived'` and `experts.deleted_at` set. Native Agent is never deleted by archive.
