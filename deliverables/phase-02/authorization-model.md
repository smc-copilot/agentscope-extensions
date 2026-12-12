# Authorization model (frozen)

Source of truth: `docs/phase-2/decision-matrix.md` (2026-12-12).

## Principals and roles

Roles are carried on the trusted `Principal` (`subject`, `roles`, optional `dept_id`). Server-side `role_binding` can augment forwarded roles when org tables are seeded.

| Role | Purpose |
| --- | --- |
| `platform_admin` | Global governance |
| `expert_developer` | Phase 1 expert CRUD (no approver rights) |
| `expert_admin` | Scoped expert governance |
| `department_admin` | Dept-scoped approve/grant/audit |
| `expert_owner` | Own-expert metadata; subscription suggest only |
| `employee` | Self-service subscription request; invoke via grant |
| `auditor` | Read audit / history |

## Permissions

| Permission | Use |
| --- | --- |
| `expert:discover` | Visible in catalog; may request subscription |
| `expert:invoke` | Create/continue protected session |
| `expert:manage` | Expert metadata (never via subscription grant) |
| `expert:admin` | Grant/revoke governance |

Subscription approval may grant only `expert:discover` and `expert:invoke`.

## Conflict resolution (order)

1. Default **DENY**.
2. Explicit **DENY** grant beats any ALLOW.
3. **Revoke barrier** blocks other ALLOW sources until a new explicit grant.
4. Natural expiry removes only that grant row.
5. Restore = new `grant_id` / version; never reuse old session epoch.
6. Public expert visibility defaults **off**.

## Runtime outcomes

`AuthzService` returns structured decisions consumed by routes and session binding.  
`INDETERMINATE` or Redis epoch mismatch when Redis is configured → session continuation **denied** (fail-closed).

## Storage

- **SQLite** (default): authz tables applied at schema **v4** migration (`experts/db.py` + `authz/schema.sql`).
- **PostgreSQL**: `storage/postgresql_schema.sql` — not wired as default runtime in 0.5.0.