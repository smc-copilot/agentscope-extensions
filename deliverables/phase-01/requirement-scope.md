# Requirement scope (PRD-01)

## In scope

- Users: `platform_admin`, `expert_developer` via Expert Console and Expert API.
- Create / find / edit / archive / categorize Experts.
- Bind Experts to AgentScope native Agents (create-agent or bind record id).
- Jump to native Web UI for config/debug (`debug_url`).
- Taxonomy: categories, folders (unique name per category), tags; 409 on referenced delete.
- Binding health: `HEALTHY` | `UNHEALTHY` | `UNKNOWN`.
- Consume trusted principal (mock or forwarded); no Casdoor OIDC/JWKS in Extension.

## Out of scope

- Octop MCP/REST expert invocation, employee chat, files, tasks (stage 4A).
- Employee/department RBAC, subscriptions, Redis `auth_epoch`, Session/Workspace isolation (stage 2).
- Skill/MCP/Knowledge assembly (stage 3); Bundle/version/release/cost/evaluation (5–8).
- Changes to AgentScope core or native Web UI.
- Changes to the remote server's nginx/compose/runtime or code.
- Create idempotency keys (explicitly deferred).
